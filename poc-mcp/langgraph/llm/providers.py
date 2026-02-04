"""
Clients LLM pour OpenAI, Gemini et Hugging Face
"""
from typing import Dict, Any, List
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
from huggingface_hub import InferenceClient
from llm.config import LLMConfig


class LLMProviders:
    """Factory pour créer les clients LLM"""
    
    @staticmethod
    def create_openai_client(config: LLMConfig) -> ChatOpenAI:
        """Créer un client OpenAI"""
        return ChatOpenAI(
            model=config.openai_model,
            api_key=config.openai_api_key,
            temperature=0.7,
        )
    
    @staticmethod
    def create_gemini_client(config: LLMConfig):
        """Créer un client Gemini (google.genai SDK)."""
        from google import genai

        client = genai.Client(api_key=config.gemini_api_key)
        return {
            "client": client,
            "model": config.gemini_model,
        }
    
    @staticmethod
    def create_huggingface_client(config: LLMConfig) -> InferenceClient:
        """Créer un client Hugging Face"""
        return InferenceClient(
            token=config.huggingface_api_key,
        )


class LLMWrapper:
    """
    Wrapper unifié pour tous les LLMs
    Gère OpenAI, Gemini et Hugging Face avec la même interface
    """
    
    def __init__(self, config: LLMConfig):
        self.config = config
        self.provider = config.provider
        
        if self.provider == "openai":
            self.client = LLMProviders.create_openai_client(config)
        elif self.provider == "gemini":
            self.client = LLMProviders.create_gemini_client(config)
        elif self.provider == "huggingface":
            self.client = LLMProviders.create_huggingface_client(config)
        else:
            raise ValueError(f"Provider non supporté: {self.provider}")
    
    async def invoke(self, messages: List[Dict[str, str]]) -> str:
        """
        Invoke le LLM avec une liste de messages

        Args:
            messages: Liste de dict avec 'role' et 'content'
                      [{"role": "system", "content": "..."}, {"role": "user", "content": "..."}]

        Returns:
            Réponse du LLM (str)
        """
        if self.provider == "huggingface":
            return await self._invoke_huggingface(messages)
        elif self.provider == "gemini":
            return await self._invoke_gemini(messages)
        else:  # openai
            return await self._invoke_langchain(messages)
    
    async def _invoke_langchain(self, messages: List[Dict[str, str]]) -> str:
        """Invoke pour OpenAI via LangChain"""
        langchain_messages = []

        for msg in messages:
            role = msg["role"]
            content = msg["content"]

            if role == "system":
                langchain_messages.append(SystemMessage(content=content))
            elif role == "user":
                langchain_messages.append(HumanMessage(content=content))
            elif role == "assistant":
                langchain_messages.append(AIMessage(content=content))

        response = await self.client.ainvoke(langchain_messages)
        return response.content

    async def _invoke_gemini(self, messages: List[Dict[str, str]]) -> str:
        """Invoke pour Gemini (google.genai)."""
        # Construire le prompt pour Gemini
        prompt = ""

        for msg in messages:
            role = msg["role"]
            content = msg["content"]

            if role == "system":
                prompt += f"Instructions système : {content}\n\n"
            elif role == "user":
                prompt += f"Utilisateur : {content}\n\n"
            elif role == "assistant":
                prompt += f"Assistant : {content}\n\n"

        response = self.client["client"].models.generate_content(
            model=self.client["model"],
            contents=prompt,
        )
        text = getattr(response, "text", None)
        if text:
            return text
        # Fallback robuste
        return str(response)

    async def _invoke_huggingface(self, messages: List[Dict[str, str]]) -> str:
        """Invoke pour Hugging Face"""
        # Construire le prompt pour Llama
        prompt = ""
        
        for msg in messages:
            role = msg["role"]
            content = msg["content"]
            
            if role == "system":
                prompt += f"<|begin_of_text|><|start_header_id|>system<|end_header_id|>\n\n{content}<|eot_id|>"
            elif role == "user":
                prompt += f"<|start_header_id|>user<|end_header_id|>\n\n{content}<|eot_id|>"
            elif role == "assistant":
                prompt += f"<|start_header_id|>assistant<|end_header_id|>\n\n{content}<|eot_id|>"
        
        prompt += "<|start_header_id|>assistant<|end_header_id|>\n\n"
        
        # Appel à l'API Hugging Face
        response = self.client.text_generation(
            prompt,
            model=self.config.huggingface_model,
            max_new_tokens=1000,
            temperature=0.7,
            return_full_text=False,
        )
        
        return response.strip()
