# POC-MCP-08 — Evidence : Cursor Agent + MCP

## Date de test

- **Date** : 2026-02-01
- **Machine** : Windows 11, Node 24.13.0, Cursor (derniere version)
- **Branche** : `poc-mcp/08-cursor-agent`
- **Testeur** : Hamza AMDOUNI

---

## 1. Serveurs MCP visibles dans Cursor

### Outlook Calendar (MintMCP) — A valider

- **Config** : `.cursor/mcp.json` → `https://outlook-calendar.mintmcp.com/mcp`
- **Type** : HTTP (SSE)
- **Resultat attendu** : 6 tools detectes (list_calendars, list_events, create_event, update_event, delete_event, search_events)
- **Screenshot** : `[A AJOUTER]` — capture de Cursor Settings > MCP montrant outlook-calendar

### Google Calendar (google-calendar-mcp) — Incompatible

- Meme conclusion que POC-07 : pas un vrai serveur MCP
- Retire de `.cursor/mcp.json` dans le commit `0ded880`

### MCP local (stdio) — Non applicable

- Aucun serveur MCP local stdio disponible pour les calendriers

---

## 2. Cursor Agent — tools calendars

### Outlook Calendar — A valider

- **Action** : ouvrir Cursor Composer (Agent mode), taper "liste mes evenements Outlook"
- **Resultat attendu** : Cursor appelle `list_events` via MCP et affiche les evenements
- **Screenshot** : `[A AJOUTER]`

### (Recommande) Creer puis supprimer un event

- **Action** : dans Cursor Composer, taper "cree un evenement POC MCP Test demain a 14h dans mon Outlook"
- **Puis** : "supprime l'evenement POC MCP Test"
- **Screenshot** : `[A AJOUTER]`

---

## 3. Tool calls valides

| Tool call | Statut | Notes |
|---|---|---|
| `list_calendars` Outlook | A valider | Via Cursor Composer |
| `list_events` Outlook | A valider | Via Cursor Composer |
| `create_event` Outlook | A valider | (recommande) |
| `delete_event` Outlook | A valider | (recommande) |
| Google Calendar | N/A | Pas un serveur MCP |

---

## Resume

| Critere | Statut | Notes |
|---|---|---|
| Cursor affiche serveurs MCP (min 3) | **Partiel** | 1 serveur (Outlook). Google incompatible. |
| Cursor Agent voit les tools calendars | **A valider** | |
| Tool call OK Google Calendar | **N/A** | Pas un vrai serveur MCP |
| Tool call OK Outlook Calendar | **A valider** | |
| Creer + supprimer event "POC MCP Test" | **A valider** | Recommande |
| Screenshots dans evidence | **En cours** | A completer manuellement |

---

## Actions restantes

- [ ] Installer Cursor si pas deja fait (https://cursor.com)
- [ ] Ouvrir le projet strowger-ai dans Cursor
- [ ] Verifier que le serveur outlook-calendar est detecte dans Settings > MCP
- [ ] Executer des tool calls dans Cursor Composer (Agent mode)
- [ ] Capturer les screenshots
- [ ] Mettre a jour ce fichier avec les captures

---

## Playbook

Voir [poc-07-08-ide-playbook.md](poc-07-08-ide-playbook.md) pour les etapes detaillees. Les etapes sont les memes que VS Code, mais dans Cursor :

1. **Verifier le serveur** : Cursor Settings (`Ctrl+,`) > chercher "MCP" > outlook-calendar visible
2. **Tester un tool call** : Cursor Composer (`Ctrl+I`) > Agent mode > "liste mes evenements Outlook"
3. **Capturer les preuves** : screenshots des etapes ci-dessus
