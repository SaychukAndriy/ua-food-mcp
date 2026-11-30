"""MCP server for a Ukrainian food & nutrition database."""


def main() -> None:
    """Entry point for `uv run ua-food-mcp`: start the server over stdio."""
    from ua_food_mcp.server import mcp

    mcp.run()
