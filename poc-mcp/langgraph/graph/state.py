"""
State enrichi pour les workflows avec LLM
"""
from typing import TypedDict, Optional, Dict, Any, Literal

OperationType = Literal["create", "list", "update", "delete", "ping"]


class GraphState(TypedDict):
    """
    State partage pour les workflows LangGraph + LLM
    """
    # Input utilisateur (en langage naturel)
    user_instruction: str

    # Type d'operation detecte
    operation: Optional[OperationType]

    # Parametres extraits par le LLM
    extracted_params: Optional[Dict[str, Any]]

    # Resultat brut de l'appel MCP
    mcp_result: Optional[Dict[str, Any]]

    # Reponse formatee pour l'utilisateur
    output: Optional[str]

    # Erreurs eventuelles
    error: Optional[str]

    # Contexte optionnel (pour delete/update)
    events_context: Optional[str]
