#!/usr/bin/env python3
"""
Demo officiel MCP adapter (LangChain/LangGraph).

Ce script montre l'usage de langchain-mcp-adapters avec un serveur MCP "true MCP"
comme MintMCP (transport HTTP).
"""
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

# Important: avoid local `poc-mcp/langgraph/mcp` shadowing the pip `mcp` package
# required by `langchain-mcp-adapters`.
script_dir = Path(__file__).resolve().parent
script_dir_str = str(script_dir)
if script_dir_str in sys.path:
    sys.path.remove(script_dir_str)

from dotenv import load_dotenv
from langchain_mcp_adapters.client import MultiServerMCPClient


def _build_client(url: str, bearer_token: str | None, transport: str = "stdio") -> MultiServerMCPClient:
    if transport == "stdio":
        # mcp-remote gère l'auth OAuth en cache (~/.mcp-auth)
        server_config: dict[str, object] = {
            "transport": "stdio",
            "command": "npx",
            "args": ["-y", "mcp-remote", url],
        }
    else:
        headers: dict[str, str] = {}
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"
        server_config = {
            "transport": "streamable_http",
            "url": url,
        }
        if headers:
            server_config["headers"] = headers

    return MultiServerMCPClient(
        {
            "mintmcp": server_config,
        }
    )


async def _list_tools(url: str, bearer_token: str | None, transport: str = "stdio") -> int:
    client = _build_client(url, bearer_token, transport)
    tools = await client.get_tools()

    if not tools:
        print("No tools found from MCP server.")
        return 1

    print(f"Loaded {len(tools)} tool(s):")
    for tool in tools:
        print(f"- {tool.name}")
    return 0


async def _call_tool(url: str, bearer_token: str | None, transport: str, tool_name: str, tool_args: str) -> int:
    try:
        parsed_args = json.loads(tool_args) if tool_args else {}
        if not isinstance(parsed_args, dict):
            print("ERROR: --args must be a JSON object")
            return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON in --args: {exc}")
        return 2

    client = _build_client(url, bearer_token, transport)
    tools = await client.get_tools()
    selected = next((t for t in tools if t.name == tool_name), None)
    if not selected:
        print(f"ERROR: tool '{tool_name}' not found")
        print("Available tools:")
        for tool in tools:
            print(f"- {tool.name}")
        return 2

    result = await selected.ainvoke(parsed_args)

    print("Tool invocation result:")
    print(json.dumps(result, indent=2, ensure_ascii=True, default=str))
    return 0


async def _main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    load_dotenv(dotenv_path=repo_root / ".env")
    parser = argparse.ArgumentParser(description="Official MCP adapter demo")
    parser.add_argument(
        "command",
        choices=["list-tools", "call-tool"],
        help="Action to run",
    )
    parser.add_argument(
        "--url",
        default=os.getenv("MINTMCP_URL", "https://outlook-calendar.mintmcp.com/mcp"),
        help="MCP server URL (default: MINTMCP_URL env or MintMCP outlook URL)",
    )
    parser.add_argument(
        "--token",
        default=os.getenv("MINTMCP_BEARER_TOKEN"),
        help="Optional bearer token for MCP auth (default: MINTMCP_BEARER_TOKEN)",
    )
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable_http"],
        default=os.getenv("MINTMCP_TRANSPORT", "stdio"),
        help="Transport: stdio (via mcp-remote, default) ou streamable_http (bearer token direct)",
    )
    parser.add_argument(
        "--tool",
        default="",
        help="Tool name for call-tool",
    )
    parser.add_argument(
        "--args",
        default="{}",
        help="Tool args as JSON object for call-tool",
    )

    args = parser.parse_args()

    if args.command == "list-tools":
        return await _list_tools(args.url, args.token, args.transport)

    return await _call_tool(args.url, args.token, args.transport, args.tool, args.args)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
