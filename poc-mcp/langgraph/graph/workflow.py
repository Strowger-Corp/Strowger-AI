"""
Workflows LangGraph pour les operations Calendar avec LLM
"""
from langgraph.graph import StateGraph, END
from graph.state import GraphState
from graph.nodes import (
    start_node,
    error_handler,
    populate_events_context,
    mcp_health_ping,
    # Create
    llm_parse_create,
    mcp_create_event,
    llm_format_create_response,
    # List
    llm_parse_list,
    mcp_list_events,
    llm_format_list_response,
    # Delete
    llm_parse_delete,
    mcp_delete_event,
    llm_format_delete_response,
    # Update
    llm_parse_update,
    mcp_find_event_for_update,
    mcp_update_event,
    llm_format_update_response,
)


def create_ping_workflow() -> StateGraph:
    """
    Workflow minimal stable pour la validation MCP sans LLM/OAuth.

    Flux:
    START -> MCP health ping -> END
    """
    workflow = StateGraph(GraphState)

    workflow.add_node("start", start_node)
    workflow.add_node("mcp_ping", mcp_health_ping)
    workflow.add_node("error_node", error_handler)

    workflow.set_entry_point("start")
    workflow.add_edge("start", "mcp_ping")
    workflow.add_conditional_edges(
        "mcp_ping",
        lambda state: "error_node" if state.get("error") else END
    )
    workflow.add_edge("error_node", END)

    return workflow.compile()


def create_create_event_workflow() -> StateGraph:
    """
    Workflow pour CREER un evenement

    Flux:
    START -> LLM Parse -> MCP Create -> LLM Format -> END
    """
    workflow = StateGraph(GraphState)

    workflow.add_node("start", start_node)
    workflow.add_node("llm_parse", llm_parse_create)
    workflow.add_node("mcp_call", mcp_create_event)
    workflow.add_node("llm_format", llm_format_create_response)
    workflow.add_node("error_node", error_handler)

    workflow.set_entry_point("start")

    workflow.add_edge("start", "llm_parse")

    workflow.add_conditional_edges(
        "llm_parse",
        lambda state: "error_node" if state.get("error") else "mcp_call"
    )

    workflow.add_conditional_edges(
        "mcp_call",
        lambda state: "error_node" if state.get("error") else "llm_format"
    )

    workflow.add_edge("llm_format", END)
    workflow.add_edge("error_node", END)

    return workflow.compile()


def create_list_events_workflow() -> StateGraph:
    """
    Workflow pour LISTER les evenements

    Flux:
    START -> LLM Parse -> MCP List -> LLM Format -> END
    """
    workflow = StateGraph(GraphState)

    workflow.add_node("start", start_node)
    workflow.add_node("llm_parse", llm_parse_list)
    workflow.add_node("mcp_call", mcp_list_events)
    workflow.add_node("llm_format", llm_format_list_response)
    workflow.add_node("error_node", error_handler)

    workflow.set_entry_point("start")

    workflow.add_edge("start", "llm_parse")

    workflow.add_conditional_edges(
        "llm_parse",
        lambda state: "error_node" if state.get("error") else "mcp_call"
    )

    workflow.add_conditional_edges(
        "mcp_call",
        lambda state: "error_node" if state.get("error") else "llm_format"
    )

    workflow.add_edge("llm_format", END)
    workflow.add_edge("error_node", END)

    return workflow.compile()


def create_delete_event_workflow() -> StateGraph:
    """
    Workflow pour SUPPRIMER un evenement

    Flux:
    START -> Load Context -> LLM Parse -> MCP Delete -> LLM Format -> END
    """
    workflow = StateGraph(GraphState)

    workflow.add_node("start", start_node)
    workflow.add_node("load_context", populate_events_context)
    workflow.add_node("llm_parse", llm_parse_delete)
    workflow.add_node("mcp_call", mcp_delete_event)
    workflow.add_node("llm_format", llm_format_delete_response)
    workflow.add_node("error_node", error_handler)

    workflow.set_entry_point("start")

    workflow.add_edge("start", "load_context")
    workflow.add_edge("load_context", "llm_parse")

    workflow.add_conditional_edges(
        "llm_parse",
        lambda state: "error_node" if state.get("error") else "mcp_call"
    )

    workflow.add_conditional_edges(
        "mcp_call",
        lambda state: "error_node" if state.get("error") else "llm_format"
    )

    workflow.add_edge("llm_format", END)
    workflow.add_edge("error_node", END)

    return workflow.compile()


def create_update_event_workflow() -> StateGraph:
    """
    Workflow pour MODIFIER un evenement

    Flux:
    START -> Load Context -> LLM Parse -> MCP Find Event -> MCP Update -> LLM Format -> END
    """
    workflow = StateGraph(GraphState)

    workflow.add_node("start", start_node)
    workflow.add_node("load_context", populate_events_context)
    workflow.add_node("llm_parse", llm_parse_update)
    workflow.add_node("mcp_find", mcp_find_event_for_update)
    workflow.add_node("mcp_call", mcp_update_event)
    workflow.add_node("llm_format", llm_format_update_response)
    workflow.add_node("error_node", error_handler)

    workflow.set_entry_point("start")

    workflow.add_edge("start", "load_context")
    workflow.add_edge("load_context", "llm_parse")

    workflow.add_conditional_edges(
        "llm_parse",
        lambda state: "error_node" if state.get("error") else "mcp_find"
    )

    workflow.add_conditional_edges(
        "mcp_find",
        lambda state: "error_node" if state.get("error") else "mcp_call"
    )

    workflow.add_conditional_edges(
        "mcp_call",
        lambda state: "error_node" if state.get("error") else "llm_format"
    )

    workflow.add_edge("llm_format", END)
    workflow.add_edge("error_node", END)

    return workflow.compile()
