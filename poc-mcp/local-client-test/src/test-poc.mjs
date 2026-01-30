import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { spawn, spawnSync } from "node:child_process";

function now() {
  return new Date().toISOString();
}

function withTimeout(promise, ms, label) {
  return new Promise((resolve, reject) => {
    const t = setTimeout(() => reject(new Error(`Timeout ${label} after ${ms}ms`)), ms);
    promise.then((v) => { clearTimeout(t); resolve(v); })
           .catch((e) => { clearTimeout(t); reject(e); });
  });
}

class JsonRpcStdioClient {
  constructor(proc) {
    this.proc = proc;
    this.nextId = 1;
    this.pending = new Map();
    this.buf = "";

    proc.stdout.on("data", (chunk) => this.#onData(chunk));
    proc.on("exit", (code, signal) => {
      const msg = new Error(`Server exited (code=${code}, signal=${signal})`);
      for (const { reject } of this.pending.values()) reject(msg);
      this.pending.clear();
    });
  }

  #onData(chunk) {
    this.buf += chunk.toString("utf8");
    let idx;
    while ((idx = this.buf.indexOf("\n")) !== -1) {
      const line = this.buf.slice(0, idx).replace(/\r$/, "");
      this.buf = this.buf.slice(idx + 1);
      if (!line) continue;
      let msg;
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

  #write(payload) {
    const json = JSON.stringify(payload);
    this.proc.stdin.write(json + "\n", "utf8");
  }

  request(method, params) {
    const id = this.nextId++;
    const payload = { jsonrpc: "2.0", id, method, ...(params ? { params } : {}) };
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.#write(payload);
    });
  }

  notify(method, params) {
    const payload = { jsonrpc: "2.0", method, ...(params ? { params } : {}) };
    this.#write(payload);
  }
}

async function main() {
  const TIMEOUT = 10_000;

  const __filename = fileURLToPath(import.meta.url);
  const __dirname = path.dirname(__filename);
  const pocMcpDir = path.resolve(__dirname, "..", "..");
  const serverEntry = path.join(pocMcpDir, "local-server", "dist", "index.js");

  if (!fs.existsSync(serverEntry)) {
    console.log(`[${now()}] [client-test] server dist missing, building...`);
    const npmCmd = process.platform === "win32" ? "npm.cmd" : "npm";
    const build = spawnSync(npmCmd, ["run", "build"], {
      cwd: path.join(pocMcpDir, "local-server"),
      stdio: "inherit",
    });
    if (build.status !== 0) {
      console.error(`[${now()}] [client-test] FAIL: server build failed`);
      process.exitCode = 1;
      return;
    }
    if (!fs.existsSync(serverEntry)) {
      console.error(`[${now()}] [client-test] FAIL: server dist still missing`);
      process.exitCode = 1;
      return;
    }
  }

  console.log(
    `[${now()}] [client-test] starting MCP server via stdio: node ${serverEntry}`
  );

  const proc = spawn("node", [serverEntry], {
    stdio: ["pipe", "pipe", "inherit"],
    env: { ...process.env, MCP_DEBUG: "1", NODE_OPTIONS: "--trace-uncaught" },
  });
  const spawned = new Promise((resolve, reject) => {
    proc.once("spawn", resolve);
    proc.once("error", reject);
  });
  proc.on("spawn", () => {
    console.log(`[${now()}] [client-test] server spawned pid=${proc.pid}`);
  });
  proc.on("exit", (code, signal) => {
    console.error(`[${now()}] [client-test] server exited (code=${code}, signal=${signal})`);
  });
  proc.on("close", (code, signal) => {
    console.error(`[${now()}] [client-test] server closed (code=${code}, signal=${signal})`);
  });
  proc.stdin.on("error", (err) => {
    console.error(
      `[${now()}] [client-test] stdin error:`,
      err?.message ?? err,
      `(exitCode=${proc.exitCode ?? "null"})`
    );
  });
  if (proc.stderr) {
    proc.stderr.setEncoding("utf8");
    proc.stderr.on("data", (d) => process.stderr.write(`[server-stderr] ${d}`));
  }

  const client = new JsonRpcStdioClient(proc);

  try {
    await withTimeout(spawned, TIMEOUT, "spawn");
    await new Promise((resolve) => setTimeout(resolve, 100));
    const initResult = await withTimeout(
      client.request("initialize", {
        protocolVersion: "2024-11-05",
        capabilities: {},
        clientInfo: { name: "poc-mcp-local-client-test", version: "0.1.0" },
      }),
      TIMEOUT,
      "initialize"
    );
    console.log(`[${now()}] [client-test] initialize OK:`, JSON.stringify(initResult, null, 2));

    client.notify("notifications/initialized");

    const toolsList = await withTimeout(client.request("tools/list"), TIMEOUT, "tools/list");
    console.log(`[${now()}] [client-test] tools/list:`, JSON.stringify(toolsList, null, 2));

    const names = (toolsList?.tools || []).map((t) => t.name);
    if (!names.includes("health_ping")) {
      console.error(`[${now()}] [client-test] FAIL: health_ping not found`);
      process.exitCode = 1;
      return;
    }

    const pingRes = await withTimeout(
      client.request("tools/call", { name: "health_ping", arguments: {} }),
      TIMEOUT,
      "tools/call health_ping"
    );
    console.log(`[${now()}] [client-test] tools/call health_ping:`, JSON.stringify(pingRes, null, 2));

    if (!JSON.stringify(pingRes).includes("pong")) {
      console.error(`[${now()}] [client-test] FAIL: response does not contain 'pong'`);
      process.exitCode = 1;
      return;
    }

    console.log(`[${now()}] [client-test] SUCCESS ✅ (pong validated)`);
    process.exitCode = 0;
  } catch (e) {
    console.error(`[${now()}] [client-test] ERROR:`, e?.message ?? e);
    process.exitCode = 1;
  } finally {
    try { proc.stdin.end(); } catch {}
    setTimeout(() => { try { proc.kill("SIGTERM"); } catch {} }, 500);
    setTimeout(() => { try { proc.kill("SIGKILL"); } catch {} }, 2000);
  }
}

main();
