"""
AWS Bedrock Service Module

This module provides a unified interface for interacting with AWS Bedrock foundation models.
It supports both standard and streaming responses, multiple model providers, and includes
error handling, retry logic, and cost tracking.

Usage:
    from app.services.bedrock import BedrockService

    # Initialize service
    bedrock = BedrockService(region_name="us-east-1")

    # Generate text
    response = bedrock.generate_text(
        prompt="What is machine learning?",
        model_id="anthropic.claude-3-5-sonnet-20241022-v2:0"
    )

    # Stream response
    for chunk in bedrock.generate_text_stream(
        prompt="Explain quantum computing",
        model_id="anthropic.claude-3-5-haiku-20241022-v1:0"
    ):
        print(chunk, end="", flush=True)
"""

import json
import os
import time
from typing import Any, Dict, Generator, List, Optional, Union
from dataclasses import dataclass
from enum import Enum

try:
    import boto3
    from botocore.exceptions import ClientError, BotoCoreError
    BOTO3_AVAILABLE = True
except ImportError:
    BOTO3_AVAILABLE = False
    print("Warning: boto3 not installed. Install with: pip install boto3")


class ModelProvider(Enum):
    """Supported model providers in AWS Bedrock"""
    ANTHROPIC = "anthropic"
    AMAZON = "amazon"
    META = "meta"
    COHERE = "cohere"
    AI21 = "ai21"
    MISTRAL = "mistral"
    STABILITY = "stability"


@dataclass
class ModelConfig:
    """Configuration for a specific model"""
    model_id: str
    provider: ModelProvider
    name: str
    max_tokens: int
    supports_streaming: bool
    supports_system_prompt: bool
    cost_per_1k_input_tokens: float  # in USD
    cost_per_1k_output_tokens: float  # in USD


class BedrockModels:
    """Registry of available Bedrock models with their configurations"""

    # Anthropic Claude Models
    CLAUDE_3_5_SONNET = ModelConfig(
        model_id="anthropic.claude-3-5-sonnet-20241022-v2:0",
        provider=ModelProvider.ANTHROPIC,
        name="Claude 3.5 Sonnet",
        max_tokens=8192,
        supports_streaming=True,
        supports_system_prompt=True,
        cost_per_1k_input_tokens=0.003,
        cost_per_1k_output_tokens=0.015
    )

    CLAUDE_3_5_HAIKU = ModelConfig(
        model_id="anthropic.claude-3-5-haiku-20241022-v1:0",
        provider=ModelProvider.ANTHROPIC,
        name="Claude 3.5 Haiku",
        max_tokens=8192,
        supports_streaming=True,
        supports_system_prompt=True,
        cost_per_1k_input_tokens=0.00025,
        cost_per_1k_output_tokens=0.00125
    )

    CLAUDE_3_OPUS = ModelConfig(
        model_id="anthropic.claude-3-opus-20240229-v1:0",
        provider=ModelProvider.ANTHROPIC,
        name="Claude 3 Opus",
        max_tokens=4096,
        supports_streaming=True,
        supports_system_prompt=True,
        cost_per_1k_input_tokens=0.015,
        cost_per_1k_output_tokens=0.075
    )

    CLAUDE_3_SONNET = ModelConfig(
        model_id="anthropic.claude-3-sonnet-20240229-v1:0",
        provider=ModelProvider.ANTHROPIC,
        name="Claude 3 Sonnet",
        max_tokens=4096,
        supports_streaming=True,
        supports_system_prompt=True,
        cost_per_1k_input_tokens=0.003,
        cost_per_1k_output_tokens=0.015
    )

    CLAUDE_3_HAIKU = ModelConfig(
        model_id="anthropic.claude-3-haiku-20240307-v1:0",
        provider=ModelProvider.ANTHROPIC,
        name="Claude 3 Haiku",
        max_tokens=4096,
        supports_streaming=True,
        supports_system_prompt=True,
        cost_per_1k_input_tokens=0.00025,
        cost_per_1k_output_tokens=0.00125
    )

    # Amazon Titan Models
    TITAN_TEXT_PREMIER = ModelConfig(
        model_id="amazon.titan-text-premier-v1:0",
        provider=ModelProvider.AMAZON,
        name="Titan Text Premier",
        max_tokens=3072,
        supports_streaming=True,
        supports_system_prompt=False,
        cost_per_1k_input_tokens=0.0005,
        cost_per_1k_output_tokens=0.0015
    )

    TITAN_TEXT_EXPRESS = ModelConfig(
        model_id="amazon.titan-text-express-v1",
        provider=ModelProvider.AMAZON,
        name="Titan Text Express",
        max_tokens=8192,
        supports_streaming=True,
        supports_system_prompt=False,
        cost_per_1k_input_tokens=0.0002,
        cost_per_1k_output_tokens=0.0006
    )

    TITAN_EMBED_V2 = ModelConfig(
        model_id="amazon.titan-embed-text-v2:0",
        provider=ModelProvider.AMAZON,
        name="Titan Embeddings V2",
        max_tokens=8192,
        supports_streaming=False,
        supports_system_prompt=False,
        cost_per_1k_input_tokens=0.0001,
        cost_per_1k_output_tokens=0.0
    )

    # Meta Llama Models
    LLAMA_3_2_90B = ModelConfig(
        model_id="meta.llama3-2-90b-instruct-v1:0",
        provider=ModelProvider.META,
        name="Llama 3.2 90B Instruct",
        max_tokens=2048,
        supports_streaming=True,
        supports_system_prompt=True,
        cost_per_1k_input_tokens=0.0027,
        cost_per_1k_output_tokens=0.0027
    )

    LLAMA_3_2_11B = ModelConfig(
        model_id="meta.llama3-2-11b-instruct-v1:0",
        provider=ModelProvider.META,
        name="Llama 3.2 11B Instruct",
        max_tokens=2048,
        supports_streaming=True,
        supports_system_prompt=True,
        cost_per_1k_input_tokens=0.0004,
        cost_per_1k_output_tokens=0.0004
    )

    LLAMA_3_2_3B = ModelConfig(
        model_id="meta.llama3-2-3b-instruct-v1:0",
        provider=ModelProvider.META,
        name="Llama 3.2 3B Instruct",
        max_tokens=2048,
        supports_streaming=True,
        supports_system_prompt=True,
        cost_per_1k_input_tokens=0.00015,
        cost_per_1k_output_tokens=0.00015
    )

    # Cohere Models
    COMMAND_R_PLUS = ModelConfig(
        model_id="cohere.command-r-plus-v1:0",
        provider=ModelProvider.COHERE,
        name="Command R+",
        max_tokens=4000,
        supports_streaming=True,
        supports_system_prompt=True,
        cost_per_1k_input_tokens=0.003,
        cost_per_1k_output_tokens=0.015
    )

    COHERE_EMBED_V3 = ModelConfig(
        model_id="cohere.embed-english-v3",
        provider=ModelProvider.COHERE,
        name="Cohere Embed English V3",
        max_tokens=512,
        supports_streaming=False,
        supports_system_prompt=False,
        cost_per_1k_input_tokens=0.0001,
        cost_per_1k_output_tokens=0.0
    )

    # Mistral Models
    MISTRAL_LARGE = ModelConfig(
        model_id="mistral.mistral-large-2407-v1:0",
        provider=ModelProvider.MISTRAL,
        name="Mistral Large",
        max_tokens=8192,
        supports_streaming=True,
        supports_system_prompt=True,
        cost_per_1k_input_tokens=0.004,
        cost_per_1k_output_tokens=0.012
    )

    @classmethod
    def get_all_models(cls) -> List[ModelConfig]:
        """Get all available model configurations"""
        return [
            getattr(cls, attr) for attr in dir(cls)
            if isinstance(getattr(cls, attr), ModelConfig)
        ]

    @classmethod
    def get_model_by_id(cls, model_id: str) -> Optional[ModelConfig]:
        """Get model configuration by model ID"""
        for model in cls.get_all_models():
            if model.model_id == model_id:
                return model
        return None

    @classmethod
    def get_models_by_provider(cls, provider: ModelProvider) -> List[ModelConfig]:
        """Get all models for a specific provider"""
        return [m for m in cls.get_all_models() if m.provider == provider]


class BedrockService:
    """
    Service for interacting with AWS Bedrock foundation models.

    Features:
    - Support for multiple model providers (Anthropic, Amazon, Meta, Cohere, etc.)
    - Streaming and non-streaming responses
    - Automatic retry with exponential backoff
    - Cost tracking
    - Error handling
    """

    def __init__(
        self,
        region_name: Optional[str] = None,
        aws_access_key_id: Optional[str] = None,
        aws_secret_access_key: Optional[str] = None,
        max_retries: int = 3,
        retry_delay: float = 1.0
    ):
        """
        Initialize Bedrock service.

        Args:
            region_name: AWS region (default: from env or us-east-1)
            aws_access_key_id: AWS access key (default: from env)
            aws_secret_access_key: AWS secret key (default: from env)
            max_retries: Maximum number of retry attempts
            retry_delay: Initial retry delay in seconds
        """
        if not BOTO3_AVAILABLE:
            raise ImportError("boto3 is required. Install with: pip install boto3")

        self.region_name = region_name or os.getenv("AWS_REGION", "us-east-1")
        self.max_retries = max_retries
        self.retry_delay = retry_delay

        # Initialize clients
        session_kwargs = {
            "region_name": self.region_name
        }

        if aws_access_key_id and aws_secret_access_key:
            session_kwargs["aws_access_key_id"] = aws_access_key_id
            session_kwargs["aws_secret_access_key"] = aws_secret_access_key

        self.bedrock_runtime = boto3.client("bedrock-runtime", **session_kwargs)
        self.bedrock = boto3.client("bedrock", **session_kwargs)

        # Cost tracking
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.total_cost = 0.0

    def list_available_models(self) -> List[Dict[str, Any]]:
        """
        List all foundation models available in your region.

        Returns:
            List of model summaries
        """
        try:
            response = self.bedrock.list_foundation_models()
            return response.get("modelSummaries", [])
        except Exception as e:
            print(f"Error listing models: {e}")
            return []

    def generate_text(
        self,
        prompt: str,
        model_id: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        top_p: float = 0.9,
        system_prompt: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Generate text using a Bedrock model.

        Args:
            prompt: The input prompt
            model_id: Model ID (default: Claude 3.5 Sonnet)
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature (0.0-1.0)
            top_p: Nucleus sampling parameter
            system_prompt: System prompt (if supported by model)
            **kwargs: Additional model-specific parameters

        Returns:
            Dictionary with 'text', 'model', 'usage', and 'cost' keys
        """
        model_id = model_id or BedrockModels.CLAUDE_3_5_SONNET.model_id
        model_config = BedrockModels.get_model_by_id(model_id)

        # Build request body based on provider
        body = self._build_request_body(
            prompt=prompt,
            model_id=model_id,
            max_tokens=max_tokens,
            temperature=temperature,
            top_p=top_p,
            system_prompt=system_prompt,
            **kwargs
        )

        # Invoke model with retry logic
        response = self._invoke_with_retry(model_id, body)

        # Parse response based on provider
        result = self._parse_response(response, model_id)

        # Track costs
        if model_config and "usage" in result:
            usage = result["usage"]
            input_tokens = usage.get("input_tokens", 0)
            output_tokens = usage.get("output_tokens", 0)

            cost = (
                (input_tokens / 1000) * model_config.cost_per_1k_input_tokens +
                (output_tokens / 1000) * model_config.cost_per_1k_output_tokens
            )

            self.total_input_tokens += input_tokens
            self.total_output_tokens += output_tokens
            self.total_cost += cost

            result["cost"] = cost

        return result

    def generate_text_stream(
        self,
        prompt: str,
        model_id: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        top_p: float = 0.9,
        system_prompt: Optional[str] = None,
        **kwargs
    ) -> Generator[str, None, None]:
        """
        Generate text with streaming response.

        Args:
            prompt: The input prompt
            model_id: Model ID (default: Claude 3.5 Sonnet)
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature (0.0-1.0)
            top_p: Nucleus sampling parameter
            system_prompt: System prompt (if supported by model)
            **kwargs: Additional model-specific parameters

        Yields:
            Text chunks as they are generated
        """
        model_id = model_id or BedrockModels.CLAUDE_3_5_SONNET.model_id

        # Build request body
        body = self._build_request_body(
            prompt=prompt,
            model_id=model_id,
            max_tokens=max_tokens,
            temperature=temperature,
            top_p=top_p,
            system_prompt=system_prompt,
            **kwargs
        )

        try:
            response = self.bedrock_runtime.invoke_model_with_response_stream(
                modelId=model_id,
                body=json.dumps(body)
            )

            stream = response.get("body")
            if stream:
                for event in stream:
                    chunk = event.get("chunk")
                    if chunk:
                        chunk_data = json.loads(chunk.get("bytes").decode())
                        text = self._extract_text_from_chunk(chunk_data, model_id)
                        if text:
                            yield text

        except Exception as e:
            print(f"Error streaming response: {e}")
            raise

    def generate_embeddings(
        self,
        texts: Union[str, List[str]],
        model_id: Optional[str] = None
    ) -> Union[List[float], List[List[float]]]:
        """
        Generate embeddings for text(s).

        Args:
            texts: Single text or list of texts
            model_id: Embedding model ID (default: Titan Embed V2)

        Returns:
            Single embedding vector or list of embedding vectors
        """
        model_id = model_id or BedrockModels.TITAN_EMBED_V2.model_id

        is_single = isinstance(texts, str)
        text_list = [texts] if is_single else texts

        embeddings = []
        for text in text_list:
            body = {"inputText": text}

            response = self.bedrock_runtime.invoke_model(
                modelId=model_id,
                body=json.dumps(body)
            )

            response_body = json.loads(response["body"].read())
            embedding = response_body.get("embedding", [])
            embeddings.append(embedding)

        return embeddings[0] if is_single else embeddings

    def get_usage_stats(self) -> Dict[str, Any]:
        """Get usage statistics and costs"""
        return {
            "total_input_tokens": self.total_input_tokens,
            "total_output_tokens": self.total_output_tokens,
            "total_tokens": self.total_input_tokens + self.total_output_tokens,
            "total_cost_usd": round(self.total_cost, 6)
        }

    def reset_usage_stats(self):
        """Reset usage statistics"""
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.total_cost = 0.0

    def _build_request_body(
        self,
        prompt: str,
        model_id: str,
        max_tokens: int,
        temperature: float,
        top_p: float,
        system_prompt: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Build request body based on model provider"""

        if model_id.startswith("anthropic.claude"):
            # Anthropic Claude format
            messages = [{"role": "user", "content": prompt}]
            body = {
                "anthropic_version": "bedrock-2023-05-31",
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "top_p": top_p
            }
            if system_prompt:
                body["system"] = system_prompt

        elif model_id.startswith("amazon.titan"):
            # Amazon Titan format
            body = {
                "inputText": prompt,
                "textGenerationConfig": {
                    "maxTokenCount": max_tokens,
                    "temperature": temperature,
                    "topP": top_p
                }
            }

        elif model_id.startswith("meta.llama"):
            # Meta Llama format
            body = {
                "prompt": prompt,
                "max_gen_len": max_tokens,
                "temperature": temperature,
                "top_p": top_p
            }

        elif model_id.startswith("cohere.command"):
            # Cohere format
            body = {
                "message": prompt,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "p": top_p
            }

        elif model_id.startswith("mistral"):
            # Mistral format
            body = {
                "prompt": f"<s>[INST] {prompt} [/INST]",
                "max_tokens": max_tokens,
                "temperature": temperature,
                "top_p": top_p
            }

        else:
            # Generic format
            body = {
                "prompt": prompt,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "top_p": top_p
            }

        # Add any additional kwargs
        body.update(kwargs)

        return body

    def _invoke_with_retry(self, model_id: str, body: Dict[str, Any]) -> Dict[str, Any]:
        """Invoke model with exponential backoff retry"""
        last_exception = None

        for attempt in range(self.max_retries):
            try:
                response = self.bedrock_runtime.invoke_model(
                    modelId=model_id,
                    body=json.dumps(body)
                )
                return response

            except (ClientError, BotoCoreError) as e:
                last_exception = e
                error_code = e.response.get("Error", {}).get("Code", "") if hasattr(e, "response") else ""

                # Don't retry on certain errors
                if error_code in ["ValidationException", "AccessDeniedException"]:
                    raise

                # Exponential backoff
                if attempt < self.max_retries - 1:
                    delay = self.retry_delay * (2 ** attempt)
                    print(f"Attempt {attempt + 1} failed. Retrying in {delay}s...")
                    time.sleep(delay)

        raise last_exception

    def _parse_response(self, response: Dict[str, Any], model_id: str) -> Dict[str, Any]:
        """Parse model response based on provider"""
        response_body = json.loads(response["body"].read())

        if model_id.startswith("anthropic.claude"):
            # Anthropic Claude format
            content = response_body.get("content", [])
            text = content[0].get("text", "") if content else ""
            usage = response_body.get("usage", {})

            return {
                "text": text,
                "model": model_id,
                "usage": {
                    "input_tokens": usage.get("input_tokens", 0),
                    "output_tokens": usage.get("output_tokens", 0)
                },
                "stop_reason": response_body.get("stop_reason"),
                "raw_response": response_body
            }

        elif model_id.startswith("amazon.titan"):
            # Amazon Titan format
            results = response_body.get("results", [])
            text = results[0].get("outputText", "") if results else ""

            return {
                "text": text,
                "model": model_id,
                "usage": {
                    "input_tokens": response_body.get("inputTextTokenCount", 0),
                    "output_tokens": results[0].get("tokenCount", 0) if results else 0
                },
                "raw_response": response_body
            }

        elif model_id.startswith("meta.llama"):
            # Meta Llama format
            text = response_body.get("generation", "")

            return {
                "text": text,
                "model": model_id,
                "usage": {
                    "input_tokens": response_body.get("prompt_token_count", 0),
                    "output_tokens": response_body.get("generation_token_count", 0)
                },
                "raw_response": response_body
            }

        elif model_id.startswith("cohere.command"):
            # Cohere format
            text = response_body.get("text", "")

            return {
                "text": text,
                "model": model_id,
                "usage": {},
                "raw_response": response_body
            }

        else:
            # Generic fallback
            return {
                "text": str(response_body),
                "model": model_id,
                "usage": {},
                "raw_response": response_body
            }

    def _extract_text_from_chunk(self, chunk_data: Dict[str, Any], model_id: str) -> str:
        """Extract text from streaming chunk based on provider"""

        if model_id.startswith("anthropic.claude"):
            # Anthropic streaming format
            if chunk_data.get("type") == "content_block_delta":
                delta = chunk_data.get("delta", {})
                return delta.get("text", "")

        elif model_id.startswith("amazon.titan"):
            # Amazon Titan streaming format
            return chunk_data.get("outputText", "")

        elif model_id.startswith("meta.llama"):
            # Meta Llama streaming format
            return chunk_data.get("generation", "")

        return ""


# Convenience function
def get_bedrock_client(region_name: Optional[str] = None) -> BedrockService:
    """
    Get a configured Bedrock service instance.

    Args:
        region_name: AWS region (default: from env or us-east-1)

    Returns:
        BedrockService instance
    """
    return BedrockService(region_name=region_name)
