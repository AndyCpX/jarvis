"""Server MCP di prova (stdio) usato dai test: espone un solo tool 'add'."""
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("demo")


@mcp.tool()
def add(a: int, b: int) -> int:
    """Somma due numeri interi."""
    return a + b


if __name__ == "__main__":
    mcp.run()
