# LangGraph + MCP Integration

This directory contains the POC-MCP-12 implementation: a LangGraph workflow that integrates with MCP tools.

## 🎯 Objectif

Démontrer l'intégration de LangGraph avec MCP en créant un workflow qui :
- Prend un nom d'outil MCP et des paramètres en entrée
- Appelle l'outil via le client MCP
- Traite et formate le résultat
- Affiche le résultat final

## 📁 Structure

```
langgraph/
├── mcp/
│   ├── __init__.py
│   └── client.py          # Client HTTP pour le serveur MCP
├── graph/
│   ├── __init__.py
│   ├── state.py           # Définition de l'état du graph
│   ├── nodes.py           # Fonctions des nœuds
│   └── workflow.py        # Construction du workflow
├── run_graph.py           # Point d'entrée principal
├── requirements.txt       # Dépendances Python
└── README.md              # Ce fichier
```

## 🚀 Installation

```bash
# 1. Installer les dépendances
cd poc-mcp/langgraph
pip install -r requirements.txt

# 2. S'assurer que le serveur MCP est démarré
cd ../llm-runner
pnpm install
pnpm run dev

# Dans un autre terminal
npx -y google-calendar-mcp
```

## 📖 Utilisation

### Syntaxe Générale

```bash
python run_graph.py <tool_name> [parameters_json]
```

### Exemples

#### 1. Health Check

```bash
python run_graph.py "GET:/health"
```

#### 2. Lister les Calendriers

```bash
python run_graph.py "GET:/calendars"
```

#### 3. Lister les Événements

```bash
python run_graph.py "GET:/events" '{"calendarId": "primary", "maxResults": 5}'
```

#### 4. Créer un Événement

```bash
python run_graph.py "POST:/events/create" '{
  "calendarId": "primary",
  "summary": "Test LangGraph",
  "start": {"dateTime": "2026-02-10T10:00:00+01:00"},
  "end": {"dateTime": "2026-02-10T11:00:00+01:00"}
}'
```

#### 5. Supprimer un Événement

```bash
python run_graph.py "DELETE:/events/delete" '{
  "calendarId": "primary",
  "eventId": "abc123xyz"
}'
```

#### 6. Modifier un Événement

```bash
python run_graph.py "PUT:/events/update" '{
  "calendarId": "primary",
  "eventId": "abc123xyz",
  "summary": "Test Modifié",
  "start": {"dateTime": "2026-02-10T14:00:00+01:00"},
  "end": {"dateTime": "2026-02-10T15:00:00+01:00"}
}'
```

## 🔍 Comment ça Marche ?

### Architecture du Workflow

```
START → CALL_TOOL → FORMAT → END
```

1. **START**: Valide l'entrée et affiche les paramètres
2. **CALL_TOOL**: Appelle l'outil MCP via le client HTTP
3. **FORMAT**: Formate le résultat pour l'affichage
4. **END**: Affiche le résultat final

### État du Graph (GraphState)

L'état est passé entre chaque nœud et contient :

```python
{
    "tool_name": str,              # Nom de l'outil (ex: "GET:/events")
    "parameters": dict,            # Paramètres à passer
    "result": dict,                # Résultat de l'appel
    "error": str,                  # Message d'erreur (si erreur)
    "formatted_output": str        # Résultat formaté
}
```

### Concepts LangGraph

- **State**: Données partagées entre les nœuds
- **Nodes**: Fonctions qui modifient l'état
- **Edges**: Connexions entre les nœuds
- **Graph**: Workflow compilé exécutable

## 🧪 Tests

```bash
# Test 1: Health check
python run_graph.py "GET:/health"

# Test 2: Liste des outils disponibles
python run_graph.py "GET:/mcp/info"

# Test 3: Liste des calendriers
python run_graph.py "GET:/calendars"

# Test 4: Événements à venir
python run_graph.py "GET:/events" '{
  "calendarId": "primary",
  "maxResults": 10,
  "timeMin": "2026-02-01T00:00:00+01:00"
}'
```

## 📚 Documentation

Pour plus de détails sur l'implémentation et les concepts, consultez :
- [Guide POC-MCP-12](../docs/poc-mcp-12-langgraph-integration.md)
- [Documentation LangGraph](https://python.langchain.com/docs/langgraph)

## 🔧 Configuration

Le client MCP utilise l'URL du serveur configurée via :
1. Variable d'environnement `MCP_SERVER_URL`
2. Valeur par défaut : `http://localhost:3000`

```bash
# Personnaliser l'URL du serveur
export MCP_SERVER_URL=http://localhost:8080
python run_graph.py "GET:/health"
```

## ⚠️ Prérequis

- Python 3.10+
- Serveur MCP démarré sur le port 3000
- Authentication Google Calendar configurée (si utilisation des outils Calendar)

## 🐛 Dépannage

### Erreur: "Connection refused"

Le serveur MCP n'est pas démarré. Lancer :

```bash
cd ../llm-runner
pnpm run dev
```

### Erreur: "Not authenticated"

Réauthentification nécessaire :

```bash
rm token.json
npx -y google-calendar-mcp
# Ouvrir: http://localhost:3000/mcp/auth/url
```

### Erreur: "Invalid tool name format"

Le nom de l'outil doit suivre le format `METHOD:/path`, par exemple :
- ✅ `GET:/health`
- ✅ `POST:/events/create`
- ❌ `health`
- ❌ `/events`
