"""Quick test for Gmail MCP integration with email_reply_node."""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch


async def test_email_reply_with_gmail_mcp():
    """Test that email_reply_node calls gmail_save_draft correctly."""

    # Mock the LLM
    fake_llm_output = json.dumps({
        "replies": [
            {
                "tone": "formal",
                "subject": "Re: Meeting Tomorrow",
                "body": "Thank you for reaching out.",
                "reasoning": "Professional tone"
            },
            {
                "tone": "friendly",
                "subject": "Re: Meeting Tomorrow",
                "body": "Thanks for the message!",
                "reasoning": "Warm tone"
            },
            {
                "tone": "brief",
                "subject": "Re: Meeting Tomorrow",
                "body": "Got it, thanks!",
                "reasoning": "Concise tone"
            }
        ],
        "email_id": "email_123",
        "classification": "high"
    })

    # Import after checking module structure
    from app.nodes.email_reply import email_reply_node
    from langchain_core.messages import HumanMessage, AIMessage

    # Create a mock LLM
    class FakeLLM:
        async def ainvoke(self, messages):
            return AIMessage(content=fake_llm_output)

    # Mock mcp_tools
    mock_gmail_save_draft = AsyncMock(return_value={"id": "draft_123"})
    mock_fetch_prefs = MagicMock(return_value=[])
    mock_fetch_notes = MagicMock(return_value=[])

    # Patch mcp_tools
    with patch("app.nodes.email_reply.mcp_tools") as mock_mcp:
        with patch("app.nodes.email_reply.llm_factory") as mock_llm_factory:
            # Setup mocks
            mock_llm_factory.get_llm.return_value = FakeLLM()
            mock_mcp.gmail_save_draft = mock_gmail_save_draft
            mock_mcp.fetch_preferences = mock_fetch_prefs
            mock_mcp.fetch_notes = mock_fetch_notes

            # Create test state
            state = {
                "messages": [HumanMessage(content="Test email")],
                "context": {
                    "subject": "Meeting Tomorrow",
                    "body": "Let's meet tomorrow",
                    "sender": "john@example.com",
                    "recipients": ["jane@example.com"],
                    "user_id": "user_123",
                    "email_id": "email_123"
                },
                "config": {"llm": {}}
            }

            # Run the node
            result = await email_reply_node(state)

            # Verify that gmail_save_draft was called 3 times (once per tone)
            assert mock_gmail_save_draft.call_count == 3, f"Expected 3 calls, got {mock_gmail_save_draft.call_count}"

            # Verify that the result has draft_count
            assert result["email_reply_result"]["draft_count"] == 3, "draft_count should be 3"

            print("✓ email_reply_node correctly calls gmail_save_draft for each tone")
            print(f"✓ Draft IDs saved: {result['email_reply_result'].get('draft_ids', [])}")

            # Verify the arguments passed to gmail_save_draft
            first_call = mock_gmail_save_draft.call_args_list[0]
            print(f"✓ First draft call kwargs: {first_call.kwargs}")

            return True


if __name__ == "__main__":
    success = asyncio.run(test_email_reply_with_gmail_mcp())
    if success:
        print("\n✓ All Gmail MCP integration tests passed!")
    else:
        print("\n✗ Test failed")
