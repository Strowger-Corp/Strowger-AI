"""LLM reasoner module — moved from src/llm_reasoner.py."""
from typing import Dict, Any, Optional


class MockLLMReasoner:
    """Mock LLM that generates deterministic reasoning without API calls."""

    def __init__(self):
        pass

    def generate_reasoning(
        self, 
        recommendation: Dict[str, Any],
        context: str,
        score: float
    ) -> str:
        """Generate mock reasoning based on score and context."""
        text = recommendation.get("text", "")
        tags = recommendation.get("tags", [])
        
        if score >= 0.7:
            confidence = "Very high confidence"
        elif score >= 0.5:
            confidence = "High confidence"
        elif score >= 0.3:
            confidence = "Moderate confidence"
        else:
            confidence = "Low confidence"
        
        tag_str = ", ".join(tags) if tags else "general"
        
        return (
            f"{confidence} this is relevant. "
            f"'{text}' matches your current context ({context}). "
            f"Category: {tag_str}. "
            f"Relevance score: {score:.1%}."
        )


class RealLLMReasoner:
    """Real LLM reasoner using Claude (Anthropic) or OpenAI API."""

    def __init__(self, provider: str = "anthropic"):
        self.provider = provider.lower()
        if self.provider == "anthropic":
            try:
                from anthropic import Anthropic
                self.client = Anthropic()
            except ImportError:
                raise ImportError("anthropic-sdk required. Install with: pip install anthropic")
        elif self.provider == "openai":
            try:
                from openai import OpenAI
                self.client = OpenAI()
            except ImportError:
                raise ImportError("openai required. Install with: pip install openai")
        else:
            raise ValueError(f"Unknown provider: {provider}")

    def generate_reasoning(
        self,
        recommendation: Dict[str, Any],
        context: str,
        score: float
    ) -> str:
        """Generate reasoning using real LLM API."""
        text = recommendation.get("text", "")
        tags = recommendation.get("tags", [])
        tag_str = ", ".join(tags) if tags else "general"
        
        prompt = f"""Based on this user history item and current context, explain why this is a good recommendation in 1-2 sentences.

History item: "{text}"
Tags: {tag_str}
Current context: "{context}"
Relevance score: {score:.1%}

Be concise and helpful."""

        try:
            if self.provider == "anthropic":
                message = self.client.messages.create(
                    model="claude-3-5-sonnet-20241022",
                    max_tokens=150,
                    messages=[{"role": "user", "content": prompt}]
                )
                return message.content[0].text.strip()
            elif self.provider == "openai":
                response = self.client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=150,
                    temperature=0.7
                )
                return response.choices[0].message.content.strip()
        except Exception as e:
            return f"(Reasoning unavailable: {str(e)})"

__all__ = ["MockLLMReasoner", "RealLLMReasoner"]
