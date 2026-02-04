# Evidence pack template (Issue 13)

## Test metadata

- Date: 2026-02-04
- Tester: Hamza (local validation)
- Machine / OS: Windows (PowerShell + Python venv)
- Branch / commit: local working branch

## Commands executed

Validated commands executed locally:

```bash
cd poc-mcp
npx -y google-calendar-mcp

cd poc-mcp/langgraph
python run_graph.py ping "test"
python run_graph.py list "Liste mes evenements de demain"
python run_graph.py create "Cree un evenement demain a 14h Reunion equipe"
python run_graph.py update "Change l'heure de Reunion equipe a 16h"
python run_graph.py delete "Supprime l'evenement Reunion equipe"
python tests/ping_smoke.py

curl http://localhost:3000/health
curl "http://localhost:3000/mcp/calendars"
```

## Artifacts and screenshots

- CI pipeline URL / job IDs: to attach in MR
- MintMCP demo log (`poc-mcp/artifacts/mintmcp-demo.log`): to attach if rerun
- LLM runner output log path: optional (not part of this local batch)
- LangGraph output log path: captured from terminal session
- VS Code screenshots: referenced in `poc-mcp/docs/poc-07-evidence-vscode.md`
- Cursor screenshots: referenced in `poc-mcp/docs/poc-08-evidence-cursor.md`
- Windsurf screenshots: referenced in `poc-mcp/docs/poc-09-evidence-windsurf.md`

## Coverage checklist

- [ ] POC-MCP-03 CI green evidence
- [ ] POC-MCP-06 MintMCP demo evidence
- [ ] POC-MCP-07 VS Code evidence
- [ ] POC-MCP-08 Cursor evidence
- [ ] POC-MCP-09 Windsurf evidence
- [ ] POC-MCP-11 LLM runner output
- [x] POC-MCP-12 LangGraph output

## Security checks

- [ ] No tokens/secrets in logs/screenshots
- [ ] `token.json` not tracked
- [ ] `.env` not tracked
- [ ] `venv/` not tracked
- [ ] Personal data minimized in shared artifacts

## Notes / limitations

- Local Google OAuth and MCP calls validated.
- Update and delete flows validated end-to-end (`tool=update_event` and `tool=delete_event`, both `ok=true`).
- Avoid sharing raw OAuth callback URLs/codes or API keys in MR evidence.
- Gemini provider currently shows a non-blocking `google.generativeai` deprecation warning.
