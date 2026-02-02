import { resolve } from "node:path";
import { config } from "dotenv";

config({ path: resolve(import.meta.dirname!, "..", "..", "..", ".env") });

const MCP_BASE_URL = process.env.MCP_SERVER_URL || "http://localhost:3000";

export interface McpEndpoint {
  path: string;
  method: string;
  description: string;
}

export interface ToolDefinition {
  name: string;
  description: string;
  endpoint: string;
  httpMethod: string;
  parameters: Record<string, unknown>;
}

const PARAM_HINTS: Record<string, Record<string, unknown>> = {
  "GET /mcp/calendars": {},
  "GET /mcp/events/upcoming": {
    calendarId: { type: "string", description: "Calendar ID (email or 'primary')" },
  },
  "POST /mcp/events/create": {
    summary: { type: "string", description: "Event title" },
    start: { type: "string", description: "Start datetime (ISO 8601)" },
    end: { type: "string", description: "End datetime (ISO 8601)" },
    calendarId: { type: "string", description: "Calendar ID" },
    description: { type: "string", description: "Event description" },
    location: { type: "string", description: "Event location" },
  },
  "DELETE /mcp/events/delete": {
    eventId: { type: "string", description: "Event ID to delete" },
    calendarId: { type: "string", description: "Calendar ID" },
  },
};

function endpointToToolName(ep: McpEndpoint): string {
  const parts = ep.path.replace("/mcp/", "").split("/");
  return parts.join("_");
}

export async function fetchMcpTools(): Promise<ToolDefinition[]> {
  const res = await fetch(`${MCP_BASE_URL}/mcp/info`);
  if (!res.ok) {
    throw new Error(`Failed to fetch /mcp/info: HTTP ${res.status}`);
  }
  const json = (await res.json()) as Record<string, unknown>;
  const data = ("data" in json ? json.data : json) as { endpoints?: McpEndpoint[] };
  const endpoints = data.endpoints || [];

  return endpoints.map((ep) => ({
    name: endpointToToolName(ep),
    description: ep.description,
    endpoint: ep.path,
    httpMethod: ep.method,
    parameters: PARAM_HINTS[`${ep.method} ${ep.path}`] || {},
  }));
}

export async function callMcpTool(
  tool: ToolDefinition,
  args: Record<string, string>,
): Promise<unknown> {
  let url = `${MCP_BASE_URL}${tool.endpoint}`;
  const method = tool.httpMethod as "GET" | "POST" | "PUT" | "DELETE";
  const opts: RequestInit = { method };

  if (method === "GET" || method === "DELETE") {
    const params = new URLSearchParams(args);
    if (params.toString()) url += `?${params}`;
  } else {
    opts.headers = { "Content-Type": "application/json" };
    opts.body = JSON.stringify(args);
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
