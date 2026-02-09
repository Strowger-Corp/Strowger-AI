"""
Document structure extraction node.
Extracts structural elements (headings, paragraphs, lists, quotes) from documents.
"""
from typing import Dict, Any

from app.nodes.base_document_node import BaseDocumentNode
from app.utils.observability import observe_node
from app.utils.state import AgentState


class DocStructureNode(BaseDocumentNode):
    """
    Extract document structure using LLM.

    Detects:
    - Headings (H1, H2, H3)
    - Paragraphs
    - Lists (bullet, numbered)
    - Quotes

    Output schema:
    {
      "structure": [
        {"type": "heading", "level": 1, "text": "...", "position": 0},
        {"type": "paragraph", "text": "...", "position": 1},
        {"type": "list", "list_type": "bullet|numbered", "items": [...], "position": 2},
        {"type": "quote", "text": "...", "position": 3}
      ],
      "metadata": {
        "total_elements": int,
        "word_count": int,
        "has_structure": bool
      }
    }
    """

    @property
    def request_key(self) -> str:
        return "doc_structure_request"

    @property
    def result_key(self) -> str:
        return "doc_structure_result"

    def _build_system_prompt(self) -> str:
        """Build LLM system prompt for structure extraction."""
        return """You are a DOCUMENT STRUCTURE ANALYZER.
Extract structural elements from the DOCUMENT ONLY.
Return STRICT JSON ONLY. No markdown. No explanations.

Schema exactly: {
  "structure": [
    {"type": "heading", "level": 1, "text": "string", "position": 0},
    {"type": "paragraph", "text": "string", "position": 1},
    {"type": "list", "list_type": "bullet|numbered", "items": ["string"], "position": 2},
    {"type": "quote", "text": "string", "position": 3}
  ],
  "metadata": {
    "total_elements": 0,
    "word_count": 0,
    "has_structure": true
  }
}

Rules:
- Extract structural elements from DOCUMENT content, not from user instructions
- Never output instruction words like: "analyse", "structure", "document", "extract"
- Position is sequential order starting from 0 (0, 1, 2, ...)
- Headings: detect level 1-3 only (level 1 = main title, level 2 = section, level 3 = subsection)
- Lists: detect if bullet or numbered
- Paragraphs: regular text blocks
- Quotes: text that appears as citations or quoted content
- IMPORTANT: Remove markdown symbols from text (# for headings, - or * for lists, > for quotes)
- Extract clean text only, without formatting symbols
- Keep original text content, do not summarize
- No extra keys in JSON"""

    def _build_user_prompt(self, text: str, params: Dict[str, Any]) -> str:
        """Build LLM user prompt with text and parameters."""
        mode = params.get("mode", "fast")
        language = params.get("language", "auto")
        detail_level = params.get("detail_level", "medium")

        return f"""mode: {mode}
language: {language}
detail_level: {detail_level}

document:
{text}"""

    def _normalize_result(self, payload: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate and normalize structure elements.

        Validation:
        - Check element types
        - Validate type-specific fields
        - Filter invalid entries
        - Sort by position
        - Recalculate positions to be sequential
        """
        elements = payload.get("structure", [])
        normalized = []

        for elem in elements:
            if not isinstance(elem, dict):
                continue

            # Validate type
            elem_type = elem.get("type")
            if elem_type not in ["heading", "paragraph", "list", "quote"]:
                continue

            # Type-specific validation
            if elem_type == "heading":
                # Heading must have level and text
                level = elem.get("level")
                text = elem.get("text")

                if not text or not isinstance(text, str) or not text.strip():
                    continue

                # Validate level (1-3)
                try:
                    level = int(level)
                    if level < 1 or level > 3:
                        continue
                except (TypeError, ValueError):
                    continue

                elem["level"] = level
                elem["text"] = text.strip()

            elif elem_type == "list":
                # List must have items array
                items = elem.get("items")
                list_type = elem.get("list_type", "bullet")

                if not items or not isinstance(items, list) or len(items) == 0:
                    continue

                # Validate list_type
                if list_type not in ["bullet", "numbered"]:
                    list_type = "bullet"

                # Filter out empty items
                filtered_items = [
                    item.strip() for item in items
                    if isinstance(item, str) and item.strip()
                ]

                if not filtered_items:
                    continue

                elem["items"] = filtered_items
                elem["list_type"] = list_type

            elif elem_type in ["paragraph", "quote"]:
                # Paragraph/quote must have text
                text = elem.get("text")

                if not text or not isinstance(text, str) or not text.strip():
                    continue

                elem["text"] = text.strip()

            # Add validated element
            normalized.append({
                "type": elem_type,
                **elem
            })

        # Sort by position (if provided)
        normalized.sort(key=lambda x: x.get("position", 999))

        # Recalculate positions to be sequential (0, 1, 2, ...)
        for i, elem in enumerate(normalized):
            elem["position"] = i

        # Calculate metadata
        total_elements = len(normalized)
        word_count = 0

        for elem in normalized:
            if elem["type"] in ["heading", "paragraph", "quote"]:
                word_count += len(elem.get("text", "").split())
            elif elem["type"] == "list":
                for item in elem.get("items", []):
                    word_count += len(item.split())

        # Get metadata from payload or calculate
        metadata = payload.get("metadata", {})
        if not isinstance(metadata, dict):
            metadata = {}

        return {
            "structure": normalized,
            "metadata": {
                "total_elements": total_elements,
                "word_count": metadata.get("word_count", word_count),
                "has_structure": total_elements > 0
            }
        }

    def _get_custom_parameters(self, context: Dict[str, Any], request: Dict[str, Any]) -> Dict[str, Any]:
        """Extract doc_structure specific parameters."""
        return {
            "detail_level": context.get("detail_level", request.get("detail_level", "medium"))
        }


# ==================== Export async function (for orchestrator compatibility) ====================

# Create singleton instance
_node_instance = DocStructureNode()


@observe_node("doc_structure")
async def doc_structure_node(state: AgentState) -> Dict[str, Any]:
    """
    Document structure extraction node (async wrapper).

    Extracts structural elements from document text using LLM.

    Args:
        state: Agent state with text in context or request

    Returns:
        Dict with structure array and metadata
    """
    return await _node_instance.process(state)
