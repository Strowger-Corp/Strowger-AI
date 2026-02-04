# POC-MCP (Node 24)

Objectif : valider MCP end-to-end :
- MCP local (server stdio + client test) + CI GitLab green
- Remote : MintMCP Google Calendar + Outlook (OAuth)
- IDE agents : VS Code Copilot Agent + Cursor
- LLM runner : LLM → MCP Client → MCP Server
- LangGraph : mini flow appelant un tool MCP

## Prérequis

### Node.js (via Volta)

Le projet utilise **[Volta](https://volta.sh/)** pour gérer la version de Node.js.
La version est pinée dans chaque `package.json` (`"volta": { "node": "24.13.0" }`).

**Installation (une seule fois) :**

```bash
# Windows
winget install Volta.Volta
# → Fermer et rouvrir le terminal après installation

# Linux / macOS
curl https://get.volta.sh | bash
```

Puis installer Node + pnpm :

```bash
volta install node@24.13.0
volta install pnpm@10.6.2
```

**Usage :** rien à faire ensuite. Volta détecte automatiquement les versions requises via `package.json` et les active quand vous entrez dans le projet.

**Vérification :**

```bash
node -v   # v24.13.0
pnpm -v   # 10.6.2
```

## Démarrage rapide

```bash
# Tout-en-un (install + build + test)
./poc-mcp/run-poc.sh

# Ou manuellement :
cd poc-mcp/local-server && pnpm install && pnpm run build
cd ../local-client-test && pnpm install && pnpm run test:poc
```

## Structure
- **local-server/** - Serveur MCP local (stdio)
- **local-client-test/** - Client de test pour le serveur local
- **mintmcp-client/** - Client MCP pour Google Calendar & Outlook
- **llm-runner/** - Runner LLM intégrant les outils MCP
- **langgraph/** - Flow LangGraph appelant les outils MCP
- **docs/** - Documentation du projet
- **artifacts/** - (gitignored)

## 🔐 Authentification Google Calendar

Le serveur MCP Google Calendar nécessite une authentification OAuth. Si vous rencontrez des erreurs d'authentification, consultez le guide complet :

**📖 [Guide d'Authentification Google Calendar](docs/google-calendar-authentication.md)**

### Démarrage Rapide OAuth

```bash
# 1. Tuer tout processus sur le port 3000
pkill -f "google-calendar-mcp" || true

# 2. Supprimer le token expiré
rm token.json

# 3. Lancer le serveur pour obtenir l'URL d'authentification
npx -y google-calendar-mcp

# 4. Ouvrir dans votre navigateur
# http://localhost:3000/mcp/auth/url
```

## 📚 Documentation

- [Guide LLM Runner (POC-MCP-11)](docs/guide-poc-mcp-11-llm-runner.md)
- [Guide d'Authentification Google Calendar](docs/google-calendar-authentication.md)
- [🔧 Guide: Corriger Suppression/Modification d'Événements](docs/fix-delete-update-events-guide.md)
- [Sélection des Serveurs MCP](docs/server-selection-documentation.md)
- [Sécurité](docs/security.md)
- [Démo IDE](docs/ide-demo.md)

## 🐛 Problèmes Connus

### Suppression et Modification d'Événements

Si vous rencontrez l'erreur `"Invalid delete data. Calendar ID and event ID are required"` lors de la suppression ou modification d'événements, consultez le guide de correction :

**📖 [Guide de Correction DELETE/UPDATE](docs/fix-delete-update-events-guide.md)**

Ce guide vous explique comment :
1. Diagnostiquer l'API du serveur MCP
2. Corriger le format des paramètres
3. Tester les corrections
4. Valider que tout fonctionne

## How to run end-to-end

1) Local MCP server + client smoke

```bash
./poc-mcp/run-poc.sh
```

Expected: local stdio server build + client test success (`pong` validated).

2) MintMCP setup and remote calendar flow

See `poc-mcp/docs/poc-05-06-mintmcp-setup.md`.

3) LLM runner tool-calling

```bash
cd poc-mcp/llm-runner
pnpm install
pnpm run llm:run "Liste mes calendriers Google"
```

Expected: logs include selected MCP tool + final natural-language response.

4) LangGraph node -> MCP tool (`ping`)

```bash
cd poc-mcp/langgraph
python run_graph.py ping "test"
```

Expected: clear `OUTPUT` plus `MCP RESULT SUMMARY` with `tool=health_check` and `ok=true`.

4b) Official MCP adapter demo (true MCP transport)

```bash
cd poc-mcp/langgraph
python run_mcp_adapter_demo.py list-tools --url https://outlook-calendar.mintmcp.com/mcp
```

Expected: list of tools loaded through `langchain-mcp-adapters`.

5) IDE evidence references

- VS Code: `poc-mcp/docs/poc-07-evidence-vscode.md`
- Cursor: `poc-mcp/docs/poc-08-evidence-cursor.md`
- Windsurf: `poc-mcp/docs/poc-09-evidence-windsurf.md`
- IDE playbook: `poc-mcp/docs/poc-09-ide-demo.md`
