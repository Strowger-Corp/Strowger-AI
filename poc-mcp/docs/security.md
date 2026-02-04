# POC-MCP — Regles de securite

> NEVER COMMIT TOKENS: `token.json`, `.env`, API keys, OAuth refresh/access tokens must stay local and untracked.

## 1. Ou sont stockes les tokens

### Google Calendar

| Fichier | Emplacement | Contenu |
|---------|-------------|---------|
| `.env` | Racine du projet | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_OAUTH_TOKEN` |
| `token.json` | Racine du projet | Access token + refresh token OAuth |

**Important** :
- `token.json` est genere automatiquement lors de l'OAuth
- Il contient l'access token (expire en 1h) et le refresh token (expire en 7j)
- Ce fichier est **gitignore** et ne doit JAMAIS etre committe

### Outlook Calendar (MintMCP)

| Stockage | Description |
|----------|-------------|
| MintMCP Cloud | Les tokens sont geres cote serveur MintMCP |
| Local | Aucun token local — tout passe par le service heberge |

**Important** :
- L'OAuth Outlook se fait via popup navigateur
- Les tokens sont stockes par MintMCP, pas localement
- Aucune configuration locale requise

## 2. Reset / Cleanup des tokens

### Google Calendar — Reset complet

```bash
# 1. Supprimer le token local
rm /home/poste1/MCP/strowger-ai/token.json

# 2. Supprimer la variable d'env (optionnel)
# Editer .env et supprimer GOOGLE_OAUTH_TOKEN

# 3. Refaire le flow OAuth
cd poc-mcp/mintmcp-client
source ../../.env
npx -y google-calendar-mcp
# Ouvrir http://localhost:3000/mcp/auth/url
# Suivre les etapes OAuth
```

### Google Calendar — Revoquer l'acces complet

Si vous voulez supprimer completement l'acces de l'app a votre compte Google :

1. Aller sur https://myaccount.google.com/permissions
2. Trouver "Google Calendar Integration"
3. Cliquer "Remove Access"
4. Supprimer `token.json` localement

### Outlook Calendar (MintMCP) — Deconnexion

1. Dans l'IDE, cliquer "Stop Server" sur outlook-calendar
2. Aller sur https://account.microsoft.com/privacy/app-access
3. Trouver MintMCP et revoquer l'acces
4. Relancer le serveur MCP pour refaire OAuth
```


## 3. Regles NEVER COMMIT

### Fichiers interdits de commit

| Fichier | Raison |
|---------|--------|
| `.env` | Contient CLIENT_ID, CLIENT_SECRET |
| `.env.*` | Variantes de .env |
| `token.json` | Access/refresh tokens OAuth |
| `*.token` | Tout fichier token |
| `credentials.json` | Credentials Google Cloud |
| `*_secret.json` | Fichiers secrets |

### Comment verifier avant un commit

```bash
# Lister les fichiers staged
git diff --cached --name-only

# Verifier qu'aucun fichier sensible n'est present
git diff --cached --name-only | grep -E "(\.env|token|secret|credential)" && echo "DANGER: Fichier sensible!" || echo "OK"
```

### Pre-commit hook (optionnel)

Creer `.git/hooks/pre-commit` :

```bash
#!/bin/bash
# Pre-commit hook pour bloquer les fichiers sensibles

FORBIDDEN_PATTERNS="\.env|token\.json|secret|credential|\.token"

if git diff --cached --name-only | grep -qE "$FORBIDDEN_PATTERNS"; then
    echo "ERROR: Tentative de commit de fichiers sensibles!"
    echo "Fichiers detectes:"
    git diff --cached --name-only | grep -E "$FORBIDDEN_PATTERNS"
    echo ""
    echo "Utilisez 'git reset HEAD <file>' pour unstage ces fichiers"
    exit 1
fi
```

Rendre executable :
```bash
chmod +x .git/hooks/pre-commit
```


## 4. Procedure en cas de fuite

### Si un token/secret a ete committe

**Etape 1 : Revoquer immediatement**

```bash
# Google Calendar
# 1. Aller sur https://console.cloud.google.com/apis/credentials
# 2. Supprimer le Client OAuth compromis
# 3. Creer un nouveau Client OAuth
# 4. Mettre a jour .env avec les nouvelles credentials

# Outlook (MintMCP)
# Aucune action locale — contacter MintMCP si necessaire
```

**Etape 2 : Supprimer du git history**

```bash
# Installer BFG Repo-Cleaner
# https://rtyley.github.io/bfg-repo-cleaner/

# Supprimer le fichier de tout l'historique
bfg --delete-files token.json
bfg --delete-files .env

# Ou avec git filter-branch (plus lent)
git filter-branch --force --index-filter \
  "git rm --cached --ignore-unmatch .env token.json" \
  --prune-empty --tag-name-filter cat -- --all

# Forcer le push (ATTENTION: action destructive)
git push origin --force --all
```

**Etape 3 : Notifier l'equipe**

1. Informer les autres devs de pull --force
2. Regenerer les credentials
3. Verifier les logs d'acces API pour activite suspecte

---

## 5. Checklist securite pour les MRs

Avant chaque merge request sur le POC-MCP :

- [ ] Aucun fichier `.env*` dans la MR
- [ ] Aucun fichier `token.json` dans la MR
- [ ] Aucune cle API en dur dans le code
- [ ] Les fichiers `mcp.json` contiennent uniquement des URLs (pas de secrets)
- [ ] Les logs ne contiennent pas de tokens
- [ ] Le `.gitignore` est a jour


## 6. Reference rapide

### Commandes utiles

```bash
# Verifier que .env n'est pas tracke
git ls-files | grep .env

# Verifier que token.json n'est pas tracke
git ls-files | grep token.json

# Lister tous les fichiers ignores
git status --ignored

# Voir les secrets dans .env (ne pas partager!)
cat .env | grep -E "(SECRET|TOKEN|KEY)"
```

### Structure des fichiers sensibles

```
strowger-ai/
├── .env                    # GITIGNORE - secrets
├── token.json              # GITIGNORE - OAuth tokens
├── .gitignore              # OK - liste des fichiers ignores
├── .vscode/mcp.json        # OK - pas de secrets (URLs only)
├── .cursor/mcp.json        # OK - pas de secrets
├── .windsurf/mcp.json      # OK - pas de secrets
└── poc-mcp/
    ├── artifacts/          # GITIGNORE - logs
    └── mintmcp-client/
        └── .env.example    # OK - template sans valeurs
```
```

---

## Etape 9 : Verifier le .gitignore final

Lire le `.gitignore` actuel et le completer si necessaire :

```bash
cat /home/poste1/MCP/strowger-ai/.gitignore
```

S'assurer qu'il contient tous les patterns listes a l'etape 2.

---

## Etape 10 : Validation finale

### 10.1 Verifier qu'aucun secret n'est dans le repo

```bash
cd /home/poste1/MCP/strowger-ai

# Rechercher des patterns suspects dans le code
grep -r "GOCSPX-" --include="*.ts" --include="*.js" --include="*.md" . || echo "OK"
grep -r "ya29\." --include="*.ts" --include="*.js" --include="*.md" . || echo "OK"
grep -r "refresh_token" --include="*.ts" --include="*.js" . || echo "OK"
```

### 10.2 Tester le pre-commit hook

```bash
# Essayer d'ajouter un fichier interdit
touch test_token.json
git add test_token.json
git commit -m "test"
# Devrait etre bloque par le hook

# Cleanup
rm test_token.json
```

---

## Definition of Done

- [ ] `.gitignore` couvre : `poc-mcp/artifacts/`, `.env*`, `token.json`
- [ ] `poc-mcp/docs/security.md` existe
- [ ] Contient : ou sont stockes les tokens
- [ ] Contient : comment reset/cleanup
- [ ] Contient : regles NEVER COMMIT
- [ ] Contient : procedure si fuite
- [ ] Checklist securite pour MRs documentee
- [ ] Review securite OK
- [ ] Aucune donnee sensible dans le repo
