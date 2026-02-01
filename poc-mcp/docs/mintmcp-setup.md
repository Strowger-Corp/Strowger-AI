# POC-05 — MCP Remote Setup (Google Calendar + Outlook Calendar)

## Objectif

Valider l'integration de serveurs MCP externes (calendriers) dans notre stack, en testant deux providers : Google Calendar et Outlook Calendar.

---

## Resultats du POC

### Matrice de compatibilite

| | Google Calendar | Outlook Calendar |
|---|---|---|
| **Package** | `google-calendar-mcp` (npm) | MintMCP hosted |
| **Transport** | HTTP REST (localhost:3000) | HTTP SSE (remote) |
| **Protocole MCP standard** | **Non** — API REST classique | **Oui** — JSON-RPC sur SSE |
| **Scripts TypeScript** | 9 endpoints, calendriers, evenements | Non teste via script |
| **VS Code (Copilot)** | Incompatible (pas un vrai serveur MCP) | 6 tools detectes |
| **Cursor** | Incompatible | Compatible (meme config) |
| **Windsurf** | Incompatible | Compatible (meme config) |
| **Claude Code** | Incompatible | Incompatible (pas de support HTTP MCP) |

### Conclusions

1. **`google-calendar-mcp`** expose une API REST classique (Express sur port 3000), **pas** le protocole MCP standard (JSON-RPC sur stdio ou SSE). Il fonctionne via nos scripts TypeScript mais ne peut pas etre utilise comme outil MCP dans un IDE.

2. **MintMCP Outlook** est un **vrai serveur MCP** conforme au protocole. Il est detecte automatiquement par VS Code, Cursor et Windsurf. L'OAuth Microsoft est geree cote MintMCP — aucune configuration Azure AD locale requise.

3. **Pour le MVP** : si on veut Google Calendar comme outil MCP dans l'IDE, il faudra soit trouver un package MCP-compatible, soit ecrire un wrapper MCP autour de l'API Google Calendar.

### Architecture testee

```
Scripts TypeScript (HTTP fetch)
       |
       v
google-calendar-mcp (Express, port 3000)   <-- API REST, pas MCP
       |
       v
Google Calendar API (OAuth 2.0)


IDE (VS Code / Cursor / Windsurf)
       |
       v  (SSE + JSON-RPC)
MintMCP Gateway (https://outlook-calendar.mintmcp.com/mcp)   <-- vrai MCP
       |
       v
Microsoft Graph API (OAuth geree par MintMCP)
```

---

## Google Calendar — Setup et utilisation

### Pour l'equipe (quickstart)

> Le projet Google Cloud Console est deja configure. Vous n'avez **pas** besoin de creer un projet Google Cloud.
> Demandez a l'admin de vous ajouter comme **test user** (voir section Admin ci-dessous).

#### Prerequis

- [Volta](https://volta.sh/) installe (`volta install pnpm@10.6.2`)
- Node 24.13.0 (gere automatiquement par Volta)

#### Etape 1 : Installer les dependances

```bash
cd poc-mcp/mintmcp-client
pnpm install
```

#### Etape 2 : Configurer les credentials

```bash
cp .env.example .env
```

Remplir `.env` avec les valeurs fournies par l'admin du projet :

```env
GOOGLE_CLIENT_ID=xxxx.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=GOCSPX-xxxx
```

> Les valeurs `GOOGLE_CLIENT_ID` et `GOOGLE_CLIENT_SECRET` sont **les memes pour toute l'equipe**. Demandez-les a l'admin du projet (ne pas les partager en public).

#### Etape 3 : OAuth (une seule fois)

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
7. Vous devez voir `{"success":true,"data":true}` — les tokens sont sauvegardes
8. Revenir au terminal et faire `Ctrl+C` pour arreter le serveur

> Les tokens sont sauvegardes dans `token.json` (dans le repertoire de travail). Ce fichier est gitignored.

#### Etape 4 : Tester

**Option A — Demo runner (recommande)** :

```bash
pnpm run mintmcp:demo
```

Cette commande execute les 3 appels d'un coup et genere un log dans `poc-mcp/artifacts/mintmcp-demo.log`.

Resultat attendu : `Demo complete — 3/3 steps passed`

**Option B — Scripts individuels** :

```bash
pnpm run tools:list       # Liste les endpoints disponibles (9 attendus)
pnpm run calendar:list    # Liste vos calendriers Google
pnpm run events:list      # Liste vos prochains evenements
```

#### Resultat attendu

- `tools:list` — 9 endpoints (auth/url, calendars, events, events/upcoming, etc.)
- `calendar:list` — au moins 1 calendrier (votre calendrier principal)
- `events:list` — liste d'evenements (ou vide si aucun evenement a venir)

> **Limitation** : ces scripts communiquent avec `google-calendar-mcp` via HTTP REST. Ce n'est **pas** le protocole MCP standard. Ce serveur ne peut pas etre utilise comme outil MCP dans un IDE.

---

### Pour l'admin (setup initial du projet Google Cloud)

> Cette section ne concerne que la personne qui configure le projet Google Cloud Console pour la premiere fois.

#### Creer les credentials OAuth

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

#### Ajouter un test user

Tant que l'app est en mode **Testing** (pas publiee), chaque membre de l'equipe doit etre ajoute comme test user :

1. Google Cloud Console > APIs & Services > OAuth consent screen
2. Section **Test users** > Add users
3. Ajouter l'adresse email Google de chaque membre

> Si vous passez l'app en mode **Production**, tous les comptes Google peuvent s'authentifier sans etre test user. Pour un POC, le mode Testing suffit.

---

## Outlook Calendar — MintMCP hosted

### Comment ca marche

MintMCP fournit un serveur MCP distant conforme au protocole standard (JSON-RPC sur SSE). L'OAuth Microsoft est geree centralement par MintMCP — aucune configuration Azure AD ni token local requis.

**Endpoint** : `https://outlook-calendar.mintmcp.com/mcp`

**Tools disponibles** (6 detectes) :

| Tool | Description |
|---|---|
| `list_calendars` | Liste les calendriers Outlook |
| `list_events` | Liste les evenements d'un calendrier |
| `create_event` | Cree un nouvel evenement |
| `update_event` | Modifie un evenement existant |
| `delete_event` | Supprime un evenement |
| `search_events` | Recherche dans les evenements |

### Utilisation dans l'IDE

L'authentification Microsoft se fait automatiquement lors de la premiere connexion dans l'IDE (popup navigateur).

### Self-hosted (optionnel)

Si vous preferez ne pas passer par MintMCP, vous pouvez configurer votre propre serveur Outlook via Microsoft Graph API :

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

Les fichiers de config sont fournis dans le repo. Seul **Outlook Calendar** est configure (Google Calendar n'est pas compatible MCP).

### VS Code

Fichier : `.vscode/mcp.json`

```json
{
  "servers": {
    "outlook-calendar": {
      "type": "http",
      "url": "https://outlook-calendar.mintmcp.com/mcp"
    }
  }
}
```

Prerequis : extension **GitHub Copilot** avec un abonnement actif (Copilot Pro ou Business).

### Cursor

Fichier : `.cursor/mcp.json`

```json
{
  "mcpServers": {
    "outlook-calendar": {
      "url": "https://outlook-calendar.mintmcp.com/mcp"
    }
  }
}
```

### Windsurf

Fichier : `.windsurf/mcp.json`

```json
{
  "mcpServers": {
    "outlook-calendar": {
      "url": "https://outlook-calendar.mintmcp.com/mcp"
    }
  }
}
```

### Claude Code

Claude Code ne supporte actuellement que le transport **stdio** pour les serveurs MCP. Les serveurs HTTP distants comme MintMCP ne sont pas compatibles.

---

## Reset des tokens

### Google Calendar

```bash
# Supprimer le token local
rm token.json   # (dans poc-mcp/mintmcp-client/)
```

Puis refaire l'etape OAuth (etape 3 ci-dessus).

### Outlook Calendar

Aucun token local. Pour reauthentifier, se deconnecter de MintMCP via le navigateur, puis relancer le serveur MCP dans l'IDE.

---

## Erreurs courantes

| Erreur | Cause | Solution |
|---|---|---|
| `EADDRINUSE: address already in use :::3000` | Un serveur tourne deja sur le port 3000 | `netstat -ano \| findstr :3000` puis `taskkill /PID <pid> /F` |
| `No authentication found` | OAuth pas encore fait | Suivre l'etape 3 (Google Calendar) |
| `Invalid client` | Mauvais Client ID/Secret | Verifier `.env` |
| `This app isn't verified` | Mode Testing Google | Cliquer "Continue" (vous devez etre test user) |
| `Access blocked: app not verified` | Pas ajoute comme test user | Demander a l'admin de vous ajouter |
| `Token expired` | Token Google non rafraichi | Supprimer `token.json` et refaire OAuth |
| `Redirect URI mismatch` | URI mal configuree | Verifier que le type de credential est "Desktop app" |
| `Copilot quota reached` | Quota GitHub Copilot epuise | Attendre la reinitialisation ou upgrader l'abonnement |
| `Failed to parse message` (VS Code) | Le serveur n'implemente pas MCP | Normal pour `google-calendar-mcp` — utiliser les scripts TypeScript |
