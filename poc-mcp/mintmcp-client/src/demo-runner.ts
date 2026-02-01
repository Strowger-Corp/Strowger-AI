import { resolve, dirname } from "node:path";
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import {
  spawnGoogleCalendarServer,
  waitForServer,
  mcpFetch,
  log,
} from "./mcp-client.js";

interface McpEndpoint {
  path: string;
  method: string;
  description: string;
}

interface McpInfo {
  endpoints: McpEndpoint[];
  [key: string]: unknown;
}

interface CalendarList {
  items: { summary: string; id: string }[];
}

interface CalendarEvent {
  summary?: string;
  start?: { dateTime?: string; date?: string };
}

const ARTIFACTS_DIR = resolve(
  dirname(fileURLToPath(import.meta.url)),
  "..",
  "..",
  "artifacts",
);
const LOG_PATH = resolve(ARTIFACTS_DIR, "mintmcp-demo.log");

const lines: string[] = [];

function out(text: string): void {
  console.log(text);
  lines.push(text);
}

function separator(): void {
  out("============================================");
}

interface StepResult {
  name: string;
  ok: boolean;
}

async function runStep<T>(
  index: number,
  total: number,
  name: string,
  endpoint: string,
  summarize: (data: T) => string,
): Promise<StepResult> {
  out("");
  out(`--- Step ${index}/${total}: ${name} ---`);
  try {
    const data = await mcpFetch<T>(endpoint);
    const summary = summarize(data);
    out(`Status: OK`);
    out(summary);
    out(JSON.stringify(data, null, 2));
    return { name, ok: true };
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    out(`Status: ERROR`);
    out(`Error: ${msg}`);
    if (msg.includes("authentication") || msg.includes("token") || msg.includes("OAuth")) {
      out(`→ Run OAuth flow first. See poc-mcp/docs/poc-05-06-mintmcp-setup.md (Etape 3)`);
    }
    return { name, ok: false };
  }
}

async function main(): Promise<void> {
  const startTime = new Date().toISOString();

  separator();
  out("  MintMCP Demo Runner");
  out(`  Date: ${startTime}`);
  separator();

  log("demo", "spawning google-calendar-mcp server...");
  const server = spawnGoogleCalendarServer();

  try {
    await waitForServer(30_000);
    log("demo", "server ready");

    const results: StepResult[] = [];

    results.push(
      await runStep<McpInfo>(1, 3, "tools/list", "/mcp/info", (data) =>
        `Endpoints: ${data.endpoints?.length ?? "?"}`,
      ),
    );

    results.push(
      await runStep<CalendarList>(2, 3, "list_calendars", "/mcp/calendars", (data) =>
        `Calendars: ${data.items?.length ?? "?"}`,
      ),
    );

    results.push(
      await runStep<CalendarEvent[]>(
        3,
        3,
        "get_calendar_events (next 24h)",
        "/mcp/events/upcoming?maxResults=20",
        (data) => `Events: ${Array.isArray(data) ? data.length : "?"}`,
      ),
    );

    const passed = results.filter((r) => r.ok).length;
    out("");
    separator();
    out(`  Demo complete — ${passed}/${results.length} steps passed`);
    out(`  Log: poc-mcp/artifacts/mintmcp-demo.log`);
    separator();

    // Write log file
    mkdirSync(ARTIFACTS_DIR, { recursive: true });
    writeFileSync(LOG_PATH, lines.join("\n") + "\n", "utf-8");
    log("demo", `log written to ${LOG_PATH}`);

    process.exit(passed === results.length ? 0 : 1);
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    out("");
    out(`FATAL: ${msg}`);
    separator();

    mkdirSync(ARTIFACTS_DIR, { recursive: true });
    writeFileSync(LOG_PATH, lines.join("\n") + "\n", "utf-8");

    process.exit(1);
  } finally {
    server.kill();
  }
}

main();
