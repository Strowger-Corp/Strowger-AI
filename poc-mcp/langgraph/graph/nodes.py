"""
Noeuds des workflows LangGraph + LLM
"""
import asyncio
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Dict, Any, TYPE_CHECKING

from llm.config import get_llm_config, validate_config
from mcp.client import MCPClient
from graph.state import GraphState

if TYPE_CHECKING:
    from llm.agent import CalendarLLMAgent


@lru_cache(maxsize=1)
def _get_llm_agent() -> "CalendarLLMAgent":
    """Initialise l'agent LLM de maniere lazy pour laisser le mode ping sans LLM."""
    from llm.agent import CalendarLLMAgent

    llm_config = get_llm_config()
    validate_config(llm_config)
    print(f"[LLM] Provider: {llm_config.provider}")
    return CalendarLLMAgent(llm_config)


def _to_utc_iso(dt: datetime) -> str:
    """Convertit une date en ISO-8601 UTC (suffixe Z)."""
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _format_events_context(events: list[dict[str, Any]]) -> str:
    if not events:
        return "Aucun evenement trouve dans la fenetre de recherche."

    lines = []
    for event in events[:20]:
        event_id = event.get("id", "")
        summary = event.get("summary", "Sans titre")
        start = event.get("start", {}).get("dateTime") or event.get("start", {}).get("date") or "date inconnue"
        lines.append(f"- id={event_id} | title={summary} | start={start}")
    return "\n".join(lines)


# === NOEUDS COMMUNS ===

def start_node(state: GraphState) -> Dict[str, Any]:
    """Noeud de demarrage"""
    print(f"\n[START] Instruction: {state['user_instruction']}")
    print(f"[START] Operation: {state.get('operation', 'auto-detect')}")
    return {}


def error_handler(state: GraphState) -> Dict[str, Any]:
    """Gere les erreurs"""
    error_msg = state.get("error", "Erreur inconnue")
    print(f"[ERROR] {error_msg}")
    return {
        "output": f"Erreur: {error_msg}"
    }


def populate_events_context(state: GraphState) -> Dict[str, Any]:
    """Charge un contexte d'evenements utile au parsing delete/update."""
    print("[MCP] Loading events context for LLM parsing...")

    now_utc = datetime.now(timezone.utc)
    time_min = _to_utc_iso(now_utc - timedelta(days=7))
    time_max = _to_utc_iso(now_utc + timedelta(days=30))

    try:
        with MCPClient() as client:
            result = client.list_events(
                calendar_id="primary",
                time_min=time_min,
                time_max=time_max,
                max_results=50,
            )
            events = result.get("data", {}).get("items", [])
            context = _format_events_context(events)
            print(f"[MCP] Events context loaded ({len(events)} events)")
            return {
                "events_context": context,
                "error": None,
            }
    except Exception as exc:
        # Le contexte est un plus: on ne casse pas le workflow si la collecte echoue.
        print(f"[MCP][WARN] Unable to load events context: {exc}")
        return {
            "events_context": "",
            "error": None,
        }


# === NOEUDS PING ===

def mcp_health_ping(state: GraphState) -> Dict[str, Any]:
    """Noeud stable sans OAuth/LLM: health ping du serveur MCP."""
    print("[MCP] health_check...")

    try:
        with MCPClient() as client:
            result = client.health_check()

        if result.get("error"):
            return {
                "error": f"MCP server unavailable: {result['error']}",
                "mcp_result": {"tool": "health_check", "ok": False, "raw": result},
            }

        status = str(result.get("status", "unknown")).lower()
        ok = status in {"ok", "healthy"}
        return {
            "mcp_result": {
                "tool": "health_check",
                "ok": ok,
                "status": status,
                "raw": result,
            },
            "output": "MCP health ping succeeded" if ok else "MCP health ping returned non-OK status",
            "error": None if ok else f"Unexpected MCP health status: {status}",
        }
    except Exception as exc:
        return {
            "error": f"MCP health ping failed: {exc}",
            "mcp_result": {"tool": "health_check", "ok": False, "raw": {"error": str(exc)}},
        }


# === NOEUDS CREATE EVENT ===

def llm_parse_create(state: GraphState) -> Dict[str, Any]:
    """Parse l'instruction pour creer un evenement"""
    print("[LLM] Parsing create event instruction...")

    try:
        llm_agent = _get_llm_agent()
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
    """Appelle l'API MCP pour creer un evenement"""
    print("[MCP] Creating event...")

    params = state["extracted_params"]

    try:
        with MCPClient() as client:
            event_data = {
                "calendarId": params.get("calendarId", "primary"),
                "summary": params["summary"],
                "start": params["start"],
                "end": params["end"]
            }

            if params.get("description"):
                event_data["description"] = params["description"]

            result = client.create_event(**event_data)

            print(f"[MCP] Event created: {result.get('success')}")
            create_ok = bool(result.get("success", False))
            create_error = result.get("error") if not create_ok else None
            return {
                "mcp_result": {
                    "tool": "create_event",
                    "ok": create_ok,
                    "error": create_error,
                    "raw": result,
                },
                "error": create_error
            }
    except Exception as e:
        return {
            "error": f"Erreur MCP: {str(e)}"
        }


def llm_format_create_response(state: GraphState) -> Dict[str, Any]:
    """Formate la reponse de creation"""
    if state.get("error"):
        return {"output": f"Erreur: {state['error']}"}

    print("[LLM] Formatting create response...")

    try:
        llm_agent = _get_llm_agent()
        formatted = asyncio.run(
            llm_agent.format_response(state["mcp_result"].get("raw", {}), "create")
        )
        return {"output": f"OK: {formatted}"}
    except Exception:
        return {"output": "OK: Evenement cree avec succes"}


# === NOEUDS LIST EVENTS ===

def llm_parse_list(state: GraphState) -> Dict[str, Any]:
    """Parse l'instruction pour lister des evenements"""
    print("[LLM] Parsing list events instruction...")

    try:
        llm_agent = _get_llm_agent()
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
    """Appelle l'API MCP pour lister des evenements"""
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
            list_ok = bool(result.get("success", False))
            list_error = result.get("error") if not list_ok else None
            return {
                "mcp_result": {
                    "tool": "list_events",
                    "ok": list_ok,
                    "error": list_error,
                    "raw": result,
                },
                "error": list_error
            }
    except Exception as e:
        return {
            "error": f"Erreur MCP: {str(e)}"
        }


def llm_format_list_response(state: GraphState) -> Dict[str, Any]:
    """Formate la reponse de liste"""
    if state.get("error"):
        return {"output": f"Erreur: {state['error']}"}

    print("[LLM] Formatting list response...")

    result = state["mcp_result"].get("raw", {})
    events = result.get("data", {}).get("items", [])

    if not events:
        return {"output": "Aucun evenement trouve."}

    output = f"{len(events)} evenement(s) trouve(s):\n\n"
    for event in events[:10]:
        summary = event.get("summary", "Sans titre")
        start = event.get("start", {}).get("dateTime", "Date inconnue")
        output += f"  - {summary} - {start}\n"

    return {"output": output.strip()}


# === NOEUDS DELETE EVENT ===

def llm_parse_delete(state: GraphState) -> Dict[str, Any]:
    """Parse l'instruction pour supprimer un evenement"""
    print("[LLM] Parsing delete event instruction...")

    try:
        llm_agent = _get_llm_agent()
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
    """Appelle l'API MCP pour supprimer un evenement"""
    print("[MCP] Deleting event...")

    params = state["extracted_params"]
    event_id = params.get("eventId")
    event_title = params.get("eventTitle", "")

    try:
        with MCPClient() as client:
            if not event_id and event_title:
                # Fallback robuste: retrouver l'ID par titre si le LLM n'a pas retourné eventId.
                now_utc = datetime.now(timezone.utc)
                search_result = client.list_events(
                    calendar_id=params.get("calendarId", "primary"),
                    time_min=_to_utc_iso(now_utc - timedelta(days=7)),
                    time_max=_to_utc_iso(now_utc + timedelta(days=60)),
                    max_results=100,
                )
                events = search_result.get("data", {}).get("items", [])
                match = next(
                    (
                        e for e in events
                        if event_title.lower() in e.get("summary", "").lower()
                    ),
                    None,
                )
                if match:
                    event_id = match.get("id")

            if not event_id:
                return {
                    "error": "ID d'evenement manquant. Impossible de supprimer."
                }

            result = client.delete_event(
                calendar_id=params.get("calendarId", "primary"),
                event_id=event_id
            )

            print(f"[MCP] Event deleted: {result.get('success')}")
            delete_ok = bool(result.get("success", False))
            delete_error = result.get("error") if not delete_ok else None
            return {
                "mcp_result": {
                    "tool": "delete_event",
                    "ok": delete_ok,
                    "error": delete_error,
                    "raw": result,
                },
                "error": delete_error
            }
    except Exception as e:
        return {
            "error": f"Erreur MCP: {str(e)}"
        }


def llm_format_delete_response(state: GraphState) -> Dict[str, Any]:
    """Formate la reponse de suppression"""
    if state.get("error"):
        return {"output": f"Erreur: {state['error']}"}

    return {"output": "OK: Evenement supprime avec succes"}


# === NOEUDS UPDATE EVENT ===

def llm_parse_update(state: GraphState) -> Dict[str, Any]:
    """Parse l'instruction pour modifier un evenement"""
    print("[LLM] Parsing update event instruction...")

    try:
        llm_agent = _get_llm_agent()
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
    """Recherche l'evenement par titre pour obtenir son ID"""
    print("[MCP] Searching for event to update...")

    params = state["extracted_params"]
    event_title = params.get("eventTitle", "")

    if params.get("eventId"):
        print(f"[MCP] Event ID already provided: {params['eventId']}")
        return {"error": None}

    if not event_title:
        return {
            "error": "Titre d'evenement manquant. Impossible de trouver l'evenement a modifier."
        }

    try:
        with MCPClient() as client:
            now_utc = datetime.now(timezone.utc)
            time_min = _to_utc_iso(now_utc - timedelta(days=7))
            time_max = _to_utc_iso(now_utc + timedelta(days=30))

            result = client.list_events(
                calendar_id="primary",
                time_min=time_min,
                time_max=time_max,
                max_results=50,
            )

            events = result.get("data", {}).get("items", [])
            print(f"[MCP] Found {len(events)} events in search range")

            matching_event = None
            for event in events:
                event_summary = event.get("summary", "").lower()
                if event_title.lower() in event_summary:
                    matching_event = event
                    break

            if not matching_event:
                return {
                    "error": f"Aucun evenement trouve avec le titre '{event_title}'"
                }

            event_id = matching_event.get("id")
            print(f"[MCP] Found event: {matching_event.get('summary')} (ID: {event_id})")

            updated_params = params.copy()
            updated_params["eventId"] = event_id

            # Si seule une nouvelle heure a été demandée, on conserve la date de l'événement ciblé.
            start_time_only = updated_params.pop("newStartTimeOnly", None)
            end_time_only = updated_params.pop("newEndTimeOnly", None)
            if start_time_only and "start" not in updated_params:
                start_raw = matching_event.get("start", {}).get("dateTime")
                end_raw = matching_event.get("end", {}).get("dateTime")
                tz_name = matching_event.get("start", {}).get("timeZone", "Africa/Tunis")
                if start_raw:
                    base_start = datetime.fromisoformat(start_raw.replace("Z", "+00:00"))
                    if end_raw:
                        base_end = datetime.fromisoformat(end_raw.replace("Z", "+00:00"))
                        duration = base_end - base_start
                    else:
                        duration = timedelta(hours=1)

                    hour, minute = map(int, start_time_only.split(":"))
                    new_start = base_start.replace(hour=hour, minute=minute, second=0, microsecond=0)

                    if end_time_only:
                        end_hour, end_minute = map(int, end_time_only.split(":"))
                        new_end = base_start.replace(hour=end_hour, minute=end_minute, second=0, microsecond=0)
                    else:
                        new_end = new_start + duration

                    updated_params["start"] = {
                        "dateTime": new_start.isoformat(timespec="seconds"),
                        "timeZone": tz_name,
                    }
                    updated_params["end"] = {
                        "dateTime": new_end.isoformat(timespec="seconds"),
                        "timeZone": tz_name,
                    }

            return {
                "extracted_params": updated_params,
                "error": None
            }
    except Exception as e:
        return {
            "error": f"Erreur lors de la recherche d'evenement: {str(e)}"
        }


def mcp_update_event(state: GraphState) -> Dict[str, Any]:
    """Appelle l'API MCP pour modifier un evenement"""
    print("[MCP] Updating event...")

    params = state["extracted_params"]
    event_id = params.get("eventId")

    if not event_id:
        return {
            "error": "ID d'evenement manquant. Impossible de modifier."
        }

    try:
        with MCPClient() as client:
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
            update_ok = bool(result.get("success", False))
            update_error = result.get("error") if not update_ok else None
            return {
                "mcp_result": {
                    "tool": "update_event",
                    "ok": update_ok,
                    "error": update_error,
                    "raw": result,
                },
                "error": update_error
            }
    except Exception as e:
        return {
            "error": f"Erreur MCP: {str(e)}"
        }


def llm_format_update_response(state: GraphState) -> Dict[str, Any]:
    """Formate la reponse de mise a jour"""
    if state.get("error"):
        return {"output": f"Erreur: {state['error']}"}

    return {"output": "OK: Evenement modifie avec succes"}
