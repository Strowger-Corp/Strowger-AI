import { spawnGoogleCalendarServer, waitForServer, mcpFetch, log } from "./mcp-client.js";

interface DateTimeObject {
  dateTime: string;
  timeZone: string;
}

interface EventData {
  calendarId: string;
  summary: string;
  description?: string;
  location?: string;
  start: DateTimeObject;
  end: DateTimeObject;
}

async function main(): Promise<void> {
  const args = process.argv.slice(2);

  if (args.length < 3) {
    console.error("Usage: tsx event-create.ts <summary> <start> <end> [description] [location] [calendarId] [timeZone]");
    console.error("Example: tsx event-create.ts 'Meeting' '2026-02-02T14:00:00+01:00' '2026-02-02T15:00:00+01:00' 'Team meeting' 'Office'");
    process.exit(1);
  }

  const summary = args[0];
  const start = args[1];
  const end = args[2];
  const description = args[3] || undefined;
  const location = args[4] || undefined;
  const calendarId = args[5] || "rania.amri.pro@gmail.com";
  const timeZone = args[6] || "Africa/Tunis";

  const proc = spawnGoogleCalendarServer();

  try {
    await new Promise<void>((resolve, reject) => {
      proc.once("spawn", resolve);
      proc.once("error", reject);
    });
    log("event-create", `server spawned pid=${proc.pid}`);

    await waitForServer();
    log("event-create", "server is ready");

    // Build event data with proper Google Calendar API format
    const eventData: EventData = {
      calendarId,
      summary,
      start: { dateTime: start, timeZone },
      end: { dateTime: end, timeZone },
      ...(description && { description }),
      ...(location && { location }),
    };

    log("event-create", "creating event:", JSON.stringify(eventData, null, 2));

    // Wrap in eventData as expected by google-calendar-mcp API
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
