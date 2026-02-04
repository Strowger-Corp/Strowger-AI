# LangGraph MCP integration

This document covers the POC-MCP-12 LangGraph integration and the stable `ping` demo.

## What is validated

- `run_graph.py` launches a mini LangGraph workflow.
- The `ping` node calls MCP via `poc-mcp/langgraph/mcp/client.py`.
- The command prints both workflow output and a structured `mcp_result` summary.
- Official MCP adapters are available via `run_mcp_adapter_demo.py` (true MCP transport).

## Setup

```bash
cd poc-mcp/langgraph
python -m venv venv
source venv/bin/activate  # Windows PowerShell: .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Optional env (recommended for predictable datetimes):

```bash
export CALENDAR_TIMEZONE=Africa/Tunis
# PowerShell: $env:CALENDAR_TIMEZONE="Africa/Tunis"
```

Start your MCP server in another terminal:

```bash
cd <repo-root>
npx -y google-calendar-mcp
```

## Run the stable ping demo

```bash
cd poc-mcp/langgraph
python run_graph.py ping "test"
```

Expected output snippet:

```text
Workflow: PING
Instruction: test
...
OUTPUT:
MCP health ping succeeded

MCP RESULT SUMMARY:
{
  "tool": "health_check",
  "ok": true,
  "status": "ok"
}
```

If the MCP server is not running, the command exits non-zero and prints a clear error.

## Existing CRUD demos

These flows keep the existing behavior and now preload `events_context` for update/delete parsing:

```bash
python run_graph.py create "Cree un evenement demain a 14h Reunion equipe"
python run_graph.py list "Liste mes evenements de demain"
python run_graph.py update "Change Reunion equipe a 16h"
python run_graph.py delete "Supprime l evenement Reunion equipe"
```

Practical test sequence:

```bash
python run_graph.py list "Liste mes evenements de demain apres midi stp"
python run_graph.py update "Change l'heure de Reunion equipe a 16h"
python run_graph.py delete "Supprime l'evenement Reunion equipe"
```

Expected summary:
- list -> `tool: list_events`, `ok: true`
- update -> `tool: update_event`, `ok: true`
- delete -> `tool: delete_event`, `ok: true`

## Notes

- `ping` does not require LLM keys or OAuth data.
- Time windows used by update helpers are now UTC-aware.
- Datetimes are timezone-aware and use `CALENDAR_TIMEZONE` (default: `Africa/Tunis`).
- If a legacy `google.generativeai` warning still appears, reinstall deps in the same venv:
  `pip uninstall -y google-generativeai && pip install -r requirements.txt`.

## Official MCP adapter demo (LangChain/LangGraph)

This repo keeps the existing custom HTTP client for Google local POC compatibility.
In parallel, you can run an official adapter demo against a true MCP endpoint.

```bash
cd poc-mcp/langgraph
python run_mcp_adapter_demo.py list-tools --url https://outlook-calendar.mintmcp.com/mcp
```

Call one tool (example):

```bash
python run_mcp_adapter_demo.py call-tool --tool "<tool_name>" --args "{}"
```

If your endpoint requires auth:

```bash
export MINTMCP_BEARER_TOKEN=<token>
# PowerShell: $env:MINTMCP_BEARER_TOKEN="<token>"
```
