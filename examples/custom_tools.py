from app.services.mcp.tools import register_tool
from typing import Dict, Any
import asyncio

async def example_search_tool(query: str) -> str:
    return f"Search results for: {query}"

async def example_calculator_tool(operation: str, a: float, b: float) -> float:
    if operation == "add":
        return a + b
    elif operation == "subtract":
        return a - b
    elif operation == "multiply":
        return a * b
    elif operation == "divide":
        return a / b if b != 0 else 0.0
    else:
        raise ValueError(f"Unknown operation: {operation}")

def setup_custom_tools():
    register_tool(
        name="search",
        description="Search for information",
        handler=example_search_tool,
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"}
            },
            "required": ["query"]
        }
    )
    
    register_tool(
        name="calculator",
        description="Perform mathematical operations",
        handler=example_calculator_tool,
        input_schema={
            "type": "object",
            "properties": {
                "operation": {"type": "string", "enum": ["add", "subtract", "multiply", "divide"]},
                "a": {"type": "number"},
                "b": {"type": "number"}
            },
            "required": ["operation", "a", "b"]
        }
    )
