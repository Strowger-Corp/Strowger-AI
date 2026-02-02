import { spawn, type ChildProcess } from "node:child_process";
import { resolve } from "node:path";
import { writeFileSync, existsSync } from "node:fs";
import { config } from "dotenv";

// Load .env from project root
config({ path: resolve(import.meta.dirname!, "..", "..", "..", ".env") });

const BASE_URL = process.env.MCP_SERVER_URL || "http://localhost:3000";

function now(): string {
  return new Date().toISOString();
}

export function log(label: string, ...args: unknown[]): void {
  console.log(`[${now()}] [${label}]`, ...args);
}

export async function withTimeout<T>(promise: Promise<T>, ms: number, label: string): Promise<T> {
  return new Promise((resolve, reject) => {
    const t = setTimeout(() => reject(new Error(`Timeout ${label} after ${ms}ms`)), ms);
    promise
      .then((v) => { clearTimeout(t); resolve(v); })
      .catch((e) => { clearTimeout(t); reject(e); });
  });
}

export async function mcpFetch<T = unknown>(endpoint: string, method: "GET" | "POST" | "PUT" | "DELETE" = "GET", body?: object): Promise<T> {
  const url = `${BASE_URL}${endpoint}`;
  const opts: RequestInit = { method };
  if (body) {
    opts.headers = { "Content-Type": "application/json" };
    opts.body = JSON.stringify(body);
  }

  const res = await fetch(url, opts);
  if (!res.ok) {
    const errorText = await res.text();
    let errorMessage = `HTTP ${res.status} ${res.statusText} — ${url}`;
    try {
      const errorJson = JSON.parse(errorText);
      errorMessage += `\nError details: ${JSON.stringify(errorJson, null, 2)}`;
    } catch {
      errorMessage += `\nResponse: ${errorText}`;
    }
    throw new Error(errorMessage);
  }
  const json = await res.json() as Record<string, unknown>;

  // Handle { success, data } envelope or return raw response
  if ("success" in json && json.success === false) {
    const err = json.error as { message?: string } | undefined;
    throw new Error(err?.message || `Request failed: ${endpoint}`);
  }
  if ("success" in json && "data" in json) {
    return json.data as T;
  }
  return json as T;
}

export function spawnGoogleCalendarServer(): ChildProcess {
  const clientId = process.env.GOOGLE_CLIENT_ID;
  const clientSecret = process.env.GOOGLE_CLIENT_SECRET;

  if (!clientId || !clientSecret) {
    console.error(
      "[error] Missing GOOGLE_CLIENT_ID or GOOGLE_CLIENT_SECRET.\n" +
      "Copy .env.example to .env and fill in your credentials.\n" +
      "See poc-mcp/docs/poc-05-06-mintmcp-setup.md for setup instructions."
    );
    process.exit(1);
  }

  // Project root where token.json is located
  const projectRoot = resolve(import.meta.dirname!, "..", "..", "..");
  const tokenPath = resolve(projectRoot, "token.json");

  // Write token from env if GOOGLE_OAUTH_TOKEN is set and token.json doesn't exist
  const tokenFromEnv = process.env.GOOGLE_OAUTH_TOKEN;
  if (tokenFromEnv && !existsSync(tokenPath)) {
    try {
      writeFileSync(tokenPath, tokenFromEnv, "utf-8");
      log("mcp-client", "token.json created from GOOGLE_OAUTH_TOKEN env variable");
    } catch (err) {
      console.error("[error] Failed to write token.json from env:", err);
    }
  }

  return spawn("npx", ["-y", "google-calendar-mcp"], {
    stdio: "inherit",
    shell: true,
    cwd: projectRoot,
    env: {
      ...process.env,
      GOOGLE_CLIENT_ID: clientId,
      GOOGLE_CLIENT_SECRET: clientSecret,
    },
  });
}

export async function waitForServer(timeoutMs = 30_000): Promise<void> {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(`${BASE_URL}/health`);
      if (res.ok) return;
    } catch { /* server not ready yet */ }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`Server not ready after ${timeoutMs}ms`);
}
