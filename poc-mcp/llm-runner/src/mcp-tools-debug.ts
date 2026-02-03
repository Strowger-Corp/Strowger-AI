import { spawn, type ChildProcess } from "node:child_process";
import { resolve } from "node:path";
import { getConfig } from "./config.js";

const config = getConfig();

export interface MCPTool {
  name: string;
  description: string;
  parameters?: Record<string, unknown>;
}

export interface MCPCallResult {
  success: boolean;
  data?: unknown;
  error?: string;
}

let serverProcess: ChildProcess | null = null;

export async function startMCPServer(): Promise<void> {
  if (serverProcess) return;

  const projectRoot = resolve(import.meta.dirname!, "..", "..", "..");

  serverProcess = spawn("npx", ["-y", "google-calendar-mcp"], {
    stdio: "pipe",
    shell: true,
    cwd: projectRoot,
    env: {
      ...process.env,
      GOOGLE_CLIENT_ID: process.env.GOOGLE_CLIENT_ID,
      GOOGLE_CLIENT_SECRET: process.env.GOOGLE_CLIENT_SECRET,
    },
  });

  // Wait for server to be ready
  const maxWait = 30000;
  const start = Date.now();

  while (Date.now() - start < maxWait) {
    try {
      const res = await fetch(`${config.mcpServerUrl}/health`);
      if (res.ok) {
        console.log("[mcp] Server ready");
        return;
      }
    } catch {
      // Not ready yet
    }
    await new Promise(r => setTimeout(r, 500));
  }

  throw new Error("MCP server failed to start");
}

export async function stopMCPServer(): Promise<void> {
  if (serverProcess) {
    serverProcess.kill();
    serverProcess = null;
  }
}

export async function listTools(): Promise<MCPTool[]> {
  const res = await fetch(`${config.mcpServerUrl}/mcp/info`);
  const data = await res.json() as { endpoints?: Array<{ path: string; method: string; description: string }> };

  return (data.endpoints || []).map(ep => ({
    name: `${ep.method}:${ep.path}`,
    description: ep.description,
  }));
}

export async function callTool(toolName: string, params: Record<string, unknown>): Promise<MCPCallResult> {
  // Parse tool name (format: "METHOD:/path")
  const [method, path] = toolName.split(":");

  let url = `${config.mcpServerUrl}/mcp${path}`;
  const options: RequestInit = {
    method: method || "GET",
    headers: { "Content-Type": "application/json" },
  };

  // Special handling for event creation - calendarId as query param
  if (path === "/events/create" && params.calendarId) {
    url += `?calendarId=${encodeURIComponent(params.calendarId as string)}`;
    
    // Remove calendarId from body params and send only the resource
    const { calendarId, resource, ...rest } = params;
    
    if (method === "POST" || method === "PUT") {
      // If there's a resource object, send it directly
      // Otherwise send the remaining params
      const bodyContent = resource || rest;
      options.body = JSON.stringify(bodyContent);
      
      console.log(`[mcp-tools] DEBUG - URL: ${url}`);
      console.log(`[mcp-tools] DEBUG - Body:`, JSON.stringify(bodyContent, null, 2));
    }
  } else if (method === "POST" || method === "PUT") {
    options.body = JSON.stringify(params);
  }

  try {
    const res = await fetch(url, options);
    const data = await res.json() as { success: boolean; data?: unknown; error?: { message: string } };

    if (data.success === false) {
      console.log(`[mcp-tools] DEBUG - Error response:`, JSON.stringify(data, null, 2));
      return { success: false, error: data.error?.message || "Unknown error" };
    }

    return { success: true, data: data.data || data };
  } catch (error) {
    console.log(`[mcp-tools] DEBUG - Exception:`, error);
    return { success: false, error: String(error) };
  }
}