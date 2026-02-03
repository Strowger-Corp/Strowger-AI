# POC-MCP-10 — Securite & hygiene

## Objectif

Eviter toute fuite de secrets (OAuth tokens, API keys) et documenter les regles d'hygiene pour le POC et le MVP.

---

## 1. Ou sont stockes les tokens (local machine)

| Fichier | Contenu | Emplacement |
|---|---|---|
| `.env` | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Racine du projet |
| `token.json` | OAuth refresh token Google | Racine ou `tokens/` |
| `credentials.json` | Google Cloud service account | Jamais dans le repo |
| `mcp_config.json` | Config MCP Windsurf (peut contenir URLs) | `~/.codeium/windsurf/` |

**Tous ces fichiers sont gitignored.** Aucun ne doit apparaitre dans un commit.

---

## 2. Comment reset/cleanup les tokens

### Google Calendar

```bash
# Supprimer le token OAuth local
rm -f token.json
rm -f tokens/*.json

# Relancer l'OAuth
cd poc-mcp/mintmcp-client
pnpm run tools:list
# → Le serveur ouvrira une URL d'authentification Google
```

**Note** : en mode test Google Cloud, les tokens expirent apres **7 jours**. Il faudra refaire l'OAuth regulierement.

### Outlook Calendar (MintMCP)

```bash
# Pas de token local — l'OAuth est geree par MintMCP
# Pour se deconnecter : revoquer l'acces dans les parametres Microsoft
# https://account.microsoft.com/privacy/app-access
```

### Reset complet

```bash
# Supprimer tous les fichiers sensibles locaux
rm -f .env
rm -f token.json
rm -rf tokens/
rm -rf poc-mcp/artifacts/

# Reconfigurer
cp .env.example .env
# Remplir les credentials dans .env
```

---

## 3. Regles "NEVER COMMIT"

Les fichiers suivants ne doivent **jamais** etre commites :

| Pattern | Raison |
|---|---|
| `.env` | Contient les client ID/secret Google |
| `.env.*` (sauf `.env.example`) | Variantes d'environnement |
| `token.json` | OAuth refresh token |
| `tokens/` | Dossier de tokens |
| `*.key`, `*.pem` | Cles privees |
| `credentials.json` | Service account Google |
| `client_secret*.json` | Fichier OAuth telecharge depuis Google Cloud |
| `secrets/` | Tout dossier de secrets |
| `poc-mcp/artifacts/` | Logs de demo (peuvent contenir des donnees personnelles) |

### Verification avant commit

```bash
# Verifier qu'aucun secret n'est staged
git diff --cached --name-only | grep -iE '\.env|token|secret|credential|key\.json|\.pem|\.key'

# Si un fichier sensible apparait, le retirer du staging
git reset HEAD <fichier>
```

---

## 4. Procedure si fuite detectee

Si un secret est accidentellement commite :

1. **Ne pas paniquer** — mais agir immediatement
2. **Revoquer le secret** :
   - Google : [Google Cloud Console](https://console.cloud.google.com) → APIs & Services → Credentials → Supprimer/regenerer
   - Microsoft : [Privacy Dashboard](https://account.microsoft.com/privacy/app-access) → Revoquer l'acces
3. **Supprimer du git history** :
   ```bash
   git filter-branch --force --index-filter \
     "git rm --cached --ignore-unmatch <fichier>" \
     --prune-empty --tag-name-filter cat -- --all
   git push --force
   ```
4. **Regenerer de nouveaux credentials** et mettre a jour `.env`
5. **Notifier l'equipe** du changement de credentials

---

## 5. Checklist securite pour les MRs

Avant chaque merge request, verifier :

- [ ] **Aucun `.env`** dans les fichiers changes
- [ ] **Aucun token/secret** dans le code source ou les docs
- [ ] **`.gitignore`** couvre les nouveaux patterns si ajout de services
- [ ] **`.env.example`** mis a jour si nouvelles variables requises (sans valeurs reelles)
- [ ] **Logs/artifacts** ne contiennent pas de donnees personnelles (emails, noms, IDs)
- [ ] **URLs d'API** ne contiennent pas de tokens dans les query params
- [ ] **Screenshots** dans les docs ne montrent pas de secrets

---

## 6. .gitignore actuel

```gitignore
# Env / secrets — NEVER COMMIT
.env
.env.*
!.env.example
tokens/
token.json
*.key
*.pem
credentials.json
client_secret*.json
secrets/

# POC artifacts
poc-mcp/artifacts/

# Node
node_modules/
*.log
.pnpm-store/

# Build output
dist/

# IDE / tools
.cursor/*cache*
.vscode/*.log
.claude/
.DS_Store
nul
```

---

## 7. Audit du repo actuel

| Verification | Statut |
|---|---|
| `.env` gitignored | OK |
| `token.json` gitignored | OK |
| `credentials.json` gitignored | OK |
| `poc-mcp/artifacts/` gitignored | OK |
| Aucun secret dans les fichiers trackes | OK |
| `.env.example` present (sans valeurs reelles) | OK |
| Configs IDE (`.vscode/mcp.json`, etc.) sans secrets | OK |
