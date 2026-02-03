# POC-09 — Evidence : Windsurf + MCP Outlook Calendar

## Date : 2026-02-01

## IDE : Windsurf (SWE-1.5)

## Serveur MCP : MintMCP Outlook Calendar

- URL : `https://outlook-calendar.mintmcp.com/mcp`
- Protocole : MCP standard (JSON-RPC sur SSE)

---

## Configuration

La config MCP dans Windsurf se trouve dans le fichier global :
```
C:\Users\<user>\.codeium\windsurf\mcp_config.json
```

Le fichier `.windsurf/mcp.json` du projet n'est **pas** lu automatiquement par Windsurf.
Il faut configurer via **Windsurf Settings → MCP** ou copier manuellement dans `mcp_config.json`.

Format :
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

## Tests realises

### 1. list_calendars

**Commande** : "List my Outlook calendars using the MCP tools"

**Resultat** : OK

- 3 calendriers detectes :
  - Calendar (defaut, hamzaamd@outlook.com)
  - United States holidays (lecture seule)
  - Birthdays (lecture seule)

### 2. create_event

**Commande** : "creer un evenement RANIA a 15h aujourd'hui. c'est une reunion pour verifier l'avancement du POC."

**Resultat** : OK

- Evenement "RANIA" cree avec succes
- Date : 2026-02-01, 15:00 - 15:30 (Europe/Berlin)
- Description : "Reunion pour verifier l'avancement du POC"
- Outil MCP utilise : `outlook-calendar / create_event`
- Evenement visible dans Outlook Web (confirme par screenshot)

---

## Outils MCP disponibles

| Outil | Teste | Statut |
|---|---|---|
| list_calendars | Oui | Fonctionnel |
| list_events | Non | - |
| create_event | Oui | Fonctionnel |
| update_event | Non | - |
| delete_event | Non | - |
| search_events | Non | - |

---

## Comparaison avec Cursor

| | Windsurf | Cursor |
|---|---|---|
| Detection serveur MCP | OK | OK |
| OAuth Microsoft | OK | Echoue ("Invalid redirect URL") |
| Tool calls | Fonctionnel | Non teste (bloque par OAuth) |

---

## Conclusion

Windsurf est **pleinement compatible** avec MintMCP Outlook Calendar.
L'OAuth Microsoft fonctionne correctement (contrairement a Cursor).
Les tool calls `list_calendars` et `create_event` sont valides avec preuve dans Outlook.

---

## Screenshots

- Windsurf : creation evenement RANIA via MCP tool call
- Outlook Web : evenement RANIA visible dans le calendrier
