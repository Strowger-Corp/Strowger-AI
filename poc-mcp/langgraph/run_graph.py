#!/usr/bin/env python3
"""
POC-MCP-12 — LangGraph + LLM + MCP Integration
Point d'entrée principal avec 4 workflows
"""
import sys
from pathlib import Path

# Ajouter le répertoire parent au PYTHONPATH
current_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(current_dir))

from graph.workflow import (
    create_create_event_workflow,
    create_list_events_workflow,
    create_delete_event_workflow,
    create_update_event_workflow,
)
from graph.state import GraphState


def print_header():
    print("=" * 70)
    print("  POC-MCP-12 — LangGraph + LLM + MCP")
    print("  Workflows: CREATE | LIST | UPDATE | DELETE")
    print("=" * 70)
    print()


def print_usage():
    print("Usage:")
    print("  python run_graph.py <operation> \"<instruction>\"")
    print()
    print("Operations:")
    print("  create  - Créer un événement")
    print("  list    - Lister des événements")
    print("  update  - Modifier un événement")
    print("  delete  - Supprimer un événement")
    print()
    print("Exemples:")
    print('  python run_graph.py create "Crée un événement demain à 14h Réunion d\'équipe"')
    print('  python run_graph.py list "Liste mes événements de demain"')
    print('  python run_graph.py update "Change Réunion d\'équipe à 16h"')
    print('  python run_graph.py delete "Supprime l\'événement Réunion d\'équipe"')
    print()


def main():
    print_header()
    
    if len(sys.argv) < 3:
        print_usage()
        return 1
    
    operation = sys.argv[1].lower()
    instruction = sys.argv[2]
    
    # Sélectionner le workflow
    if operation == "create":
        app = create_create_event_workflow()
    elif operation == "list":
        app = create_list_events_workflow()
    elif operation == "update":
        app = create_update_event_workflow()
    elif operation == "delete":
        app = create_delete_event_workflow()
    else:
        print(f"❌ Opération invalide: {operation}")
        print_usage()
        return 1
    
    # Préparer le state initial
    initial_state: GraphState = {
        "user_instruction": instruction,
        "operation": operation,
        "extracted_params": None,
        "mcp_result": None,
        "output": None,
        "error": None,
        "events_context": None
    }
    
    print(f"🚀 Workflow: {operation.upper()}")
    print(f"📝 Instruction: {instruction}")
    print("-" * 70)
    print()
    
    try:
        # Exécuter le workflow
        final_state = app.invoke(initial_state)
        
        # Afficher le résultat
        print()
        print("-" * 70)
        print("📤 RÉSULTAT:")
        print("-" * 70)
        print(final_state["output"])
        print()
        print("=" * 70)
        print("✅ Workflow terminé avec succès!")
        print("=" * 70)
        
        return 0
    
    except Exception as e:
        print()
        print("=" * 70)
        print(f"❌ ERREUR: {str(e)}")
        print("=" * 70)
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
