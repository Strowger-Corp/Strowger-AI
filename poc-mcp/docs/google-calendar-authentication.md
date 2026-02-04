# Guide d'Authentification Google Calendar MCP

## 📋 Objectif

Ce guide explique comment résoudre les problèmes d'authentification avec le serveur MCP Google Calendar et comment (ré)authentifier votre compte Google.

---

## 🚨 Problèmes Courants

### Problème 1 : Token Expiré

**Symptôme** :
```
[mcp-tools] DEBUG - Error response: {
  "success": false,
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Not authenticated with Google Calendar"
  }
}
```

**Cause** : Le fichier `token.json` contient un access token expiré (durée de vie : 1 heure).

**Solution** : Suivez la procédure de réauthentification ci-dessous.

---

### Problème 2 : Port 3000 Occupé

**Symptôme** :
```
Error: listen EADDRINUSE: address already in use :::3000
```

**Cause** : Une instance précédente du serveur MCP est encore en cours d'exécution.

**Solution** :

```bash
# 1. Trouver le processus qui occupe le port 3000
lsof -i :3000

# Exemple de sortie :
# COMMAND     PID   USER   FD   TYPE DEVICE SIZE/OFF NODE NAME
# MainThrea 10837 poste1   23u  IPv6  67597      0t0  TCP *:3000 (LISTEN)

# 2. Tuer le processus (remplacez 10837 par le PID affiché)
kill 10837

# 3. Vérifier que le port est libre
lsof -i :3000
# Si aucun résultat → le port est libre ✅
```

**Alternative rapide** :
```bash
# Tuer tous les processus Node.js sur le port 3000
pkill -f "google-calendar-mcp" || true
```

---

## 🔐 Procédure de Réauthentification Google

### Méthode 1 : Via l'URL d'Authentification (Recommandé)

#### Étape 1 : Supprimer le Token Expiré

```bash
cd /home/poste1/MCP/strowger-ai
rm token.json
```

#### Étape 2 : S'assurer que le Port est Libre

```bash
# Tuer tout processus existant
pkill -f "google-calendar-mcp" || true

# Vérifier que le port 3000 est libre
lsof -i :3000
```

#### Étape 3 : Lancer le Serveur MCP

```bash
npx -y google-calendar-mcp
```

**Sortie attendue** :
```
Google Calendar MCP Server listening on port 3000
Authentication required. Visit: http://localhost:3000/mcp/auth/url
```

#### Étape 4 : Accéder à l'URL d'Authentification

**Option A : Depuis le serveur local**

Si vous êtes sur la machine locale :
1. Ouvrez votre navigateur
2. Allez à : **http://localhost:3000/mcp/auth/url**

**Option B : Depuis une machine distante (SSH)**

Si vous êtes connecté via SSH :
```bash
# Sur votre machine locale, créez un tunnel SSH
ssh -L 3000:localhost:3000 poste1@<ip-du-serveur>

# Puis ouvrez dans votre navigateur local
http://localhost:3000/mcp/auth/url
```

#### Étape 5 : Suivre le Flow OAuth Google

1. **Page de redirection** : Le serveur vous redirigera vers Google OAuth
2. **Connexion Google** : Connectez-vous avec votre compte Google
3. **Autorisation** : Acceptez les permissions demandées :
   - `calendar.events` : Lire/écrire vos événements
   - `calendar` : Accéder à vos calendriers
4. **Redirection automatique** : Google vous redirige vers `http://localhost:3000/mcp/auth/callback`
5. **Confirmation** : Vous verrez un message de succès

#### Étape 6 : Vérifier le Token

```bash
# Le serveur a créé token.json automatiquement
ls -la /home/poste1/MCP/strowger-ai/token.json

# Vérifier le contenu (optionnel)
cat token.json | jq .
```

**Contenu attendu** :
```json
{
  "access_token": "ya29.A0...",
  "scope": "https://www.googleapis.com/auth/calendar.events https://www.googleapis.com/auth/calendar",
  "token_type": "Bearer",
  "expiry_date": 1770111501555
}
```

#### Étape 7 : Tester le Serveur

```bash
# Vérifier que le serveur répond
curl http://localhost:3000/health
# Sortie attendue : {"status":"ok"}

# Tester l'accès aux calendriers
curl http://localhost:3000/mcp/calendars
# Devrait retourner la liste de vos calendriers
```

#### Étape 8 : Arrêter le Serveur Manuel et Utiliser le LLM Runner

```bash
# Arrêtez le serveur manuel (Ctrl+C dans le terminal du serveur)

# Relancez votre commande LLM
cd /home/poste1/MCP/strowger-ai/poc-mcp/llm-runner
pnpm run llm:run "lister mes événements de la semaine"
```

---

### Méthode 2 : Via Script de Test (Alternative)

Si la méthode 1 ne fonctionne pas, utilisez les scripts de test du projet :

```bash
cd /home/poste1/MCP/strowger-ai/poc-mcp/mintmcp-client

# Installer les dépendances (si pas encore fait)
pnpm install

# Lancer le script de test qui gère l'authentification
tsx src/calendar-list.ts
```

Ce script :
- Lance le serveur MCP
- Attend qu'il soit prêt
- Affiche l'URL d'authentification si nécessaire
- Teste l'accès aux calendriers

---

## 🔧 Dépannage

### Le Serveur Ne Démarre Pas

**Vérifier les credentials Google** :
```bash
cat /home/poste1/MCP/strowger-ai/.env | grep GOOGLE
```

Vous devez avoir :
```
GOOGLE_CLIENT_ID=887250530550-m2l4avbs6kp3q41pt0g9a004mpt5olvc.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=<YOUR_GOOGLE_CLIENT_SECRET>
```

### L'URL d'Authentification Ne Fonctionne Pas

**Vérifier que le serveur écoute** :
```bash
netstat -tuln | grep 3000
# Ou
lsof -i :3000
```

**Vérifier les logs du serveur** :
- Le serveur affiche normalement l'URL dans la console
- Si aucun message → voir les erreurs stderr

### Le Callback Échoue

**Vérifier la configuration OAuth Google** :
1. Allez sur [Google Cloud Console](https://console.cloud.google.com/)
2. Sélectionnez votre projet
3. APIs & Services > Credentials
4. Vérifiez que `http://localhost:3000/mcp/auth/callback` est dans les **Authorized redirect URIs**

---

## 📝 Checklist de Réauthentification

- [ ] Token expiré supprimé (`rm token.json`)
- [ ] Port 3000 libre (`lsof -i :3000` → aucun résultat)
- [ ] Credentials Google configurés dans `.env`
- [ ] Serveur MCP lancé (`npx -y google-calendar-mcp`)
- [ ] URL d'authentification accessible (`http://localhost:3000/mcp/auth/url`)
- [ ] Flow OAuth complété (redirection vers Google → autorisation → callback)
- [ ] Token créé (`token.json` existe et contient un `access_token`)
- [ ] Serveur répond (`curl http://localhost:3000/health`)
- [ ] LLM Runner fonctionne (`pnpm run llm:run "test"`)

---

## 🔄 Renouvellement Automatique du Token

**Note** : Le serveur `google-calendar-mcp` devrait automatiquement rafraîchir l'access token avec le refresh token, mais ce comportement peut parfois échouer.

Si vous rencontrez souvent des erreurs d'authentification, ajoutez un cron job pour régénérer le token :

```bash
# Créer un script de renouvellement
cat > /home/poste1/MCP/strowger-ai/refresh-token.sh << 'EOF'
#!/bin/bash
cd /home/poste1/MCP/strowger-ai
# Le serveur renouvellera automatiquement le token au prochain démarrage
pkill -f "google-calendar-mcp" || true
EOF

chmod +x refresh-token.sh
```

---

## 📚 Ressources

- [Documentation Google Calendar MCP](https://github.com/nspady/google-calendar-mcp)
- [Google OAuth 2.0](https://developers.google.com/identity/protocols/oauth2)
- [Guide POC-MCP-11](./guide-poc-mcp-11-llm-runner.md)
- [Documentation de Sélection des Serveurs](./server-selection-documentation.md)

---

**Dernière mise à jour** : 2026-02-03
**Auteur** : Claude Code
**Version** : 1.0

## Windows note - OAuth `client_id` missing

If Google shows `Error 400: invalid_request` with `Missing required parameter: client_id`, the MCP process is running without exported Google env vars.

`google-calendar-mcp` does not automatically load your local `.env` file.

Use PowerShell before starting the server:

```powershell
$env:GOOGLE_CLIENT_ID="your_client_id"
$env:GOOGLE_CLIENT_SECRET="your_client_secret"

# optional checks
$env:GOOGLE_CLIENT_ID.Length
$env:GOOGLE_CLIENT_SECRET.Length

npx -y google-calendar-mcp
```
