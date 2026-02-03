import { spawnGoogleCalendarServer, waitForServer, mcpFetch, log } from "./mcp-client.js";

async function main(): Promise<void> {
  const args = process.argv.slice(2);
  
  if (args.length < 2) {
    console.error("Usage: tsx event-delete.ts <eventId> <calendarId>");
    console.error("Example: tsx event-delete.ts '29ri86ps7cvfpbtv8niem7i0d6' 'amdounii.hamza@gmail.com'");
    process.exit(1);
  }

  const [eventId, calendarId] = args;

  const proc = spawnGoogleCalendarServer();

  try {
    await new Promise<void>((resolve, reject) => {
      proc.once("spawn", resolve);
      proc.once("error", reject);
    });
    log("event-delete", `server spawned pid=${proc.pid}`);

    await waitForServer();
    log("event-delete", "server is ready");

    log("event-delete", `deleting event ${eventId} from calendar ${calendarId}`);

    const result = await mcpFetch(`/mcp/events/delete?eventId=${eventId}&calendarId=${calendarId}`, "DELETE");

    log("event-delete", "event deleted successfully:");
    console.log(JSON.stringify(result, null, 2));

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
