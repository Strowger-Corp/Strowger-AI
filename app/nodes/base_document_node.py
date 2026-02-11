"""Base class for document processing nodes."""
import json
import re
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage

from app.utils.state import AgentState
from app.utils import llm_factory
from app.utils.logger import get_logger
from config import load_config

logger = get_logger(__name__)


class BaseDocumentNode(ABC):
    """Abstract base for document nodes. Subclasses implement prompts and normalization."""

    def __init__(self):
        self.node_name = self.__class__.__name__

    async def process(self, state: AgentState) -> Dict[str, Any]:
        """Extract text → build prompts → call LLM → parse JSON → normalize → return."""
        messages = state.get("messages", [])
        context = state.get("context", {})
        config = state.get("config") or load_config()
        request = state.get(self.request_key) or {}

        try:
            # Extract text
            text = self._extract_text(state)
            if not text:
                return self._error_response(
                    state,
                    f"{self.node_name} requires non-empty text"
                )

            # Get parameters
            params = self._get_parameters(state)

            # Update request
            request["text"] = text
            request.update(params)

            # Call LLM
            llm_config = config.get("llm", {})
            llm = llm_factory.get_llm(llm_config)

            system_prompt = self._build_system_prompt()
            user_prompt = self._build_user_prompt(text, params)

            logger.info(f"[{self.node_name}] Processing text (length={len(text)})")

            model_response = await llm.ainvoke([
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ])

            # Parse JSON
            raw_output = getattr(model_response, "content", model_response)
            payload = self._extract_json_payload(raw_output)

            # Normalize
            result = self._normalize_result(payload, params)

            # Format response
            return self._success_response(state, result, request)

        except Exception as e:
            logger.exception(f"[{self.node_name}] Processing failed: {e}")
            return self._error_response(state, str(e), request)

    def _extract_text(self, state: AgentState) -> Optional[str]:
        """Extract text: context.text > request.text > last message."""
        context = state.get("context", {})
        request = state.get(self.request_key, {})
        messages = state.get("messages", [])

        # Priority 1: context.text (explicit document)
        context_text = context.get("text")
        if isinstance(context_text, str) and context_text.strip():
            return context_text.strip()

        # Priority 2: request.text (from previous routing)
        request_text = request.get("text")
        if isinstance(request_text, str) and request_text.strip():
            return request_text.strip()

        # Priority 3: last message content (fallback)
        if messages:
            last_message = messages[-1]
            if isinstance(last_message, HumanMessage) and isinstance(last_message.content, str):
                text = last_message.content.strip()
                if text:
                    return text

        return None

    def _get_parameters(self, state: AgentState) -> Dict[str, Any]:
        """Extract mode, language, and custom params from state."""
        context = state.get("context", {})
        request = state.get(self.request_key, {})

        # Check if task-based routing (context.task = node_name)
        task_is_current = context.get("task") == self._get_task_name()

        # Priority: context if task-based, otherwise request
        if task_is_current:
            params = {
                "mode": context.get("mode", "fast"),
                "language": context.get("language", "auto"),
            }
            params.update(self._get_custom_parameters(context, {}))
        else:
            params = {
                "mode": request.get("mode", context.get("mode", "fast")),
                "language": request.get("language", context.get("language", "auto")),
            }
            params.update(self._get_custom_parameters(context, request))

        return params

    def _extract_json_payload(self, content: Any) -> Dict[str, Any]:
        """Extract JSON from LLM response, handling code fences."""
        if isinstance(content, list):
            parts: List[str] = []
            for part in content:
                if isinstance(part, dict):
                    text_part = part.get("text")
                    if text_part is not None:
                        parts.append(str(text_part))
                else:
                    parts.append(str(part))
            raw_text = "".join(parts).strip()
        else:
            raw_text = str(content).strip()

        if isinstance(content, list):
            parts: List[str] = []
            for part in content:
                if isinstance(part, dict):
                    text_part = part.get("text")
                    if text_part is not None:
                        parts.append(str(text_part))
                else:
                    parts.append(str(part))
            raw_text = "".join(parts).strip()
        else:
            raw_text = str(content).strip()

        if not raw_text:
            raise ValueError("Empty model output")

        try:
            return json.loads(raw_text)
        except json.JSONDecodeError:
            pass

        start = raw_text.find("{")
        end = raw_text.rfind("}")

        if start < 0 or end < 0 or end <= start:
            raise ValueError("No JSON object found in model output")

        json_text = raw_text[start : end + 1]

        try:
            return json.loads(json_text)
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in model output: {e}")

    def _success_response(
        self,
        state: AgentState,
        result: Dict[str, Any],
        request: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Format successful response."""
        messages = state.get("messages", [])
        response_text = json.dumps(result, ensure_ascii=False)

        return {
            "messages": messages + [AIMessage(content=response_text)],
            self.result_key: result,
            self.request_key: request,
            "response": response_text,
            "route_key": None,
        }

    def _error_response(
        self,
        state: AgentState,
        error_message: str,
        request: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Format error response."""
        messages = state.get("messages", [])

        response = {
            "messages": messages,
            "error": error_message,
            "route_key": None,
        }

        if request is not None:
            response[self.request_key] = request

        return response

    def _get_task_name(self) -> str:
        """Derive task name from class name (e.g. DocStructureNode → doc_structure)."""
        # Convert DocStructureNode -> doc_structure
        name = self.__class__.__name__.replace("Node", "")
        # Convert CamelCase to snake_case
        return re.sub(r'(?<!^)(?=[A-Z])', '_', name).lower()

    # Abstract methods — implement in subclasses

    @abstractmethod
    def _build_system_prompt(self) -> str:
        """Build LLM system prompt."""
        pass

    @abstractmethod
    def _build_user_prompt(self, text: str, params: Dict[str, Any]) -> str:
        """Build LLM user prompt with text and parameters."""
        pass

    @abstractmethod
    def _normalize_result(self, payload: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
        """Validate and normalize LLM output."""
        pass

    @abstractmethod
    def _get_custom_parameters(self, context: Dict[str, Any], request: Dict[str, Any]) -> Dict[str, Any]:
        """Extract node-specific parameters."""
        pass

    @property
    @abstractmethod
    def request_key(self) -> str:
        """State key for request data (e.g. 'doc_structure_request')."""
        pass

    @property
    @abstractmethod
    def result_key(self) -> str:
        """State key for result data (e.g. 'doc_structure_result')."""
        pass
