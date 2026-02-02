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
- local-server/
- local-client-test/
- mintmcp-client/
- llm-runner/
- langgraph/
- docs/
- artifacts/ (gitignored)
