import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";

// ✅ IMPORTANT: never use console.log in stdio MCP server
const DEBUG = process.env.MCP_DEBUG === "1";
const log = (...args: any[]) => {
  if (DEBUG) console.error("[local-server]", ...args);
};

const server = new McpServer({
  name: "poc-mcp-local-server",
  version: "0.1.0",
});
log("boot");
log("stdin", {
  isTTY: process.stdin.isTTY,
  readable: process.stdin.readable,
  fd: (process.stdin as any).fd,
});

/**
 * Tool 1: health_ping
 */
server.tool("health_ping", {}, async () => {
  return {
    content: [
      {
        type: "text",
        text: JSON.stringify(
          { ok: true, message: "pong", ts: new Date().toISOString() },
          null,
          2
        ),
      },
    ],
  };
});

/**
 * Tool 2: get_time (external API: worldtimeapi.org)
 */
server.tool(
  "get_time",
  { tz: z.string().default("Africa/Tunis") },
  async ({ tz }) => {
    const url = `https://worldtimeapi.org/api/timezone/${encodeURIComponent(tz)}`;

    try {
      const res = await fetch(url, { method: "GET" });

      if (!res.ok) {
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify(
                { ok: false, error: `worldtimeapi non-OK (${res.status})`, tz },
                null,
                2
              ),
            },
          ],
        };
      }

      const data: any = await res.json();

      return {
        content: [
          {
            type: "text",
            text: JSON.stringify(
              {
                ok: true,
                tz,
                datetime: data.datetime,
                utc_offset: data.utc_offset,
              },
              null,
              2
            ),
          },
        ],
      };
    } catch (e: any) {
      return {
        content: [
          {
            type: "text",
            text: JSON.stringify(
              {
                ok: false,
                error: "worldtimeapi unreachable",
                detail: e?.message ?? String(e),
                tz,
              },
              null,
              2
            ),
          },
        ],
      };
    }
  }
);

async function main() {
  // log("starting..."); // ✅ ok (stderr)
  const transport = new StdioServerTransport();
  const prevOnError = transport.onerror;
  transport.onerror = (error) => {
    log("transport error", String(error));
    prevOnError?.(error);
  };
  const prevOnClose = transport.onclose;
  transport.onclose = () => {
    log("transport close");
    prevOnClose?.();
  };
  process.on("exit", (code) => log("process exit", code));
  process.on("uncaughtException", (err) => log("uncaughtException", String(err)));
  process.on("unhandledRejection", (err) => log("unhandledRejection", String(err)));
  await server.connect(transport);
  const prevOnMessage = transport.onmessage;
  transport.onmessage = (message: any) => {
    log("recv", JSON.stringify(message));
    prevOnMessage?.(message);
  };
  const prevSend = transport.send.bind(transport);
  transport.send = (message) => {
    log("send", JSON.stringify(message));
    return prevSend(message);
  };
  log("connected");
  // Keep the process alive until the transport closes.
  const keepAlive = setInterval(() => {}, 1 << 30);
  await new Promise<void>((resolve) => {
    const onclose = transport.onclose;
    transport.onclose = () => {
      onclose?.();
      clearInterval(keepAlive);
      resolve();
    };
  });
  // log("connected (waiting for client)"); // ✅ ok (stderr)
}

main().catch((err) => {
  console.error("[local-server] fatal:", err);
  process.exit(1);
});
