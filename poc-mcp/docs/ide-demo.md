# IDE Demo Playbook — MCP Calendar Integration

Ce playbook permet d'executer une demo MCP complete en moins de 5 minutes.

## Prerequis

| IDE | Extension requise | Config MCP |
|-----|-------------------|------------|
| VS Code | GitHub Copilot (Pro/Business) | `.vscode/mcp.json` |
| Cursor | Integre | `.cursor/mcp.json` |
| Windsurf | Integre | `.windsurf/mcp.json` |

## Verification du serveur MCP

1. Ouvrir le projet `strowger-ai` dans votre IDE
2. Verifier que le serveur `outlook-calendar` est detecte :
   - **VS Code** : `Ctrl+Shift+P` → `MCP: List Servers`
   - **Cursor** : Settings → Tools & MCP
   - **Windsurf** : Settings → MCP
```

---

## Etape 3 : Rediger la section Discovery (lister les tools MCP)



## Demo 1 : Discovery — Lister les tools MCP

### Prompt

```
Quels sont les tools MCP disponibles pour le calendrier ?
```

### Output attendu

L'agent doit lister les 6 tools Outlook Calendar :

| Tool | Description |
|------|-------------|
| `list_calendars` | Liste les calendriers |
| `list_events` | Liste les evenements |
| `create_event` | Cree un evenement |
| `update_event` | Modifie un evenement |
| `delete_event` | Supprime un evenement |
| `search_events` | Recherche dans les evenements |

### Checklist

- [ ] OK : 6 tools listes
- [ ] KO : "No MCP tools found" → verifier config MCP
- [ ] KO : "Server not running" → cliquer "Start Server"
```

---

## Etape 4 : Rediger le flow Google Calendar

## Demo 2 : Google Calendar (Terminal)

> Google Calendar fonctionne uniquement via scripts TypeScript (pas en tant que serveur MCP dans l'IDE).

### 2.1 Lister les calendriers

```bash
cd poc-mcp/mintmcp-client
pnpm run calendar:list
```

**Output attendu** :
```json
{
  "items": [
    { "id": "votre.email@gmail.com", "summary": "votre.email@gmail.com", "primary": true },
    ...
  ]
}
```

### 2.2 Lister les evenements (prochaines 24h)

```bash
pnpm run events:list
```

**Output attendu** :
```
Events for next 24 hours:
- [2026-02-03 10:00] Reunion equipe
- [2026-02-03 14:00] Call client
...
```

### Checklist Google Calendar

- [ ] OK : `calendar:list` retourne au moins 1 calendrier
- [ ] OK : `events:list` retourne les evenements ou "No events"
- [ ] KO : "No authentication found" → refaire OAuth (voir Troubleshooting)
- [ ] KO : "EADDRINUSE" → `pkill -f google-calendar-mcp`
```

---

## Etape 5 : Rediger le flow Outlook Calendar (IDE)


```markdown
---

## Demo 3 : Outlook Calendar (IDE)

### 3.1 Lister les calendriers

**Prompt** :
```
Liste mes calendriers Outlook
```

**Output attendu** :
```
Voici vos calendriers Outlook :
1. votre.email@outlook.com (principal)
2. Calendrier partage equipe
...
```

### 3.2 Lister les evenements

**Prompt** :
```
Quels sont mes evenements Outlook pour les 7 prochains jours ?
```

**Output attendu** :
```
Voici vos evenements pour les 7 prochains jours :
- Lundi 3 fevrier 10:00 : Reunion hebdomadaire
- Mardi 4 fevrier 14:00 : Formation MCP
...
```

### Checklist Outlook Calendar

- [ ] OK : Calendriers listes avec nom et ID
- [ ] OK : Evenements affiches avec date/heure
- [ ] KO : "Authentication required" → cliquer Start Server + popup Microsoft
- [ ] KO : "Invalid redirect URL" → reessayer ou utiliser VS Code
```

---

## Etape 6 : Rediger la section Create/Delete event

Ajouter dans `ide-demo.md` :

```markdown
---

## Demo 4 : Create + Delete "POC MCP Test"

### 4.1 Creer un evenement de test

**Prompt Outlook (IDE)** :
```
Cree un evenement "POC MCP Test" demain de 15:00 a 16:00 dans mon calendrier Outlook
```

**Commande Google (Terminal)** :
```bash
pnpm run event:create "POC MCP Test" "2026-02-03T15:00:00+01:00" "2026-02-03T16:00:00+01:00" "Test automatise POC MCP" "Bureau"
```

**Output attendu** :
```json
{
  "id": "abc123xyz",
  "summary": "POC MCP Test",
  "start": { "dateTime": "2026-02-03T15:00:00+01:00" },
  "end": { "dateTime": "2026-02-03T16:00:00+01:00" }
}
```

### 4.2 Supprimer l'evenement de test

**Prompt Outlook (IDE)** :
```
Supprime l'evenement "POC MCP Test" de mon calendrier
```

**Commande Google (Terminal)** :
```bash
pnpm run event:delete <calendarId> <eventId>
```

**Output attendu** :
```
Event deleted successfully
```

### Checklist Create/Delete

- [ ] OK : Evenement cree avec ID retourne
- [ ] OK : Evenement visible dans Google Calendar / Outlook
- [ ] OK : Evenement supprime
- [ ] KO : "Not found" → verifier calendarId et eventId
```

---

## Etape 7 : Rediger la section Troubleshooting

Ajouter dans `ide-demo.md` :

```markdown
---

## Troubleshooting

### Probleme : "No authentication found"

**Cause** : OAuth pas encore effectue ou token expire.

**Solution Google Calendar** :
```bash
# Supprimer le token expire
rm token.json

# Relancer OAuth
source .env
npx -y google-calendar-mcp
# Ouvrir http://localhost:3000/mcp/auth/url
# Suivre le flow OAuth
```

**Solution Outlook** :
1. Dans l'IDE, cliquer "Stop Server" puis "Start Server"
2. Completer le popup Microsoft

---

### Probleme : "EADDRINUSE: address already in use :::3000"

**Cause** : Un serveur tourne deja sur le port 3000.

**Solution** :
```bash
pkill -f google-calendar-mcp
# ou
lsof -ti :3000 | xargs kill -9
```

---

### Probleme : "Tool not found" / "No MCP tools"

**Cause** : Serveur MCP non demarre ou config manquante.

**Solution** :
1. Verifier que le fichier de config existe :
   - VS Code : `.vscode/mcp.json`
   - Cursor : `.cursor/mcp.json`
2. Redemarrer l'IDE
3. Cliquer "Start Server" sur le serveur MCP

---

### Probleme : "Token expired" / "401 Unauthorized"

**Cause** : Access token Google expire (duree 1h).

**Solution** :
```bash
# Le refresh token devrait fonctionner automatiquement
# Si ca ne marche pas, supprimer et refaire OAuth
rm token.json
```

---

### Probleme : "Invalid redirect URL" (MintMCP Outlook)

**Cause** : Bug connu avec certains navigateurs/IDEs.

**Solution** :
1. Essayer avec VS Code au lieu de Cursor
2. Vider le cache du navigateur
3. Reessayer l'authentification
```

---

## Etape 8 : Ajouter la checklist finale

Ajouter dans `ide-demo.md` :

```markdown
---

## Checklist finale de la demo

| Etape | Description | OK | KO |
|-------|-------------|----|----|
| 1 | Discovery : 6 tools MCP listes | [ ] | [ ] |
| 2 | Google Calendar : calendriers listes | [ ] | [ ] |
| 3 | Google Calendar : evenements listes | [ ] | [ ] |
| 4 | Outlook Calendar : calendriers listes | [ ] | [ ] |
| 5 | Outlook Calendar : evenements listes | [ ] | [ ] |
| 6 | Create event "POC MCP Test" | [ ] | [ ] |
| 7 | Delete event "POC MCP Test" | [ ] | [ ] |

**Resultat** : ___/7 etapes OK

---

## Temps estime

| Phase | Duree |
|-------|-------|
| Setup IDE | 1 min |
| Discovery | 30 sec |
| Google Calendar flow | 1 min |
| Outlook Calendar flow | 1 min |
| Create/Delete test | 1 min |
| **Total** | **< 5 min** |
```

---

## Etape 9 : Valider le playbook

### 9.1 Tester sur votre machine

```bash
# Ouvrir le projet dans VS Code
code /home/poste1/MCP/strowger-ai

# Suivre chaque etape du playbook ide-demo.md
# Cocher les cases OK/KO
```

### 9.2 Faire valider par un autre dev

Demander a un collegue de suivre le playbook en autonomie et noter :
- Temps total
- Etapes bloquantes
- Suggestions d'amelioration

---

## Definition of Done

- [ ] `poc-mcp/docs/ide-demo.md` existe
- [ ] Contient : Discovery prompt
- [ ] Contient : Google Calendar flow
- [ ] Contient : Outlook Calendar flow
- [ ] Contient : Create + Delete event
- [ ] Contient : Expected outputs + checklist
- [ ] Contient : Troubleshooting
- [ ] Playbook valide sur 1 machine dev
- [ ] Utilisable pour POC-MCP-07 et POC-MCP-08
