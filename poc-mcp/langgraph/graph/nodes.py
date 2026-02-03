"""
Nœuds des workflows LangGraph + LLM
"""
import asyncio
from typing import Dict, Any
from llm.config import get_llm_config, validate_config
from llm.agent import CalendarLLMAgent
from mcp.client import MCPClient
from graph.state import GraphState


# Initialiser l'agent LLM (global)
llm_config = get_llm_config()
validate_config(llm_config)
llm_agent = CalendarLLMAgent(llm_config)

print(f"[LLM] Provider: {llm_config.provider}")


# === NŒUDS COMMUNS ===

def start_node(state: GraphState) -> Dict[str, Any]:
    """Nœud de démarrage"""
    print(f"\n[START] Instruction: {state['user_instruction']}")
    print(f"[START] Operation: {state.get('operation', 'auto-detect')}")
    return {}


def error_handler(state: GraphState) -> Dict[str, Any]:
    """Gère les erreurs"""
    error_msg = state.get("error", "Erreur inconnue")
    print(f"[ERROR] {error_msg}")
    return {
        "output": f"❌ Erreur : {error_msg}"
    }


# === NŒUDS CREATE EVENT ===

def llm_parse_create(state: GraphState) -> Dict[str, Any]:
    """Parse l'instruction pour créer un événement"""
    print("[LLM] Parsing create event instruction...")
    
    try:
        params = asyncio.run(
            llm_agent.parse_create_event(state["user_instruction"])
        )
        print(f"[LLM] Extracted params: {params}")
        return {
            "extracted_params": params,
            "error": None
        }
    except Exception as e:
        return {
            "error": f"Erreur LLM parsing: {str(e)}"
        }


def mcp_create_event(state: GraphState) -> Dict[str, Any]:
    """Appelle l'API MCP pour créer un événement"""
    print("[MCP] Creating event...")
    
    params = state["extracted_params"]
    
    try:
        with MCPClient() as client:
            # Préparer les params pour l'API
            event_data = {
                "calendarId": params.get("calendarId", "primary"),
                "summary": params["summary"],
                "start": params["start"],
                "end": params["end"]
            }
            
            if params.get("description"):
                event_data["description"] = params["description"]
            
            # L'API MCP attend "POST:/events/create" avec eventData
            # Voir mcp-tools.ts ligne 153-160
            result = client.create_event(**event_data)
            
            print(f"[MCP] Event created: {result.get('success')}")
            return {
                "mcp_result": result,
                "error": None
            }
    except Exception as e:
        return {
            "error": f"Erreur MCP: {str(e)}"
        }


def llm_format_create_response(state: GraphState) -> Dict[str, Any]:
    """Formate la réponse de création"""
    if state.get("error"):
        return {"output": f"❌ {state['error']}"}
    
    print("[LLM] Formatting create response...")
    
    try:
        formatted = asyncio.run(
            llm_agent.format_response(state["mcp_result"], "create")
        )
        return {"output": f"✅ {formatted}"}
    except Exception as e:
        # Fallback sans LLM
        return {"output": f"✅ Événement créé avec succès!"}


# === NŒUDS LIST EVENTS ===

def llm_parse_list(state: GraphState) -> Dict[str, Any]:
    """Parse l'instruction pour lister des événements"""
    print("[LLM] Parsing list events instruction...")
    
    try:
        params = asyncio.run(
            llm_agent.parse_list_events(state["user_instruction"])
        )
        print(f"[LLM] Extracted params: {params}")
        return {
            "extracted_params": params,
            "error": None
        }
    except Exception as e:
        return {
            "error": f"Erreur LLM parsing: {str(e)}"
        }


def mcp_list_events(state: GraphState) -> Dict[str, Any]:
    """Appelle l'API MCP pour lister des événements"""
    print("[MCP] Listing events...")
    
    params = state["extracted_params"]
    
    try:
        with MCPClient() as client:
            result = client.list_events(
                calendar_id=params.get("calendarId", "primary"),
                time_min=params.get("timeMin"),
                time_max=params.get("timeMax"),
                max_results=params.get("maxResults", 10)
            )
            
            print(f"[MCP] Found {len(result.get('data', {}).get('items', []))} events")
            return {
                "mcp_result": result,
                "error": None
            }
    except Exception as e:
        return {
            "error": f"Erreur MCP: {str(e)}"
        }


def llm_format_list_response(state: GraphState) -> Dict[str, Any]:
    """Formate la réponse de liste"""
    if state.get("error"):
        return {"output": f"❌ {state['error']}"}
    
    print("[LLM] Formatting list response...")
    
    result = state["mcp_result"]
    events = result.get("data", {}).get("items", [])
    
    if not events:
        return {"output": "📅 Aucun événement trouvé."}
    
    output = f"📅 {len(events)} événement(s) trouvé(s):\n\n"
    for event in events[:10]:
        summary = event.get("summary", "Sans titre")
        start = event.get("start", {}).get("dateTime", "Date inconnue")
        output += f"  • {summary} - {start}\n"
    
    return {"output": output.strip()}


# === NŒUDS DELETE EVENT ===

def llm_parse_delete(state: GraphState) -> Dict[str, Any]:
    """Parse l'instruction pour supprimer un événement"""
    print("[LLM] Parsing delete event instruction...")
    
    try:
        params = asyncio.run(
            llm_agent.parse_delete_event(
                state["user_instruction"],
                state.get("events_context")
            )
        )
        print(f"[LLM] Extracted params: {params}")
        return {
            "extracted_params": params,
            "error": None
        }
    except Exception as e:
        return {
            "error": f"Erreur LLM parsing: {str(e)}"
        }


def mcp_delete_event(state: GraphState) -> Dict[str, Any]:
    """Appelle l'API MCP pour supprimer un événement"""
    print("[MCP] Deleting event...")
    
    params = state["extracted_params"]
    event_id = params.get("eventId")
    
    if not event_id:
        return {
            "error": "ID d'événement manquant. Impossible de supprimer."
        }
    
    try:
        with MCPClient() as client:
            result = client.delete_event(
                calendar_id=params.get("calendarId", "primary"),
                event_id=event_id
            )
            
            print(f"[MCP] Event deleted: {result.get('success')}")
            return {
                "mcp_result": result,
                "error": None
            }
    except Exception as e:
        return {
            "error": f"Erreur MCP: {str(e)}"
        }


def llm_format_delete_response(state: GraphState) -> Dict[str, Any]:
    """Formate la réponse de suppression"""
    if state.get("error"):
        return {"output": f"❌ {state['error']}"}
    
    return {"output": "✅ Événement supprimé avec succès!"}


# === NŒUDS UPDATE EVENT ===

def llm_parse_update(state: GraphState) -> Dict[str, Any]:
    """Parse l'instruction pour modifier un événement"""
    print("[LLM] Parsing update event instruction...")
    
    try:
        params = asyncio.run(
            llm_agent.parse_update_event(
                state["user_instruction"],
                state.get("events_context")
            )
        )
        print(f"[LLM] Extracted params: {params}")
        return {
            "extracted_params": params,
            "error": None
        }
    except Exception as e:
        return {
            "error": f"Erreur LLM parsing: {str(e)}"
        }


def mcp_find_event_for_update(state: GraphState) -> Dict[str, Any]:
    """Recherche l'événement par titre pour obtenir son ID"""
    print("[MCP] Searching for event to update...")

    params = state["extracted_params"]
    event_title = params.get("eventTitle", "")

    # Si on a déjà l'ID, on skip cette étape
    if params.get("eventId"):
        print(f"[MCP] Event ID already provided: {params['eventId']}")
        return {"error": None}

    if not event_title:
        return {
            "error": "Titre d'événement manquant. Impossible de trouver l'événement à modifier."
        }

    try:
        with MCPClient() as client:
            # Chercher dans les 30 prochains jours
            from datetime import datetime, timedelta
            today = datetime.now()
            time_min = (today - timedelta(days=7)).strftime("%Y-%m-%dT00:00:00+01:00")
            time_max = (today + timedelta(days=30)).strftime("%Y-%m-%dT23:59:59+01:00")

            result = client.list_events(
                calendar_id="primary",
                time_min=time_min,
                time_max=time_max,
                max_results=50
            )

            events = result.get("data", {}).get("items", [])
            print(f"[MCP] Found {len(events)} events in search range")

            # Chercher l'événement par titre (case-insensitive)
            matching_event = None
            for event in events:
                event_summary = event.get("summary", "").lower()
                if event_title.lower() in event_summary:
                    matching_event = event
                    break

            if not matching_event:
                return {
                    "error": f"Aucun événement trouvé avec le titre '{event_title}'"
                }

            # Mettre à jour les paramètres avec l'ID trouvé
            event_id = matching_event.get("id")
            print(f"[MCP] Found event: {matching_event.get('summary')} (ID: {event_id})")

            updated_params = params.copy()
            updated_params["eventId"] = event_id

            return {
                "extracted_params": updated_params,
                "error": None
            }
    except Exception as e:
        return {
            "error": f"Erreur lors de la recherche d'événement: {str(e)}"
        }


def mcp_update_event(state: GraphState) -> Dict[str, Any]:
    """Appelle l'API MCP pour modifier un événement"""
    print("[MCP] Updating event...")

    params = state["extracted_params"]
    event_id = params.get("eventId")

    if not event_id:
        return {
            "error": "ID d'événement manquant. Impossible de modifier."
        }

    try:
        with MCPClient() as client:
            # Construire les données de mise à jour
            update_data = {
                "calendarId": params.get("calendarId", "primary"),
                "eventId": event_id
            }

            if "summary" in params:
                update_data["summary"] = params["summary"]
            if "start" in params:
                update_data["start"] = params["start"]
            if "end" in params:
                update_data["end"] = params["end"]

            result = client.update_event(**update_data)

            print(f"[MCP] Event updated: {result.get('success')}")
            return {
                "mcp_result": result,
                "error": None
            }
    except Exception as e:
        return {
            "error": f"Erreur MCP: {str(e)}"
        }


def llm_format_update_response(state: GraphState) -> Dict[str, Any]:
    """Formate la réponse de mise à jour"""
    if state.get("error"):
        return {"output": f"❌ {state['error']}"}
    
    return {"output": "✅ Événement modifié avec succès!"}
