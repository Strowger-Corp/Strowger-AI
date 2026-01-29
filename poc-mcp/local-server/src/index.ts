import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";

const server = new McpServer({
  name: "poc-mcp-local-server",
  version: "0.1.0",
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
                {
                  ok: false,
                  error: `worldtimeapi non-OK (${res.status})`,
                  tz,
                },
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
  const transport = new StdioServerTransport();
  await server.connect(transport);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
