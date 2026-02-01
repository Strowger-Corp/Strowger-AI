# IDE Demo Playbook — VS Code Copilot + MCP

## Prerequis

- VS Code avec l'extension **GitHub Copilot** installee
- Abonnement **Copilot Pro** ou **Copilot Business** actif (avec quota disponible)
- Le projet `strowger-ai` ouvert dans VS Code

---

## Etape 1 : Verifier les serveurs MCP

1. Ouvrir la palette de commandes : `Ctrl+Shift+P`
2. Taper `MCP: List Servers`
3. Vous devez voir **outlook-calendar** dans la liste
4. Cliquer dessus → verifier que 6 tools sont listes

Si le serveur n'apparait pas :
- Verifier que `.vscode/mcp.json` est present a la racine du projet
- Recharger la fenetre VS Code : `Ctrl+Shift+P` → `Developer: Reload Window`

---

## Etape 2 : Demarrer le serveur MCP

1. Dans la liste des serveurs MCP, cliquer sur **outlook-calendar**
2. Cliquer **Start Server**
3. Le statut doit passer a **Running**
4. Si c'est la premiere connexion, une fenetre navigateur s'ouvre pour l'authentification Microsoft

---

## Etape 3 : Tester un tool call dans Copilot Chat

1. Ouvrir **Copilot Chat** : `Ctrl+Shift+I` (ou cliquer l'icone Copilot)
2. Passer en **Agent mode** (si disponible)
3. Taper une de ces commandes :

```
Liste mes calendriers Outlook
```

```
Quels sont mes prochains evenements Outlook ?
```

```
Cree un evenement "Test MCP" demain a 10h dans mon calendrier Outlook
```

4. Copilot doit appeler un des 6 tools MCP et afficher le resultat

---

## Etape 4 : Capturer les preuves (screenshots)

Pour le dossier evidence (`poc-mcp/docs/poc-07-evidence-vscode.md`), capturer :

1. **Screenshot 1** : Liste des serveurs MCP dans VS Code → outlook-calendar visible
2. **Screenshot 2** : Tools detectes (6 tools listes)
3. **Screenshot 3** : Resultat d'un tool call dans Copilot Chat

Sauvegarder les screenshots dans `poc-mcp/docs/evidence/` ou les attacher a la MR.

---

## Troubleshooting

| Probleme | Solution |
|---|---|
| Serveur MCP pas visible | Verifier `.vscode/mcp.json` + recharger VS Code |
| "Quota reached" dans Copilot | Attendre la reinitialisation du quota ou upgrader l'abonnement |
| Auth Microsoft echoue | Verifier votre compte Microsoft et les permissions |
| "Failed to parse message" | Si c'est pour google-calendar : normal, ce n'est pas un serveur MCP |
| Tools non detectes | Redemarrer le serveur MCP dans la liste |
