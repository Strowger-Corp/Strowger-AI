import { config } from "dotenv";
import { resolve } from "node:path";

// Load local .env
config();

// Also load parent .env for Google Calendar credentials
config({ path: resolve(import.meta.dirname!, "..", "..", "..", ".env") });

export type LLMProvider = "openai" | "gemini" | "huggingface";

export interface Config {
  llmProvider: LLMProvider;
  openaiApiKey?: string;
  geminiApiKey?: string;
  huggingfaceApiKey?: string;
  mcpServerUrl: string;
}

export function getConfig(): Config {
  const provider = (process.env.LLM_PROVIDER || "openai") as LLMProvider;

  return {
    llmProvider: provider,
    openaiApiKey: process.env.OPENAI_API_KEY,
    geminiApiKey: process.env.GEMINI_API_KEY,
    huggingfaceApiKey: process.env.HUGGINGFACE_API_KEY,
    mcpServerUrl: process.env.MCP_SERVER_URL || "http://localhost:3000",
  };
}

export function validateConfig(config: Config): void {
  if (config.llmProvider === "openai" && !config.openaiApiKey) {
    throw new Error("OPENAI_API_KEY is required when using openai provider");
  }
  if (config.llmProvider === "gemini" && !config.geminiApiKey) {
    throw new Error("GEMINI_API_KEY is required when using gemini provider");
  }
  if (config.llmProvider === "huggingface" && !config.huggingfaceApiKey) {
    throw new Error("HUGGINGFACE_API_KEY is required when using huggingface provider");
  }
}
