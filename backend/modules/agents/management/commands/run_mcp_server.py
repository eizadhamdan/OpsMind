from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Start the OpsMind MCP server (stdio by default, --http for streamable HTTP on port 8765)."

    def add_arguments(self, parser):
        parser.add_argument("--http", action="store_true")
        parser.add_argument("--tenant", default="default")

    def handle(self, *args, **o):
        from modules.agents.mcp_server import build_server

        server = build_server(o["tenant"])
        server.run(transport="streamable-http" if o["http"] else "stdio")
