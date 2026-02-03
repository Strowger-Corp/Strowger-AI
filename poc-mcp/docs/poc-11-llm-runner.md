# POC-MCP-11 — LLM Runner

> Flux complet : Instruction → LLM → Tool Selection → MCP callTool → Réponse finale

## Objectif

Valider qu'un LLM peut autonomement :
1. Recevoir une instruction en langage naturel
2. Choisir le bon outil MCP parmi ceux disponibles
3. Appeler l'outil via HTTP
4. Résumer le résultat en langage naturel

## Pré-requis

- Le serveur Google Calendar MCP tourne sur `localhost:3000`
- OAuth Google complété (tokens valides)
- `.env` configuré (copier `.env.example`)

## Installation

```bash
cd poc-mcp/llm-runner
pnpm install
```

## Utilisation

### Mode mock (pas de clé API requise)

```bash
pnpm run llm:run "Liste mes calendriers Google"
pnpm run llm:run "Quels sont mes prochains événements ?"
```

### Mode OpenAI

```bash
# Dans .env :
# LLM_PROVIDER=openai
# OPENAI_API_KEY=sk-...

pnpm run llm:run "Liste mes calendriers Google"
```

### Mode Anthropic

```bash
# Dans .env :
# LLM_PROVIDER=anthropic
# ANTHROPIC_API_KEY=sk-ant-...

pnpm run llm:run "Liste mes calendriers Google"
```

## Output attendu (mode mock)

```
================================================
  LLM Runner — POC-MCP-11
  Provider: mock (mock-v1)
  Date: 2026-02-02T...
================================================

[1/5] Instruction: "Liste mes calendriers Google"
[2/5] MCP Tools loaded: 9 endpoints from /mcp/info
[3/5] LLM response: call tool "calendars" with {}
    → tool invoked: GET /mcp/calendars
[4/5] MCP result: 3 item(s)
[5/5] LLM final answer: "[mock] Résultat de calendars: 3 élément(s)..."

================================================
  Done — tool invoked: calendars
================================================
```

## Architecture

```
poc-mcp/llm-runner/src/
├── index.ts        # CLI : parse args, lance runner
├── mcp-tools.ts    # GET /mcp/info → tool definitions
├── llm-client.ts   # Abstraction LLM (mock + OpenAI + Anthropic)
└── runner.ts       # Orchestrateur 5 étapes
```

### Flux

```
Instruction (argv)
  → mcp-tools.ts : charge les endpoints MCP
  → llm-client.ts : demande au LLM quel outil utiliser
  → mcp-tools.ts : appelle l'outil MCP
  → llm-client.ts : demande au LLM de résumer
  → stdout : affiche le résultat
```

## Providers supportés

| Provider | Variable | Modèle par défaut | Coût |
|----------|----------|-------------------|------|
| `mock` | `LLM_PROVIDER=mock` | mock-v1 | Gratuit |
| `openai` | `OPENAI_API_KEY` | gpt-4o-mini | ~$0.001/req |
| `anthropic` | `ANTHROPIC_API_KEY` | claude-sonnet-4 | ~$0.003/req |

## Erreurs courantes

| Erreur | Cause | Solution |
|--------|-------|----------|
| `MCP server not running` | Serveur non démarré | `cd poc-mcp/mintmcp-client && pnpm run tools:list` |
| `Set OPENAI_API_KEY` | Clé manquante | Ajouter dans `.env` |
| `Unknown LLM provider` | Provider invalide | Utiliser `mock`, `openai`, ou `anthropic` |
| `Tool not found` | Outil inconnu | Vérifier `/mcp/info` |
