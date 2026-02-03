# Guide POC-MCP-11 — LLM Runner

## Objectif

Valider le flux complet "LLM entre client et server" via un script autonome :
**Instruction → LLM → tool selection → MCP callTool → reponse finale**

---

## Etape 1 : Creer la structure du projet

### 1.1 Creer le dossier llm-runner

```bash
mkdir -p /home/poste1/MCP/strowger-ai/poc-mcp/llm-runner/src
cd /home/poste1/MCP/strowger-ai/poc-mcp/llm-runner
```

### 1.2 Initialiser le package.json

Creer `package.json` :

```json
{
  "name": "poc-mcp-llm-runner",
  "version": "0.1.0",
  "private": true,
  "type": "module",
  "scripts": {
    "llm:run": "tsx src/runner.ts",
    "llm:test": "tsx src/test-connection.ts"
  },
  "engines": {
    "node": ">=24.13.0"
  },
  "volta": {
    "node": "24.13.0",
    "pnpm": "10.6.2"
  },
  "dependencies": {
    "openai": "^4.70.0",
    "@google/generative-ai": "^0.21.0",
    "dotenv": "^17.2.3"
  },
  "devDependencies": {
    "@types/node": "^25.1.0",
    "tsx": "^4.21.0",
    "typescript": "^5.9.3"
  }
}
```

### 1.3 Creer tsconfig.json

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "NodeNext",
    "moduleResolution": "NodeNext",
    "esModuleInterop": true,
    "strict": true,
    "skipLibCheck": true,
    "outDir": "dist"
  },
  "include": ["src/**/*"]
}
```

---

## Etape 2 : Configurer les variables d'environnement

### 2.1 Creer .env.example

Creer `poc-mcp/llm-runner/.env.example` :

```env
# LLM Provider Configuration
# Uncomment ONE provider and add your API key

# Option 1: OpenAI (Recommended)
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-xxxxx

# Option 2: Google Gemini
# LLM_PROVIDER=gemini
# GEMINI_API_KEY=AIzaSyxxxxx

# MCP Server URL (Google Calendar)
MCP_SERVER_URL=http://localhost:3000

# Google Calendar credentials (from parent .env)
# These are loaded automatically from ../../.env
```

### 2.2 Creer le fichier .env local

```bash
cp .env.example .env
# Editer .env et ajouter votre cle API
```

### 2.3 Mettre a jour .gitignore

Ajouter dans le `.gitignore` racine :

```gitignore
# LLM Runner
poc-mcp/llm-runner/.env
poc-mcp/llm-runner/node_modules/
```

---

## Etape 3 : Creer le module de configuration

Creer `src/config.ts` :

```typescript
import { config } from "dotenv";
import { resolve } from "node:path";

// Load local .env
config();

// Also load parent .env for Google Calendar credentials
config({ path: resolve(import.meta.dirname!, "..", "..", "..", ".env") });

export type LLMProvider = "openai" | "gemini";

export interface Config {
  llmProvider: LLMProvider;
  openaiApiKey?: string;
  geminiApiKey?: string;
  mcpServerUrl: string;
}

export function getConfig(): Config {
  const provider = (process.env.LLM_PROVIDER || "openai") as LLMProvider;

  return {
    llmProvider: provider,
    openaiApiKey: process.env.OPENAI_API_KEY,
    geminiApiKey: process.env.GEMINI_API_KEY,
    mcpServerUrl: process.env.MCP_SERVER_URL || "http://localhost:3000",
  };
}

export function validateConfig(config: Config): void {
  if (config.llmProvider === "openai" && !config.openaiApiKey) {
    throw new Error("OPENAI_API_KEY is required when using openai provider");
  }
  if (config.llmProvider === "gemini" && !config.geminiApiKey) {
    throw new Error("GEMINI_API_KEY is required when using gemini provider");
  }
}
```

---

## Etape 4 : Creer le client MCP

Creer `src/mcp-client.ts` :

```typescript
import { spawn, type ChildProcess } from "node:child_process";
import { resolve } from "node:path";
import { getConfig } from "./config.js";

const config = getConfig();

export interface MCPTool {
  name: string;
  description: string;
  parameters?: Record<string, unknown>;
}

export interface MCPCallResult {
  success: boolean;
  data?: unknown;
  error?: string;
}

let serverProcess: ChildProcess | null = null;

export async function startMCPServer(): Promise<void> {
  if (serverProcess) return;

  const projectRoot = resolve(import.meta.dirname!, "..", "..", "..");

  serverProcess = spawn("npx", ["-y", "google-calendar-mcp"], {
    stdio: "pipe",
    shell: true,
    cwd: projectRoot,
    env: {
      ...process.env,
      GOOGLE_CLIENT_ID: process.env.GOOGLE_CLIENT_ID,
      GOOGLE_CLIENT_SECRET: process.env.GOOGLE_CLIENT_SECRET,
    },
  });

  // Wait for server to be ready
  const maxWait = 30000;
  const start = Date.now();

  while (Date.now() - start < maxWait) {
    try {
      const res = await fetch(`${config.mcpServerUrl}/health`);
      if (res.ok) {
        console.log("[mcp] Server ready");
        return;
      }
    } catch {
      // Not ready yet
    }
    await new Promise(r => setTimeout(r, 500));
  }

  throw new Error("MCP server failed to start");
}

export async function stopMCPServer(): Promise<void> {
  if (serverProcess) {
    serverProcess.kill();
    serverProcess = null;
  }
}

export async function listTools(): Promise<MCPTool[]> {
  const res = await fetch(`${config.mcpServerUrl}/mcp/info`);
  const data = await res.json() as { endpoints?: Array<{ path: string; method: string; description: string }> };

  return (data.endpoints || []).map(ep => ({
    name: `${ep.method}:${ep.path}`,
    description: ep.description,
  }));
}

export async function callTool(toolName: string, params: Record<string, unknown>): Promise<MCPCallResult> {
  // Parse tool name (format: "METHOD:/path")
  const [method, path] = toolName.split(":");

  const url = `${config.mcpServerUrl}/mcp${path}`;
  const options: RequestInit = {
    method: method || "GET",
    headers: { "Content-Type": "application/json" },
  };

  if (method === "POST" || method === "PUT") {
    options.body = JSON.stringify(params);
  }

  try {
    const res = await fetch(url, options);
    const data = await res.json() as { success: boolean; data?: unknown; error?: { message: string } };

    if (data.success === false) {
      return { success: false, error: data.error?.message || "Unknown error" };
    }

    return { success: true, data: data.data || data };
  } catch (error) {
    return { success: false, error: String(error) };
  }
}
```

---

## Etape 5 : Creer le client LLM

Creer `src/llm-client.ts` :

```typescript
import OpenAI from "openai";
import { GoogleGenerativeAI, FunctionDeclarationSchemaType } from "@google/generative-ai";
import { getConfig } from "./config.js";
import { listTools, callTool, type MCPTool } from "./mcp-client.js";

const config = getConfig();

// Convert MCP tools to OpenAI tool format
function formatToolsForOpenAI(tools: MCPTool[]): OpenAI.Chat.Completions.ChatCompletionTool[] {
  return tools.map(tool => ({
    type: "function" as const,
    function: {
      name: tool.name.replace(/[^a-zA-Z0-9_]/g, "_"),
      description: tool.description,
      parameters: {
        type: "object",
        properties: {},
      },
    },
  }));
}

// Convert MCP tools to Gemini tool format
function formatToolsForGemini(tools: MCPTool[]) {
  return [{
    functionDeclarations: tools.map(tool => ({
      name: tool.name.replace(/[^a-zA-Z0-9_]/g, "_"),
      description: tool.description,
      parameters: {
        type: FunctionDeclarationSchemaType.OBJECT,
        properties: {},
      },
    })),
  }];
}

export async function processWithLLM(instruction: string): Promise<string> {
  const tools = await listTools();
  console.log(`[llm] Available tools: ${tools.length}`);

  if (config.llmProvider === "gemini") {
    return processWithGemini(instruction, tools);
  } else {
    return processWithOpenAI(instruction, tools);
  }
}

async function processWithOpenAI(instruction: string, tools: MCPTool[]): Promise<string> {
  const client = new OpenAI({ apiKey: config.openaiApiKey });

  const formattedTools = formatToolsForOpenAI(tools);

  console.log("[llm] Sending request to OpenAI GPT-4...");

  const response = await client.chat.completions.create({
    model: "gpt-4-turbo-preview",
    messages: [
      { role: "user", content: instruction },
    ],
    tools: formattedTools,
    tool_choice: "auto",
  });

  const message = response.choices[0].message;

  // Check for tool calls
  if (message.tool_calls && message.tool_calls.length > 0) {
    for (const toolCall of message.tool_calls) {
      console.log(`[llm] Tool invoked: ${toolCall.function.name}`);

      // Find original tool name
      const originalTool = tools.find(t =>
        t.name.replace(/[^a-zA-Z0-9_]/g, "_") === toolCall.function.name
      );

      if (originalTool) {
        const args = JSON.parse(toolCall.function.arguments || "{}");
        const result = await callTool(originalTool.name, args);
        console.log(`[mcp] Tool result:`, result.success ? "success" : result.error);

        // Continue with tool result
        const followUp = await client.chat.completions.create({
          model: "gpt-4-turbo-preview",
          messages: [
            { role: "user", content: instruction },
            message,
            {
              role: "tool",
              tool_call_id: toolCall.id,
              content: JSON.stringify(result.data || result.error),
            },
          ],
        });

        return followUp.choices[0].message.content || "No response";
      }
    }
  }

  return message.content || "No response generated";
}

async function processWithGemini(instruction: string, tools: MCPTool[]): Promise<string> {
  const genAI = new GoogleGenerativeAI(config.geminiApiKey!);

  const model = genAI.getGenerativeModel({
    model: "gemini-1.5-pro",
    tools: formatToolsForGemini(tools),
  });

  console.log("[llm] Sending request to Google Gemini...");

  const chat = model.startChat();
  const result = await chat.sendMessage(instruction);
  const response = result.response;

  // Check for function calls
  const functionCalls = response.functionCalls();

  if (functionCalls && functionCalls.length > 0) {
    for (const fc of functionCalls) {
      console.log(`[llm] Tool invoked: ${fc.name}`);

      // Find original tool name
      const originalTool = tools.find(t =>
        t.name.replace(/[^a-zA-Z0-9_]/g, "_") === fc.name
      );

      if (originalTool) {
        const mcpResult = await callTool(originalTool.name, fc.args as Record<string, unknown>);
        console.log(`[mcp] Tool result:`, mcpResult.success ? "success" : mcpResult.error);

        // Send function response back to Gemini
        const followUp = await chat.sendMessage([{
          functionResponse: {
            name: fc.name,
            response: { result: mcpResult.data || mcpResult.error },
          },
        }]);

        return followUp.response.text();
      }
    }
  }

  return response.text() || "No response generated";
}
```

---

## Etape 6 : Creer le runner principal

Creer `src/runner.ts` :

```typescript
import { getConfig, validateConfig } from "./config.js";
import { startMCPServer, stopMCPServer } from "./mcp-client.js";
import { processWithLLM } from "./llm-client.js";

async function main(): Promise<void> {
  const instruction = process.argv.slice(2).join(" ");

  if (!instruction) {
    console.error("Usage: pnpm run llm:run <instruction>");
    console.error('Example: pnpm run llm:run "Liste mes evenements Google Calendar pour demain"');
    process.exit(1);
  }

  console.log("=".repeat(50));
  console.log("  LLM Runner — MCP Integration");
  console.log("=".repeat(50));

  const config = getConfig();

  try {
    validateConfig(config);
  } catch (error) {
    console.error(`[error] Configuration: ${error}`);
    process.exit(1);
  }

  console.log(`[config] Provider: ${config.llmProvider}`);
  console.log(`[config] MCP Server: ${config.mcpServerUrl}`);
  console.log(`[input] Instruction: "${instruction}"`);
  console.log("-".repeat(50));

  try {
    // Start MCP server
    console.log("[mcp] Starting server...");
    await startMCPServer();

    // Process with LLM
    console.log("[llm] Processing instruction...");
    const response = await processWithLLM(instruction);

    console.log("-".repeat(50));
    console.log("[output] Final response:");
    console.log(response);
    console.log("=".repeat(50));

    process.exitCode = 0;
  } catch (error) {
    console.error(`[error] ${error}`);
    process.exitCode = 1;
  } finally {
    await stopMCPServer();
  }
}

main();
```

---

## Etape 7 : Creer le script de test

Creer `src/test-connection.ts` :

```typescript
import { getConfig, validateConfig } from "./config.js";
import { startMCPServer, stopMCPServer, listTools } from "./mcp-client.js";

async function main(): Promise<void> {
  console.log("=".repeat(50));
  console.log("  LLM Runner — Connection Test");
  console.log("=".repeat(50));

  const config = getConfig();

  console.log(`[config] Provider: ${config.llmProvider}`);
  console.log(`[config] MCP Server: ${config.mcpServerUrl}`);
  console.log(`[config] OpenAI API Key: ${config.openaiApiKey ? "***" + config.openaiApiKey.slice(-4) : "NOT SET"}`);
  console.log(`[config] Gemini API Key: ${config.geminiApiKey ? "***" + config.geminiApiKey.slice(-4) : "NOT SET"}`);
  console.log("-".repeat(50));

  try {
    validateConfig(config);
    console.log("[config] OK - Configuration valid");
  } catch (error) {
    console.error(`[config] ERROR - ${error}`);
    process.exit(1);
  }

  try {
    console.log("[mcp] Starting server...");
    await startMCPServer();
    console.log("[mcp] OK - Server started");

    const tools = await listTools();
    console.log(`[mcp] OK - Found ${tools.length} tools:`);
    tools.forEach(tool => {
      console.log(`  - ${tool.name}: ${tool.description}`);
    });

    console.log("-".repeat(50));
    console.log("All tests passed!");

    process.exitCode = 0;
  } catch (error) {
    console.error(`[error] ${error}`);
    process.exitCode = 1;
  } finally {
    await stopMCPServer();
  }
}

main();
```

---

## Etape 8 : Installer les dependances

```bash
cd /home/poste1/MCP/strowger-ai/poc-mcp/llm-runner
pnpm install
```

---

## Etape 9 : Configurer la cle API

### 9.1 Creer le fichier .env

```bash
cp .env.example .env
```

### 9.2 Ajouter votre cle API

Editer `.env` :

```env
# Pour OpenAI (GPT-4)
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-proj-xxxxx

# OU pour Google Gemini
# LLM_PROVIDER=gemini
# GEMINI_API_KEY=AIzaSyxxxxx
```

### 9.3 Obtenir une cle API

| Provider | Comment obtenir la cle |
|----------|------------------------|
| OpenAI | https://platform.openai.com/api-keys |
| Gemini | https://aistudio.google.com/app/apikey |

---

## Etape 10 : Tester la connexion

```bash
pnpm run llm:test
```

**Output attendu** :

```
==================================================
  LLM Runner — Connection Test
==================================================
[config] Provider: openai
[config] MCP Server: http://localhost:3000
[config] OpenAI API Key: ***xxxx
[config] Gemini API Key: NOT SET
--------------------------------------------------
[config] OK - Configuration valid
[mcp] Starting server...
[mcp] OK - Server started
[mcp] OK - Found 9 tools:
  - GET:/auth/url: Get Google OAuth2 authorization URL
  - POST:/auth/callback: Handle OAuth2 callback after authorization
  - GET:/calendars: Get list of available calendars
  - GET:/events: Get events from a specific calendar
  - GET:/events/upcoming: Get upcoming events across all calendars
  - POST:/events/create: Create a new calendar event
  - PUT:/events/update: Update an existing calendar event
  - DELETE:/events/delete: Delete a calendar event
  - GET:/events/detail: Get details of a specific event
--------------------------------------------------
All tests passed!
```

---

## Etape 11 : Executer le runner

### 11.1 Tester avec une instruction simple

```bash
pnpm run llm:run "Liste mes calendriers Google"
```

**Output attendu** :

```
==================================================
  LLM Runner — MCP Integration
==================================================
[config] Provider: openai
[config] MCP Server: http://localhost:3000
[input] Instruction: "Liste mes calendriers Google"
--------------------------------------------------
[mcp] Starting server...
[mcp] Server ready
[llm] Processing instruction...
[llm] Available tools: 9
[llm] Sending request to OpenAI GPT-4...
[llm] Tool invoked: GET__calendars
[mcp] Tool result: success
--------------------------------------------------
[output] Final response:
Voici vos calendriers Google :
1. rania.amri.pro@gmail.com (calendrier principal)
2. Jours feries en Tunisie
==================================================
```

### 11.2 Tester avec une instruction complexe

```bash
pnpm run llm:run "Quels sont mes evenements pour demain ?"
```

### 11.3 Tester avec Gemini

Modifier `.env` :

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=AIzaSyxxxxx
```

Puis :

```bash
pnpm run llm:run "Liste mes calendriers Google"
```

---

## Etape 12 : Creer la documentation llm-runner.md

Creer `poc-mcp/docs/llm-runner.md` :

```markdown
# LLM Runner — Documentation

## Vue d'ensemble

Le LLM Runner permet de valider le flux complet :
**Instruction utilisateur → LLM → Selection d'outil → MCP callTool → Reponse finale**

## Installation

```bash
cd poc-mcp/llm-runner
pnpm install
cp .env.example .env
# Editer .env avec votre cle API
```

## Configuration

### Providers supportes

| Provider | Variable | Modele | Documentation |
|----------|----------|--------|---------------|
| OpenAI | `OPENAI_API_KEY` | gpt-4-turbo-preview | https://platform.openai.com/api-keys |
| Google Gemini | `GEMINI_API_KEY` | gemini-1.5-pro | https://aistudio.google.com/app/apikey |

### Exemple .env

```env
# OpenAI
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-proj-xxxxx

# OU Gemini
# LLM_PROVIDER=gemini
# GEMINI_API_KEY=AIzaSyxxxxx

MCP_SERVER_URL=http://localhost:3000
```

## Utilisation

### Tester la connexion

```bash
pnpm run llm:test
```

### Executer une instruction

```bash
pnpm run llm:run "Votre instruction ici"
```

### Exemples d'instructions

```bash
# Lister les calendriers
pnpm run llm:run "Liste mes calendriers Google"

# Voir les evenements
pnpm run llm:run "Quels sont mes evenements pour demain ?"

# Creer un evenement
pnpm run llm:run "Cree un evenement 'Reunion test' demain a 14h"
```

## Output attendu

```
==================================================
  LLM Runner — MCP Integration
==================================================
[config] Provider: openai
[config] MCP Server: http://localhost:3000
[input] Instruction: "Liste mes calendriers"
--------------------------------------------------
[mcp] Starting server...
[mcp] Server ready
[llm] Processing instruction...
[llm] Available tools: 9
[llm] Sending request to OpenAI GPT-4...
[llm] Tool invoked: GET__calendars    <-- TRACE: tool selectionne
[mcp] Tool result: success             <-- TRACE: appel MCP reussi
--------------------------------------------------
[output] Final response:
Voici vos calendriers...
==================================================
```

## Troubleshooting

| Erreur | Cause | Solution |
|--------|-------|----------|
| OPENAI_API_KEY required | Cle API manquante | Ajouter dans .env |
| GEMINI_API_KEY required | Cle API manquante | Ajouter dans .env |
| MCP server failed to start | Port 3000 occupe | `pkill -f google-calendar-mcp` |
| No authentication found | Token OAuth manquant | Refaire OAuth Google Calendar |
| 429 Too Many Requests | Rate limit API | Attendre ou upgrader le plan |
```

---

## Definition of Done

- [ ] `poc-mcp/llm-runner/` cree avec structure TypeScript
- [ ] `package.json` avec scripts `llm:run` et `llm:test`
- [ ] Support provider configurable (OpenAI/Gemini)
- [ ] `.env` pour cle API (non committe)
- [ ] Runner prend une instruction en argument
- [ ] Appelle le LLM pour selection d'outil
- [ ] Declenche un tool MCP via callTool
- [ ] Affiche reponse finale + trace "tool invoked"
- [ ] `poc-mcp/docs/llm-runner.md` cree
- [ ] Demo reproductible localement
- [ ] Aucun secret committe
