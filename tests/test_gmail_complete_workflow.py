"""
Test complete Gmail workflow with all 8 operations.
Supports both mock and real modes via STROWGER_MODE env var.

Complete workflow:
1. Get email (read incoming message)
2. Generate reply suggestions (3 tones)
3. Save drafts (all 3 suggestions)
4. Send draft (chosen one)
5. Add label (tag as "replied")
6. Mark as read
7. Archive (remove from inbox)
"""

import os
import sys
import pytest
import asyncio
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Set test mode BEFORE importing modules
os.environ.setdefault("STROWGER_MODE", "mock")

from app.services.mcp.gmail import (
    gmail_get_email,
    gmail_save_draft,
    gmail_list_drafts,
    gmail_send_draft,
    gmail_delete_draft,
    gmail_add_label,
    gmail_mark_as_read,
    gmail_archive
)


@pytest.mark.asyncio
async def test_complete_workflow_mock():
    """Test complete workflow in mock mode."""
    
    user_id = "test_user"
    email_id = "mock_email_001"
    
    # 1. Get email
    print("\n=== Step 1: Get Email ===")
    email = await gmail_get_email(user_id, email_id)
    print(f"Retrieved email: {email['subject']}")
    assert email["id"] == email_id
    assert "subject" in email
    assert "body" in email
    
    # 2. Generate 3 reply suggestions (simulate email_reply_node)
    print("\n=== Step 2: Generate Reply Suggestions ===")
    tones = ["formal", "friendly", "brief"]
    draft_ids = []
    
    for tone in tones:
        result = await gmail_save_draft(
            user_id=user_id,
            email_id=email_id,
            subject=f"Re: {email['subject']}",
            body=f"This is a {tone} reply to your email.",
            tone=tone
        )
        draft_ids.append(result["id"])
        print(f"Saved {tone} draft: {result['id']}")
    
    assert len(draft_ids) == 3
    
    # 3. List drafts
    print("\n=== Step 3: List All Drafts ===")
    drafts = await gmail_list_drafts(user_id)
    print(f"Total drafts: {drafts['count']}")
    assert drafts["count"] >= 3
    
    # 4. Send one draft (e.g., the formal one)
    print("\n=== Step 4: Send Chosen Draft ===")
    chosen_draft = draft_ids[0]  # Send formal reply
    send_result = await gmail_send_draft(user_id, chosen_draft)
    print(f"Sent draft: {chosen_draft}")
    assert send_result["success"] is True
    assert send_result["sent"] is True
    
    # 5. Add label to original email
    print("\n=== Step 5: Tag as 'replied' ===")
    label_result = await gmail_add_label(user_id, email_id, "replied")
    print(f"Added label: {label_result['label_name']}")
    assert label_result["success"] is True
    assert label_result["label_name"] == "replied"
    
    # 6. Mark as read
    print("\n=== Step 6: Mark as Read ===")
    read_result = await gmail_mark_as_read(user_id, email_id)
    print(f"Marked as read: {email_id}")
    assert read_result["success"] is True
    assert read_result["marked_read"] is True
    
    # 7. Archive
    print("\n=== Step 7: Archive Email ===")
    archive_result = await gmail_archive(user_id, email_id)
    print(f"Archived: {email_id}")
    assert archive_result["success"] is True
    assert archive_result["archived"] is True
    
    # 8. Cleanup: Delete remaining unsent drafts
    print("\n=== Step 8: Cleanup Unsent Drafts ===")
    for draft_id in draft_ids[1:]:  # Delete the 2 unsent drafts
        delete_result = await gmail_delete_draft(user_id, draft_id)
        print(f"Deleted draft: {draft_id}")
        assert delete_result["success"] is True
    
    print("\n✅ Complete workflow test PASSED")


@pytest.mark.asyncio
async def test_individual_new_operations():
    """Test each new operation independently."""
    
    user_id = "test_user"
    
    # Test get_email
    print("\n=== Test: Get Email ===")
    email = await gmail_get_email(user_id, "email_123")
    assert email["id"] == "email_123"
    assert "subject" in email
    assert "body" in email
    print(f"✅ get_email: {email['subject']}")
    
    # Test add_label
    print("\n=== Test: Add Label ===")
    label_result = await gmail_add_label(user_id, "email_123", "important")
    assert label_result["success"] is True
    assert label_result["label_name"] == "important"
    print(f"✅ add_label: {label_result['label_name']}")
    
    # Test mark_as_read
    print("\n=== Test: Mark as Read ===")
    read_result = await gmail_mark_as_read(user_id, "email_123")
    assert read_result["success"] is True
    assert read_result["marked_read"] is True
    print(f"✅ mark_as_read: email_123")
    
    # Test archive
    print("\n=== Test: Archive ===")
    archive_result = await gmail_archive(user_id, "email_123")
    assert archive_result["success"] is True
    assert archive_result["archived"] is True
    print(f"✅ archive: email_123")


@pytest.mark.asyncio
@pytest.mark.skipif(os.getenv("STROWGER_MODE") != "real", reason="Only run with STROWGER_MODE=real")
async def test_real_gmail_workflow():
    """
    Test workflow with real Gmail API.
    
    Prerequisites:
    - STROWGER_MODE=real
    - credentials.json in project root
    - OAuth2 consent completed (gmail_token.json exists or will be created)
    - Test email ID from your Gmail inbox
    
    Usage:
        STROWGER_MODE=real pytest tests/test_gmail_complete_workflow.py::test_real_gmail_workflow -v
    """
    
    user_id = "me"
    
    # You need to replace this with a real email ID from your Gmail
    # Get one by running: gmail_list_drafts or checking Gmail web interface
    email_id = input("\nEnter a real Gmail message ID to test (or press Enter to skip): ").strip()
    
    if not email_id:
        pytest.skip("No email ID provided for real Gmail test")
    
    print(f"\n🔴 TESTING WITH REAL GMAIL API 🔴")
    print(f"Email ID: {email_id}")
    
    # 1. Get email
    print("\n=== Step 1: Get Real Email ===")
    email = await gmail_get_email(user_id, email_id)
    print(f"Subject: {email['subject']}")
    print(f"From: {email['from']}")
    print(f"Snippet: {email['snippet']}")
    
    # 2. Save one test draft
    print("\n=== Step 2: Save Test Draft ===")
    draft_result = await gmail_save_draft(
        user_id=user_id,
        email_id=email_id,
        subject=f"Re: {email['subject']}",
        body="This is an automated test reply from Strowger-AI. Please ignore.",
        tone="formal"
    )
    draft_id = draft_result["draft_id"]
    print(f"✅ Created draft: {draft_id}")
    
    # 3. Add test label
    print("\n=== Step 3: Add Label ===")
    label_result = await gmail_add_label(user_id, email_id, "strowger-test")
    print(f"✅ Added label: {label_result['label_name']}")
    
    # 4. Mark as read (only if it's unread)
    print("\n=== Step 4: Mark as Read ===")
    read_result = await gmail_mark_as_read(user_id, email_id)
    print(f"✅ Marked as read")
    
    # 5. Archive (optional - comment out if you want to keep in inbox)
    # print("\n=== Step 5: Archive ===")
    # archive_result = await gmail_archive(user_id, email_id)
    # print(f"✅ Archived email")
    
    # 6. Cleanup: Delete test draft
    print("\n=== Step 6: Cleanup Test Draft ===")
    delete_result = await gmail_delete_draft(user_id, draft_id)
    print(f"✅ Deleted test draft")
    
    print("\n✅ Real Gmail workflow test PASSED")


if __name__ == "__main__":
    print(f"Test mode: {os.getenv('STROWGER_MODE', 'mock')}")
    
    print("\n" + "="*60)
    print("TESTING: Complete Workflow (Mock Mode)")
    print("="*60)
    asyncio.run(test_complete_workflow_mock())
    
    print("\n" + "="*60)
    print("TESTING: Individual New Operations")
    print("="*60)
    asyncio.run(test_individual_new_operations())
    
    print("\n" + "="*60)
    print("ALL TESTS PASSED!")
    print("="*60)
    
    if os.getenv("STROWGER_MODE") == "real":
        print("\n" + "="*60)
        print("TESTING: Real Gmail API")
        print("="*60)
        asyncio.run(test_real_gmail_workflow())
