"""Test Gmail MCP service directly without full orchestrator import."""

import asyncio


async def test_gmail_service_directly():
    """Test Gmail MCP service in isolation."""
    
    # Import Gmail service directly
    from app.services.mcp.gmail import (
        gmail_save_draft,
        gmail_list_drafts,
        gmail_delete_draft,
        MockEmailClient
    )
    
    print("✓ Gmail service imports successful")
    
    # Test MockEmailClient directly
    client = MockEmailClient()
    
    # Save a draft
    draft = await gmail_save_draft(
        user_id="user_123",
        email_id="email_456",
        subject="Re: Test email",
        body="This is a reply to the test email.",
        tone="formal",
        recipients=["test@example.com"]
    )
    
    print(f"✓ Draft saved: {draft}")
    assert draft["id"], "Draft should have an ID"
    assert draft["tone"] == "formal", "Draft should have correct tone"
    
    # List drafts
    drafts_list = await gmail_list_drafts(user_id="user_123")
    print(f"✓ Drafts listed: {drafts_list}")
    assert drafts_list["count"] == 1, "Should have 1 draft"
    
    # Save another draft with different tone
    draft2 = await gmail_save_draft(
        user_id="user_123",
        email_id="email_456",
        subject="Re: Test email",
        body="Ha, thanks for the email!",
        tone="friendly",
        recipients=["test@example.com"]
    )
    
    # List drafts again
    drafts_list = await gmail_list_drafts(user_id="user_123")
    print(f"✓ Drafts after second save: {drafts_list}")
    assert drafts_list["count"] == 2, "Should have 2 drafts"
    
    # Delete a draft
    deleted = await gmail_delete_draft(
        user_id="user_123",
        draft_id=draft["id"]
    )
    
    print(f"✓ Draft deleted: {deleted}")
    assert deleted["success"], "Delete should succeed"
    
    # Verify count after deletion
    drafts_list = await gmail_list_drafts(user_id="user_123")
    print(f"✓ Drafts after deletion: {drafts_list}")
    assert drafts_list["count"] == 1, "Should have 1 draft left"
    
    print("\n✓ All Gmail service tests passed!")
    return True


if __name__ == "__main__":
    try:
        result = asyncio.run(test_gmail_service_directly())
        if result:
            print("\n✓✓✓ Gmail MCP Service Test Suite PASSED ✓✓✓")
    except Exception as e:
        print(f"\n✗ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
