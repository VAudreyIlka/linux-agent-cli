import shutil
import asyncio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from langchain_core.tools import tool


class McpFileSystemClient:
    def __init__(self, allowed_directory: str):
        """
        初始化文件系统 MCP 客户端
        :param allowed_directory: 允许 AI 访问的根目录 (安全起见，不要给 C:\)
        """
        self.allowed_directory = allowed_directory
        self.tools = []

        # 检查是否安装了 npm/npx
        if not shutil.which("npx"):
            raise RuntimeError("❌ 未找到 npx！请先安装 Node.js 以使用 MCP Server。")

        # 定义服务器启动参数
        self.server_params = StdioServerParameters(
            command="npx",
            args=["-y", "@modelcontextprotocol/server-filesystem", self.allowed_directory],
        )

    async def get_langchain_tools(self):
        """
        连接 MCP Server，获取工具，并转换为 LangChain 可用的格式
        """
        # 注意：这里我们使用一个临时的连接来获取工具定义
        # 在实际执行时，LangChain 可能需要保持连接，这里简化为"获取工具列表"
        # 真正的 MCP 结合 LangGraph 通常需要长连接管理，
        # 这里我们用一种"各种工具的 Wrapper"方式来实现简易集成。

        tools = []

        # 定义一个读取文件的 LangChain Tool，内部调用 MCP
        # 注意：为了简化，我们在 Tool 内部建立临时连接。
        # 生产环境应该维护一个全局的长连接 Session。

        @tool
        async def read_file(path: str) -> str:
            """
            读取指定路径文件的内容。用于查看日志、配置文件或代码。
            输入必须是绝对路径或相对路径。
            """
            async with stdio_client(self.server_params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    try:
                        # 调用 MCP 的 read_file 工具
                        result = await session.call_tool("read_file", arguments={"path": path})
                        return result.content[0].text
                    except Exception as e:
                        return f"❌ 读取失败: {str(e)}"

        @tool
        async def list_directory(path: str) -> str:
            """
            列出目录下的所有文件和文件夹。
            """
            async with stdio_client(self.server_params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    try:
                        result = await session.call_tool("list_directory", arguments={"path": path})
                        return result.content[0].text
                    except Exception as e:
                        return f"❌ 列出目录失败: {str(e)}"

        return [read_file, list_directory]


# 测试代码
if __name__ == "__main__":
    async def test():
        # 允许它访问你的项目目录
        client = McpFileSystemClient("D:\\Linux-assist")
        tools = await client.get_langchain_tools()
        print(f"✅ 获取到 {len(tools)} 个 MCP 工具")

        # 测试读取
        print("📂 尝试读取 Director.py 的前 100 个字符...")
        content = await tools[0].invoke({"path": "D:\\Linux-assist\\src\\MultiAgent\\Director.py"})
        print(content[:100])


    asyncio.run(test())