from langgraph.graph import StateGraph, END
from langchain_core.messages import HumanMessage
from app.services.mcp.web_search import setup_web_search
from app.nodes import (
    process_input_node,
    mcp_tool_node,
    decision_node,
    doc_topics_node,
    response_node,
    error_handler_node
)
from app.utils.logger import get_logger
from app.utils.state import AgentState
from app.services.mcp.client import MCPClient
from app.services.mcp.server import MCPServer, set_mcp_server
from app.services.mcp.google_calendar import setup_google_calendar
from typing import Any, List, Dict, Optional

logger = get_logger(__name__)

_orchestrator_instance = None

class Orchestrator:
    def __init__(self, config: dict = None):
        self.config = config or {}
        self.mcp_client = MCPClient(self.config.get("mcp", {}))
        self.mcp_server = MCPServer(self.config.get("mcp_server", {}))
        set_mcp_server(self.mcp_server)   # publish as the singleton for all nodes
        self.graph = self._build_graph()
        setup_web_search()                # registers tools on the singleton MCPServer
        setup_google_calendar()
    
    def _build_graph(self) -> StateGraph:
        """
        Simple workflow:
        1. Input → Clean message
        2. Decision → Check if tool needed
        3. If tool needed → MCP Tool → Back to Decision
        4. If no tool → Response → End
        5. If error → Error Handler → End
        """
        workflow = StateGraph(AgentState)
        
        # Add nodes
        workflow.add_node("process_input", process_input_node)
        workflow.add_node("decision", decision_node)
        workflow.add_node("mcp_tools", mcp_tool_node)
        workflow.add_node("doc_topics", doc_topics_node)
        workflow.add_node("response", response_node)
        workflow.add_node("error_handler", error_handler_node)
        
        # Start here
        workflow.set_entry_point("process_input")
        
        # Flow: Input → Decision
        workflow.add_edge("process_input", "decision")
        
        # Decision routes to: MCP Tools, Response, or Error Handler
        workflow.add_conditional_edges(
            "decision",
            self._route_decision,
            {
                "mcp_tools": "mcp_tools",
                "doc_topics": "doc_topics",
                "response": "response",
                "error": "error_handler"
            }
        )
        
        # After MCP tools, go back to decision
        workflow.add_edge("mcp_tools", "decision")

        # Doc topics can finish directly or route to error handler.
        workflow.add_conditional_edges(
            "doc_topics",
            self._route_doc_topics,
            {
                "error_handler": "error_handler",
                "end": END
            }
        )
        
        # Response can still route to error_handler when node returns an error
        workflow.add_conditional_edges(
            "response",
            self._route_response,
            {
                "error_handler": "error_handler",
                "end": END
            }
        )
        workflow.add_edge("error_handler", END)
        
        return workflow.compile()
    
    def _route_decision(self, state: AgentState) -> str:
        """Simple routing: check state flags"""
        if state.get("error"):
            return "error"
        if state.get("route_key") == "doc_topics":
            return "doc_topics"
        if state.get("needs_mcp_tools"):
            return "mcp_tools"
        return "response"

    def _route_doc_topics(self, state: AgentState) -> str:
        """Route doc topic node output to error handler when needed."""
        if state.get("error"):
            return "error_handler"
        return "end"

    def _route_response(self, state: AgentState) -> str:
        """Route response output to error handler when response node sets an error."""
        if state.get("error"):
            return "error_handler"
        return "end"
    
    async def process(self, input_data: dict) -> dict:
        """Process a message through the workflow"""
        try:
            context = input_data.get("context", {})
            if "llm" not in context:
                context["llm"] = self.config.get("llm", {})

            initial_state = {
                "messages": [HumanMessage(content=input_data.get("message", ""))],
                "context": context,
                "session_id": input_data.get("session_id"),
                "mcp_client": self.mcp_client,
                "config": self.config,
                "needs_mcp_tools": False,
                "mcp_tools_needed": [],
                "doc_topics_request": None,
                "route_key": None,
                "error": None
            }

            
            result = await self.graph.ainvoke(initial_state)
            response_text = result.get("response")
            if response_text is None and result.get("messages"):
                response_text = result.get("messages", [])[-1].content
            if response_text is None:
                response_text = ""
            return {
                "response": response_text,
                "state": result
            }
        except Exception as e:
            logger.error(f"Orchestrator error: {e}")
            return {
                "response": f"Error: {str(e)}",
                "error": str(e)
            }
    
    def stream(self, input_data: dict):
        """Stream processing"""
        context = input_data.get("context", {})
        if "llm" not in context:
            context["llm"] = self.config.get("llm", {})

        initial_state = {
            "messages": [HumanMessage(content=input_data.get("message", ""))],
            "context": context,
            "session_id": input_data.get("session_id"),
            "mcp_client": self.mcp_client,
            "config": self.config,
            "needs_mcp_tools": False,
            "mcp_tools_needed": [],
            "doc_topics_request": None,
            "route_key": None,
            "error": None
        }
        return self.graph.astream(initial_state)

def get_orchestrator_instance() -> Orchestrator:
    global _orchestrator_instance
    if _orchestrator_instance is None:
        from config import load_config
        config = load_config()
        _orchestrator_instance = Orchestrator(config)
    return _orchestrator_instance


# ============================================================================
# LEGACY INTERFACE (Backward Compatible)
# ============================================================================

def run_workflow(
    context: str,
    top_k: int = 3,
    mode: str = "mock",
    user_id: Optional[str] = None,
    mock_data_path: Optional[str] = None,
    enable_reasoning: bool = False,
    llm_mode: Optional[str] = None,
    llm_provider: str = "anthropic",
    enable_embeddings: bool = False,
    embedding_mode: Optional[str] = None,
    vector_store_mode: str = "mock",
) -> List[Dict[str, Any]]:
    """Legacy orchestrator combining MCP, recommender, embeddings, and LLM.

    Steps:
    - retrieve history from MCP server (real Supabase or mock)
    - get recommendations (using embeddings or tokens)
    - optionally generate LLM reasoning for each recommendation
    - return formatted results

    Note: For advanced workflows, use Orchestrator instead.
    """
    from app.core.recommender import PersonalHistoryRecommender
    from app.utils.config import get_mcp_server, get_llm_reasoner, get_embedder, get_vector_store

    # Step 1: Retrieve history from MCP server
    mcp = get_mcp_server(mode=mode, user_id=user_id, mock_data_path=mock_data_path)
    history = mcp.get_user_history()

    # Step 2: Set up recommender with optional embeddings
    vector_store = None
    if enable_embeddings:
        embedder = get_embedder(mode=embedding_mode)
        vector_store = get_vector_store(embedder, mode=vector_store_mode)

    recommender = PersonalHistoryRecommender(history, vector_store=vector_store)
    recs = recommender.recommend(context, top_k=top_k, use_embeddings=enable_embeddings)

    # Step 3: Optionally add LLM reasoning
    if enable_reasoning:
        llm = get_llm_reasoner(mode=llm_mode, provider=llm_provider)
        for rec in recs:
            reasoning = llm.generate_reasoning(
                recommendation=rec,
                context=context,
                score=rec.get("_score", 0)
            )
            rec["reasoning"] = reasoning

    return recs


__all__ = ["Orchestrator", "run_workflow", "get_orchestrator_instance"]
