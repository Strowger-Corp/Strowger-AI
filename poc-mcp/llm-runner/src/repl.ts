import * as readline from "node:readline";
import { run } from "./runner.js";
import { getLogPath, getJsonLogPath } from "./logger.js";
import { readFileSync, existsSync } from "node:fs";

const COMMANDS = {
  help: "Affiche cette aide",
  logs: "Affiche les 5 derniers logs",
  "logs:all": "Affiche tous les logs",
  stats: "Affiche les statistiques d'utilisation",
  clear: "Efface l'écran",
  exit: "Quitte le mode interactif",
};

function printHelp(): void {
  console.log("\n📚 Commandes disponibles:");
  console.log("─".repeat(40));
  for (const [cmd, desc] of Object.entries(COMMANDS)) {
    console.log(`  /${cmd.padEnd(12)} ${desc}`);
  }
  console.log("─".repeat(40));
  console.log("  Ou tape une instruction en langage naturel\n");
}

function printLogs(limit?: number): void {
  const jsonLogPath = getJsonLogPath();
  if (!existsSync(jsonLogPath)) {
    console.log("📭 Aucun log trouvé\n");
    return;
  }

  const lines = readFileSync(jsonLogPath, "utf-8").trim().split("\n");
  const logs = lines.map((l) => JSON.parse(l));
  const toShow = limit ? logs.slice(-limit) : logs;

  console.log(`\n📋 Logs (${toShow.length}/${logs.length}):`);
  console.log("─".repeat(60));

  for (const log of toShow) {
    const status = log.status === "success" ? "✅" : log.status === "error" ? "❌" : "⚪";
    const tool = log.toolSelected || "—";
    const duration = log.durationMs < 1000 ? `${log.durationMs}ms` : `${(log.durationMs / 1000).toFixed(1)}s`;

    console.log(`${status} [${log.timestamp.split(" ")[1]?.slice(0, 8) || log.timestamp}] ${duration.padEnd(6)} │ ${tool.padEnd(15)} │ "${log.instruction?.slice(0, 35)}${(log.instruction?.length || 0) > 35 ? "..." : ""}"`);
  }
  console.log("─".repeat(60));
  console.log(`📁 Fichier: ${getLogPath()}\n`);
}

function printStats(): void {
  const jsonLogPath = getJsonLogPath();
  if (!existsSync(jsonLogPath)) {
    console.log("📭 Aucune statistique disponible\n");
    return;
  }

  const lines = readFileSync(jsonLogPath, "utf-8").trim().split("\n");
  const logs = lines.map((l) => JSON.parse(l));

  const total = logs.length;
  const success = logs.filter((l) => l.status === "success").length;
  const errors = logs.filter((l) => l.status === "error").length;
  const noTool = logs.filter((l) => l.status === "no_tool").length;
  const avgDuration = logs.reduce((sum, l) => sum + (l.durationMs || 0), 0) / total;

  const toolCounts: Record<string, number> = {};
  for (const log of logs) {
    if (log.toolSelected) {
      toolCounts[log.toolSelected] = (toolCounts[log.toolSelected] || 0) + 1;
    }
  }

  const topTools = Object.entries(toolCounts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 5);

  console.log("\n📊 Statistiques d'utilisation:");
  console.log("─".repeat(40));
  console.log(`  Total requêtes:    ${total}`);
  console.log(`  ✅ Succès:         ${success} (${((success / total) * 100).toFixed(0)}%)`);
  console.log(`  ❌ Erreurs:        ${errors} (${((errors / total) * 100).toFixed(0)}%)`);
  console.log(`  ⚪ Sans tool:      ${noTool}`);
  console.log(`  ⏱️  Durée moyenne:  ${avgDuration.toFixed(0)}ms`);
  console.log();
  console.log("  🔧 Top outils:");
  for (const [tool, count] of topTools) {
    console.log(`     ${tool.padEnd(20)} ${count}x`);
  }
  console.log("─".repeat(40));
  console.log();
}

export async function startRepl(): Promise<void> {
  const rl = readline.createInterface({
    input: process.stdin,
    output: process.stdout,
  });

  console.log();
  console.log("═".repeat(48));
  console.log("  🤖 LLM Runner — Mode Interactif");
  console.log("  Tape /help pour voir les commandes");
  console.log("═".repeat(48));
  console.log();

  const prompt = (): void => {
    rl.question("💬 > ", async (input) => {
      const trimmed = input.trim();

      if (!trimmed) {
        prompt();
        return;
      }

      // Handle commands
      if (trimmed.startsWith("/")) {
        const cmd = trimmed.slice(1).toLowerCase();

        switch (cmd) {
          case "help":
            printHelp();
            break;
          case "logs":
            printLogs(5);
            break;
          case "logs:all":
            printLogs();
            break;
          case "stats":
            printStats();
            break;
          case "clear":
            console.clear();
            break;
          case "exit":
          case "quit":
          case "q":
            console.log("\n👋 À bientôt!\n");
            rl.close();
            process.exit(0);
          default:
            console.log(`❓ Commande inconnue: /${cmd}. Tape /help pour l'aide.\n`);
        }

        prompt();
        return;
      }

      // Run LLM instruction
      try {
        await run(trimmed);
      } catch (err) {
        console.error(`❌ Erreur: ${err instanceof Error ? err.message : err}`);
      }

      console.log();
      prompt();
    });
  };

  prompt();
}
