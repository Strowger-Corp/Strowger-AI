import { spawnGoogleCalendarServer, waitForServer, mcpFetch, log } from "./mcp-client.js";

async function main(): Promise<void> {
  const proc = spawnGoogleCalendarServer();

  try {
    await new Promise<void>((resolve, reject) => {
      proc.once("spawn", resolve);
      proc.once("error", reject);
    });
    log("calendar-list", `server spawned pid=${proc.pid}`);

    await waitForServer();
    log("calendar-list", "server is ready");

    const calendars = await mcpFetch("/mcp/calendars");

    log("calendar-list", "result:");
    console.log(JSON.stringify(calendars, null, 2));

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
