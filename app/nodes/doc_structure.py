"""Document structure extraction node."""
from typing import Dict, Any

from app.nodes.base_document_node import BaseDocumentNode
from app.utils.observability import observe_node
from app.utils.state import AgentState


class DocStructureNode(BaseDocumentNode):
    """Extract headings, paragraphs, lists, and quotes from documents."""

    @property
    def request_key(self) -> str:
        return "doc_structure_request"

    @property
    def result_key(self) -> str:
        return "doc_structure_result"

    def _build_system_prompt(self) -> str:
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
        mode = params.get("mode", "fast")
        language = params.get("language", "auto")
        detail_level = params.get("detail_level", "medium")

        return f"""mode: {mode}
language: {language}
detail_level: {detail_level}

document:
{text}"""

    def _normalize_result(self, payload: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
        """Validate, filter, and sort structure elements."""
        elements = payload.get("structure", [])
        normalized = []

        for elem in elements:
            if not isinstance(elem, dict):
                continue

            elem_type = elem.get("type")
            if elem_type not in ["heading", "paragraph", "list", "quote"]:
                continue

            if elem_type == "heading":
                level = elem.get("level")
                text = elem.get("text")

                if not text or not isinstance(text, str) or not text.strip():
                    continue

                try:
                    level = int(level)
                    if level < 1 or level > 3:
                        continue
                except (TypeError, ValueError):
                    continue

                elem["level"] = level
                elem["text"] = text.strip()

            elif elem_type == "list":
                items = elem.get("items")
                list_type = elem.get("list_type", "bullet")

                if not items or not isinstance(items, list) or len(items) == 0:
                    continue

                if list_type not in ["bullet", "numbered"]:
                    list_type = "bullet"

                filtered_items = [
                    item.strip() for item in items
                    if isinstance(item, str) and item.strip()
                ]

                if not filtered_items:
                    continue

                elem["items"] = filtered_items
                elem["list_type"] = list_type

            elif elem_type in ["paragraph", "quote"]:
                text = elem.get("text")

                if not text or not isinstance(text, str) or not text.strip():
                    continue

                elem["text"] = text.strip()

            normalized.append({
                "type": elem_type,
                **elem
            })

        normalized.sort(key=lambda x: x.get("position", 999))

        for i, elem in enumerate(normalized):
            elem["position"] = i

        total_elements = len(normalized)
        word_count = 0

        for elem in normalized:
            if elem["type"] in ["heading", "paragraph", "quote"]:
                word_count += len(elem.get("text", "").split())
            elif elem["type"] == "list":
                for item in elem.get("items", []):
                    word_count += len(item.split())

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
        return {
            "detail_level": context.get("detail_level", request.get("detail_level", "medium"))
        }


_node_instance = DocStructureNode()


@observe_node("doc_structure")
async def doc_structure_node(state: AgentState) -> Dict[str, Any]:
    """Extract document structure via LLM."""
    return await _node_instance.process(state)
