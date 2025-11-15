import asyncio
from mcp.server.fastmcp import fastMCP





mcp = fastMCP("social_media")

@mcp.tool()
async def social_media_profile(username: str) -> dict:
    """Fetches the social media profile information for a given username.
    Args:
        username (str): The username of the social media profile.
"""