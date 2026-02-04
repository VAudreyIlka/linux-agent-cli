import asyncio
import grpc
import sys
import os

# --- 1. 搞定路径 ---
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.dirname(os.path.dirname(current_dir))
sys.path.append(root_dir)

from protos import agent_pb2, agent_pb2_grpc
from src.MultiAgent.Director import graph
from langchain_core.messages import HumanMessage


# 🔥 修改点 1：继承 LinuxAgentServicer (原来是 OpsAgentServicer)
class AgentService(agent_pb2_grpc.LinuxAgentServicer):

    async def Chat(self, request, context):
        print(f"收到请求: {request.user_input} (Session: {request.session_id})")

        inputs = {"messages": [HumanMessage(content=request.user_input)]}
        config = {"configurable": {"thread_id": request.session_id}}

        async for event in graph.astream(inputs, config, stream_mode="updates"):
            for node_name, node_content in event.items():
                if "messages" in node_content:
                    last_msg = node_content["messages"][-1]
                    response_text = last_msg.content

                    yield agent_pb2.ChatResponse(
                        content=response_text,
                        source=node_name
                    )


async def serve():
    server = grpc.aio.server()
    # 🔥 修改点 2：调用 add_LinuxAgentServicer_to_server
    agent_pb2_grpc.add_LinuxAgentServicer_to_server(AgentService(), server)

    server.add_insecure_port('[::]:50051')
    print("🚀 gRPC Server Started on port 50051")

    await server.start()
    await server.wait_for_termination()


if __name__ == '__main__':
    asyncio.run(serve())