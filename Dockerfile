# 1. 基础镜像：使用官方轻量级 Python 3.10
FROM python:3.10-slim

# 2. 设置工作目录
WORKDIR /app

# 3. 安装系统依赖 & Node.js
# 为什么？因为你的 Agent 需要调用 'npx' 来启动 MCP Server
# 3. 安装系统依赖 & Node.js (🔥 升级到 20.x)
RUN apt-get update && apt-get install -y \
    curl \
    gnupg \
    && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y nodejs \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# 4. 复制依赖清单并安装 Python 包
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 5. 安装 gRPC 编译工具 (确保容器内能编译 proto)
RUN pip install grpcio-tools

# 6. 复制项目代码
COPY . .

# 7. 重新编译 Proto (确保版本兼容)
# 这步很关键，防止你本地编译的 py 文件和容器环境不一致
RUN python -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. protos/agent.proto

# 8. 设置环境变量
# 强制设置 Python 路径，防止 ModuleNotFoundError
ENV PYTHONPATH=/app

# 9. 暴露 gRPC 端口
EXPOSE 50051

# 10. 启动命令
#CMD ["python", "src/MultiAgent/server.py"]
CMD ["python", "-u", "src/MultiAgent/server.py"]