import type { ToolDefinition } from "./mcp-tools.js";

export interface ToolCall {
  toolName: string;
  arguments: Record<string, string>;
}

export interface LlmResponse {
  type: "tool_call" | "text";
  toolCall?: ToolCall;
  text?: string;
}

export interface LlmClient {
  provider: string;
  model: string;
  chat(instruction: string, tools: ToolDefinition[]): Promise<LlmResponse>;
  summarize(instruction: string, toolName: string, result: unknown): Promise<string>;
}

// ── Mock provider ──────────────────────────────────────────────

const MOCK_PATTERNS: { pattern: RegExp; toolName: string; args: Record<string, string> }[] = [
  { pattern: /créer|create|ajouter|add.*event|nouveau/i, toolName: "events_create", args: { summary: "Test LLM Runner", start: "2026-02-03T10:00:00+01:00", end: "2026-02-03T11:00:00+01:00", calendarId: "hamzawi.zoutch@gmail.com" } },
  { pattern: /supprimer|delete|remove|annuler/i, toolName: "events_delete", args: { eventId: "unknown", calendarId: "primary" } },
  { pattern: /calendrier|calendar|liste.*cal/i, toolName: "calendars", args: {} },
  { pattern: /événement|event|prochain|upcoming|agenda/i, toolName: "events_upcoming", args: {} },
];

function createMockClient(): LlmClient {
  return {
    provider: "mock",
    model: "mock-v1",
    async chat(instruction, _tools) {
      for (const { pattern, toolName, args } of MOCK_PATTERNS) {
        if (pattern.test(instruction)) {
          return { type: "tool_call", toolCall: { toolName, arguments: args } };
        }
      }
      return { type: "text", text: `[mock] Je ne sais pas quel outil utiliser pour: "${instruction}"` };
    },
    async summarize(_instruction, toolName, result) {
      const count = Array.isArray(result) ? result.length : 1;
      return `[mock] Résultat de ${toolName}: ${count} élément(s) trouvé(s).\n${JSON.stringify(result, null, 2)}`;
    },
  };
}

// ── OpenAI provider ────────────────────────────────────────────

function toolsToOpenAiFunctions(tools: ToolDefinition[]) {
  return tools.map((t) => ({
    type: "function" as const,
    function: {
      name: t.name,
      description: t.description,
      parameters: {
        type: "object",
        properties: t.parameters,
      },
    },
  }));
}

async function createOpenAiClient(): Promise<LlmClient> {
  const { default: OpenAI } = await import("openai");
  const apiKey = process.env.OPENAI_API_KEY;
  if (!apiKey) throw new Error("Set OPENAI_API_KEY in .env");
  const client = new OpenAI({ apiKey });
  const model = process.env.OPENAI_MODEL || "gpt-4o-mini";

  return {
    provider: "openai",
    model,
    async chat(instruction, tools) {
      const res = await client.chat.completions.create({
        model,
        messages: [
          { role: "system", content: "You are a helpful assistant that uses MCP tools to interact with Google Calendar. Always respond in the same language as the user instruction." },
          { role: "user", content: instruction },
        ],
        tools: toolsToOpenAiFunctions(tools),
      });
      const choice = res.choices[0];
      const msg = choice.message;
      if (msg.tool_calls && msg.tool_calls.length > 0) {
        const tc = msg.tool_calls[0];
        return {
          type: "tool_call",
          toolCall: {
            toolName: tc.function.name,
            arguments: JSON.parse(tc.function.arguments),
          },
        };
      }
      return { type: "text", text: msg.content || "" };
    },
    async summarize(instruction, toolName, result) {
      const res = await client.chat.completions.create({
        model,
        messages: [
          { role: "system", content: "Summarize the MCP tool result in natural language. Respond in the same language as the user instruction." },
          { role: "user", content: `Instruction: "${instruction}"\nTool used: ${toolName}\nResult:\n${JSON.stringify(result, null, 2)}` },
        ],
      });
      return res.choices[0].message.content || JSON.stringify(result);
    },
  };
}

// ── Anthropic provider ─────────────────────────────────────────

async function createAnthropicClient(): Promise<LlmClient> {
  const { default: Anthropic } = await import("@anthropic-ai/sdk");
  const apiKey = process.env.ANTHROPIC_API_KEY;
  if (!apiKey) throw new Error("Set ANTHROPIC_API_KEY in .env");
  const client = new Anthropic({ apiKey });
  const model = process.env.ANTHROPIC_MODEL || "claude-sonnet-4-20250514";

  return {
    provider: "anthropic",
    model,
    async chat(instruction, tools) {
      const anthropicTools = tools.map((t) => ({
        name: t.name,
        description: t.description,
        input_schema: {
          type: "object" as const,
          properties: t.parameters,
        },
      }));
      const res = await client.messages.create({
        model,
        max_tokens: 1024,
        system: "You are a helpful assistant that uses MCP tools to interact with Google Calendar. Always respond in the same language as the user instruction.",
        messages: [{ role: "user", content: instruction }],
        tools: anthropicTools,
      });
      for (const block of res.content) {
        if (block.type === "tool_use") {
          return {
            type: "tool_call",
            toolCall: {
              toolName: block.name,
              arguments: block.input as Record<string, string>,
            },
          };
        }
      }
      const textBlock = res.content.find((b) => b.type === "text");
      return { type: "text", text: textBlock && "text" in textBlock ? textBlock.text : "" };
    },
    async summarize(instruction, toolName, result) {
      const res = await client.messages.create({
        model,
        max_tokens: 1024,
        messages: [{
          role: "user",
          content: `Summarize this MCP tool result in natural language. Respond in the same language as the original instruction.\n\nInstruction: "${instruction}"\nTool used: ${toolName}\nResult:\n${JSON.stringify(result, null, 2)}`,
        }],
      });
      const textBlock = res.content.find((b) => b.type === "text");
      return textBlock && "text" in textBlock ? textBlock.text : JSON.stringify(result);
    },
  };
}

// ── Factory ────────────────────────────────────────────────────

export async function createLlmClient(provider?: string): Promise<LlmClient> {
  const p = provider || process.env.LLM_PROVIDER || "mock";
  switch (p) {
    case "openai": return createOpenAiClient();
    case "anthropic": return createAnthropicClient();
    case "mock": return createMockClient();
    default: throw new Error(`Unknown LLM provider: ${p}. Use openai, anthropic, or mock.`);
  }
}
