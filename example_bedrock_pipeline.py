#!/usr/bin/env python3
"""
Example: Using AWS Bedrock Claude 3.5 Sonnet in LangGraph Pipeline
Developer: dev-rayen
Note: Claude models require activation via AWS Console use case form
"""
import asyncio
from dotenv import load_dotenv
from app.core.orchestrator import Orchestrator
from app.utils.logger import get_logger

# Load AWS credentials from .env
load_dotenv()

logger = get_logger(__name__)


async def example_1_simple_query():
    """Example 1: Simple query using Bedrock"""
    print("=" * 70)
    print("EXAMPLE 1: Simple Query with Bedrock Claude 3.5 Sonnet")
    print("=" * 70)

    # Configure orchestrator to use Bedrock
    config = {
        "llm": {
            "provider": "bedrock",
            "model": "us.anthropic.claude-3-5-sonnet-20241022-v2:0",
            "temperature": 0.7,
            "max_tokens": 1024
        }
    }

    orchestrator = Orchestrator(config)

    input_data = {
        "message": "What is AWS Bedrock and why should developers use it?",
        "session_id": "dev-rayen-session-1"
    }

    print(f"Query: {input_data['message']}\n")

    result = await orchestrator.process(input_data)

    print(f"Response:\n{result['response']}\n")
    print("✅ Example 1 complete!\n")


async def example_2_with_web_search():
    """Example 2: Using Bedrock with MCP web search tools"""
    print("=" * 70)
    print("EXAMPLE 2: Bedrock with Web Search (MCP Tools)")
    print("=" * 70)

    config = {
        "llm": {
            "provider": "bedrock",
            "model": "us.anthropic.claude-3-5-sonnet-20241022-v2:0",
            "temperature": 0.7
        },
        "mcp": {
            "enabled": True
        }
    }

    orchestrator = Orchestrator(config)

    input_data = {
        "message": "Search for the latest news about AWS Bedrock in 2026",
        "session_id": "dev-rayen-session-2"
    }

    print(f"Query: {input_data['message']}\n")
    print("(Will use MCP web search tool if available)\n")

    result = await orchestrator.process(input_data)

    print(f"Response:\n{result['response']}\n")
    print("✅ Example 2 complete!\n")


async def example_3_streaming():
    """Example 3: Streaming responses with Bedrock"""
    print("=" * 70)
    print("EXAMPLE 3: Streaming Response with Bedrock")
    print("=" * 70)

    config = {
        "llm": {
            "provider": "bedrock",
            "model": "us.anthropic.claude-3-5-sonnet-20241022-v2:0",
            "temperature": 0.8
        }
    }

    orchestrator = Orchestrator(config)

    input_data = {
        "message": "Write a short story about an AI assistant helping developers build amazing applications",
        "session_id": "dev-rayen-session-3"
    }

    print(f"Query: {input_data['message']}\n")
    print("Streaming response:\n")

    async for chunk in orchestrator.stream(input_data):
        if isinstance(chunk, dict) and "response" in chunk:
            print(chunk["response"], end="", flush=True)

    print("\n\n✅ Example 3 complete!\n")


async def example_4_different_models():
    """Example 4: Comparing different Bedrock models"""
    print("=" * 70)
    print("EXAMPLE 4: Comparing Bedrock Models")
    print("=" * 70)

    query = "Explain Python list comprehensions in one sentence."

    # Test with Claude 3.5 Sonnet (Powerful)
    print("\n--- Claude 3.5 Sonnet (Most capable) ---")
    config_sonnet = {
        "llm": {
            "provider": "bedrock",
            "model": "us.anthropic.claude-3-5-sonnet-20241022-v2:0",
            "temperature": 0.7
        }
    }
    orchestrator_sonnet = Orchestrator(config_sonnet)
    result_sonnet = await orchestrator_sonnet.process({
        "message": query,
        "session_id": "comparison-sonnet"
    })
    print(f"Response: {result_sonnet['response']}")
    print("Cost: ~$0.003/1K input, $0.015/1K output")

    # Test with Claude 3.5 Haiku (Faster & cheaper)
    print("\n--- Claude 3.5 Haiku (Fast & economical) ---")
    config_haiku = {
        "llm": {
            "provider": "bedrock",
            "model": "us.anthropic.claude-3-5-haiku-20241022-v2:0",
            "temperature": 0.7
        }
    }
    orchestrator_haiku = Orchestrator(config_haiku)
    result_haiku = await orchestrator_haiku.process({
        "message": query,
        "session_id": "comparison-haiku"
    })
    print(f"Response: {result_haiku['response']}")
    print("Cost: ~$0.001/1K input, $0.005/1K output")

    print("\n💡 Tip: Use Sonnet for complex tasks, Haiku for simple/fast responses")
    print("✅ Example 4 complete!\n")


async def example_5_custom_model_id():
    """Example 5: Using specific inference profile ID"""
    print("=" * 70)
    print("EXAMPLE 5: Using Specific Inference Profile ID")
    print("=" * 70)

    config = {
        "llm": {
            "provider": "bedrock",
            # Use exact inference profile ID
            "model": "us.anthropic.claude-3-5-sonnet-20241022-v2:0",
            "temperature": 0.3,  # Lower temperature for factual responses
            "max_tokens": 500
        }
    }

    orchestrator = Orchestrator(config)

    input_data = {
        "message": "Explain the difference between OAuth and JWT authentication",
        "session_id": "dev-rayen-session-5"
    }

    print(f"Query: {input_data['message']}\n")

    result = await orchestrator.process(input_data)

    print(f"Response:\n{result['response']}\n")
    print("✅ Example 5 complete!\n")


async def main():
    """Run all examples"""
    print("\n" + "=" * 70)
    print("AWS BEDROCK + LANGGRAPH PIPELINE EXAMPLES")
    print("Developer: dev-rayen")
    print("Using: Claude 3.5 Sonnet (requires activation via AWS Console)")
    print("=" * 70)
    print()

    try:
        await example_1_simple_query()
        # await example_2_with_web_search()  # Uncomment if MCP web search is configured
        # await example_3_streaming()  # Uncomment to test streaming
        # await example_4_different_models()  # Uncomment to compare models
        # await example_5_custom_model_id()  # Uncomment for custom model ID

        print("=" * 70)
        print("✅ ALL EXAMPLES COMPLETED!")
        print("=" * 70)
        print()
        print("🚀 Your LangGraph pipeline now uses AWS Bedrock Claude 3.5 Sonnet!")
        print()
        print("Configuration Summary:")
        print("  Provider: bedrock")
        print("  Model: us.anthropic.claude-3-5-sonnet-20241022-v2:0")
        print("  Region: us-east-1 (from .env)")
        print("  Credentials: AWS_ACCESS_KEY_ID from .env")
        print()
        print("💡 Tips:")
        print("  - Use 'claude-3-5-sonnet' for complex reasoning tasks")
        print("  - Use 'claude-3-5-haiku' for faster, cheaper responses")
        print("  - Use 'claude-sonnet-4' for latest model (if available)")
        print("  - Set temperature=0.3 for factual, temperature=0.8 for creative")
        print()

    except Exception as e:
        print(f"\n❌ Error: {e}")
        print("\nTroubleshooting:")
        print("1. Ensure .env file has AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION")
        print("2. Submit Anthropic use case form: https://console.aws.amazon.com/bedrock/home#/models")
        print("3. Wait 15 minutes after submitting form")
        print("4. Verify IAM permissions allow bedrock:InvokeModel")
        print("5. Run verify_bedrock_permissions.py to check permissions")


if __name__ == "__main__":
    asyncio.run(main())
