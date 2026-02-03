# POC-MCP-12 — LangGraph + MCP Integration

## 📋 Objectif

Valider l'intégration du protocole **MCP (Model Context Protocol)** dans un workflow orchestré par **LangGraph**. Un nœud du graphe appellera un outil MCP et retournera le résultat.

---

## 🎯 Qu'est-ce que LangGraph ?

### Définition Simple

**LangGraph** est un framework pour créer des applications multi-agents et des workflows complexes avec des LLMs. Il permet de :
- 🔗 **Orchestrer** des séquences d'actions
- 🤖 **Coordonner** plusieurs agents
- 🔄 **Gérer** des boucles et des conditions
- 📊 **Visualiser** les flux d'exécution

### Analogie

Imaginez LangGraph comme un **organigramme programmable** :
- Chaque **nœud** = une action (appel LLM, appel API, transformation de données)
- Chaque **arête** = une transition entre actions
- Le **graphe** = le workflow complet

```
[Début] → [Node: Appel LLM] → [Node: Appel MCP Tool] → [Fin]
```

### Concepts Clés

| Concept | Description | Exemple |
|---------|-------------|---------|
| **State** | L'état partagé entre les nœuds | `{"user_input": "...", "result": "..."}` |
| **Node** | Une fonction qui transforme le state | `def call_mcp_tool(state): ...` |
| **Edge** | Connexion entre nœuds | `graph.add_edge("node_a", "node_b")` |
| **Conditional Edge** | Transition conditionnelle | `if state["ready"]: goto("next")` |
| **Graph** | Ensemble de nœuds et arêtes | `StateGraph(MyState)` |

---

## 🏗️ Architecture du POC

### Vue d'Ensemble

```
┌─────────────────────────────────────────────────────────────┐
│                     LangGraph Workflow                       │
│                                                              │
│  ┌─────────────┐      ┌─────────────┐      ┌─────────────┐│
│  │   START     │─────▶│  MCP Node   │─────▶│     END     ││
│  │   (Input)   │      │ (Call Tool) │      │  (Output)   ││
│  └─────────────┘      └─────────────┘      └─────────────┘│
│                              │                              │
│                              ▼                              │
│                       ┌─────────────┐                       │
│                       │  MCP Server │                       │
│                       │ (port 3000) │                       │
│                       └─────────────┘                       │
└─────────────────────────────────────────────────────────────┘
```

### Flux d'Exécution

1. **Initialisation** : Créer le state initial avec l'input utilisateur
2. **Node MCP** : Appeler un outil MCP (ex: `get_time`, `health_ping`)
3. **Récupération** : Obtenir le résultat de l'outil MCP
4. **Formatage** : Transformer le résultat pour l'output final
5. **Fin** : Retourner le résultat à l'utilisateur

---

## 📂 Structure du Projet

```
poc-mcp/langgraph/
├── requirements.txt          # Dépendances Python
├── run_graph.py             # Point d'entrée principal
├── graph/
│   ├── __init__.py
│   ├── state.py             # Définition du State
│   ├── nodes.py             # Fonctions des nœuds
│   └── workflow.py          # Construction du graphe
├── mcp/
│   ├── __init__.py
│   └── client.py            # Client MCP Python
└── README.md                # Documentation du dossier
```

---

## 🚀 Étape 1 : Création de la Structure

### 1.1 Créer le Dossier

```bash
cd /home/poste1/MCP/strowger-ai/poc-mcp
mkdir -p langgraph/graph langgraph/mcp
touch langgraph/__init__.py
touch langgraph/graph/__init__.py
touch langgraph/mcp/__init__.py
```

### 1.2 Créer requirements.txt

```txt
# LangGraph et LangChain
langgraph>=0.2.0
langchain>=0.3.0
langchain-core>=0.3.0

# Client HTTP pour appeler le serveur MCP
httpx>=0.27.0
requests>=2.31.0

# Utilitaires
python-dotenv>=1.0.0
pydantic>=2.0.0
```

### 1.3 Installer les Dépendances

```bash
cd langgraph
python3 -m venv venv
source venv/bin/activate  # Sur Linux/Mac
# ou: venv\Scripts\activate  # Sur Windows

pip install -r requirements.txt

#pour tuer le serveur
pkill -f "google-calendar-mcp" || true   
#sinon
sudo kill -9 32878 34600 34740
# lancer à nouveau le serveur 
npx -y google-calendar-mcp

```

---



## ✅ Étape  : Tests

### Démarrer le Serveur MCP

**Dans un terminal séparé** :
```bash
cd /home/poste1/MCP/strowger-ai
npx -y google-calendar-mcp
```

### 7.2 Exécuter le Workflow

```bash
cd /home/poste1/MCP/strowger-ai/poc-mcp/langgraph
source venv/bin/activate

# Test 1: Health check
python run_graph.py "GET:/health"

# Info sur les outils disponibles
python run_graph.py "GET:/info"

# Test 2: Lister les calendriers
python run_graph.py "GET:/calendars"

# Test 3: Lister les événements
python run_graph.py "GET:/events" '{"calendarId": "primary", "maxResults": 5}'

# Créer un événement
python run_graph.py "POST:/events/create" '{
  "calendarId": "primary",
  "summary": "Test LangGraph",
  "start": {"dateTime": "2026-02-10T10:00:00+01:00"},
  "end": {"dateTime": "2026-02-10T11:00:00+01:00"}
}'
```

### 7.3 Output Attendu

```
============================================================
  POC-MCP-12 — LangGraph + MCP Integration
============================================================

🚀 Executing workflow with tool: health
------------------------------------------------------------

[START] User input: Appeler l'outil health
[START] MCP tool: health
[MCP] Calling tool: health
[MCP] Params: None
[MCP] Result received: ok
[FORMAT] Formatting output...

------------------------------------------------------------
📤 OUTPUT:
------------------------------------------------------------
✅ Serveur MCP opérationnel
   Status: ok
   Uptime: 123.45s

============================================================
✅ Workflow completed successfully!
============================================================
```

---




LangGraph peut générer une visualisation du workflow :

```python
# Dans run_graph.py, ajouter:
from IPython.display import Image, display

# Après create_mcp_workflow():
try:
    display(Image(app.get_graph().draw_mermaid_png()))
except Exception:
    print(app.get_graph().draw_ascii())
```

---



