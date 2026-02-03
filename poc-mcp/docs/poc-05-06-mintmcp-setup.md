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
| **Cursor** | Incompatible | Detecte mais OAuth echoue ("Invalid redirect URL") |
| **Windsurf** | Incompatible | Fonctionnel (list_calendars + create_event valides) |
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

......................................................................

IDE (VS Code / Cursor / Windsurf)
       |
       v  (SSE + JSON-RPC)
MintMCP Gateway (https://outlook-calendar.mintmcp.com/mcp)   <-- vrai MCP
       |
       v
Microsoft Graph API (OAuth geree par MintMCP)
```

---

## Pour l'equipe — 2 cas de test

> **Chaque membre accede a son propre calendrier.** Les credentials Google sont partages (meme projet Cloud), mais les tokens OAuth sont personnels. Pour Outlook, aucune config — tout se fait via le popup Microsoft dans l'IDE.

### Scenario type

**veut tester Google Calendar (terminal)** :
1. Clone le repo
2. Demande a l'admin de l'ajouter comme test user + recoit les credentials
3. Installe Volta + pnpm (2 commandes)
4. `pnpm install` → `.env` → OAuth via navigateur (une seule fois)
5. `pnpm run mintmcp:demo` → **3/3 passed** → elle voit ses calendriers et ses evenements

** veut tester Outlook Calendar (IDE)** :
1. Ouvre le projet dans VS Code
2. Le serveur MCP `outlook-calendar` est detecte automatiquement
3. Click "Start Server" → popup Microsoft → se connecte avec son compte
4. Dans Copilot Chat : "liste mes evenements Outlook" → resultat affiche

---

### Cas 1 : Google Calendar via terminal (sans IDE)

> Fonctionne sur n'importe quel poste avec Node.js. Pas besoin de VS Code, Cursor ou autre IDE.
> Le projet Google Cloud Console est deja configure. Demandez a l'admin de vous ajouter comme **test user**.

#### Prerequis

1. Installer [Volta](https://volta.sh/) (gestionnaire de versions Node/pnpm) :

   **Windows (PowerShell admin)** :
   ```powershell
   winget install Volta.Volta
   ```

   **Linux/macOS** :
   ```bash
   curl https://get.volta.sh | bash
   ```

2. Installer pnpm via Volta :
   ```bash
   volta install pnpm@10.6.2
   ```

   > **Node 24.13.0** sera installe automatiquement par Volta quand vous entrerez dans le projet (version epinglee dans `package.json`). Vous n'avez rien a faire.

3. Un compte Google (l'admin doit vous ajouter comme test user)

#### Etape 1 : Cloner et installer

```bash
git clone git@gitlab.com:Hamzaamd/strowger-ai.git
cd strowger-ai/poc-mcp/mintmcp-client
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

#### Etape 3 : Authentification OAuth (une seule fois)

Le serveur a besoin d'un token OAuth pour acceder a **votre** calendrier Google personnel. Cette etape se fait **une seule fois** par poste.

**Windows (PowerShell) :**
```powershell
$env:GOOGLE_CLIENT_ID="<valeur du .env>"
$env:GOOGLE_CLIENT_SECRET="<valeur du .env>"
npx -y google-calendar-mcp
```

**Linux/macOS :**
```bash
source .env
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

```bash
pnpm run mintmcp:demo
```

Resultat attendu :

```
============================================
  MintMCP Demo Runner
============================================
--- Step 1/3: tools/list ---
Status: OK
Endpoints: 9
--- Step 2/3: list_calendars ---
Status: OK
Calendars: 3
--- Step 3/3: get_calendar_events (next 24h) ---
Status: OK
Events: 20
============================================
  Demo complete — 3/3 steps passed
  Log: poc-mcp/artifacts/mintmcp-demo.log
============================================
```

Le fichier `poc-mcp/artifacts/mintmcp-demo.log` contient le log complet.

Scripts individuels disponibles :

```bash
pnpm run tools:list       # 9 endpoints
pnpm run calendar:list    # vos calendriers Google
pnpm run events:list      # vos prochains evenements
```

> **Limitation** : Google Calendar fonctionne uniquement via ces scripts (API REST). Ce n'est **pas** un vrai serveur MCP — il ne peut pas etre utilise comme outil dans un IDE.

---

### Cas 2 : Outlook Calendar via IDE (VS Code, Cursor ou Windsurf)

> Necessite un IDE compatible MCP. Aucune configuration locale, aucun token a gerer.

#### Prerequis

- **VS Code** avec l'extension GitHub Copilot (abonnement Copilot Pro ou Business)
- **ou Cursor** (version desktop, pas cursor.com)
- **ou Windsurf** (version desktop)

#### Etape 1 : Ouvrir le projet

Ouvrir le dossier `strowger-ai` dans votre IDE.

#### Etape 2 : Verifier le serveur MCP

Le fichier de config MCP est deja dans le repo et sera detecte automatiquement :

- VS Code : `.vscode/mcp.json`
- Cursor : `.cursor/mcp.json`
- Windsurf : `.windsurf/mcp.json`

**VS Code** : `Ctrl+Shift+P` → `MCP: List Servers` → `outlook-calendar` doit apparaitre

**Cursor** : Settings (`Ctrl+,`) → `Tools & MCP` → `outlook-calendar` doit apparaitre

**Windsurf** : Settings → MCP → `outlook-calendar` doit apparaitre

#### Etape 3 : Authentification Microsoft (une seule fois)

1. Cliquer **Start Server** (VS Code) ou **Connect** (Cursor)
2. Une fenetre navigateur s'ouvre avec la page d'autorisation Microsoft
3. Se connecter avec **votre compte Microsoft/Outlook**
4. Accepter les permissions (lecture/ecriture calendriers)
5. Le serveur passe en statut **Running** (pastille verte)

> **Erreur connue (Cursor)** : MintMCP peut retourner "Invalid redirect URL" au callback. Si c'est le cas, reessayer ou utiliser VS Code a la place.

#### Etape 4 : Tester un tool call

Dans le chat IA de votre IDE :

```
Liste mes evenements Outlook
```

ou :

```
Cree un evenement "Test POC MCP" demain a 10h dans mon Outlook
```

L'agent doit appeler un des 6 tools MCP et afficher le resultat.

**Tools Outlook disponibles** (6) :

| Tool | Description |
|---|---|
| `list_calendars` | Liste les calendriers Outlook |
| `list_events` | Liste les evenements |
| `create_event` | Cree un evenement |
| `update_event` | Modifie un evenement |
| `delete_event` | Supprime un evenement |
| `search_events` | Recherche dans les evenements |

---

## Pour l'admin (setup initial du projet Google Cloud)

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

**Important** : Windsurf ne lit pas `.windsurf/mcp.json` du projet. La config MCP est globale :

```
C:\Users\<user>\.codeium\windsurf\mcp_config.json
```

Contenu :
```json
{
  "mcpServers": {
    "outlook-calendar": {
      "url": "https://outlook-calendar.mintmcp.com/mcp"
    }
  }
}
```

On peut aussi configurer via **Windsurf Settings → MCP Servers**.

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
| `Invalid redirect URL` (MintMCP) | Redirect URI non configure dans Azure AD de MintMCP | **Probleme connu** : utiliser la solution self-hosted (voir ci-dessous) ou contacter MintMCP |
| `Copilot quota reached` | Quota GitHub Copilot epuise | Attendre la reinitialisation ou upgrader l'abonnement |
| `Failed to parse message` (VS Code) | Le serveur n'implemente pas MCP | Normal pour `google-calendar-mcp` — utiliser les scripts TypeScript |
