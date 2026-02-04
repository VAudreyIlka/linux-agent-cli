# Linux Intelligent Operations Assistant (CLI)

> 基于 **ReAct 范式** 开发的 C/S 架构 Linux 运维工具。

[![Python](https://img.shields.io/badge/Python-3.10-blue.svg)](https://www.python.org/)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.1-orange.svg)](https://langchain-ai.github.io/langgraph/)
[![DeepSeek](https://img.shields.io/badge/Model-DeepSeek--V3-blueviolet.svg)](https://www.deepseek.com/)

## 📖 项目描述 (Project Description)

本项目是一个基于 **LangGraph** 编排多智能体工作流的运维命令行工具。它整合了 **Hybrid RAG** (混合检索) 与 **MCP 协议**，支持用户通过自然语言指令，自动执行查阅文档、编写脚本及操作宿主机文件等任务。

系统采用 C/S 架构，服务端利用 **gRPC** 实现异步通信，客户端提供交互式 CLI 界面。

---

## 🛠️ 核心功能与实现 (Core Implementation)

以下内容对应项目核心技术点：

### 1. LangGraph 智能体架构
* **状态流转设计**: 基于 `StateGraph` 构建星型拓扑 (Star Topology)。在 State Schema 中使用 `operator.add` 作为 Reducer，实现了消息历史的不可变追加与状态管理。
* **多轮对话管理**: 在 Supervisor 节点实现了状态复位逻辑。通过显式重置路由标志位 (`state["type"]`)，确保系统在多轮交互中能正确切换上下文。
* **鲁棒性路由**: 针对模型偶尔返回 Markdown 格式导致的解析失败，编写了 Regex 预处理逻辑，提取代码块内容并结合 Pydantic 进行字段校验。

### 2. 混合检索增强 (Hybrid RAG)
* **异构索引构建**: 编写 ETL 管道解析 `tldr` 文档。将命令语义特征向量化存入 **Redis**，同时将“命令-参数”实体关系抽取至 **Neo4j**。
* **双路协同召回**: 检索时并行查询向量库与图数据库。利用 Neo4j 的显式实体关系补充纯向量检索在精确参数匹配上的不足，合并后注入 Prompt。

### 3. MCP 跨语言工具集成
* **协议客户端封装**: 基于 `langchain-mcp-adapters` 封装通用客户端。通过 `StdioServerParameters` 配置管道，在 Python 进程中托管并复用 Node.js 文件操作工具链。
* **路径安全**: 针对 Agent 编造虚拟路径导致的 `ENOENT` 问题，在 Tool 层动态注入 `os.path.abspath` 获取真实根目录，限制操作范围。

### 4. 服务化工程 (Service Engineering)
* **异步流式服务**: 利用 `grpc.aio` 实现全异步服务端。通过 `async for` 消费 LangGraph 事件流，并实时 `yield` 转换为 gRPC 响应，实现 Agent 思考过程 (Thought) 的透传。
* **混合运行时**: 在 Dockerfile 中通过构建脚本注入 Node.js v20 运行时，支持单容器内基于 Stdio 管道的 Python/Node.js 跨语言通信。

---

## 📂 项目结构 (Structure)

```text
linux-agent-cli/
├── docker-compose.yml      # 环境编排 (Redis, Neo4j, Server)
├── Dockerfile              # Python + Node.js 混合环境构建
├── protos/                 # gRPC 接口定义 (agent.proto)
├── scripts/
│   └── etl_pipeline.py     # tldr 数据处理脚本 (ETL)
└── src/
    └── MultiAgent/
        ├── Director.py     # LangGraph 状态机定义
        ├── McpHelper.py    # MCP 协议适配器
        ├── GraphLoader.py  # 知识库加载逻辑
        ├── server.py       # gRPC 异步服务端
        └── client.py       # CLI 客户端
