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
- `local-server/` — Serveur MCP stdio (health_ping, get_time)
- `local-client-test/` — Client JSON-RPC stdio
- `mintmcp-client/` — Client HTTP pour Google Calendar + demo runner
- `llm-runner/` — LLM Runner : LLM → MCP (POC-11)
- `langgraph/` — LangGraph integration (POC-12)
- `docs/` — Documentation par issue
- `artifacts/` — Logs de demo (gitignored)

## Avancement des issues

| Issue | Description | Statut |
|---|---|---|
| POC-MCP-05 | MintMCP Remote Setup (Google + Outlook) | Done |
| POC-MCP-06 | Demo Runner + log artifact | Done |
| POC-MCP-07 | VS Code Copilot Agent | Partiel (quota Copilot) |
| POC-MCP-08 | Cursor Agent | Partiel (OAuth MintMCP) |
| POC-MCP-09 | IDE Demo Playbook | Done |
| POC-MCP-10 | Securite & hygiene | Done |
| POC-MCP-11 | LLM Runner | A faire |
| POC-MCP-12 | LangGraph integration | A faire |
| POC-MCP-13 | Evidence Pack + MR finale | A faire |

---

## Note d'intégration

**Date:** 2026-02-03

L'état des travaux POC-MCP (issues 05..11) a été intégré dans la branche `feat/poc-mcp`. Les changements ont été consolidés via une branche d'intégration et un squash-merge afin de fournir un historique lisible et une base propre pour les tests et la livraison. Une sauvegarde a été créée sous `backup/pre-clean-20260203T143222Z` avant nettoyage. La CI GitHub Actions a été ajoutée pour valider les builds TypeScript sur PRs et pushes vers `feat/poc-mcp`.

Pour revenir en arrière, la sauvegarde est disponible et les commits d'intégration sont présents dans l'historique du dépôt.

