import { appendFileSync, mkdirSync, existsSync } from "node:fs";
import { resolve, dirname } from "node:path";

export interface RunLog {
  timestamp: string;
  provider: string;
  model: string;
  instruction: string;
  toolsLoaded: number;
  toolSelected: string | null;
  toolArgs: Record<string, unknown> | null;
  mcpEndpoint: string | null;
  mcpResultCount: number | null;
  llmSummary: string | null;
  status: "success" | "error" | "no_tool";
  error?: string;
  durationMs: number;
}

const ARTIFACTS_DIR = resolve(import.meta.dirname!, "..", "..", "artifacts");
const LOG_FILE = resolve(ARTIFACTS_DIR, "llm-runner.log");
const JSON_LOG_FILE = resolve(ARTIFACTS_DIR, "llm-runner.jsonl");

function ensureDir(): void {
  if (!existsSync(ARTIFACTS_DIR)) {
    mkdirSync(ARTIFACTS_DIR, { recursive: true });
  }
}

function formatTimestamp(date: Date): string {
  return date.toISOString().replace("T", " ").replace("Z", "");
}

function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(2)}s`;
}

export function writeLog(log: RunLog): void {
  ensureDir();

  // ── Human-readable log ──
  const separator = "─".repeat(60);
  const lines = [
    "",
    separator,
    `📅 ${log.timestamp}`,
    `🤖 Provider: ${log.provider} (${log.model})`,
    `⏱️  Duration: ${formatDuration(log.durationMs)}`,
    `📊 Status: ${log.status.toUpperCase()}`,
    separator,
    `📝 Instruction:`,
    `   "${log.instruction}"`,
    "",
    `🔧 Tools loaded: ${log.toolsLoaded} endpoints`,
  ];

  if (log.toolSelected) {
    lines.push(`🎯 Tool selected: ${log.toolSelected}`);
    lines.push(`   Args: ${JSON.stringify(log.toolArgs, null, 2).split("\n").join("\n   ")}`);
    lines.push(`   Endpoint: ${log.mcpEndpoint}`);
    lines.push(`📦 MCP result: ${log.mcpResultCount} item(s)`);
  }

  if (log.llmSummary) {
    lines.push("");
    lines.push(`💬 LLM Summary:`);
    // Wrap long summaries
    const summaryLines = log.llmSummary.split("\n");
    for (const line of summaryLines) {
      lines.push(`   ${line}`);
    }
  }

  if (log.error) {
    lines.push("");
    lines.push(`❌ Error: ${log.error}`);
  }

  lines.push(separator);
  lines.push("");

  appendFileSync(LOG_FILE, lines.join("\n"), "utf-8");

  // ── JSON log (for programmatic access) ──
  appendFileSync(JSON_LOG_FILE, JSON.stringify(log) + "\n", "utf-8");
}

export function getLogPath(): string {
  return LOG_FILE;
}

export function getJsonLogPath(): string {
  return JSON_LOG_FILE;
}

export class RunLogger {
  private startTime: number;
  private log: Partial<RunLog>;

  constructor() {
    this.startTime = Date.now();
    this.log = {
      timestamp: formatTimestamp(new Date()),
      status: "success",
    };
  }

  setProvider(provider: string, model: string): void {
    this.log.provider = provider;
    this.log.model = model;
  }

  setInstruction(instruction: string): void {
    this.log.instruction = instruction;
  }

  setToolsLoaded(count: number): void {
    this.log.toolsLoaded = count;
  }

  setToolCall(toolName: string, args: Record<string, unknown>, endpoint: string): void {
    this.log.toolSelected = toolName;
    this.log.toolArgs = args;
    this.log.mcpEndpoint = endpoint;
  }

  setMcpResult(count: number): void {
    this.log.mcpResultCount = count;
  }

  setSummary(summary: string): void {
    this.log.llmSummary = summary;
  }

  setNoTool(): void {
    this.log.status = "no_tool";
    this.log.toolSelected = null;
  }

  setError(error: string): void {
    this.log.status = "error";
    this.log.error = error;
  }

  finish(): void {
    this.log.durationMs = Date.now() - this.startTime;
    writeLog(this.log as RunLog);
  }
}
