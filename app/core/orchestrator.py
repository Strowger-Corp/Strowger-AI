"""Orchestrator — MCP-based graph + legacy recommendation pipeline."""

from typing import Any, List, Dict, Optional
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from langgraph.graph import StateGraph, END
from langchain_core.messages import HumanMessage

# LangGraph availability flag for routes.py
LANGGRAPH_AVAILABLE = True

# MCP and Web Search imports (from HEAD)
from app.services.mcp.web_search import setup_web_search
from app.services.mcp.google_calendar import setup_google_calendar
from app.services.mcp.gmail import setup_gmail_service
from app.services.mcp.client import MCPClient
from app.services.mcp.server import MCPServer, set_mcp_server
from app.services.mcp.tools import fetch_notes, fetch_preferences

from app.nodes import (
    process_input_node,
    mcp_tool_node,
    decision_node,
    doc_topics_node,
    doc_structure_node,
    email_classify_node,
    email_reply_node,
    response_node,
    error_handler_node,
)

from app.core.recommender import PersonalHistoryRecommender, prepare_unified_memory, apply_preference_bias
from app.utils.config import get_mcp_server, get_llm_reasoner, get_embedder, get_vector_store
from app.utils.logger import get_logger
from app.utils.observability import WorkflowTracker
from app.utils.state import AgentState

logger = get_logger(__name__)

LANGGRAPH_AVAILABLE = True

_orchestrator_instance = None


# MCP-based orchestrator

class Orchestrator:
    """MCP-based orchestrator with web search, calendar, and tools."""

    def __init__(self, config: dict = None):
        self.config = config or {}
        self.mcp_client = MCPClient(self.config.get("mcp", {}))
        self.mcp_server = MCPServer(self.config.get("mcp_server", {}))
        set_mcp_server(self.mcp_server)
        self.graph = self._build_graph()
        setup_web_search()
        setup_google_calendar()
        setup_gmail_service()

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph workflow."""
        workflow = StateGraph(AgentState)

        workflow.add_node("process_input", process_input_node)
        workflow.add_node("decision", decision_node)
        workflow.add_node("mcp_tools", mcp_tool_node)
        workflow.add_node("doc_topics", doc_topics_node)
        workflow.add_node("doc_structure", doc_structure_node)
        workflow.add_node("email_classify", email_classify_node)
        workflow.add_node("email_reply", email_reply_node)
        workflow.add_node("response", response_node)
        workflow.add_node("error_handler", error_handler_node)

        workflow.set_entry_point("process_input")
        workflow.add_edge("process_input", "decision")

        workflow.add_conditional_edges(
            "decision",
            self._route_decision,
            {
                "mcp_tools": "mcp_tools",
                "doc_topics": "doc_topics",
                "doc_structure": "doc_structure",
                "email_classify": "email_classify",
                "email_reply": "email_reply",
                "response": "response",
                "error": "error_handler",
            }
        )

        workflow.add_edge("mcp_tools", "decision")

        workflow.add_conditional_edges(
            "doc_topics",
            self._route_doc_topics,
            {
                "error_handler": "error_handler",
                "end": END
            }
        )

        workflow.add_conditional_edges(
            "doc_structure",
            self._route_doc_structure,
            {
                "error_handler": "error_handler",
                "end": END
            }
        )

        workflow.add_conditional_edges(
            "email_classify",
            self._route_email_classify,
            {
                "error_handler": "error_handler",
                "end": END
            }
        )

        workflow.add_conditional_edges(
            "email_reply",
            self._route_email_reply,
            {
                "error_handler": "error_handler",
                "end": END
            }
        )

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
        if state.get("error"):
            return "error"
        if state.get("route_key") == "doc_topics":
            return "doc_topics"
        if state.get("route_key") == "doc_structure":
            return "doc_structure"
        if state.get("route_key") == "email_classify":
            return "email_classify"
        if state.get("route_key") == "email_reply":
            return "email_reply"
        if state.get("needs_mcp_tools"):
            return "mcp_tools"
        return "response"

    def _route_doc_topics(self, state: AgentState) -> str:
        if state.get("error"):
            return "error_handler"
        return "end"

    def _route_doc_structure(self, state: AgentState) -> str:
        if state.get("error"):
            return "error_handler"
        return "end"

    def _route_email_classify(self, state: AgentState) -> str:
        if state.get("error"):
            return "error_handler"
        return "end"

    def _route_email_reply(self, state: AgentState) -> str:
        if state.get("error"):
            return "error_handler"
        return "end"

    def _route_response(self, state: AgentState) -> str:
        if state.get("error"):
            return "error_handler"
        return "end"

    async def process(self, input_data: dict) -> dict:
        """Process a message through the workflow"""
        message = input_data.get("message", "")
        session_id = input_data.get("session_id")

        with WorkflowTracker(message, session_id=session_id) as wf:
            try:
                context = input_data.get("context", {})
                if "llm" not in context:
                    context["llm"] = self.config.get("llm", {})

                initial_state = {
                    "messages": [HumanMessage(content=message)],
                    "context": context,
                    "session_id": session_id,
                    "mcp_client": self.mcp_client,
                    "config": self.config,
                    "needs_mcp_tools": False,
                    "mcp_tools_needed": [],
                    "doc_topics_request": None,
                    "doc_structure_request": None,
                    "email_classify_request": None,
                    "route_key": None,
                    "error": None,
                }

                result = await self.graph.ainvoke(initial_state)
                wf.set_result(result)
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
            "email_classify_request": None,
            "route_key": None,
            "error": None,
        }
        return self.graph.astream(initial_state)


def get_orchestrator_instance() -> Orchestrator:
    """Get or create the singleton Orchestrator."""
    global _orchestrator_instance
    if _orchestrator_instance is None:
        from config import load_config
        config = load_config()
        _orchestrator_instance = Orchestrator(config)
    return _orchestrator_instance


# Legacy recommendation pipeline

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
    """Legacy pipeline: history + notes → recommender → preference bias → optional LLM reasoning."""
    # Retrieve history
    mcp = get_mcp_server(mode=mode, user_id=user_id, mock_data_path=mock_data_path)
    history = mcp.get_user_history()

    # Retrieve notes & preferences
    notes = []
    preferences = []
    if user_id:
        try:
            notes = fetch_notes(user_id)
            preferences = fetch_preferences(user_id)
        except Exception as e:
            print(f"Could not fetch notes/preferences: {e}")

    # Merge history + notes
    unified_memory = prepare_unified_memory(history, notes)

    # Set up recommender
    vector_store = None
    if enable_embeddings:
        embedder = get_embedder(mode=embedding_mode)
        vector_store = get_vector_store(embedder, mode=vector_store_mode)

    recommender = PersonalHistoryRecommender(unified_memory, vector_store=vector_store)

    # Get recommendations (fetch extra for filtering)
    recs = recommender.recommend(context, top_k=top_k * 2, use_embeddings=enable_embeddings)

    # Apply preference bias
    recs = apply_preference_bias(recs, preferences)

    # Re-sort and trim
    recs.sort(key=lambda x: x.get("_score", 0), reverse=True)
    final_recs = recs[:top_k]

    # Optional LLM reasoning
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


# LangGraph orchestrator (advanced RAG)

class QueryType(Enum):
    RECOMMENDATION = "recommendation"
    SEARCH = "search"
    CLARIFICATION = "clarification"


@dataclass
class GraphState:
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
        self.rag_retriever = rag_retriever
        self.rag_ranker = rag_ranker
        self.rag_augmenter = rag_augmenter
        self.llm_reasoner = llm_reasoner
        self.graph = self._build_graph()

    def _build_graph(self):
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
        state.completed_at = datetime.now()
        if state.started_at:
            duration = (state.completed_at - state.started_at).total_seconds()
            state.metadata["duration_seconds"] = duration
        return state

    def run(self, query: str, user_id: str = "default", **kwargs) -> Dict[str, Any]:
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


__all__ = [
    "Orchestrator",
    "get_orchestrator_instance",
    "run_workflow",
    "LangGraphOrchestrator",
    "GraphState",
    "QueryType",
]
