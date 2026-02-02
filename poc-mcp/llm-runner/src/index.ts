import { run } from "./runner.js";

const args = process.argv.slice(2);

if (args.length === 0) {
  console.error("Usage: pnpm run llm:run \"<instruction>\"");
  console.error("");
  console.error("Examples:");
  console.error('  pnpm run llm:run "Liste mes calendriers Google"');
  console.error('  pnpm run llm:run "Quels sont mes prochains événements ?"');
  console.error('  pnpm run llm:run "Crée un événement demain à 10h"');
  console.error("");
  console.error("Options (via .env):");
  console.error("  LLM_PROVIDER=mock|openai|anthropic  (default: mock)");
  console.error("  OPENAI_API_KEY=sk-...               (required for openai)");
  console.error("  ANTHROPIC_API_KEY=sk-ant-...         (required for anthropic)");
  process.exit(1);
}

const instruction = args.join(" ");
const provider = args.find((a) => a.startsWith("--provider="))?.split("=")[1];

run(instruction, provider).catch((err) => {
  console.error(`[fatal] ${err instanceof Error ? err.message : String(err)}`);
  process.exitCode = 1;
});
