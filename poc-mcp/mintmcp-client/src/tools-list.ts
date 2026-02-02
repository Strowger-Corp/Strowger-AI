import { spawnGoogleCalendarServer, waitForServer, mcpFetch, log } from "./mcp-client.js";

interface McpTool {
  name: string;
  description?: string;
}

async function main(): Promise<void> {
  const proc = spawnGoogleCalendarServer();

  try {
    await new Promise<void>((resolve, reject) => {
      proc.once("spawn", resolve);
      proc.once("error", reject);
    });
    log("tools-list", `server spawned pid=${proc.pid}`);

    await waitForServer();
    log("tools-list", "server is ready");

    const info = await mcpFetch<{ endpoints?: { path: string; method: string; description: string }[] }>("/mcp/info");
    const tools: McpTool[] = (info?.endpoints || []).map((ep) => ({
      name: `${ep.method} ${ep.path}`,
      description: ep.description,
    }));

    log("tools-list", `found ${tools.length} endpoints:`);
    console.log(JSON.stringify(tools, null, 2));

    process.exitCode = 0;
  } catch (e: unknown) {
    const msg = e instanceof Error ? e.message : String(e);
    console.error(`[error] ${msg}`);
    process.exitCode = 1;
  } finally {
    try { proc.kill(); } catch {}
  }
}

main();
