import asyncio
import grpc
import sys
import os

# --- 路径处理 (保持不变) ---
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from protos import agent_pb2, agent_pb2_grpc


async def main():
    # 1. 建立通道 (Channel) - 在循环外面建立，保持长连接
    # ⚠️ 注意：如果你是在 Docker 外部运行，这里连接 localhost:50051 是对的
    async with grpc.aio.insecure_channel('localhost:50051') as channel:

        # 2. 创建存根 (Stub)
        stub = agent_pb2_grpc.LinuxAgentStub(channel)

        # 定义一个固定的 session_id，这样多轮对话时 AI 还能记得你刚才说过什么
        session_id = "interactive_user_001"

        print("\n" + "=" * 50)
        print("🚀 Linux 智能助手 (gRPC Client) 已连接！")
        print("💡 提示：输入 'q' 或 'exit' 退出")
        print("=" * 50 + "\n")

        # 3. 进入交互循环
        while True:
            # 获取用户输入
            try:
                user_input = input("👉 你: ").strip()
            except EOFError:
                break  # 处理 Ctrl+D 退出

            if not user_input:
                continue

            if user_input.lower() in ['q', 'exit', 'quit']:
                print("👋 再见！")
                break

            # 构造请求
            req = agent_pb2.ChatRequest(
                session_id=session_id,
                user_input=user_input
            )

            print("🤖 AI 思考中...", end="\r")  # \r 可以在同一行刷新

            try:
                # 4. 调用远程流式接口
                # 这里的 async for 会等待服务器把结果一段段推回来
                async for response in stub.Chat(req):
                    # 打印格式：[节点名] 回复内容
                    # 这里的 flush=True 确保内容立刻显示出来
                    print(f"\n[{response.source}] 说:\n{response.content}\n")
                    print("-" * 30)

            except grpc.RpcError as e:
                print(f"\n❌ 通信错误: {e.code()} - {e.details()}")
            except Exception as e:
                print(f"\n❌ 未知错误: {e}")


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n👋 强制退出")