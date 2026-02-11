import os
from typing import Dict, Any
from dotenv import load_dotenv

load_dotenv()

def load_config() -> Dict[str, Any]:
    return {
        "llm": {
            "provider": os.getenv("LLM_PROVIDER", "bedrock"),
            "model": os.getenv("LLM_MODEL", "claude-3.5-sonnet"),
            "temperature": float(os.getenv("LLM_TEMPERATURE", "0.7")),
            "region": os.getenv("AWS_REGION", "us-east-1"),
            "max_tokens": int(os.getenv("BEDROCK_MAX_TOKENS", "4096")),
        },
        "mcp": {
            "servers": {
                "default": {
                    "command": os.getenv("MCP_COMMAND", "npx"),
                    "args": ["-y", "@modelcontextprotocol/server-example"],
                    "env": {}
                }
            }
        },
        "mcp_server": {
            "name": "strowger-mcp-server",
            "tools": []
        },
        "websocket": {
            "host": os.getenv("WS_HOST", "0.0.0.0"),
            "port": int(os.getenv("WS_PORT", "8000")),
            "allowed_origins": os.getenv("WS_ORIGINS", "*").split(",")
        },
        "logging": {
            "level": os.getenv("LOG_LEVEL", "INFO")
        },
        "langfuse": {
            "enabled": bool(os.getenv("LANGFUSE_PUBLIC_KEY")),
            "public_key": os.getenv("LANGFUSE_PUBLIC_KEY", ""),
            "secret_key": os.getenv("LANGFUSE_SECRET_KEY", ""),
            "host": os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com"),
        }
    }
