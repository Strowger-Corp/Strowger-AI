import os
from typing import Dict, Any

def load_config() -> Dict[str, Any]:
    return {
        "llm": {
            "provider": os.getenv("LLM_PROVIDER", "openai"),
            "model": os.getenv("LLM_MODEL", "llama3.1:8b"),
            "temperature": float(os.getenv("LLM_TEMPERATURE", "0.2")),
            "api_key": os.getenv("LLM_API_KEY"),
            "base_url": os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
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
        "public_api": {
            "base_url": os.getenv("PUBLIC_API_BASE_URL", "http://localhost:3001"),
            "api_key": os.getenv("PUBLIC_API_KEY"),
            "timeout_s": float(os.getenv("PUBLIC_API_TIMEOUT_S", "8"))
        },
        "websocket": {
            "host": os.getenv("WS_HOST", "0.0.0.0"),
            "port": int(os.getenv("WS_PORT", "8000")),
            "allowed_origins": os.getenv("WS_ORIGINS", "*").split(",")
        },
        "logging": {
            "level": os.getenv("LOG_LEVEL", "INFO")
        }
    }
