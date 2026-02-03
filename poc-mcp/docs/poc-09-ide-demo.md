# POC-MCP-09 — IDE Demo Playbook

Playbook unique pour executer une demo MCP complete en < 5 min.
Couvre Google Calendar (terminal) et Outlook Calendar (IDE).

---

## Prerequis

- **Volta** installe ([volta.sh](https://volta.sh))
- **pnpm** disponible (`volta install pnpm` si besoin)
- Le projet `strowger-ai` clone et les dependances installees :
  ```bash
  cd poc-mcp/mintmcp-client
  pnpm install
  ```
- Fichier `.env` configure (voir `poc-mcp/docs/poc-05-06-mintmcp-setup.md`)

---

## Partie 1 : Google Calendar (terminal)

### Etape 1 — list tools MCP

```bash
cd poc-mcp/mintmcp-client
pnpm run tools:list
```

**Output attendu** :
```
Status: OK
Endpoints: 9
```

**Checklist** :
- [ ] 9 endpoints affiches
- [ ] Aucune erreur

---

### Etape 2 — list calendars

```bash
pnpm run calendar:list
```

**Output attendu** :
```
Status: OK
Calendars: 3   (ou plus selon votre compte)
```

**Checklist** :
- [ ] Au moins 1 calendrier affiche
- [ ] Le calendrier principal est present

---

### Etape 3 — list events (next 24h)

```bash
pnpm run events:list
```

**Output attendu** :
```
Status: OK
Events: N   (nombre d'evenements dans les 24h)
```

**Checklist** :
- [ ] Liste affichee (peut etre vide si pas d'evenements)
- [ ] Aucune erreur OAuth

---

### Etape 4 — create event "POC MCP Test"

```bash
pnpm run event:create
```

**Output attendu** :
```
Event created: POC MCP Test
```

**Checklist** :
- [ ] Evenement cree sans erreur
- [ ] Visible dans Google Calendar (verifier via navigateur)

---

### Etape 5 — delete event "POC MCP Test"

```bash
pnpm run event:delete
```

**Output attendu** :
```
Event deleted
```

**Checklist** :
- [ ] Evenement supprime sans erreur
- [ ] Plus visible dans Google Calendar

---

### Raccourci : demo complete (etapes 1-3)

```bash
pnpm run mintmcp:demo
```

**Output attendu** :
```
============================================
  MintMCP Demo Runner
  Date: 2026-02-01T...
============================================
--- Step 1/3: tools/list ---
Status: OK
--- Step 2/3: list_calendars ---
Status: OK
--- Step 3/3: get_calendar_events (next 24h) ---
Status: OK
============================================
  Demo complete — 3/3 steps passed
============================================
```

Log genere dans `poc-mcp/artifacts/mintmcp-demo.log`.

---

## Partie 2 : Outlook Calendar (IDE)

### IDE supporte

| IDE | Statut | Notes |
|---|---|---|
| **Windsurf** | Fonctionnel | OAuth OK, tool calls OK |
| **VS Code (Copilot)** | Partiel | 6 tools detectes, tool calls dependant du quota Copilot |
| **Cursor** | Bloque | OAuth MintMCP echoue ("Invalid redirect URL") |
| **Claude Code** | Incompatible | Ne supporte pas HTTP MCP (stdio uniquement) |

**Recommandation** : utiliser **Windsurf** pour la demo Outlook.

---

### Configuration

**Windsurf** (config globale) :
```
C:\Users\<user>\.codeium\windsurf\mcp_config.json
```

**VS Code** (config projet) :
```
.vscode/mcp.json
```

**Cursor** (config projet) :
```
.cursor/mcp.json
```

Contenu identique :
```json
{
  "mcpServers": {
    "outlook-calendar": {
      "url": "https://outlook-calendar.mintmcp.com/mcp"
    }
  }
}
```

---

### Etape 1 — Discovery (list tools MCP)

**Prompt** :
```
List the available MCP tools for Outlook Calendar
```

**Output attendu** : 6 outils detectes :
- `list_calendars`
- `list_events`
- `create_event`
- `update_event`
- `delete_event`
- `search_events`

**Checklist** :
- [ ] Serveur `outlook-calendar` detecte
- [ ] 6 outils listes

---

### Etape 2 — list calendars

**Prompt** :
```
List my Outlook calendars using the MCP tools
```

**Output attendu** :
```
- Calendar (default)
- United States holidays
- Birthdays
```

**Checklist** :
- [ ] Au moins 1 calendrier affiche
- [ ] OAuth Microsoft reussi (popup navigateur si premiere fois)

---

### Etape 3 — list events

**Prompt** :
```
List my upcoming Outlook calendar events for this week
```

**Output attendu** : liste des evenements de la semaine.

**Checklist** :
- [ ] Evenements affiches (peut etre vide)
- [ ] Aucune erreur

---

### Etape 4 — create event "POC MCP Test"

**Prompt** :
```
Create an event called "POC MCP Test" tomorrow at 10:00 for 30 minutes in my Outlook calendar
```

**Output attendu** : confirmation de creation avec details (titre, date, heure).

**Checklist** :
- [ ] Evenement cree via MCP tool call
- [ ] Visible dans Outlook Web/App

---

### Etape 5 — delete event "POC MCP Test"

**Prompt** :
```
Delete the event "POC MCP Test" from my Outlook calendar
```

**Output attendu** : confirmation de suppression.

**Checklist** :
- [ ] Evenement supprime
- [ ] Plus visible dans Outlook

---

## Troubleshooting

| Probleme | Cause | Solution |
|---|---|---|
| `GOOGLE_CLIENT_ID` manquant | `.env` non configure | Copier `.env.example` → `.env` et remplir les credentials |
| Timeout au demarrage du serveur | `npx` telecharge le package | Relancer, le 2e run est plus rapide |
| `No authentication found` | Token OAuth expire ou absent | Relancer OAuth : `curl http://localhost:3000/mcp/auth/url` |
| Token Google expire | Token de 7 jours (mode test) | Refaire OAuth, ou passer en production dans Google Cloud |
| Serveur MCP non detecte (IDE) | Config absente ou mauvais chemin | Verifier le fichier de config MCP de l'IDE |
| "Invalid redirect URL" (Cursor) | MintMCP ne supporte pas le callback Cursor | Limitation externe MintMCP — utiliser Windsurf |
| "Quota reached" (VS Code Copilot) | Limite d'utilisation Copilot atteinte | Attendre reinitialisation ou upgrader l'abonnement |
| OAuth Microsoft echoue | Compte ou permissions | Verifier compte Microsoft et accepter les permissions |
| `tool not found` | Serveur MCP non demarre | Redemarrer le serveur dans les settings IDE |

---

## Checklist globale OK/KO

| Test | Google (terminal) | Outlook (IDE) |
|---|---|---|
| list tools / discovery | [ ] | [ ] |
| list calendars | [ ] | [ ] |
| list events | [ ] | [ ] |
| create "POC MCP Test" | [ ] | [ ] |
| delete "POC MCP Test" | [ ] | [ ] |

**Resultat** : ___/5 Google + ___/5 Outlook = ___/10 total
