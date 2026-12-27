"""ASGI entry point for deployments with the mcp extra."""

from .mcp_server import create_server

app = create_server().http_app(transport="streamable-http", stateless_http=True)
