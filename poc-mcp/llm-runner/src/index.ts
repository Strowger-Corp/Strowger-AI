import { run } from "./runner.js";
import { startRepl } from "./repl.js";

const args = process.argv.slice(2);

// Check for interactive mode
if (args.includes("-i") || args.includes("--interactive") || args[0] === "repl") {
  startRepl();
} else if (args.length === 0) {
  console.error("Usage:");
  console.error("  pnpm run llm:run \"<instruction>\"    # Single command");
  console.error("  pnpm run llm:repl                   # Interactive mode");
  console.error("");
  console.error("Examples:");
  console.error('  pnpm run llm:run "Liste mes calendriers Google"');
  console.error('  pnpm run llm:run "Quels sont mes prochains événements ?"');
  console.error('  pnpm run llm:run "Crée un événement demain à 10h"');
  console.error("");
  console.error("Providers (via .env LLM_PROVIDER):");
  console.error("  mock      - Free, pattern-based (default)");
  console.error("  groq      - Free, Llama 3.3 70B");
  console.error("  openai    - GPT-4o-mini (~$0.001/req)");
  console.error("  anthropic - Claude Sonnet (~$0.003/req)");
  process.exit(1);
} else {
  const instruction = args.filter((a) => !a.startsWith("--")).join(" ");
  const provider = args.find((a) => a.startsWith("--provider="))?.split("=")[1];

  run(instruction, provider).catch((err) => {
    console.error(`[fatal] ${err instanceof Error ? err.message : String(err)}`);
    process.exitCode = 1;
  });
}
