#!/usr/bin/env python3
"""Golden parsing tests for French calendar prompts."""

import unittest

from llm.agent import CalendarLLMAgent


class _FakeLLM:
    def __init__(self, response: str):
        self._response = response

    async def invoke(self, _messages):
        return self._response


def _build_agent(fake_response: str) -> CalendarLLMAgent:
    agent = CalendarLLMAgent.__new__(CalendarLLMAgent)
    agent.llm = _FakeLLM(fake_response)
    agent.config = None
    return agent


class TestAgentParsing(unittest.IsolatedAsyncioTestCase):
    async def test_list_tomorrow_afternoon_window(self):
        agent = _build_agent(
            """```json
{"startDate":"2026-02-05","endDate":"2026-02-05","maxResults":10}
```"""
        )
        result = await agent.parse_list_events("Liste mes evenements de demain apres midi stp")
        self.assertEqual(result["timeMin"], "2026-02-05T12:00:00+01:00")
        self.assertEqual(result["timeMax"], "2026-02-05T17:59:59+01:00")

    async def test_list_tomorrow_morning_window(self):
        agent = _build_agent(
            """```json
{"startDate":"2026-02-05","endDate":"2026-02-05","maxResults":10}
```"""
        )
        result = await agent.parse_list_events("Liste mes evenements de demain matin")
        self.assertEqual(result["timeMin"], "2026-02-05T06:00:00+01:00")
        self.assertEqual(result["timeMax"], "2026-02-05T11:59:59+01:00")


if __name__ == "__main__":
    unittest.main()
