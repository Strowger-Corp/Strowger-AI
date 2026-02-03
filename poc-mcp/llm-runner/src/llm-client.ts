import OpenAI from "openai";
import { GoogleGenerativeAI, SchemaType } from "@google/generative-ai";
import { HfInference } from "@huggingface/inference";
import { getConfig } from "./config.js";
import { listTools, callTool, type MCPTool } from "./mcp-tools.js";

const config = getConfig();

// Convert MCP tools to OpenAI tool format
function formatToolsForOpenAI(tools: MCPTool[]): OpenAI.Chat.Completions.ChatCompletionTool[] {
  return tools.map(tool => ({
    type: "function" as const,
    function: {
      name: tool.name.replace(/[^a-zA-Z0-9_]/g, "_"),
      description: tool.description,
      parameters: {
        type: "object",
        properties: {},
      },
    },
  }));
}

// Convert MCP tools to Gemini tool format
function formatToolsForGemini(tools: MCPTool[]) {
  return [{
    functionDeclarations: tools.map(tool => ({
      name: tool.name.replace(/[^a-zA-Z0-9_]/g, "_"),
      description: tool.description,
      parameters: {
        type: SchemaType.OBJECT,
        properties: {},
      },
    })),
  }];
}

// Format tools for Llama 3 prompt
function formatToolsForLlama(tools: MCPTool[]): string {
  return tools.map(tool => {
    const name = tool.name.replace(/[^a-zA-Z0-9_]/g, "_");
    return `- ${name}: ${tool.description}`;
  }).join("\n");
}

export async function processWithLLM(instruction: string): Promise<string> {
  const tools = await listTools();
  console.log(`[llm] Available tools: ${tools.length}`);

  if (config.llmProvider === "gemini") {
    return processWithGemini(instruction, tools);
  } else if (config.llmProvider === "huggingface") {
    return processWithHuggingFace(instruction, tools);
  } else {
    return processWithOpenAI(instruction, tools);
  }
}

async function processWithOpenAI(instruction: string, tools: MCPTool[]): Promise<string> {
  const client = new OpenAI({ apiKey: config.openaiApiKey });

  const formattedTools = formatToolsForOpenAI(tools);

  console.log("[llm] Sending request to OpenAI GPT-4...");

  const response = await client.chat.completions.create({
    model: "gpt-4o",
    messages: [
      { role: "user", content: instruction },
    ],
    tools: formattedTools,
    tool_choice: "auto",
  });

  const message = response.choices[0].message;

  // Check for tool calls
  if (message.tool_calls && message.tool_calls.length > 0) {
    for (const toolCall of message.tool_calls) {
      console.log(`[llm] Tool invoked: ${toolCall.function.name}`);

      // Find original tool name
      const originalTool = tools.find(t =>
        t.name.replace(/[^a-zA-Z0-9_]/g, "_") === toolCall.function.name
      );

      if (originalTool) {
        const args = JSON.parse(toolCall.function.arguments || "{}");
        const result = await callTool(originalTool.name, args);
        console.log(`[mcp] Tool result:`, result.success ? "success" : result.error);

        // Continue with tool result
        const followUp = await client.chat.completions.create({
          model: "gpt-4o",
          messages: [
            { role: "user", content: instruction },
            message,
            {
              role: "tool",
              tool_call_id: toolCall.id,
              content: JSON.stringify(result.data || result.error),
            },
          ],
        });

        return followUp.choices[0].message.content || "No response";
      }
    }
  }

  return message.content || "No response generated";
}

async function processWithGemini(instruction: string, tools: MCPTool[]): Promise<string> {
  const genAI = new GoogleGenerativeAI(config.geminiApiKey!);

  const model = genAI.getGenerativeModel({
    model: "gemini-2.0-flash",
    tools: formatToolsForGemini(tools),
  });

  console.log("[llm] Sending request to Google Gemini...");

  const chat = model.startChat();
  const result = await chat.sendMessage(instruction);
  const response = result.response;

  // Check for function calls
  const functionCalls = response.functionCalls();

  if (functionCalls && functionCalls.length > 0) {
    for (const fc of functionCalls) {
      console.log(`[llm] Tool invoked: ${fc.name}`);

      // Find original tool name
      const originalTool = tools.find(t =>
        t.name.replace(/[^a-zA-Z0-9_]/g, "_") === fc.name
      );

      if (originalTool) {
        const mcpResult = await callTool(originalTool.name, fc.args as Record<string, unknown>);
        console.log(`[mcp] Tool result:`, mcpResult.success ? "success" : mcpResult.error);

        // Send function response back to Gemini
        const followUp = await chat.sendMessage([{
          functionResponse: {
            name: fc.name,
            response: { result: mcpResult.data || mcpResult.error },
          },
        }]);

        return followUp.response.text();
      }
    }
  }

  return response.text() || "No response generated";
}

async function processWithHuggingFace(instruction: string, tools: MCPTool[]): Promise<string> {
  const hf = new HfInference(config.huggingfaceApiKey);
  
  // @ts-ignore
  if (hf.apiRoot) {
    // @ts-ignore
    hf.apiRoot = "https://router.huggingface.co";
  }

  const toolsDescription = formatToolsForLlama(tools);

  // ÉTAPE 1: Détection de l'intention et sélection de l'outil
  const intentSystemPrompt = `Tu es un assistant intelligent qui analyse les demandes des utilisateurs concernant leur calendrier Google.

Outils disponibles:
${toolsDescription}

Ta tâche: Identifier quel outil utiliser pour répondre à la demande.

Réponds UNIQUEMENT dans ce format:
TOOL_CALL: nom_de_l_outil

Exemples:
- "Liste mes calendriers" → TOOL_CALL: GET__calendars
- "Crée un événement" → TOOL_CALL: POST__events_create
- "Quels sont mes événements demain?" → TOOL_CALL: GET__events_list

Important: Réponds UNIQUEMENT avec "TOOL_CALL: " suivi du nom de l'outil, rien d'autre.`;

  console.log("[llm] Sending request to Hugging Face (Llama 3) - Step 1: Intent Detection...");

  try {
    // Step 1: Detect intent and select tool
    const intentResponse = await hf.chatCompletion({
      model: "meta-llama/Llama-3.1-8B-Instruct",
      messages: [
        { role: "system", content: intentSystemPrompt },
        { role: "user", content: instruction },
      ],
      max_tokens: 100,
    });

    const intentContent = intentResponse.choices[0].message.content || "";
    console.log(`[llm] Intent detected: ${intentContent.substring(0, 100)}`);

    // Check if the model wants to call a tool
    const toolCallMatch = intentContent.match(/TOOL_CALL:\s*(\S+)/);

    if (!toolCallMatch) {
      // No tool needed, respond directly
      return intentContent;
    }

    const toolName = toolCallMatch[1];
    console.log(`[llm] Tool selected: ${toolName}`);

    // Find the original tool
    const originalTool = tools.find(t =>
      t.name.replace(/[^a-zA-Z0-9_]/g, "_") === toolName
    );

    if (!originalTool) {
      return `Désolé, je n'ai pas trouvé l'outil ${toolName}.`;
    }

    // ÉTAPE 2: Extraction des paramètres si nécessaire
    let params: Record<string, unknown> = {};

    if (toolName.includes("POST__events_create")) {
      console.log("[llm] Step 2: Parameter Extraction for event creation...");
      params = await extractEventParamsWithLLM(hf, instruction);
    } else if (toolName.includes("GET__events")) {
      // Handle both GET__events and GET__events_list
      console.log("[llm] Step 2: Parameter Extraction for event listing...");
      params = await extractEventListParamsWithLLM(hf, instruction);
    } else if (toolName.includes("DELETE__events_delete")) {
      console.log("[llm] Step 2: Parameter Extraction for event deletion...");
      params = await extractEventDeleteParamsWithLLM(hf, instruction);
    } else if (toolName.includes("PUT__events_update")) {
      console.log("[llm] Step 2: Parameter Extraction for event update...");
      params = await extractEventUpdateParamsWithLLM(hf, instruction);
    }

    // Call the tool with extracted parameters
    console.log(`[llm] Calling tool with params:`, JSON.stringify(params, null, 2));
    const mcpResult = await callTool(originalTool.name, params);
    console.log(`[mcp] Tool result:`, mcpResult.success ? "success" : mcpResult.error);

    // ÉTAPE 3: Formatage de la réponse
    const summarySystemPrompt = `Tu es un assistant utile qui présente les résultats de manière claire et concise en français.
Ne mentionne pas les détails techniques. Présente les informations de manière naturelle et conviviale.`;

    const summaryResponse = await hf.chatCompletion({
      model: "meta-llama/Llama-3.1-8B-Instruct",
      messages: [
        { role: "system", content: summarySystemPrompt },
        { role: "user", content: `Demande originale: "${instruction}"\n\nRésultat de l'action:\n${JSON.stringify(mcpResult.success ? mcpResult.data : mcpResult.error, null, 2)}\n\nRésume ce résultat de manière conviviale pour l'utilisateur.` },
      ],
      max_tokens: 1000,
    });

    return summaryResponse.choices[0].message.content || "Action effectuée avec succès.";

  } catch (error: any) {
    if (error.message?.includes('api-inference.huggingface.co')) {
      console.log("[llm] Fallback to direct fetch with new endpoint...");
      return await processWithHuggingFaceDirect(instruction, tools);
    }
    throw error;
  }
}

// Extract event creation parameters using LLM
async function extractEventParamsWithLLM(
  hf: HfInference,
  instruction: string
): Promise<Record<string, unknown>> {
  // First, get available calendars
  const calendarsResult = await callTool("GET:/calendars", {});
  
  console.log(`[llm] Calendars result:`, JSON.stringify(calendarsResult, null, 2));
  
  let calendarId = "";
  
  // Check different possible response structures
  if (calendarsResult.success) {
    let calendars: any[] = [];
    
    // Case 1: data is directly an array
    if (Array.isArray(calendarsResult.data)) {
      calendars = calendarsResult.data;
    }
    // Case 2: data has a calendars property
    else if (calendarsResult.data && typeof calendarsResult.data === 'object') {
      const dataObj = calendarsResult.data as any;
      if (Array.isArray(dataObj.calendars)) {
        calendars = dataObj.calendars;
      } else if (Array.isArray(dataObj.items)) {
        calendars = dataObj.items;
      }
    }
    
    console.log(`[llm] Found ${calendars.length} calendars`);
    
    if (calendars.length > 0) {
      // Try to find owner calendar first
      const ownerCalendar = calendars.find((cal: any) => 
        cal.accessRole === "owner" || cal.accessRole === "OWNER"
      );
      
      // If not found, try primary
      const primaryCalendar = calendars.find((cal: any) => 
        cal.primary === true
      );
      
      // If still not found, take the first calendar with write access
      const writableCalendar = calendars.find((cal: any) => 
        cal.accessRole === "owner" || 
        cal.accessRole === "writer" ||
        cal.accessRole === "OWNER" ||
        cal.accessRole === "WRITER"
      );
      
      const selectedCalendar = ownerCalendar || primaryCalendar || writableCalendar || calendars[0];
      
      if (selectedCalendar) {
        calendarId = selectedCalendar.id;
        console.log(`[llm] Selected calendar: ${selectedCalendar.summary || selectedCalendar.id} (${selectedCalendar.accessRole})`);
      }
    }
  }

  if (!calendarId) {
    console.error(`[llm] Calendar search failed. Full response:`, JSON.stringify(calendarsResult, null, 2));
    throw new Error("Impossible de trouver un calendrier approprié");
  }

  // Use LLM to extract event parameters
  const extractionPrompt = `Tu es un extracteur de paramètres pour la création d'événements de calendrier.

Date actuelle: ${new Date().toLocaleDateString('fr-FR', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}
Heure actuelle: ${new Date().toLocaleTimeString('fr-FR')}

Demande de l'utilisateur: "${instruction}"

Extrait les informations suivantes et réponds UNIQUEMENT en JSON valide (sans texte avant ou après):

{
  "summary": "titre de l'événement extrait de la demande",
  "startDate": "date au format YYYY-MM-DD",
  "startTime": "heure de début au format HH:MM",
  "endTime": "heure de fin au format HH:MM (1 heure après le début par défaut)"
}

Règles:
- "demain" = ${new Date(Date.now() + 86400000).toISOString().split('T')[0]}
- "aujourd'hui" = ${new Date().toISOString().split('T')[0]}
- Si l'heure de fin n'est pas spécifiée, ajoute 1 heure à l'heure de début
- Les mois en français: janvier=01, février=02, mars=03, avril=04, mai=05, juin=06, juillet=07, août=08, septembre=09, octobre=10, novembre=11, décembre=12

Réponds UNIQUEMENT avec le JSON, sans texte supplémentaire.`;

  const extractionResponse = await hf.chatCompletion({
    model: "meta-llama/Llama-3.1-8B-Instruct",
    messages: [
      { role: "system", content: "Tu es un extracteur de paramètres. Réponds UNIQUEMENT en JSON valide." },
      { role: "user", content: extractionPrompt },
    ],
    max_tokens: 300,
  });

  const extractedContent = extractionResponse.choices[0].message.content || "{}";
  console.log(`[llm] Raw extraction: ${extractedContent}`);

  // Clean and parse JSON
  let cleanJson = extractedContent.trim();
  cleanJson = cleanJson.replace(/```json\n?/g, '').replace(/```\n?/g, '');
  cleanJson = cleanJson.replace(/^[^{]*({.*})[^}]*$/s, '$1');

  let extracted: any;
  try {
    extracted = JSON.parse(cleanJson);
  } catch (e) {
    console.error(`[llm] Failed to parse JSON: ${cleanJson}`);
    throw new Error("Impossible d'extraire les paramètres de l'événement");
  }

  // Build event parameters
  // Google Calendar expects local datetime when timeZone is specified, not UTC
  const startDateTimeStr = `${extracted.startDate}T${extracted.startTime}:00`;
  const endDateTimeStr = `${extracted.startDate}T${extracted.endTime}:00`;

  // The google-calendar-mcp server expects data wrapped in 'eventData' object
  return {
    eventData: {
      calendarId: calendarId,
      summary: extracted.summary,
      start: {
        dateTime: startDateTimeStr,
        timeZone: "Africa/Tunis"
      },
      end: {
        dateTime: endDateTimeStr,
        timeZone: "Africa/Tunis"
      }
    }
  };
}

// Extract event listing parameters using LLM
async function extractEventListParamsWithLLM(
  hf: HfInference,
  instruction: string
): Promise<Record<string, unknown>> {
  // Get available calendars
  const calendarsResult = await callTool("GET:/calendars", {});
  
  let calendarId = "";
  
  if (calendarsResult.success) {
    let calendars: any[] = [];
    
    if (Array.isArray(calendarsResult.data)) {
      calendars = calendarsResult.data;
    } else if (calendarsResult.data && typeof calendarsResult.data === 'object') {
      const dataObj = calendarsResult.data as any;
      if (Array.isArray(dataObj.calendars)) {
        calendars = dataObj.calendars;
      } else if (Array.isArray(dataObj.items)) {
        calendars = dataObj.items;
      }
    }
    
    if (calendars.length > 0) {
      const primaryCalendar = calendars.find((cal: any) => 
        cal.accessRole === "owner" || cal.primary === true
      ) || calendars[0];
      
      if (primaryCalendar) {
        calendarId = primaryCalendar.id;
      }
    }
  }

  // Extract date range
  const today = new Date();
  const tomorrow = new Date(today);
  tomorrow.setDate(tomorrow.getDate() + 1);

  let timeMin = today.toISOString();
  let timeMax = new Date(today.getTime() + 7 * 24 * 60 * 60 * 1000).toISOString(); // Default: next 7 days

  if (instruction.toLowerCase().includes('demain')) {
    timeMin = tomorrow.toISOString();
    const dayAfterTomorrow = new Date(tomorrow);
    dayAfterTomorrow.setDate(dayAfterTomorrow.getDate() + 1);
    timeMax = dayAfterTomorrow.toISOString();
  } else if (instruction.toLowerCase().includes("aujourd'hui")) {
    const endOfDay = new Date(today);
    endOfDay.setHours(23, 59, 59);
    timeMax = endOfDay.toISOString();
  }

  return {
    calendarId: calendarId,
    timeMin: timeMin,
    timeMax: timeMax,
    maxResults: 10
  };
}

// Extract event deletion parameters using LLM
async function extractEventDeleteParamsWithLLM(
  hf: HfInference,
  instruction: string
): Promise<Record<string, unknown>> {
  // First, get available calendars
  const calendarsResult = await callTool("GET:/calendars", {});
  
  let calendarId = "";
  
  if (calendarsResult.success) {
    let calendars: any[] = [];
    
    if (Array.isArray(calendarsResult.data)) {
      calendars = calendarsResult.data;
    } else if (calendarsResult.data && typeof calendarsResult.data === 'object') {
      const dataObj = calendarsResult.data as any;
      if (Array.isArray(dataObj.calendars)) {
        calendars = dataObj.calendars;
      } else if (Array.isArray(dataObj.items)) {
        calendars = dataObj.items;
      }
    }
    
    if (calendars.length > 0) {
      const primaryCalendar = calendars.find((cal: any) => 
        cal.accessRole === "owner" || cal.primary === true
      ) || calendars[0];
      
      if (primaryCalendar) {
        calendarId = primaryCalendar.id;
        console.log(`[llm] Selected calendar: ${primaryCalendar.summary || primaryCalendar.id}`);
      }
    }
  }

  if (!calendarId) {
    throw new Error("Impossible de trouver un calendrier approprié");
  }

  // Extract event details from instruction
  const extractionPrompt = `Tu es un extracteur de paramètres pour la recherche d'événements de calendrier.

Date actuelle: ${new Date().toLocaleDateString('fr-FR', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}

Demande de l'utilisateur: "${instruction}"

Extrait les informations suivantes et réponds UNIQUEMENT en JSON valide (sans texte avant ou après):

{
  "summary": "titre de l'événement à rechercher",
  "date": "date au format YYYY-MM-DD"
}

Règles:
- "demain" = ${new Date(Date.now() + 86400000).toISOString().split('T')[0]}
- "aujourd'hui" = ${new Date().toISOString().split('T')[0]}
- Les mois en français: janvier=01, février=02, mars=03, avril=04, mai=05, juin=06, juillet=07, août=08, septembre=09, octobre=10, novembre=11, décembre=12

Réponds UNIQUEMENT avec le JSON, sans texte supplémentaire.`;

  const extractionResponse = await hf.chatCompletion({
    model: "meta-llama/Llama-3.1-8B-Instruct",
    messages: [
      { role: "system", content: "Tu es un extracteur de paramètres. Réponds UNIQUEMENT en JSON valide." },
      { role: "user", content: extractionPrompt },
    ],
    max_tokens: 200,
  });

  const extractedContent = extractionResponse.choices[0].message.content || "{}";
  console.log(`[llm] Raw extraction:`, extractedContent);

  // Clean and parse JSON
  let cleanJson = extractedContent.trim();
  cleanJson = cleanJson.replace(/```json\n?/g, '').replace(/```\n?/g, '');
  cleanJson = cleanJson.replace(/^[^{]*({.*})[^}]*$/s, '$1');

  let extracted: any;
  try {
    extracted = JSON.parse(cleanJson);
  } catch (e) {
    console.error(`[llm] Failed to parse JSON: ${cleanJson}`);
    throw new Error("Impossible d'extraire les paramètres de l'événement");
  }

  // Search for the event
  const startOfDay = new Date(extracted.date);
  startOfDay.setHours(0, 0, 0, 0);
  const endOfDay = new Date(extracted.date);
  endOfDay.setHours(23, 59, 59, 999);

  console.log(`[llm] Searching for event "${extracted.summary}" on ${extracted.date}...`);

  const eventsResult = await callTool("GET:/events", {
    calendarId: calendarId,
    timeMin: startOfDay.toISOString(),
    timeMax: endOfDay.toISOString(),
    maxResults: 50
  });

  if (!eventsResult.success || !eventsResult.data) {
    throw new Error("Impossible de récupérer les événements");
  }

  // Find matching event
  let events: any[] = [];
  const data = eventsResult.data as any;
  
  if (Array.isArray(data)) {
    events = data;
  } else if (data.items && Array.isArray(data.items)) {
    events = data.items;
  } else if (data.data && Array.isArray(data.data)) {
    events = data.data;
  }

  console.log(`[llm] Found ${events.length} events on that day`);

  const matchingEvent = events.find((event: any) => 
    event.summary?.toLowerCase().includes(extracted.summary.toLowerCase())
  );

  if (!matchingEvent) {
    throw new Error(`Événement "${extracted.summary}" introuvable le ${extracted.date}`);
  }

  console.log(`[llm] Found event to delete: ${matchingEvent.summary} (ID: ${matchingEvent.id})`);

  return {
    eventId: matchingEvent.id,
    calendarId: calendarId
  };
}

// Extract event update parameters using LLM
async function extractEventUpdateParamsWithLLM(
  hf: HfInference,
  instruction: string
): Promise<Record<string, unknown>> {
  // First, get available calendars
  const calendarsResult = await callTool("GET:/calendars", {});

  let calendarId = "";

  if (calendarsResult.success) {
    let calendars: any[] = [];

    if (Array.isArray(calendarsResult.data)) {
      calendars = calendarsResult.data;
    } else if (calendarsResult.data && typeof calendarsResult.data === 'object') {
      const dataObj = calendarsResult.data as any;
      if (Array.isArray(dataObj.calendars)) {
        calendars = dataObj.calendars;
      } else if (Array.isArray(dataObj.items)) {
        calendars = dataObj.items;
      }
    }

    if (calendars.length > 0) {
      const primaryCalendar = calendars.find((cal: any) =>
        cal.accessRole === "owner" || cal.primary === true
      ) || calendars[0];

      if (primaryCalendar) {
        calendarId = primaryCalendar.id;
        console.log(`[llm] Selected calendar: ${primaryCalendar.summary || primaryCalendar.id}`);
      }
    }
  }

  if (!calendarId) {
    throw new Error("Impossible de trouver un calendrier approprié");
  }

  // Extract event details from instruction
  const searchPrompt = `Tu es un extracteur de paramètres pour la recherche d'événements de calendrier.

Date actuelle: ${new Date().toLocaleDateString('fr-FR', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}

Demande de l'utilisateur: "${instruction}"

Extrait l'événement à modifier et réponds UNIQUEMENT en JSON valide:

{
  "summary": "titre de l'événement à modifier",
  "date": "date au format YYYY-MM-DD"
}

Règles:
- "demain" = ${new Date(Date.now() + 86400000).toISOString().split('T')[0]}
- "aujourd'hui" = ${new Date().toISOString().split('T')[0]}
- Les mois en français: janvier=01, février=02, mars=03, avril=04, mai=05, juin=06, juillet=07, août=08, septembre=09, octobre=10, novembre=11, décembre=12

Réponds UNIQUEMENT avec le JSON, sans texte supplémentaire.`;

  const searchResponse = await hf.chatCompletion({
    model: "meta-llama/Llama-3.1-8B-Instruct",
    messages: [
      { role: "system", content: "Tu es un extracteur de paramètres. Réponds UNIQUEMENT en JSON valide." },
      { role: "user", content: searchPrompt },
    ],
    max_tokens: 200,
  });

  const searchContent = searchResponse.choices[0].message.content || "{}";
  let cleanJson = searchContent.trim();
  cleanJson = cleanJson.replace(/```json\n?/g, '').replace(/```\n?/g, '');
  cleanJson = cleanJson.replace(/^[^{]*({.*})[^}]*$/s, '$1');

  let extracted: any;
  try {
    extracted = JSON.parse(cleanJson);
  } catch (e) {
    console.error(`[llm] Failed to parse JSON: ${cleanJson}`);
    throw new Error("Impossible d'extraire les paramètres de l'événement");
  }

  // Search for the event
  const startOfDay = new Date(extracted.date);
  startOfDay.setHours(0, 0, 0, 0);
  const endOfDay = new Date(extracted.date);
  endOfDay.setHours(23, 59, 59, 999);

  console.log(`[llm] Searching for event "${extracted.summary}" on ${extracted.date}...`);

  const eventsResult = await callTool("GET:/events", {
    calendarId: calendarId,
    timeMin: startOfDay.toISOString(),
    timeMax: endOfDay.toISOString(),
    maxResults: 50
  });

  if (!eventsResult.success || !eventsResult.data) {
    throw new Error("Impossible de récupérer les événements");
  }

  // Find matching event
  let events: any[] = [];
  const data = eventsResult.data as any;

  if (Array.isArray(data)) {
    events = data;
  } else if (data.items && Array.isArray(data.items)) {
    events = data.items;
  } else if (data.data && Array.isArray(data.data)) {
    events = data.data;
  }

  console.log(`[llm] Found ${events.length} events on that day`);

  const matchingEvent = events.find((event: any) =>
    event.summary?.toLowerCase().includes(extracted.summary.toLowerCase())
  );

  if (!matchingEvent) {
    throw new Error(`Événement "${extracted.summary}" introuvable le ${extracted.date}`);
  }

  console.log(`[llm] Found event to update: ${matchingEvent.summary} (ID: ${matchingEvent.id})`);

  // Now extract what needs to be updated
  const updatePrompt = `Tu es un extracteur de modifications pour un événement de calendrier.

Événement actuel:
- Titre: ${matchingEvent.summary}
- Début: ${matchingEvent.start?.dateTime || matchingEvent.start?.date}
- Fin: ${matchingEvent.end?.dateTime || matchingEvent.end?.date}

Demande de l'utilisateur: "${instruction}"

Extrait les modifications demandées et réponds UNIQUEMENT en JSON valide:

{
  "newTime": "HH:MM si l'utilisateur veut changer l'heure (null sinon)",
  "newSummary": "nouveau titre si l'utilisateur veut le changer (null sinon)"
}

Réponds UNIQUEMENT avec le JSON, sans texte supplémentaire.`;

  const updateResponse = await hf.chatCompletion({
    model: "meta-llama/Llama-3.1-8B-Instruct",
    messages: [
      { role: "system", content: "Tu es un extracteur de paramètres. Réponds UNIQUEMENT en JSON valide." },
      { role: "user", content: updatePrompt },
    ],
    max_tokens: 200,
  });

  const updateContent = updateResponse.choices[0].message.content || "{}";
  let cleanUpdateJson = updateContent.trim();
  cleanUpdateJson = cleanUpdateJson.replace(/```json\n?/g, '').replace(/```\n?/g, '');
  cleanUpdateJson = cleanUpdateJson.replace(/^[^{]*({.*})[^}]*$/s, '$1');

  let modifications: any;
  try {
    modifications = JSON.parse(cleanUpdateJson);
  } catch (e) {
    console.error(`[llm] Failed to parse modifications JSON: ${cleanUpdateJson}`);
    throw new Error("Impossible d'extraire les modifications demandées");
  }

  console.log(`[llm] Extracted modifications:`, modifications);

  // Build updated event data
  const updatedEvent: Record<string, unknown> = {
    calendarId: calendarId,
    eventId: matchingEvent.id,
    summary: modifications.newSummary || matchingEvent.summary,
  };

  // Handle time update
  if (modifications.newTime) {
    const eventDate = new Date(matchingEvent.start?.dateTime || matchingEvent.start?.date);
    const [hours, minutes] = modifications.newTime.split(':');
    eventDate.setHours(parseInt(hours), parseInt(minutes), 0, 0);

    const duration = matchingEvent.end && matchingEvent.start
      ? new Date(matchingEvent.end.dateTime || matchingEvent.end.date).getTime() -
        new Date(matchingEvent.start.dateTime || matchingEvent.start.date).getTime()
      : 3600000; // Default 1 hour

    const endDate = new Date(eventDate.getTime() + duration);

    updatedEvent.start = { dateTime: eventDate.toISOString() };
    updatedEvent.end = { dateTime: endDate.toISOString() };
  } else {
    // Keep original times
    updatedEvent.start = matchingEvent.start;
    updatedEvent.end = matchingEvent.end;
  }

  return updatedEvent;
}

// Fallback: appel direct à l'API Hugging Face
async function processWithHuggingFaceDirect(
  instruction: string,
  tools: MCPTool[]
): Promise<string> {
  const response = await fetch("https://router.huggingface.co/models/meta-llama/Llama-3.1-8B-Instruct/v1/chat/completions", {
    method: "POST",
    headers: {
      "Authorization": `Bearer ${config.huggingfaceApiKey}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      model: "meta-llama/Llama-3.1-8B-Instruct",
      messages: [
        { role: "system", content: "Tu es un assistant utile. Réponds en français." },
        { role: "user", content: instruction },
      ],
      max_tokens: 500,
    }),
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(`Hugging Face API error: ${error}`);
  }

  const data = await response.json();
  return data.choices[0].message.content || "No response";
}
