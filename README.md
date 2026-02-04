# Linux 智能运维助手 (命令行工具)

> 技术栈：Python, LangGraph, DeepSeek-V3, MCP, Redis, Neo4j, Docker, gRPC

## 项目描述
基于 **ReAct 范式** 开发的 C/S 架构运维工具。利用 **LangGraph** 编排多智能体工作流，整合 **Hybrid RAG** 与 **MCP 协议**，支持通过自然语言指令自动执行查阅文档、编写脚本及操作宿主机文件。

---

## 核心工作

### LangGraph 智能体架构 (Agent Orchestration)
* **状态流转设计**：基于 `StateGraph` 构建星型拓扑 (Star Topology) 工作流。在 State Schema 中使用 `operator.add` 作为 Reducer 函数，实现了消息历史 (messages) 的不可变追加 (Append-only) 与上下文状态管理。
* **多轮对话生命周期管理**：针对 LangGraph 的状态持久化机制，在 Supervisor 节点实现了状态复位逻辑。通过显式重置路由标志位 (`state["type"]`)，确保了系统在多轮交互中能正确切换上下文，支持连续的对话任务。
* **鲁棒性路由**：利用 DeepSeek 的 JSON Mode 输出结构化指令。针对模型偶尔返回 Markdown 格式 (```json) 导致 JSON 解析失败的情况，编写了基于 Regex 的预处理逻辑，提取 Markdown 代码块内的纯文本内容，并结合 Pydantic 进行字段缺失校验，确保路由指令的稳定解析。

### 混合检索增强 (Hybrid RAG)
* **异构索引构建**：编写 ETL 管道解析 `tldr` 项目的 Markdown 文档，将命令语义特征向量化存入 Redis，同时将“命令-参数”实体关系抽取至 Neo4j，构建了支持向量与图谱互补的混合知识库。
* **双路协同召回**：在检索阶段并行查询向量库与图数据库。利用 Neo4j 中的显式实体关系，补充了纯向量检索在精确参数匹配上的不足，将检索到的图谱上下文与向量文档合并后注入 Prompt。

### MCP 跨语言工具集成 (Tool Integration)
* **协议客户端封装**：基于 `langchain-mcp-adapters` 封装通用客户端，通过 `StdioServerParameters` 配置标准输入输出管道，在 Python 进程中托管并复用 Node.js 生态的文件操作工具链，实现了跨语言的工具调用。
* **幻觉路径修复**：针对 Agent 编造虚拟路径导致的 `ENOENT` 报错，在 Tool 定义层动态注入 `os.path.abspath` 获取宿主机真实根目录，并在 SystemMessage 中严格限制文件操作范围。

### 服务化工程落地 (Service Engineering)
* **异步流式服务实现**：利用 `grpc.aio` 实现全异步服务端。通过 `async for` 消费 LangGraph 的 `astream` 生成器产出的事件流，并实时 `yield` 转换为 gRPC 的流式响应，实现了 Agent 思考过程 (Thought) 的实时透传，避免了客户端的长轮询等待。
* **混合运行时集成**：在 Dockerfile 中通过构建脚本注入 Node.js v20 运行时，使容器具备了同时执行 Python 主进程与 Node.js 子进程的能力，从而支持基于 Stdio 管道的跨语言通信，无需引入额外的 Sidecar 容器。

---

## 📂 项目结构 (Structure)

```text
linux-agent-cli/
├── docker-compose.yml      # 全栈环境编排 (Redis, Neo4j, Server)
├── Dockerfile              # Python + Node.js 混合环境构建
├── protos/                 # gRPC 协议定义 (agent.proto)
├── scripts/
│   └── etl_pipeline.py     # RAG 数据清洗与入库脚本
└── src/
    └── MultiAgent/
        ├── Director.py     # LangGraph 状态机与路由逻辑
        ├── McpHelper.py    # MCP 协议客户端封装
        ├── GraphLoader.py  # 知识库加载器
        ├── client.py       # gRPC 客户端
        └── server.py       # gRPC 异步服务端

```

---

## 🚀 快速开始 (Quick Start)

### 1. 环境准备

确保本地已安装 [Docker](https://www.docker.com/) 和 [Docker Compose](https://docs.docker.com/compose/)。

### 2. 配置环境变量

复制配置文件模版：

```bash
cp .env.example .env

```

编辑 `.env` 文件，填入必要的 API Key：

```ini
# DeepSeek / SiliconFlow API Configuration
SILICON_TOKEN=sk-xxxxxxxxxxxx

# Database Configuration (Docker defaults)
REDIS_URL=redis://redis_db:6379
NEO4J_URI=bolt://neo4j_db:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=password

```

### 3. 启动服务

使用 Docker Compose 一键启动所有服务（首次启动会自动构建镜像）：

```bash
docker-compose up -d --build

```

### 4. 初始化知识库 (ETL)

服务启动后，需要解析 `tldr` 文档并写入 Redis 和 Neo4j：

```bash
# 进入容器执行 ETL 脚本
docker-compose exec server python src/MultiAgent/GraphLoader.py

```

### 5. 运行客户端

进入容器运行 CLI 客户端（或在本地运行，需确保 python 环境一致）：

```bash
docker-compose exec server python src/MultiAgent/client.py

```

---

## 🛠️ 开发指南

* **修改协议**: 如果修改了 `protos/agent.proto`，需要重新生成 Python 代码：
```bash
python -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. protos/agent.proto

```


* **调试 MCP**: 日志中如果出现 `ENOENT`，请检查 `McpHelper.py` 中的挂载路径配置。

---

## 📄 License

[MIT](https://www.google.com/search?q=LICENSE) © VAudrey Ilka

```

```
