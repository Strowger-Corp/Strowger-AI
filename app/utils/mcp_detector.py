from typing import List, Dict, Any
import re
from config import get_mcp_server

def detect_mcp_tools_needed(content: str, context: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Detect if MCP tools are needed from message content.
    
    TODO: Implement your detection logic:
    - Pattern matching
    - Keyword detection
    - Context analysis
    - Tool suggestion
    """
    mcp_tools = []
    
    # TODO: Add your detection patterns
    mcp_patterns = context.get("mcp_patterns", {})
    
    for tool_name, pattern_config in mcp_patterns.items():
        pattern = pattern_config.get("pattern")
        if pattern and re.search(pattern, content, re.IGNORECASE):
            mcp_tools.append({
                "name": tool_name,
                "arguments": _extract_arguments(content, pattern_config),
                "id": f"{tool_name}_{hash(content)}"
            })
    
    # Auto-detect common patterns
    auto_detect = context.get("auto_detect_mcp", True)
    if auto_detect:
        detected = _auto_detect_tools(content)
        mcp_tools.extend(detected)
    
    return mcp_tools

def _extract_arguments(content: str, pattern_config: Dict[str, Any]) -> Dict[str, Any]:
    """Extract arguments from content using patterns."""
    args = {}
    
    extractors = pattern_config.get("extractors", {})
    for arg_name, extractor in extractors.items():
        if isinstance(extractor, str):
            match = re.search(extractor, content, re.IGNORECASE)
            if match:
                args[arg_name] = match.group(1) if match.groups() else match.group(0)
        elif callable(extractor):
            args[arg_name] = extractor(content)
    
    return args

def _auto_detect_tools(content: str) -> List[Dict[str, Any]]:
    """
    Auto-detect common tool patterns.
    
    TODO: Add your custom detection patterns
    """
    tools = []
    
    # Detection patterns (English + French)
    common_patterns = {
        "image_search": r"(imag\w*|photo\w*|picture\w*)\s+(?:(?:for|de|pour|of)\s+)?(.+?)(?:\s|$)",
        "news_search":  r"(news|actualit\w*)\s+(?:(?:about|sur|de)\s+)?(.+?)(?:\s|$)",
        "video_search": r"(vid(?:eo|éo)\w*|watch|regarder)\s+(?:(?:for|de|pour|of)\s+)?(.+?)(?:\s|$)",
        "web_search":   r"(search|find|lookup|query|recherche\w*|cherche\w*|trouve\w*)\s+(?:(?:for|pour)\s+)?(.+?)(?:\s|$)",
        "fetch":        r"(fetch|get|retrieve|download)\s+(.+?)(?:\s|$)",
        "execute":      r"(execute|run|call)\s+(.+?)(?:\s|$)"
    }
    
    for tool_name, pattern in common_patterns.items():
        matches = re.finditer(pattern, content, re.IGNORECASE)
        for match in matches:
            tools.append({
                "name": tool_name,
                "arguments": {"query": match.group(2) if match.groups() else match.group(0)},
                "id": f"{tool_name}_{hash(match.group(0))}"
            })
    
    return tools



def get_mcp(mode: str = None, user_id: str = None, mock_data_path: str = None):
    return get_mcp_server(mode=mode, user_id=user_id, mock_data_path=mock_data_path)

__all__ = ["get_mcp"]
