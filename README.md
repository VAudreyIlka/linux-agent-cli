# Linux Intelligent Operations Assistant (CLI)

> 🛠️ **A ReAct-based Linux Operations Agent** powered by LangGraph, Hybrid RAG, and MCP Protocol.

[![Python](https://img.shields.io/badge/Python-3.10-blue.svg)](https://www.python.org/)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.1-orange.svg)](https://langchain-ai.github.io/langgraph/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED.svg)](https://www.docker.com/)

基于 **ReAct 范式** 开发的 C/S 架构运维工具。利用 **LangGraph** 编排多智能体工作流，整合 **Redis + Neo4j** 混合检索与 **MCP 协议**，支持通过自然语言指令自动执行查阅文档、编写脚本及操作宿主机文件。

---

## 🌟 核心特性 (Key Features)

* **🧠 多智能体编排 (Agent Orchestration)**
    * 基于 `StateGraph` 构建星型拓扑 (Star Topology) 工作流。
    * 实现了多轮对话的状态复位与生命周期管理，解决死锁问题。
    * DeepSeek JSON Mode + Regex 双重校验，保障路由稳定性。

* **📚 混合检索增强 (Hybrid RAG)**
    * **双路召回**：结合 Redis (向量语义) 与 Neo4j (实体关系) 进行协同检索。
    * **图谱增强**：利用“命令-参数”关系图补全纯向量检索的精度缺陷。

* **🔌 跨语言工具集成 (MCP Integration)**
    * 通过 `Stdio` 管道接管 Node.js 子进程。
    * 在 Python 中复用 `@modelcontextprotocol/server-filesystem` 工具链。
    * 内置路径沙箱机制，防止 `ENOENT` 幻觉与越权操作。

* **⚡ 服务化工程 (Engineering)**
    * 全异步 gRPC 服务端 (`grpc.aio`)，支持 Server Streaming 实时响应。
    * Docker 混合运行时构建 (Python + Node.js v20)。

---

## 📂 项目结构 (Project Structure)

```text
linux-agent-cli/
├── docker-compose.yml      # 全栈环境编排 (Redis, Neo4j, Server)
├── Dockerfile              # 混合运行时构建 (Python + Node.js)
├── requirements.txt        # Python 依赖
├── .env.example            # 环境变量配置模版
├── protos/                 # gRPC 协议定义
│   ├── agent.proto
│   └── ...
├── scripts/
│   └── etl_pipeline.py     # RAG 数据清洗与入库脚本
└── src/
    └── MultiAgent/
        ├── Director.py     # LangGraph 状态机与路由逻辑
        ├── McpHelper.py    # MCP 协议客户端封装
        ├── GraphLoader.py  # 知识库加载器
        ├── client.py       # gRPC 客户端
        └── server.py       # gRPC 异步服务端
