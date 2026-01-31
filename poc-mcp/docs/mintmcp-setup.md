# MintMCP Setup — Google Calendar + Outlook Calendar

## Vue d'ensemble

| Provider | Serveur MCP | Transport | OAuth |
|---|---|---|---|
| Google Calendar | `google-calendar-mcp` (npm) | stdio (local) | Google OAuth 2.0 (local) |
| Outlook Calendar | MintMCP hosted | HTTP remote | Géré par MintMCP |

---

## Google Calendar

### Prérequis

1. Un compte Google avec accès à Google Calendar
2. Un projet Google Cloud avec l'API Calendar activée

### Étape 1 : Créer les credentials OAuth

1. Aller sur [Google Cloud Console](https://console.cloud.google.com/)
2. Créer un projet (ou en sélectionner un existant)
3. Activer l'API **Google Calendar API** : APIs & Services → Library → chercher "Google Calendar API" → Enable
4. Configurer l'écran de consentement OAuth :
   - APIs & Services → OAuth consent screen
   - Type : **External** (ou Internal si Google Workspace)
   - Remplir le nom de l'app, email de contact
   - Scopes : ajouter `calendar.readonly` et `calendar.events`
   - Ajouter votre email comme test user
5. Créer les credentials :
   - APIs & Services → Credentials → Create Credentials → **OAuth client ID**
   - Type : **Desktop app**
   - Copier le **Client ID** et **Client Secret**

### Étape 2 : Configurer les variables d'environnement

Copier `.env.example` vers `.env` et remplir :

```bash
cp .env.example .env
```

```env
GOOGLE_CLIENT_ID=xxxx.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=GOCSPX-xxxx
```

### Étape 3 : Premier lancement (OAuth flow)

Au premier lancement du serveur MCP, le browser s'ouvre automatiquement pour l'authentification Google. Accepter les permissions demandées.

Les tokens sont stockés localement :
- **Linux/macOS** : `~/.config/google-calendar-mcp/tokens.json`
- **Windows** : `%APPDATA%/google-calendar-mcp/tokens.json`

### Reset des tokens

Si besoin de réauthentifier (changement de compte, expiration, etc.) :

```bash
# Linux/macOS
rm -rf ~/.config/google-calendar-mcp/

# Windows
rmdir /s "%APPDATA%\google-calendar-mcp"
```

Relancer le serveur MCP pour déclencher un nouveau flow OAuth.

---

## Outlook Calendar (MintMCP hosted)

### Comment ça marche

MintMCP fournit un endpoint HTTP hébergé qui gère l'OAuth Microsoft centralement. Pas besoin de configurer Azure AD ni de gérer des tokens localement.

**Endpoint** : `https://outlook-calendar.mintmcp.com/mcp`

### Prérequis

Aucune configuration locale requise. L'authentification se fait via le gateway MintMCP lors de la première connexion.

### Self-hosted (optionnel)

Si vous préférez ne pas passer par MintMCP, vous pouvez configurer votre propre serveur Outlook via Microsoft Graph API. Dans ce cas, créer une app registration dans Azure AD :

1. [Azure Portal](https://portal.azure.com/) → App registrations → New registration
2. Redirect URI : `http://localhost`
3. API permissions : `Calendars.Read`, `Calendars.ReadWrite`
4. Créer un client secret

Variables d'env (self-hosted uniquement) :
```env
MICROSOFT_CLIENT_ID=xxxx
MICROSOFT_CLIENT_SECRET=xxxx
MICROSOFT_TENANT_ID=xxxx
```

---

## Configuration IDE

Les fichiers de config IDE sont fournis dans le repo (sans secrets) :

- **VS Code** : `.vscode/mcp.json` — les secrets sont demandés via un prompt au lancement
- **Cursor** : `.cursor/mcp.json` — les secrets viennent des variables d'environnement (fichier `.env`)

---

## Vérification

Après configuration, tester avec les scripts dans `poc-mcp/mintmcp-client/` :

```bash
cd poc-mcp/mintmcp-client
pnpm install
pnpm run tools:list       # Liste les tools disponibles
pnpm run calendar:list    # Liste les calendriers
pnpm run events:list      # Liste les events (7 prochains jours)
```

### Résultat attendu

- `tools:list` → 12 tools Google Calendar (list-calendars, list-events, create-event, etc.)
- `calendar:list` → au moins 1 calendrier
- `events:list` → liste d'events (ou vide si aucun event)

### Erreurs courantes

| Erreur | Cause | Solution |
|---|---|---|
| `OAuth flow required` | Première utilisation | Lancer le serveur, le browser s'ouvre |
| `Invalid client` | Mauvais Client ID/Secret | Vérifier `.env` |
| `Redirect URI mismatch` | URI mal configurée | Ajouter `http://localhost` dans Google Cloud Console |
| `Token expired` | Token non rafraîchi | Reset tokens (voir section ci-dessus) |
