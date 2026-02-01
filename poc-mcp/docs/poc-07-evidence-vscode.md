# POC-MCP-07 — Evidence : VS Code Copilot Agent + MCP

## Date de test

- **Date** : 2026-02-01
- **Machine** : Windows 11, Node 24.13.0, VS Code (derniere version)
- **Branche** : `poc-mcp/07-vscode-copilot-agent`
- **Testeur** : Hamza AMDOUNI

---

## 1. Serveurs MCP visibles dans VS Code

### Outlook Calendar (MintMCP) — OK

- **Config** : `.vscode/mcp.json` → `https://outlook-calendar.mintmcp.com/mcp`
- **Type** : HTTP (SSE)
- **Resultat** : 6 tools detectes automatiquement par VS Code
- **Tools** : `list_calendars`, `list_events`, `create_event`, `update_event`, `delete_event`, `search_events`
- **Screenshot** : `[A AJOUTER]` — capture de la liste des serveurs MCP dans VS Code montrant outlook-calendar avec 6 tools

### Google Calendar (google-calendar-mcp) — Incompatible

- **Resultat** : le package `google-calendar-mcp` n'implemente pas le protocole MCP standard (JSON-RPC sur stdio/SSE). C'est une API REST classique.
- **Erreur VS Code** : `Failed to parse message` puis `Waiting for initialize` (timeout)
- **Conclusion** : retire de `.vscode/mcp.json` dans le commit `0ded880`

### MCP local (stdio) — Non applicable

- Aucun serveur MCP local stdio n'est disponible pour les calendriers dans ce POC.
- Le seul candidat (`google-calendar-mcp`) ne supporte pas stdio.

---

## 2. Copilot Chat (Agent mode) — tools calendars

### Outlook Calendar — En attente

- **Statut** : Copilot detecte les 6 tools mais le **quota Copilot est epuise** au moment du test
- **Action requise** : refaire le test quand le quota est disponible
- **Screenshot** : `[A AJOUTER]` — capture du message Copilot "quota reached"

### Google Calendar — Non applicable

- Pas de serveur MCP compatible, donc pas de tool call possible via Copilot

---

## 3. Tool calls valides

### Tool call Outlook — En attente

- **Outil** : `list_calendars` ou `list_events`
- **Statut** : bloque par le quota Copilot
- **Action requise** : executer dans Copilot Chat (Agent mode) : "liste mes evenements Outlook"
- **Screenshot** : `[A AJOUTER]` — capture du resultat du tool call

### Tool call Google — Non applicable

- `google-calendar-mcp` n'est pas un serveur MCP → pas de tool call IDE possible
- Les appels fonctionnent via les scripts TypeScript (`pnpm run mintmcp:demo`)

---

## Resume

| Critere | Statut | Notes |
|---|---|---|
| VS Code affiche serveurs MCP (min 3) | **Partiel** | 1 serveur (Outlook). Google Calendar incompatible MCP. |
| Copilot voit les tools calendars | **OK** | 6 tools Outlook detectes |
| Tool call OK Google Calendar | **N/A** | Pas un vrai serveur MCP |
| Tool call OK Outlook Calendar | **En attente** | Quota Copilot epuise |
| Screenshots dans poc-07-evidence-vscode.md | **En cours** | A completer manuellement |

---

## Actions restantes

- [ ] Attendre reinitialisation du quota Copilot
- [ ] Executer un tool call Outlook dans Copilot Chat (Agent mode)
- [ ] Capturer 3 screenshots :
  1. Liste des serveurs MCP dans VS Code (outlook-calendar visible)
  2. Tools/list visible dans Copilot (6 tools)
  3. Output d'un tool call calendar (list_events ou list_calendars)
- [ ] Ajouter les screenshots dans `poc-mcp/docs/evidence/` ou en attachments de la MR
- [ ] Mettre a jour ce fichier avec les captures

---

## Note sur l'issue originale

L'issue demande 3 serveurs MCP (local stdio, Google, Outlook). En pratique :
- **Outlook** fonctionne parfaitement comme serveur MCP dans VS Code
- **Google Calendar** (`google-calendar-mcp`) n'implemente pas le protocole MCP — c'est une API REST. Pour avoir Google Calendar en MCP dans l'IDE, il faudrait un autre package ou un wrapper custom.
- **MCP local stdio** : aucun serveur stdio disponible pour les calendriers dans le scope de ce POC

Cette limitation est documentee dans le rapport POC-05 (`poc-mcp/docs/poc-05-report.md`).
