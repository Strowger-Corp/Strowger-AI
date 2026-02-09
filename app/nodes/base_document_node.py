"""
Base class for document processing nodes.
Provides common functionality for text extraction, LLM calls, and response formatting.
"""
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
    """
    Abstract base class for document processing nodes.

    Handles common operations:
    - Text extraction from state (context.text > request.text > message)
    - Parameter extraction
    - LLM invocation
    - JSON response parsing
    - Error handling

    Subclasses must implement:
    - _build_system_prompt()
    - _build_user_prompt()
    - _normalize_result()
    - _get_custom_parameters()
    - request_key property
    - result_key property
    """

    def __init__(self):
        self.node_name = self.__class__.__name__

    async def process(self, state: AgentState) -> Dict[str, Any]:
        """
        Main processing pipeline.

        Steps:
        1. Extract text from state
        2. Get parameters (mode, language, custom)
        3. Build prompts and call LLM
        4. Parse JSON response
        5. Normalize/validate result
        6. Return formatted response
        """
        messages = state.get("messages", [])
        context = state.get("context", {})
        config = state.get("config") or load_config()
        request = state.get(self.request_key) or {}

        try:
            # Step 1: Extract text
            text = self._extract_text(state)
            if not text:
                return self._error_response(
                    state,
                    f"{self.node_name} requires non-empty text"
                )

            # Step 2: Get parameters
            params = self._get_parameters(state)

            # Update request with actual values
            request["text"] = text
            request.update(params)

            # Step 3: Call LLM
            llm_config = config.get("llm", {})
            llm = llm_factory.get_llm(llm_config)

            system_prompt = self._build_system_prompt()
            user_prompt = self._build_user_prompt(text, params)

            logger.info(f"[{self.node_name}] Processing text (length={len(text)})")

            model_response = await llm.ainvoke([
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ])

            # Step 4: Parse JSON
            raw_output = getattr(model_response, "content", model_response)
            payload = self._extract_json_payload(raw_output)

            # Step 5: Normalize result
            result = self._normalize_result(payload, params)

            # Step 6: Format response
            return self._success_response(state, result, request)

        except Exception as e:
            logger.exception(f"[{self.node_name}] Processing failed: {e}")
            return self._error_response(state, str(e), request)

    def _extract_text(self, state: AgentState) -> Optional[str]:
        """
        Extract text with priority: context.text > request.text > message.

        Args:
            state: Agent state

        Returns:
            Extracted text or None
        """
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
        """
        Extract common parameters from context and request.

        Args:
            state: Agent state

        Returns:
            Parameters dict with mode, language, and custom params
        """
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
        """
        Extract JSON object from LLM response.
        Handles markdown code fences and extracts first valid JSON.

        Args:
            content: LLM response content

        Returns:
            Parsed JSON dict

        Raises:
            ValueError: If no valid JSON found
        """
        # Handle list content (some LLMs return structured output)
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

        # Try direct JSON parse
        try:
            return json.loads(raw_text)
        except json.JSONDecodeError:
            pass

        # Extract JSON from markdown fences or find first JSON object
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
        """
        Format successful response.

        Args:
            state: Agent state
            result: Normalized result
            request: Request parameters

        Returns:
            Response dict
        """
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
        """
        Format error response.

        Args:
            state: Agent state
            error_message: Error description
            request: Request parameters (optional)

        Returns:
            Error response dict
        """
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
        """
        Get task name for this node (e.g., 'doc_structure').
        Default: derives from class name.
        """
        # Convert DocStructureNode -> doc_structure
        name = self.__class__.__name__.replace("Node", "")
        # Convert CamelCase to snake_case
        return re.sub(r'(?<!^)(?=[A-Z])', '_', name).lower()

    # ==================== Abstract Methods (must be implemented by subclasses) ====================

    @abstractmethod
    def _build_system_prompt(self) -> str:
        """
        Build LLM system prompt.
        Should include: task description, JSON schema, rules.

        Returns:
            System prompt string
        """
        pass

    @abstractmethod
    def _build_user_prompt(self, text: str, params: Dict[str, Any]) -> str:
        """
        Build LLM user prompt with text and parameters.

        Args:
            text: Document text to process
            params: Processing parameters (mode, language, etc.)

        Returns:
            User prompt string
        """
        pass

    @abstractmethod
    def _normalize_result(self, payload: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate and normalize LLM output.
        Should filter invalid entries, enforce constraints, add metadata.

        Args:
            payload: Raw LLM output (parsed JSON)
            params: Processing parameters

        Returns:
            Normalized result dict
        """
        pass

    @abstractmethod
    def _get_custom_parameters(self, context: Dict[str, Any], request: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract node-specific parameters.

        Args:
            context: Request context
            request: Node request

        Returns:
            Custom parameters dict
        """
        pass

    @property
    @abstractmethod
    def request_key(self) -> str:
        """
        State key for request data (e.g., 'doc_structure_request').

        Returns:
            Request key string
        """
        pass

    @property
    @abstractmethod
    def result_key(self) -> str:
        """
        State key for result data (e.g., 'doc_structure_result').

        Returns:
            Result key string
        """
        pass
