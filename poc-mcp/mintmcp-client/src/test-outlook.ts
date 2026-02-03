import { log } from "./mcp-client.js";

const MINTMCP_OUTLOOK_URL = "https://outlook-calendar.mintmcp.com/mcp";

interface McpInfo {
  endpoints?: Array<{ path: string; method: string }>;
  tools?: Array<{ name: string; description?: string }>;
  [key: string]: unknown;
}

async function testMintMCPOutlook(): Promise<void> {
  log("test", "Testing MintMCP Outlook Calendar connection...");
  log("test", `Endpoint: ${MINTMCP_OUTLOOK_URL}`);

  try {
    // Test 1: Try to connect and get info
    log("test", "\n--- Test 1: Connection test ---");
    const response = await fetch(MINTMCP_OUTLOOK_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        jsonrpc: "2.0",
        id: 1,
        method: "initialize",
        params: {
          protocolVersion: "2024-11-05",
          capabilities: {},
          clientInfo: {
            name: "poc-mcp-test-client",
            version: "0.1.0",
          },
        },
      }),
    });

    log("test", `Status: ${response.status} ${response.statusText}`);

    if (!response.ok) {
      const text = await response.text();
      log("test", `Response: ${text}`);
      throw new Error(`HTTP ${response.status}: ${text}`);
    }

    const initResult = await response.json();
    log("test", "Initialize result:", JSON.stringify(initResult, null, 2));

    // Test 2: List tools (might require auth)
    log("test", "\n--- Test 2: List tools ---");
    const toolsResponse = await fetch(MINTMCP_OUTLOOK_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        jsonrpc: "2.0",
        id: 2,
        method: "tools/list",
      }),
    });

    log("test", `Status: ${toolsResponse.status} ${toolsResponse.statusText}`);

    if (toolsResponse.ok) {
      const toolsResult = await toolsResponse.json();
      log("test", "Tools list:", JSON.stringify(toolsResult, null, 2));

      if (toolsResult.result?.tools) {
        const tools = toolsResult.result.tools as Array<{ name: string }>;
        log("test", `\n✅ Found ${tools.length} tools:`);
        tools.forEach((tool) => {
          log("test", `  - ${tool.name}`);
        });
      }
    } else {
      const errorText = await toolsResponse.text();
      log("test", `❌ Error listing tools: ${errorText}`);
      if (errorText.includes("authentication") || errorText.includes("401")) {
        log("test", "\n⚠️  Authentication required. This is expected.");
        log("test", "See poc-mcp/docs/poc-05-06-mintmcp-setup.md (section Erreurs courantes) for solutions.");
      }
    }

    log("test", "\n✅ Connection test completed");
  } catch (error) {
    const msg = error instanceof Error ? error.message : String(error);
    log("test", `\n❌ Error: ${msg}`);
    
    if (msg.includes("fetch failed") || msg.includes("ECONNREFUSED")) {
      log("test", "\n⚠️  Connection failed. Possible causes:");
      log("test", "  - Network issue");
      log("test", "  - MintMCP server down");
      log("test", "  - Firewall blocking the connection");
    }
    
    process.exitCode = 1;
  }
}

testMintMCPOutlook();
