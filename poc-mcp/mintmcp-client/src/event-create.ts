import { spawnGoogleCalendarServer, waitForServer, mcpFetch, log } from "./mcp-client.js";

interface CreateEventParams {
  summary: string;
  description?: string;
  start: { dateTime: string }; // ISO 8601 dateTime
  end: { dateTime: string }; // ISO 8601 dateTime
  calendarId?: string; // Optional, defaults to primary calendar
  location?: string;
}

async function main(): Promise<void> {
  const args = process.argv.slice(2);
  
  if (args.length < 3) {
    console.error("Usage: tsx event-create.ts <summary> <start> <end> [description] [location] [calendarId]");
    console.error("Example: tsx event-create.ts 'Meeting' '2026-02-02T14:00:00+01:00' '2026-02-02T15:00:00+01:00' 'Team meeting' 'Office'");
    process.exit(1);
  }

  const summary = args[0];
  const start = args[1];
  const end = args[2];
  const description = args[3] || undefined;
  const location = args[4] || undefined;
  // Use the actual calendar ID (email) instead of "primary"
  const calendarId = args[5] || "amdounii.hamza@gmail.com";

  const proc = spawnGoogleCalendarServer();

  try {
    await new Promise<void>((resolve, reject) => {
      proc.once("spawn", resolve);
      proc.once("error", reject);
    });
    log("event-create", `server spawned pid=${proc.pid}`);

    await waitForServer();
    log("event-create", "server is ready");

    const eventData = {
      summary,
      start: { dateTime: start },
      end: { dateTime: end },
      calendarId, // Always include calendarId (defaults to "primary")
      ...(description && { description }),
      ...(location && { location }),
    };

    log("event-create", "creating event:", JSON.stringify(eventData, null, 2));

    const result = await mcpFetch("/mcp/events/create", "POST", { eventData });

    log("event-create", "event created successfully:");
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
