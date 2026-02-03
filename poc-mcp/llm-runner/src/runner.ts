import { getConfig, validateConfig } from "./config.js";
import { startMCPServer, stopMCPServer } from "./mcp-tools.js";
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
