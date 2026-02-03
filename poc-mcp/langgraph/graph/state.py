"""
State enrichi pour les workflows avec LLM
"""
from typing import TypedDict, Optional, Dict, Any, Literal

OperationType = Literal["create", "list", "update", "delete"]


class GraphState(TypedDict):
    """
    State partagé pour les workflows LangGraph + LLM
    """
    # Input utilisateur (en langage naturel)
    user_instruction: str
    
    # Type d'opération détecté
    operation: Optional[OperationType]
    
    # Paramètres extraits par le LLM
    extracted_params: Optional[Dict[str, Any]]
    
    # Résultat brut de l'appel MCP
    mcp_result: Optional[Dict[str, Any]]
    
    # Réponse formatée pour l'utilisateur
    output: Optional[str]
    
    # Erreurs éventuelles
    error: Optional[str]
    
    # Contexte optionnel (pour delete/update)
    events_context: Optional[str]
