"""Orchestrator with LangGraph support for RAG + Recommendations.

This module provides two interfaces:
1. Legacy: run_workflow() - Simple sequential pipeline with notes/preferences
2. MCP-Based: Orchestrator - Web search, MCP tools, and Google Calendar integration
3. Advanced: LangGraphOrchestrator - Graph-based orchestration for RAG workflows

The LangGraph version enables:
- Complex multi-step workflows
- Conditional branching
- Streaming results
- Better error handling and debugging
"""

from typing import Any, List, Dict, Optional
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from langgraph.graph import StateGraph, END
from langchain_core.messages import HumanMessage

# MCP and Web Search imports (from HEAD)
from app.services.mcp.web_search import setup_web_search
from app.services.mcp.google_calendar import setup_google_calendar
from app.services.mcp.client import MCPClient
from app.services.mcp.server import MCPServer, set_mcp_server
from app.services.mcp.tools import fetch_notes, fetch_preferences

# Node imports (from HEAD)
from app.nodes import (
    process_input_node,
    mcp_tool_node,
    decision_node,
    doc_topics_node,
    doc_structure_node,
    response_node,
    error_handler_node
)

# Core imports (from incoming)
from app.core.recommender import PersonalHistoryRecommender, prepare_unified_memory, apply_preference_bias
from app.utils.config import get_mcp_server, get_llm_reasoner, get_embedder, get_vector_store
from app.utils.logger import get_logger
from app.utils.state import AgentState

logger = get_logger(__name__)

LANGGRAPH_AVAILABLE = True

_orchestrator_instance = None


# ============================================================================
# MCP-BASED ORCHESTRATOR (from HEAD)
# ============================================================================

class Orchestrator:
    """MCP-based orchestrator with web search, Google Calendar, and tool integration."""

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
        workflow.add_node("doc_structure", doc_structure_node)
        workflow.add_node("response", response_node)
        workflow.add_node("error_handler", error_handler_node)

        # Start here
        workflow.set_entry_point("process_input")

        # Flow: Input → Decision
        workflow.add_edge("process_input", "decision")

        # Decision routes to: MCP Tools, Doc Topics, Doc Structure, Response, or Error Handler
        workflow.add_conditional_edges(
            "decision",
            self._route_decision,
            {
                "mcp_tools": "mcp_tools",
                "doc_topics": "doc_topics",
                "doc_structure": "doc_structure",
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

        # Doc structure can finish directly or route to error handler.
        workflow.add_conditional_edges(
            "doc_structure",
            self._route_doc_structure,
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
        if state.get("route_key") == "doc_structure":
            return "doc_structure"
        if state.get("needs_mcp_tools"):
            return "mcp_tools"
        return "response"

    def _route_doc_topics(self, state: AgentState) -> str:
        """Route doc topic node output to error handler when needed."""
        if state.get("error"):
            return "error_handler"
        return "end"

    def _route_doc_structure(self, state: AgentState) -> str:
        """Route doc structure node output to error handler when needed."""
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
                "doc_structure_request": None,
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
            "doc_structure_request": None,
            "route_key": None,
            "error": None
        }
        return self.graph.astream(initial_state)


def get_orchestrator_instance() -> Orchestrator:
    """Get or create singleton Orchestrator instance."""
    global _orchestrator_instance
    if _orchestrator_instance is None:
        from config import load_config
        config = load_config()
        _orchestrator_instance = Orchestrator(config)
    return _orchestrator_instance


# ============================================================================
# LEGACY INTERFACE (from incoming with notes integration)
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
    - retrieve notes and preferences from DB (New)
    - merge history and notes into unified memory (New)
    - get recommendations (using embeddings or tokens)
    - apply preference bias to scores (New)
    - optionally generate LLM reasoning for each recommendation
    - return formatted results

    Note: For advanced workflows, use LangGraphOrchestrator instead.
    """
    # Step 1: Retrieve history from MCP server
    mcp = get_mcp_server(mode=mode, user_id=user_id, mock_data_path=mock_data_path)
    history = mcp.get_user_history()

    # Step 2: Retrieve Notes & Preferences (New Integration)
    notes = []
    preferences = []
    if user_id: # Fetch notes in both mock and real modes
        try:
            notes = fetch_notes(user_id)
            preferences = fetch_preferences(user_id)
        except Exception as e:
            print(f"Could not fetch notes/preferences: {e}")

    # Step 3: Prepare Unified Memory (Merge History + Notes)
    unified_memory = prepare_unified_memory(history, notes)

    # Step 4: Set up recommender with optional embeddings
    vector_store = None
    if enable_embeddings:
        embedder = get_embedder(mode=embedding_mode)
        vector_store = get_vector_store(embedder, mode=vector_store_mode)

    recommender = PersonalHistoryRecommender(unified_memory, vector_store=vector_store)

    # Step 5: Get Recommendations (Fetch slightly more to allow for filtering)
    recs = recommender.recommend(context, top_k=top_k * 2, use_embeddings=enable_embeddings)

    # Step 6: Apply Preference Bias (New Integration)
    recs = apply_preference_bias(recs, preferences)

    # Step 7: Re-sort and trim to top_k
    recs.sort(key=lambda x: x.get("_score", 0), reverse=True)
    final_recs = recs[:top_k]

    # Step 8: Optionally add LLM reasoning
    if enable_reasoning:
        llm = get_llm_reasoner(mode=llm_mode, provider=llm_provider)
        for rec in final_recs:
            reasoning = llm.generate_reasoning(
                recommendation=rec,
                context=context,
                score=rec.get("_score", 0)
            )
            rec["reasoning"] = reasoning

    return final_recs


# ============================================================================
# LANGGRAPH ORCHESTRATOR (from incoming - Advanced RAG)
# ============================================================================

class QueryType(Enum):
    """Query classification for routing."""
    RECOMMENDATION = "recommendation"
    SEARCH = "search"
    CLARIFICATION = "clarification"


@dataclass
class GraphState:
    """State object for LangGraph workflow."""
    # Input
    query: str
    user_id: str = "default"

    # Configuration
    top_k: int = 5
    use_embeddings: bool = True
    use_feedback: bool = True
    use_reasoning: bool = True
    retrieval_method: str = "hybrid"

    # Processing state
    query_type: Optional[QueryType] = None

    # Results
    retrieved_items: List[Dict[str, Any]] = field(default_factory=list)
    ranked_items: List[Dict[str, Any]] = field(default_factory=list)
    reasoning_results: List[Dict[str, Any]] = field(default_factory=list)

    # Metadata
    metadata: Dict[str, Any] = field(default_factory=dict)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    errors: List[str] = field(default_factory=list)


class LangGraphOrchestrator:
    """LangGraph-based orchestrator for RAG + Recommendations."""

    def __init__(
        self,
        rag_retriever=None,
        rag_ranker=None,
        rag_augmenter=None,
        llm_reasoner=None,
    ):
        """Initialize with RAG components."""
        self.rag_retriever = rag_retriever
        self.rag_ranker = rag_ranker
        self.rag_augmenter = rag_augmenter
        self.llm_reasoner = llm_reasoner
        self.graph = self._build_graph()

    def _build_graph(self):
        """Build LangGraph workflow."""
        workflow = StateGraph(GraphState)

        workflow.add_node("preprocess", self._node_preprocess)
        workflow.add_node("retrieve", self._node_retrieve)
        workflow.add_node("rank", self._node_rank)
        workflow.add_node("reason", self._node_reason)
        workflow.add_node("finalize", self._node_finalize)

        workflow.add_edge("preprocess", "retrieve")
        workflow.add_edge("retrieve", "rank")
        workflow.add_edge("rank", "reason")
        workflow.add_edge("reason", "finalize")
        workflow.add_edge("finalize", END)

        workflow.set_entry_point("preprocess")

        return workflow.compile()

    def _node_preprocess(self, state: GraphState) -> GraphState:
        """Preprocess query."""
        state.started_at = datetime.now()
        try:
            if "search" in state.query.lower():
                state.query_type = QueryType.SEARCH
            elif "?" in state.query:
                state.query_type = QueryType.CLARIFICATION
            else:
                state.query_type = QueryType.RECOMMENDATION
            state.metadata["query_type"] = state.query_type.value
        except Exception as e:
            state.errors.append(f"Preprocessing error: {str(e)}")
        return state

    def _node_retrieve(self, state: GraphState) -> GraphState:
        """Retrieve relevant items."""
        if not self.rag_retriever:
            state.errors.append("RAG retriever not configured")
            return state

        try:
            from app.core.rag import RAGContext
            context = RAGContext(
                query=state.query,
                top_k=state.top_k * 2,
                use_embeddings=state.use_embeddings,
                use_feedback=state.use_feedback,
                user_id=state.user_id,
            )
            # Note: For Notes integration in the LangGraph path,
            # you would likely need to update RAGContext or RAGRetriever
            # to fetch notes as well.
            results = self.rag_retriever.retrieve(context, method=state.retrieval_method)
            state.retrieved_items = [
                {
                    "id": r.item_id,
                    "text": r.text,
                    "score": r.score,
                    "tags": r.tags,
                    "metadata": r.metadata
                }
                for r in results
            ]
            state.metadata["retrieved_count"] = len(state.retrieved_items)
        except Exception as e:
            state.errors.append(f"Retrieval error: {str(e)}")

        return state

    def _node_rank(self, state: GraphState) -> GraphState:
        """Rank retrieved items."""
        if not state.retrieved_items or not self.rag_ranker:
            state.ranked_items = state.retrieved_items[:state.top_k]
            return state

        try:
            from app.core.rag import RetrievalResult
            results = [
                RetrievalResult(
                    item_id=item["id"],
                    text=item["text"],
                    score=item["score"],
                    retrieval_score=item["score"],
                    rank_score=item["score"],
                    recency=0.5,
                    feedback_score=0.5,
                    tags=item.get("tags", []),
                    metadata=item.get("metadata")
                )
                for item in state.retrieved_items
            ]
            ranked = self.rag_ranker.rank_by_relevance(results)
            ranked = self.rag_ranker.rank_with_diversity(ranked, state.top_k)
            state.ranked_items = [
                {
                    "id": r.item_id,
                    "text": r.text,
                    "score": r.score,
                    "tags": r.tags,
                    "metadata": r.metadata
                }
                for r in ranked
            ]
            state.metadata["ranked_count"] = len(state.ranked_items)
        except Exception as e:
            state.errors.append(f"Ranking error: {str(e)}")
            state.ranked_items = state.retrieved_items[:state.top_k]

        return state

    def _node_reason(self, state: GraphState) -> GraphState:
        """Add LLM reasoning."""
        if not state.use_reasoning or not self.llm_reasoner:
            state.reasoning_results = state.ranked_items
            return state

        try:
            from app.core.rag import RetrievalResult
            results = [
                RetrievalResult(
                    item_id=item["id"],
                    text=item["text"],
                    score=item["score"],
                    retrieval_score=item["score"],
                    rank_score=item["score"],
                    recency=0.5,
                    feedback_score=0.5,
                    tags=item.get("tags", []),
                    metadata=item.get("metadata")
                )
                for item in state.ranked_items
            ]
            if self.rag_augmenter:
                augmented = self.rag_augmenter.augment_with_reasoning(results, state.query)
                state.reasoning_results = augmented
            else:
                state.reasoning_results = state.ranked_items
            state.metadata["reasoning_applied"] = True
        except Exception as e:
            state.errors.append(f"Reasoning error: {str(e)}")
            state.reasoning_results = state.ranked_items

        return state

    def _node_finalize(self, state: GraphState) -> GraphState:
        """Finalize results."""
        state.completed_at = datetime.now()
        if state.started_at:
            duration = (state.completed_at - state.started_at).total_seconds()
            state.metadata["duration_seconds"] = duration
        return state

    def run(self, query: str, user_id: str = "default", **kwargs) -> Dict[str, Any]:
        """Execute workflow."""
        state = GraphState(
            query=query,
            user_id=user_id,
            top_k=kwargs.get("top_k", 5),
            use_embeddings=kwargs.get("use_embeddings", True),
            use_feedback=kwargs.get("use_feedback", True),
            use_reasoning=kwargs.get("use_reasoning", True),
            retrieval_method=kwargs.get("retrieval_method", "hybrid"),
        )
        final_state = self.graph.invoke(state)
        return {
            "query": final_state.query,
            "results": final_state.reasoning_results,
            "metadata": final_state.metadata,
            "errors": final_state.errors,
        }


# ============================================================================
# EXPORTS AND COMPATIBILITY
# ============================================================================

__all__ = [
    # MCP-based orchestrator (HEAD)
    "Orchestrator",
    "get_orchestrator_instance",
    # Legacy workflow (incoming with notes)
    "run_workflow",
    # LangGraph orchestrator (incoming - advanced)
    "LangGraphOrchestrator",
    "GraphState",
    "QueryType",
]
