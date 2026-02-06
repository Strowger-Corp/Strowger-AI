from langgraph.graph import StateGraph, END
from langchain_core.messages import HumanMessage
from app.services.mcp.web_search import setup_web_search
from app.nodes import (
    process_input_node,
    mcp_tool_node,
    decision_node,
    response_node,
    error_handler_node
)
from app.utils.logger import get_logger
from app.utils.state import AgentState
from app.services.mcp.client import MCPClient
from app.services.mcp.server import MCPServer, set_mcp_server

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
                "response": "response",
                "error": "error_handler"
            }
        )
        
        # After MCP tools, go back to decision
        workflow.add_edge("mcp_tools", "decision")
        
        # Response and Error Handler end the workflow
        workflow.add_edge("response", END)
        workflow.add_edge("error_handler", END)
        
        return workflow.compile()
    
    def _route_decision(self, state: AgentState) -> str:
        """Simple routing: check state flags"""
        if state.get("error"):
            return "error"
        if state.get("needs_mcp_tools"):
            return "mcp_tools"
        return "response"
    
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
                "needs_mcp_tools": False,
                "error": None
            }

            
            result = await self.graph.ainvoke(initial_state)
            return {
                "response": result.get("messages", [])[-1].content if result.get("messages") else "",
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
            "needs_mcp_tools": False,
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
