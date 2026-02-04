import os
import asyncio
from typing import TypedDict, Annotated, Literal
from operator import add
import json

# --- LangChain / LangGraph 组件 ---
from langchain_community.vectorstores import Redis
from langchain_neo4j import Neo4jGraph
from langchain_core.messages import AnyMessage, HumanMessage, AIMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field
from langgraph.checkpoint.memory import InMemorySaver
# from langgraph.config import get_stream_writer  <-- 已注释，防止报错
from langgraph.constants import START, END
from langgraph.graph import StateGraph
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

# --- Agent 与 MCP 组件 ---
from langgraph.prebuilt import create_react_agent
from langchain_mcp_adapters.client import MultiServerMCPClient

# --- 1. 配置参数 (优先读取环境变量，适配 Docker) ---
SILICON_TOKEN = os.getenv("SILICON_TOKEN", "")
# 注意：Docker 内部会自动将 REDIS_URL 设置为 redis://redis_db:6379
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
INDEX_NAME = os.getenv("INDEX_NAME", "linux_man_index")

NEO4J_URI = os.getenv("NEO4J_URI", "")
NEO4J_USER = os.getenv("NEO4J_USER", "")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")

# 节点列表
NODES = ["log_diagnose", "server_monitor", "script_gen", "filesystem", "other"]

# --- 2. 初始化模型与数据库连接 ---
llm = ChatOpenAI(
    model_name="deepseek-ai/DeepSeek-V3",
    api_key=SILICON_TOKEN,
    base_url="https://api.siliconflow.cn/v1",
    temperature=0  # 设置为0，让路由决策更稳定
)

embeddings = OpenAIEmbeddings(
    openai_api_base="https://api.siliconflow.cn/v1",
    openai_api_key=SILICON_TOKEN,
    model="Qwen/Qwen3-Embedding-8B",
    check_embedding_ctx_length=False
)

print(">>> 🔌 正在连接 Redis 向量库...")
redis_schema = {"content": "content", "content_vector": "content_vector", "metadata": []}
try:
    vectorstore = Redis.from_existing_index(
        embedding=embeddings,
        redis_url=REDIS_URL,
        index_name=INDEX_NAME,
        schema=redis_schema
    )
    print("✅ Redis 连接成功")
except Exception as e:
    # 仅打印错误，不中断程序，允许降级运行
    print(f"❌ Redis 连接失败: {e}")
    vectorstore = None

print(">>> 🔌 正在连接 Neo4j 云端图谱...")
try:
    neo4j_graph = Neo4jGraph(url=NEO4J_URI, username=NEO4J_USER, password=NEO4J_PASSWORD)
    print("✅ Neo4j 连接成功")
except Exception as e:
    print(f"❌ Neo4j 连接失败: {e}")
    neo4j_graph = None


# --- 3. 定义状态与路由结构 ---

class State(TypedDict):
    messages: Annotated[list[AnyMessage], add]
    type: str


class RouteQuery(BaseModel):
    """Decision on which expert to route the query to."""
    route: Literal["log_diagnose", "server_monitor", "script_gen", "filesystem", "other"] = Field(
        ...,
        description="Select the best node. You must use the key 'route' in your JSON output."
    )


# --- 4. 核心节点实现 ---

def supervisor_node(state: State):
    """大脑节点：分析用户意图，分发任务 (修复 Prompt 转义版)"""
    user_input = state["messages"][-1].content
    print(f">>> [Brain] Supervisor 收到请求: {user_input[:50]}...", flush=True)

    # 1. 强制重置状态，防止多轮对话卡死
    state["type"] = "decision_making"

    # 2. 核心 Prompt 修改
    system_prompt = """你是一个 Linux 智能运维系统的中央调度大脑。
    请分析用户问题，选择下一步该由哪个节点处理。

    可选节点：
    - log_diagnose: 回答报错原因、命令用法、Linux原理 (Hybrid RAG)。
    - server_monitor: 查看系统资源、模拟执行监控命令 (Tools)。
    - script_gen: 编写 Shell/Python 脚本代码 (Code Gen)。
    - filesystem: 读取、写入、列出本地文件内容 (MCP)。
    - other: 闲聊或无法处理的问题。

    ⚠️ 严格输出 JSON 格式，不要包含 Markdown 标记。
    必须严格遵守以下 JSON 结构示例（注意 Key 必须是 "route"）：
    {{ "route": "节点名称" }}
    """
    # 👆 注意上面： {{ "route": ... }} 变成了双花括号！这是给 LangChain 看的转义符。

    chain = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("human", "{question}")
    ]) | llm

    decision = "other"

    try:
        print("   [Brain] 正在调用 DeepSeek API...", flush=True)
        response = chain.invoke({"question": user_input})
        content = response.content.strip()

        # 清洗 Markdown
        content = content.replace("```json", "").replace("```", "").strip()

        # 解析 JSON
        import json
        data = json.loads(content)
        decision = data.get("route", "other")

        print(f"   [Brain] ✅ 路由决定 -> {decision}", flush=True)

    except Exception as e:
        print(f"❌ [Brain] 路由解析异常: {e}", flush=True)
        # 兜底逻辑
        input_lower = user_input.lower()
        if any(kw in input_lower for kw in ["文件", "目录", "看看", "读取", "ls", "cat", "src"]):
            decision = "filesystem"
        elif "脚本" in input_lower or "代码" in input_lower:
            decision = "script_gen"
        elif any(kw in input_lower for kw in ["监控", "top", "cpu", "内存"]):
            decision = "server_monitor"

        print(f"   [Brain] 触发兜底策略 -> {decision}", flush=True)

    return {"type": decision}


def filesystem_node(state: State):
    """基于 MCP 的文件系统操作 (Streaming Debug版)"""
    print(">>> [Filesystem] 正在启动 MCP Client...", flush=True)
    last_message = state["messages"][-1].content

    current_dir = os.path.dirname(os.path.abspath(__file__))
    allowed_path = current_dir

    async def run_mcp_agent():
        client = MultiServerMCPClient(
            {
                "filesystem": {
                    "command": "npx",
                    "args": ["-y", "@modelcontextprotocol/server-filesystem", allowed_path],
                    "transport": "stdio"
                }
            }
        )

        try:
            print("   [Filesystem] 正在连接 MCP Server...", flush=True)
            tools = await client.get_tools()
            # 🔥 打印工具列表，自证清白
            tool_names = [t.name for t in tools]
            print(f"   [Filesystem] 已加载工具: {tool_names[:5]}... (共{len(tools)}个)", flush=True)
        except Exception as tool_err:
            return f"获取 MCP 工具失败: {tool_err}"

        fs_system_prompt = f"""你是一个文件管理助手。
        你现在拥有的权限根目录是: {allowed_path}

        请直接调用工具完成用户请求。
        - 读文件用: read_file
        -看目录用: list_directory
        """

        agent_app = create_react_agent(llm, tools)

        messages_input = [
            SystemMessage(content=fs_system_prompt),
            HumanMessage(content=last_message)
        ]

        print("   [Filesystem] 🟢 开始执行 Agent 循环...", flush=True)
        final_content = "MCP 执行未返回结果"

        # 🔥 改用 astream (流式) 并打印中间步骤
        async for chunk in agent_app.astream({"messages": messages_input}):
            for key, value in chunk.items():
                if key == "agent":
                    # 打印 AI 的思考或工具调用意图
                    if "messages" in value:
                        msg = value["messages"][-1]
                        if hasattr(msg, "tool_calls") and msg.tool_calls:
                            for tc in msg.tool_calls:
                                print(f"   [Filesystem] 🛠️ AI 尝试调用工具: {tc['name']} (参数: {tc['args']})",
                                      flush=True)
                        else:
                            print(f"   [Filesystem] 🤔 AI 思考中: {msg.content[:50]}...", flush=True)

                elif key == "tools":
                    # 打印工具的执行结果
                    if "messages" in value:
                        tool_msg = value["messages"][-1]
                        print(f"   [Filesystem] 📄 工具返回结果: {tool_msg.content[:100]}...", flush=True)

            # 记录最后的结果用于返回
            if "messages" in chunk.values():
                # 这里逻辑稍微简化，取最后一条消息作为结果
                pass

        # 重新获取完整的最后一条消息
        final_result = await agent_app.ainvoke({"messages": messages_input})
        final_content = final_result["messages"][-1].content

        print("   [Filesystem] ✅ 任务完成", flush=True)
        return final_content

    try:
        final_response = asyncio.run(run_mcp_agent())
    except Exception as e:
        final_response = f"文件系统操作失败: {str(e)}"
        print(f"❌ MCP Error: {e}", flush=True)

    return {"messages": [AIMessage(content=final_response)], "type": "filesystem"}

def log_diagnose_node(state: State):
    print(">>> [RAG] 进入日志诊断/知识库节点")
    if not state.get("messages"): return {"type": "end"}

    question = state["messages"][-1].content
    extract_chain = ChatPromptTemplate.from_messages([
        ("system", "提取核心 Linux 命令或关键词，只输出一个词，不要标点。"),
        ("human", "{text}")
    ]) | llm | StrOutputParser()

    try:
        keyword = extract_chain.invoke({"text": question}).strip()
        print(f"   [RAG] 提取关键词: {keyword}")
    except:
        keyword = question

    context_parts = []
    if vectorstore:
        try:
            docs = vectorstore.similarity_search(keyword, k=2)
            if docs:
                redis_context = "\n".join([f"- {d.page_content[:150]}..." for d in docs])
                context_parts.append(f"【文档参考】:\n{redis_context}")
                print(f"   [RAG] Redis 命中 {len(docs)} 条文档")
        except Exception as e:
            print(f"   [RAG] Redis 查询失败: {e}")

    if neo4j_graph:
        try:
            cypher_query = """
            MATCH (n) WHERE toLower(toString(n.id)) CONTAINS toLower($kw)
            OPTIONAL MATCH (n)-[r]-(m) RETURN n.id, type(r), m.id, m.description LIMIT 5
            """
            graph_data = neo4j_graph.query(cypher_query, {"kw": keyword})
            if graph_data:
                neo4j_list = []
                for row in graph_data:
                    n_id = row.get('n.id')
                    if row.get('type(r)') and row.get('m.id'):
                        neo4j_list.append(f"- {n_id} --[{row['type(r)']}]--> {row['m.id']}")
                    else:
                        neo4j_list.append(f"- 找到节点: {n_id}")
                context_str = "\n".join(list(set(neo4j_list)))
                context_parts.append(f"【图谱关联】:\n{context_str}")
                print(f"   [RAG] Neo4j 命中 {len(neo4j_list)} 条关系")
        except Exception as e:
            print(f"   [RAG] Neo4j Error: {e}")

    final_context = "\n\n".join(context_parts) if context_parts else "未找到资料"
    prompt = ChatPromptTemplate.from_messages([
        ("system", "基于资料回答问题:\n{context}"), ("human", "{question}")
    ])
    response = (prompt | llm).invoke({"context": final_context, "question": question})
    return {"messages": [AIMessage(content=response.content)], "type": "log_diagnose"}


def script_gen_node(state: State):
    print(">>> [Script] 进入脚本生成节点")
    question = state["messages"][-1].content
    prompt = ChatPromptTemplate.from_messages([
        ("system", "编写 Shell/Python 脚本，包含注释。"), ("human", "{question}")
    ])
    response = (prompt | llm).invoke({"question": question})
    return {"messages": [AIMessage(content=response.content)], "type": "script_gen"}


def server_monitor_node(state: State):
    print(">>> [Monitor] 进入监控节点")
    question = state["messages"][-1].content
    mock_observation = "top - load average: 0.05, 0.03, 0.01\nMem: 1500.0 free"
    prompt = ChatPromptTemplate.from_messages([
        ("system", "根据结果回答:\n{observation}"), ("human", "{question}")
    ])
    response = (prompt | llm).invoke({"observation": mock_observation, "question": question})
    return {"messages": [AIMessage(content=response.content)], "type": "server_monitor"}


def other_node(state: State):
    return {"messages": [AIMessage(content="我是 Linux 运维助手，请问有什么关于服务器、脚本或报错的问题吗？")],
            "type": "other"}


def routing_func(state: State):
    destination = state["type"]
    if destination == END: return END
    if destination in NODES: return f"{destination}_node"
    return "other_node"


# --- 5. 构建图谱 ---

builder = StateGraph(State)
builder.add_node("supervisor_node", supervisor_node)
builder.add_node("log_diagnose_node", log_diagnose_node)
builder.add_node("script_gen_node", script_gen_node)
builder.add_node("server_monitor_node", server_monitor_node)
builder.add_node("other_node", other_node)
builder.add_node("filesystem_node", filesystem_node)

builder.add_edge(START, "supervisor_node")
builder.add_conditional_edges("supervisor_node", routing_func, {
    "log_diagnose_node": "log_diagnose_node",
    "script_gen_node": "script_gen_node",
    "server_monitor_node": "server_monitor_node",
    "filesystem_node": "filesystem_node",
    "other_node": "other_node",
    END: END
})
builder.add_edge("log_diagnose_node", END)
builder.add_edge("script_gen_node", END)
builder.add_edge("server_monitor_node", END)
builder.add_edge("filesystem_node", END)
builder.add_edge("other_node", END)

checkpointer = InMemorySaver()

graph = builder.compile(checkpointer=checkpointer)