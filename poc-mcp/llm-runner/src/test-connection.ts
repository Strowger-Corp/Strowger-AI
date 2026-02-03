import { getConfig, validateConfig } from "./config.js";
import { startMCPServer, stopMCPServer, listTools } from "./mcp-tools.js";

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