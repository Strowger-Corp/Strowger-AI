import { spawn, type ChildProcess } from "node:child_process";
import { resolve } from "node:path";
import { config } from "dotenv";

// Load .env from project root
config({ path: resolve(import.meta.dirname!, "..", "..", "..", ".env") });

function now(): string {
  return new Date().toISOString();
}

interface JsonRpcMessage {
  jsonrpc: string;
  id?: number;
  result?: unknown;
  error?: { message?: string; code?: number };
}

interface PendingRequest {
  resolve: (value: unknown) => void;
  reject: (reason: Error) => void;
}

export class McpStdioClient {
  private proc: ChildProcess;
  private nextId = 1;
  private pending = new Map<number, PendingRequest>();
  private buf = "";

  constructor(proc: ChildProcess) {
    this.proc = proc;
    proc.stdout!.on("data", (chunk: Buffer) => this.onData(chunk));
    proc.on("exit", (code, signal) => {
      const msg = new Error(`Server exited (code=${code}, signal=${signal})`);
      for (const { reject } of this.pending.values()) reject(msg);
      this.pending.clear();
    });
  }

  private onData(chunk: Buffer): void {
    this.buf += chunk.toString("utf8");
    let idx: number;
    while ((idx = this.buf.indexOf("\n")) !== -1) {
      const line = this.buf.slice(0, idx).replace(/\r$/, "");
      this.buf = this.buf.slice(idx + 1);
      if (!line) continue;
      let msg: JsonRpcMessage;
      try { msg = JSON.parse(line); } catch { continue; }
      if (msg && typeof msg.id !== "undefined") {
        const pending = this.pending.get(msg.id);
        if (!pending) continue;
        this.pending.delete(msg.id);
        if (msg.error) pending.reject(new Error(msg.error.message || "JSON-RPC error"));
        else pending.resolve(msg.result);
      }
    }
  }

  private write(payload: object): void {
    this.proc.stdin!.write(JSON.stringify(payload) + "\n", "utf8");
  }

  request(method: string, params?: object): Promise<unknown> {
    const id = this.nextId++;
    const payload = { jsonrpc: "2.0", id, method, ...(params ? { params } : {}) };
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.write(payload);
    });
  }

  notify(method: string, params?: object): void {
    this.write({ jsonrpc: "2.0", method, ...(params ? { params } : {}) });
  }

  kill(): void {
    try { this.proc.stdin!.end(); } catch {}
    setTimeout(() => { try { this.proc.kill("SIGTERM"); } catch {} }, 500);
    setTimeout(() => { try { this.proc.kill("SIGKILL"); } catch {} }, 2000);
  }
}

export function log(label: string, ...args: unknown[]): void {
  console.log(`[${now()}] [${label}]`, ...args);
}

export function withTimeout<T>(promise: Promise<T>, ms: number, label: string): Promise<T> {
  return new Promise((resolve, reject) => {
    const t = setTimeout(() => reject(new Error(`Timeout ${label} after ${ms}ms`)), ms);
    promise
      .then((v) => { clearTimeout(t); resolve(v); })
      .catch((e) => { clearTimeout(t); reject(e); });
  });
}

export function spawnGoogleCalendarServer(): ChildProcess {
  const clientId = process.env.GOOGLE_CLIENT_ID;
  const clientSecret = process.env.GOOGLE_CLIENT_SECRET;

  if (!clientId || !clientSecret) {
    console.error(
      "[error] Missing GOOGLE_CLIENT_ID or GOOGLE_CLIENT_SECRET.\n" +
      "Copy .env.example to .env and fill in your credentials.\n" +
      "See poc-mcp/docs/mintmcp-setup.md for setup instructions."
    );
    process.exit(1);
  }

  const npxCmd = process.platform === "win32" ? "npx.cmd" : "npx";
  return spawn(npxCmd, ["-y", "google-calendar-mcp"], {
    stdio: ["pipe", "pipe", "inherit"],
    env: {
      ...process.env,
      GOOGLE_CLIENT_ID: clientId,
      GOOGLE_CLIENT_SECRET: clientSecret,
    },
  });
}

export async function initializeClient(client: McpStdioClient): Promise<void> {
  const TIMEOUT = 15_000;

  const result = await withTimeout(
    client.request("initialize", {
      protocolVersion: "2024-11-05",
      capabilities: {},
      clientInfo: { name: "poc-mcp-mintmcp-client", version: "0.1.0" },
    }),
    TIMEOUT,
    "initialize"
  );
  log("mcp", "initialized", JSON.stringify(result, null, 2));
  client.notify("notifications/initialized");
}
