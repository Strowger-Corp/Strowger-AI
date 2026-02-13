"""Document deadline detection and extraction node."""
from typing import Dict, Any

from app.nodes.base_document_node import BaseDocumentNode
from app.utils.observability import observe_node
from app.utils.state import AgentState

_VALID_URGENCY = {"critical", "high", "medium", "low"}
_URGENCY_RANK = {"critical": 3, "high": 2, "medium": 1, "low": 0}


class DocDeadlinesNode(BaseDocumentNode):
    """Extract deadlines, due dates, and time-sensitive information from documents."""

    @property
    def request_key(self) -> str:
        return "doc_deadlines_request"

    @property
    def result_key(self) -> str:
        return "doc_deadlines_result"

    def _build_system_prompt(self) -> str:
        return (
            "You are a DEADLINE DETECTOR.\n"
            "Extract all deadlines, due dates, and time-sensitive information from the DOCUMENT ONLY.\n"
            "Return STRICT JSON ONLY. No markdown. No explanations.\n\n"
            "Schema exactly: {\n"
            '  "deadlines": [\n'
            "    {\n"
            '      "date": "ISO date string or relative description",\n'
            '      "description": "what is due or time-sensitive",\n'
            '      "urgency": "critical|high|medium|low",\n'
            '      "context": "surrounding text providing context",\n'
            '      "confidence": 0.0\n'
            "    }\n"
            "  ],\n"
            '  "metadata": {\n'
            '    "total_deadlines": 0,\n'
            '    "has_deadlines": true\n'
            "  }\n"
            "}\n\n"
            "Rules:\n"
            "- Extract deadlines from DOCUMENT content only, not from user instructions.\n"
            "- date: Use ISO format (YYYY-MM-DD) when possible, otherwise keep the original text.\n"
            "- urgency: critical = overdue or today, high = within 7 days, "
            "medium = within 30 days, low = beyond 30 days.\n"
            "- confidence is 0..1.\n"
            "- description must be short (one sentence max).\n"
            "- context is the sentence or phrase from the document that mentions the deadline.\n"
            "- No extra keys."
        )

    def _build_user_prompt(self, text: str, params: Dict[str, Any]) -> str:
        mode = params.get("mode", "fast")
        language = params.get("language", "auto")
        urgency_threshold = params.get("urgency_threshold", "low")

        return (
            f"mode: {mode}\n"
            f"language: {language}\n"
            f"urgency_threshold: {urgency_threshold}\n\n"
            f"document:\n{text}"
        )

    def _normalize_result(self, payload: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
        """Validate, filter, and normalize deadline entries."""
        deadlines_raw = payload.get("deadlines", [])
        if not isinstance(deadlines_raw, list):
            deadlines_raw = []

        urgency_threshold = params.get("urgency_threshold", "low")
        threshold_rank = _URGENCY_RANK.get(urgency_threshold, 0)

        normalized = []
        for item in deadlines_raw:
            if not isinstance(item, dict):
                continue

            description = item.get("description")
            if not isinstance(description, str) or not description.strip():
                continue

            date = item.get("date")
            if not isinstance(date, str) or not date.strip():
                continue

            urgency = item.get("urgency", "low")
            if urgency not in _VALID_URGENCY:
                urgency = "low"

            # Filter by threshold
            if _URGENCY_RANK[urgency] < threshold_rank:
                continue

            confidence = item.get("confidence", 0.5)
            try:
                confidence = float(confidence)
                confidence = max(0.0, min(1.0, confidence))
            except (TypeError, ValueError):
                confidence = 0.5

            context = item.get("context", "")
            if not isinstance(context, str):
                context = ""

            normalized.append({
                "date": date.strip(),
                "description": description.strip(),
                "urgency": urgency,
                "context": context.strip(),
                "confidence": round(confidence, 2),
            })

        # Build urgency summary
        urgency_summary = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        for d in normalized:
            urgency_summary[d["urgency"]] += 1

        return {
            "deadlines": normalized,
            "metadata": {
                "total_deadlines": len(normalized),
                "has_deadlines": len(normalized) > 0,
                "urgency_summary": urgency_summary,
            },
        }

    def _get_custom_parameters(self, context: Dict[str, Any], request: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "urgency_threshold": context.get(
                "urgency_threshold", request.get("urgency_threshold", "low")
            ),
        }


_node_instance = DocDeadlinesNode()


@observe_node("doc_deadlines")
async def doc_deadlines_node(state: AgentState) -> Dict[str, Any]:
    """Extract deadlines and due dates from a document via LLM."""
    return await _node_instance.process(state)
