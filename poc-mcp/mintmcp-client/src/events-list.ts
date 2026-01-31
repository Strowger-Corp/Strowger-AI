import { McpStdioClient, spawnGoogleCalendarServer, initializeClient, withTimeout, log } from "./mcp-client.js";

async function main(): Promise<void> {
  const proc = spawnGoogleCalendarServer();
  const client = new McpStdioClient(proc);

  try {
    await new Promise<void>((resolve, reject) => {
      proc.once("spawn", resolve);
      proc.once("error", reject);
    });
    log("events-list", `server spawned pid=${proc.pid}`);

    await new Promise((r) => setTimeout(r, 200));
    await initializeClient(client);

    const now = new Date();
    const weekLater = new Date(now.getTime() + 7 * 24 * 60 * 60 * 1000);

    const result = await withTimeout(
      client.request("tools/call", {
        name: "list-events",
        arguments: {
          timeMin: now.toISOString(),
          timeMax: weekLater.toISOString(),
          maxResults: 20,
          singleEvents: true,
          orderBy: "startTime",
        },
      }),
      15_000,
      "list-events"
    );

    log("events-list", "result:");
    console.log(JSON.stringify(result, null, 2));

    process.exitCode = 0;
  } catch (e: unknown) {
    const msg = e instanceof Error ? e.message : String(e);
    console.error(`[error] ${msg}`);
    process.exitCode = 1;
  } finally {
    client.kill();
  }
}

main();
