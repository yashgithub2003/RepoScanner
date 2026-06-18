from langchain_mcp_adapters.client import MultiServerMCPClient


async def get_mcp_tools():

    client = MultiServerMCPClient(
        {
            "repo_tools": {
                "command": "uv",
                "args": [
                    "run",
                    "mcp_server/repo_tool.py"
                ],
                "transport": "stdio",
            },
        }
    )

    tools = await client.get_tools()

    return {
        tool.name: tool
        for tool in tools
    }