import { fetchMcpTools, callMcpTool, type ToolDefinition } from "./mcp-tools.js";
import { createLlmClient, type LlmClient } from "./llm-client.js";

function log(step: number, total: number, msg: string): void {
  console.log(`[${step}/${total}] ${msg}`);
}

export async function run(instruction: string, provider?: string): Promise<void> {
  const separator = "=".repeat(48);

  // ── Init ──
  const llm: LlmClient = await createLlmClient(provider);

  console.log(separator);
  console.log("  LLM Runner — POC-MCP-11");
  console.log(`  Provider: ${llm.provider} (${llm.model})`);
  console.log(`  Date: ${new Date().toISOString()}`);
  console.log(separator);
  console.log();

  // ── Step 1: Instruction ──
  log(1, 5, `Instruction: "${instruction}"`);

  // ── Step 2: Load MCP tools ──
  let tools: ToolDefinition[];
  try {
    tools = await fetchMcpTools();
  } catch {
    console.error("[error] MCP server not running on localhost:3000");
    console.error("Start it first: cd poc-mcp/mintmcp-client && pnpm run tools:list");
    process.exitCode = 1;
    return;
  }
  log(2, 5, `MCP Tools loaded: ${tools.length} endpoints from /mcp/info`);

  // ── Step 3: LLM decides ──
  const llmResponse = await llm.chat(instruction, tools);

  if (llmResponse.type === "text") {
    log(3, 5, `LLM response (no tool call): ${llmResponse.text}`);
    console.log();
    console.log(separator);
    console.log("  Done — no tool invoked (direct LLM answer)");
    console.log(separator);
    return;
  }

  const { toolName, arguments: toolArgs } = llmResponse.toolCall!;
  log(3, 5, `LLM response: call tool "${toolName}" with ${JSON.stringify(toolArgs)}`);

  // ── Step 4: Call MCP ──
  const matchedTool = tools.find((t) => t.name === toolName);
  if (!matchedTool) {
    console.error(`[error] Tool "${toolName}" not found in MCP endpoints`);
    process.exitCode = 1;
    return;
  }

  console.log(`    → tool invoked: ${matchedTool.httpMethod} /mcp${matchedTool.endpoint}`);
  const mcpResult = await callMcpTool(matchedTool, toolArgs);
  const resultCount = Array.isArray(mcpResult) ? mcpResult.length : 1;
  log(4, 5, `MCP result: ${resultCount} item(s)`);

  // ── Step 5: LLM summarizes ──
  const summary = await llm.summarize(instruction, toolName, mcpResult);
  log(5, 5, `LLM final answer: "${summary}"`);

  console.log();
  console.log(separator);
  console.log(`  Done — tool invoked: ${toolName}`);
  console.log(separator);
}
