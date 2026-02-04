#!/usr/bin/env python3
"""
POC-MCP-12 - LangGraph + LLM + MCP Integration
Point d'entree principal avec workflows CRUD + ping.
"""
import json
import sys
from pathlib import Path
from typing import Any

# Ajouter le repertoire parent au PYTHONPATH
current_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(current_dir))

from graph.workflow import (
    create_ping_workflow,
    create_create_event_workflow,
    create_list_events_workflow,
    create_delete_event_workflow,
    create_update_event_workflow,
)
from graph.state import GraphState


def print_header():
    print("=" * 70)
    print("  POC-MCP-12 - LangGraph + LLM + MCP")
    print("  Workflows: PING | CREATE | LIST | UPDATE | DELETE")
    print("=" * 70)
    print()


def print_usage():
    print("Usage:")
    print("  python run_graph.py ping [\"message\"]")
    print("  python run_graph.py <operation> \"<instruction>\"")
    print()
    print("Operations:")
    print("  ping    - Health ping du MCP server (sans LLM)")
    print("  create  - Creer un evenement")
    print("  list    - Lister des evenements")
    print("  update  - Modifier un evenement")
    print("  delete  - Supprimer un evenement")
    print()
    print("Exemples:")
    print('  python run_graph.py ping "test"')
    print('  python run_graph.py create "Cree un evenement demain a 14h Reunion equipe"')
    print('  python run_graph.py list "Liste mes evenements de demain"')
    print('  python run_graph.py update "Change Reunion equipe a 16h"')
    print('  python run_graph.py delete "Supprime l evenement Reunion equipe"')
    print()


def safe_print(text: str) -> None:
    """Print without failing on terminal encoding issues."""
    encoding = sys.stdout.encoding or "utf-8"
    normalized = text.encode(encoding, errors="replace").decode(encoding, errors="replace")
    print(normalized)


def summarize_mcp_result(mcp_result: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(mcp_result, dict):
        return {}

    summary = {
        "tool": mcp_result.get("tool") or "unknown",
        "ok": mcp_result.get("ok", mcp_result.get("success", True)),
    }

    if "status" in mcp_result:
        summary["status"] = mcp_result.get("status")

    if "error" in mcp_result:
        summary["error"] = mcp_result.get("error")

    raw = mcp_result.get("raw")
    if isinstance(raw, dict):
        if "status" in raw and "status" not in summary:
            summary["status"] = raw["status"]
        if "error" in raw and "error" not in summary:
            summary["error"] = raw["error"]

    return summary


def build_app(operation: str):
    if operation == "ping":
        return create_ping_workflow()
    if operation == "create":
        return create_create_event_workflow()
    if operation == "list":
        return create_list_events_workflow()
    if operation == "update":
        return create_update_event_workflow()
    if operation == "delete":
        return create_delete_event_workflow()
    return None


def main() -> int:
    print_header()

    if len(sys.argv) < 2:
        print_usage()
        return 1

    operation = sys.argv[1].lower()
    instruction = sys.argv[2] if len(sys.argv) >= 3 else "ping"

    app = build_app(operation)
    if app is None:
        print(f"Operation invalide: {operation}")
        print_usage()
        return 1

    initial_state: GraphState = {
        "user_instruction": instruction,
        "operation": operation,
        "extracted_params": None,
        "mcp_result": None,
        "output": None,
        "error": None,
        "events_context": None,
    }

    print(f"Workflow: {operation.upper()}")
    print(f"Instruction: {instruction}")
    print("-" * 70)
    print()

    try:
        final_state = app.invoke(initial_state)

        if final_state.get("error"):
            print()
            print("=" * 70)
            safe_print(f"ERROR: {final_state['error']}")
            print("=" * 70)
            return 1

        output = final_state.get("output") or "(no output)"
        summary = summarize_mcp_result(final_state.get("mcp_result"))

        print()
        print("-" * 70)
        print("OUTPUT:")
        print("-" * 70)
        safe_print(output)
        print()
        print("MCP RESULT SUMMARY:")
        print(json.dumps(summary, indent=2, ensure_ascii=True))
        print()
        print("=" * 70)
        print("Workflow completed successfully")
        print("=" * 70)

        return 0

    except Exception as exc:
        print()
        print("=" * 70)
        safe_print(f"ERROR: {exc}")
        print("=" * 70)
        return 1


if __name__ == "__main__":
    sys.exit(main())
