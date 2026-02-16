from typing import TypedDict, Annotated, Sequence, Dict, Any, List, Optional
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

class AgentState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]
    context: Dict[str, Any]
    session_id: Optional[str]
    processed_input: Optional[str]
    needs_mcp_tools: bool
    mcp_tools_needed: List[Dict[str, Any]]
    ready_for_response: bool
    error: Optional[str]
    response: Optional[str]
    tool_result: Optional[Any]
    doc_topics_result: Optional[Any]
    doc_topics_request: Optional[Dict[str, Any]]
    doc_structure_result: Optional[Any]
    doc_structure_request: Optional[Dict[str, Any]]
    doc_deadlines_result: Optional[Any]
    doc_deadlines_request: Optional[Dict[str, Any]]
    doc_recommend_result: Optional[Any]
    doc_recommend_request: Optional[Dict[str, Any]]
    email_classify_result: Optional[Any]
    email_classify_request: Optional[Dict[str, Any]]
    email_reply_result: Optional[Any]
    email_reply_request: Optional[Dict[str, Any]]
    route_key: Optional[str]
    config: Dict[str, Any]
    mcp_client: Any
    
from typing import Dict, Any

_state: Dict[str, Any] = {}


def get_state():
    return _state


def set_state(key: str, value: Any):
    _state[key] = value

__all__ = ["get_state", "set_state"]
