# POC-MCP (Node 24)

Objectif : valider MCP end-to-end :
- MCP local (server stdio + client test) + CI GitLab green
- Remote : MintMCP Google Calendar + Outlook (OAuth)
- IDE agents : VS Code Copilot Agent + Cursor
- LLM runner : LLM → MCP Client → MCP Server
- LangGraph : mini flow appelant un tool MCP

## Structure
- local-server/
- local-client-test/
- mintmcp-client/
- llm-runner/
- langgraph/
- docs/
- artifacts/ (gitignored)
