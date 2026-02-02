import { resolve } from "node:path";
import { config } from "dotenv";

config({ path: resolve(import.meta.dirname!, "..", "..", "..", ".env") });

const MCP_BASE_URL = process.env.MCP_SERVER_URL || "http://localhost:3000";

export interface McpEndpoint {
  path: string;
  method: string;
  description: string;
  parameters?: { name: string; type: string; required?: boolean }[];
}

export interface ToolDefinition {
  name: string;
  description: string;
  endpoint: string;
  httpMethod: string;
  parameters: Record<string, unknown>;
  bodyWrapper?: string;
}

const PARAM_HINTS: Record<string, Record<string, unknown>> = {
  "GET /calendars": {},
  "GET /events/upcoming": {
    calendarId: { type: "string", description: "Calendar ID (email or 'primary')" },
  },
  "POST /events/create": {
    summary: { type: "string", description: "Event title" },
    start: { type: "string", description: "Start datetime (ISO 8601)" },
    end: { type: "string", description: "End datetime (ISO 8601)" },
    calendarId: { type: "string", description: "Calendar ID" },
    description: { type: "string", description: "Event description" },
    location: { type: "string", description: "Event location" },
  },
  "DELETE /events/delete": {
    eventId: { type: "string", description: "Event ID to delete" },
    calendarId: { type: "string", description: "Calendar ID" },
  },
};

function endpointToToolName(ep: McpEndpoint): string {
  return ep.path.replace(/^\//, "").replace(/\//g, "_");
}

export async function fetchMcpTools(): Promise<ToolDefinition[]> {
  const res = await fetch(`${MCP_BASE_URL}/mcp/info`);
  if (!res.ok) {
    throw new Error(`Failed to fetch /mcp/info: HTTP ${res.status}`);
  }
  const json = (await res.json()) as Record<string, unknown>;
  const data = ("data" in json ? json.data : json) as { endpoints?: McpEndpoint[] };
  const endpoints = data.endpoints || [];

  return endpoints.map((ep) => {
    const wrapper = (ep.method === "POST" || ep.method === "PUT" || ep.method === "DELETE")
      ? ep.parameters?.find((p) => p.type !== "string" && p.type !== "number")?.name
      : undefined;
    return {
      name: endpointToToolName(ep),
      description: ep.description,
      endpoint: ep.path,
      httpMethod: ep.method,
      parameters: PARAM_HINTS[`${ep.method} ${ep.path}`] || {},
      bodyWrapper: wrapper,
    };
  });
}

function transformEventArgs(args: Record<string, string>): Record<string, unknown> {
  const result: Record<string, unknown> = { ...args };
  // Google Calendar API expects start/end as { dateTime: "..." }
  if (args.start) result.start = { dateTime: args.start };
  if (args.end) result.end = { dateTime: args.end };
  return result;
}

export async function callMcpTool(
  tool: ToolDefinition,
  args: Record<string, string>,
): Promise<unknown> {
  let url = `${MCP_BASE_URL}/mcp${tool.endpoint}`;
  const method = tool.httpMethod as "GET" | "POST" | "PUT" | "DELETE";
  const opts: RequestInit = { method };

  if (method === "GET" || method === "DELETE") {
    const params = new URLSearchParams(args);
    if (params.toString()) url += `?${params}`;
  } else {
    opts.headers = { "Content-Type": "application/json" };
    // Transform args for event creation (wrap dates)
    const transformedArgs = tool.name.includes("events_create") || tool.name.includes("events_update")
      ? transformEventArgs(args)
      : args;
    const body = tool.bodyWrapper ? { [tool.bodyWrapper]: transformedArgs } : { eventData: transformedArgs };
    opts.body = JSON.stringify(body);
  }

  const res = await fetch(url, opts);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`MCP call failed: HTTP ${res.status} — ${text}`);
  }
  const json = (await res.json()) as Record<string, unknown>;
  if ("success" in json && "data" in json) return json.data;
  return json;
}

export function getMcpBaseUrl(): string {
  return MCP_BASE_URL;
}
