import os
from typing import Dict, Any
from dotenv import load_dotenv

load_dotenv()

def load_config() -> Dict[str, Any]:
    return {
        "llm": {
            "provider": os.getenv("LLM_PROVIDER", "google"),
            "model": os.getenv("LLM_MODEL", "gemini-2.5-flash"),
            "temperature": float(os.getenv("LLM_TEMPERATURE", "0.7")),
            "api_key": os.getenv("LLM_API_KEY"),
            "base_url": os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
            "provider": os.getenv("LLM_PROVIDER", "google"),
            "model": os.getenv("LLM_MODEL", "gemini-2.5-flash"),
            "temperature": float(os.getenv("LLM_TEMPERATURE", "0.7")),
            "api_key": os.getenv("LLM_API_KEY")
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
        }
    }
