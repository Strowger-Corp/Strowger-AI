# MintMCP Setup — Google Calendar + Outlook Calendar

## Vue d'ensemble

| Provider | Serveur MCP | Transport | OAuth |
|---|---|---|---|
| Google Calendar | `google-calendar-mcp` (npm) | HTTP (localhost:3000) | Google OAuth 2.0 (local) |
| Outlook Calendar | MintMCP hosted | HTTP remote | Geree par MintMCP |

---

## Pour l'equipe (quickstart)

> Le projet Google Cloud Console est deja configure. Vous n'avez **pas** besoin de creer un projet Google Cloud.
> Demandez a l'admin de vous ajouter comme **test user** (voir section Admin ci-dessous).

### Prerequis

- [Volta](https://volta.sh/) installe (`volta install pnpm@10.6.2`)
- Node 24.13.0 (gere automatiquement par Volta)

### Etape 1 : Installer les dependances

```bash
cd poc-mcp/mintmcp-client
pnpm install
```

### Etape 2 : Configurer les credentials

```bash
cp .env.example .env
```

Remplir `.env` avec les valeurs fournies par l'admin du projet :

```env
GOOGLE_CLIENT_ID=xxxx.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=GOCSPX-xxxx
```

> Les valeurs `GOOGLE_CLIENT_ID` et `GOOGLE_CLIENT_SECRET` sont **les memes pour toute l'equipe**. Demandez-les a l'admin du projet (ne pas les partager en public).

### Etape 3 : OAuth (une seule fois)

Le serveur `google-calendar-mcp` a besoin d'un token OAuth pour acceder a **votre** calendrier Google personnel. Cette etape se fait une seule fois par poste.

**Windows (PowerShell) :**
```powershell
$env:GOOGLE_CLIENT_ID="<valeur du .env>"
$env:GOOGLE_CLIENT_SECRET="<valeur du .env>"
npx -y google-calendar-mcp
```

**Linux/macOS :**
```bash
source .env  # ou export GOOGLE_CLIENT_ID=... et GOOGLE_CLIENT_SECRET=...
npx -y google-calendar-mcp
```

Le serveur demarre sur `http://localhost:3000`. Ensuite :

1. Ouvrir `http://localhost:3000/mcp/auth/url` dans le navigateur
2. Copier l'URL Google retournee dans le champ `"data"` et l'ouvrir dans le navigateur
3. Se connecter avec **votre compte Google personnel**
4. Si vous voyez "This app isn't verified", cliquer **Continue** (vous etes test user)
5. Cocher **toutes les permissions** Calendar puis cliquer **Continuer**
6. Le navigateur redirige vers `localhost:3000/auth/callback?code=...`
7. Vous devez voir `{"success":true,"data":true}` => les tokens sont sauvegardes
8. Revenir au terminal et faire `Ctrl+C` pour arreter le serveur

> Les tokens sont sauvegardes dans `token.json` (dans le repertoire de travail). Ce fichier est gitignored.

### Etape 4 : Tester

```bash
pnpm run tools:list       # Liste les endpoints disponibles (9 attendus)
pnpm run calendar:list    # Liste vos calendriers Google
pnpm run events:list      # Liste vos prochains evenements
```

### Resultat attendu

- `tools:list` => 9 endpoints (auth/url, calendars, events, events/upcoming, etc.)
- `calendar:list` => au moins 1 calendrier (votre calendrier principal)
- `events:list` => liste d'events (ou vide si aucun event a venir)

---

## Pour l'admin (setup initial du projet Google Cloud)

> Cette section ne concerne que la personne qui configure le projet Google Cloud Console pour la premiere fois. L'equipe n'a **pas** besoin de faire ces etapes.

### Creer les credentials OAuth

1. Aller sur [Google Cloud Console](https://console.cloud.google.com/)
2. Creer un projet (ou en selectionner un existant)
3. Activer l'API **Google Calendar API** : APIs & Services > Library > chercher "Google Calendar API" > Enable
4. Configurer l'ecran de consentement OAuth :
   - APIs & Services > OAuth consent screen
   - Type : **External** (ou Internal si Google Workspace)
   - Remplir le nom de l'app, email de contact
   - Scopes : ajouter `calendar.readonly` et `calendar.events`
5. Creer les credentials :
   - APIs & Services > Credentials > Create Credentials > **OAuth client ID**
   - Type : **Desktop app**
   - Copier le **Client ID** et **Client Secret**
6. Partager le Client ID et Client Secret avec l'equipe (de maniere securisee, pas dans le repo)

### Ajouter un test user

Tant que l'app est en mode **Testing** (pas publiee), chaque membre de l'equipe doit etre ajoute comme test user :

1. Google Cloud Console > APIs & Services > OAuth consent screen
2. Section **Test users** > Add users
3. Ajouter l'adresse email Google de chaque membre
4. Le membre peut maintenant faire le flow OAuth (etape 3 ci-dessus)

> Si vous passez l'app en mode **Production**, tous les comptes Google peuvent s'authentifier sans etre test user. Pour un POC, le mode Testing suffit.

---

## Outlook Calendar (MintMCP hosted)

### Comment ca marche

MintMCP fournit un endpoint HTTP heberge qui gere l'OAuth Microsoft centralement. Pas besoin de configurer Azure AD ni de gerer des tokens localement.

**Endpoint** : `https://outlook-calendar.mintmcp.com/mcp`

### Prerequis

Aucune configuration locale requise. L'authentification se fait via le gateway MintMCP lors de la premiere connexion.

### Self-hosted (optionnel)

Si vous preferez ne pas passer par MintMCP, vous pouvez configurer votre propre serveur Outlook via Microsoft Graph API. Dans ce cas, creer une app registration dans Azure AD :

1. [Azure Portal](https://portal.azure.com/) > App registrations > New registration
2. Redirect URI : `http://localhost`
3. API permissions : `Calendars.Read`, `Calendars.ReadWrite`
4. Creer un client secret

Variables d'env (self-hosted uniquement) :
```env
MICROSOFT_CLIENT_ID=xxxx
MICROSOFT_CLIENT_SECRET=xxxx
MICROSOFT_TENANT_ID=xxxx
```

---

## Configuration IDE

Les fichiers de config IDE sont fournis dans le repo (sans secrets) :

- **VS Code** : `.vscode/mcp.json` — les secrets sont demandes via un prompt au lancement
- **Cursor** : `.cursor/mcp.json` — les secrets viennent des variables d'environnement (fichier `.env`)

---

## Reset des tokens

Si besoin de reauthentifier (changement de compte, expiration, etc.) :

```bash
# Supprimer le token local
rm token.json   # (dans poc-mcp/mintmcp-client/)
```

Puis refaire l'etape 3 (OAuth).

---

## Erreurs courantes

| Erreur | Cause | Solution |
|---|---|---|
| `EADDRINUSE: address already in use :::3000` | Un serveur tourne deja sur le port 3000 | `netstat -ano \| findstr :3000` puis `taskkill /PID <pid> /F` |
| `No authentication found` | OAuth pas encore fait | Suivre l'etape 3 |
| `Invalid client` | Mauvais Client ID/Secret | Verifier `.env` |
| `This app isn't verified` | Mode Testing | Cliquer "Continue" (vous devez etre test user) |
| `Access blocked: app not verified` | Pas ajoute comme test user | Demander a l'admin de vous ajouter |
| `Token expired` | Token non rafraichi | Supprimer `token.json` et refaire OAuth |
| `Redirect URI mismatch` | URI mal configuree | Verifier que le type de credential est "Desktop app" |
