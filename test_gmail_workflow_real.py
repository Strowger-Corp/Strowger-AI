"""
Test Gmail Complete Workflow with REAL Gmail API

This script tests the complete email workflow with your real Gmail account:
1. Lists your recent emails
2. You select one to test with
3. Generates 3 reply suggestions (formal, friendly, brief)
4. Saves all 3 as Gmail drafts
5. You review them in Gmail web interface
6. (Optional) Sends one draft
7. Adds "strowger-test" label
8. Marks as read
9. Archives the email
10. Cleans up test drafts

Prerequisites:
- STROWGER_MODE=real in .env
- credentials.json in project root
- Gmail API activated in Google Cloud Console
- OAuth consent completed (or will open browser)
"""

import os
import sys
import asyncio
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Set REAL mode
os.environ["STROWGER_MODE"] = "real"

from app.services.mcp.gmail import (
    gmail_get_email,
    gmail_save_draft,
    gmail_list_drafts,
    gmail_send_draft,
    gmail_delete_draft,
    gmail_add_label,
    gmail_mark_as_read,
    gmail_archive,
    _get_gmail_service
)


async def list_recent_emails():
    """List recent emails to select one for testing."""
    print("\n🔍 Fetching your recent emails...")
    
    try:
        service = _get_gmail_service()
        results = service.users().messages().list(
            userId='me',
            maxResults=10,
            labelIds=['INBOX']
        ).execute()
        
        messages = results.get('messages', [])
        
        if not messages:
            print("❌ No emails found in your inbox")
            return []
        
        print(f"\n📧 Found {len(messages)} recent emails:\n")
        
        email_list = []
        for idx, msg in enumerate(messages, 1):
            # Get email details
            email = await gmail_get_email('me', msg['id'])
            email_list.append(email)
            
            print(f"{idx}. From: {email['from']}")
            print(f"   Subject: {email['subject']}")
            print(f"   Date: {email['date']}")
            print(f"   Labels: {', '.join(email.get('labelIds', []))}")
            print()
        
        return email_list
        
    except Exception as e:
        print(f"❌ Error fetching emails: {e}")
        return []


async def test_complete_workflow_real():
    """Test complete workflow with real Gmail API."""
    
    print("\n" + "="*70)
    print("🔴 GMAIL WORKFLOW TEST - REAL MODE 🔴")
    print("="*70)
    
    # Step 0: List recent emails
    emails = await list_recent_emails()
    
    if not emails:
        print("❌ Cannot proceed without emails")
        return
    
    # User selects an email
    while True:
        try:
            choice = input(f"\n👉 Select email number (1-{len(emails)}) or 'q' to quit: ").strip()
            if choice.lower() == 'q':
                print("Test cancelled")
                return
            
            idx = int(choice) - 1
            if 0 <= idx < len(emails):
                break
            else:
                print(f"❌ Please enter a number between 1 and {len(emails)}")
        except ValueError:
            print("❌ Invalid input. Please enter a number.")
    
    selected_email = emails[idx]
    email_id = selected_email['id']
    
    print(f"\n✅ Selected: {selected_email['subject']}")
    print(f"📧 Email ID: {email_id}")
    
    # Confirm
    confirm = input("\n⚠️  This will create drafts and modify this email. Continue? (y/n): ").strip().lower()
    if confirm != 'y':
        print("Test cancelled")
        return
    
    user_id = "me"
    
    # Step 1: Get email (already have it, but show it)
    print("\n" + "="*70)
    print("STEP 1: Get Email Content")
    print("="*70)
    print(f"✅ Subject: {selected_email['subject']}")
    print(f"✅ From: {selected_email['from']}")
    print(f"✅ Snippet: {selected_email['snippet'][:100]}...")
    
    # Step 2: Generate 3 reply suggestions
    print("\n" + "="*70)
    print("STEP 2: Generate 3 Reply Suggestions")
    print("="*70)
    
    tones = ["formal", "friendly", "brief"]
    draft_ids = []
    
    for tone in tones:
        print(f"\n📝 Creating {tone} draft...")
        result = await gmail_save_draft(
            user_id=user_id,
            email_id=email_id,
            subject=f"Re: {selected_email['subject']}",
            body=f"This is a {tone} test reply from Strowger-AI.\n\n"
                 f"Original email:\n{selected_email['snippet'][:200]}...\n\n"
                 f"[This is an automated test - you can delete this draft]",
            tone=tone
        )
        draft_ids.append(result["id"])
        print(f"✅ Saved {tone} draft: {result['id']}")
    
    print(f"\n✅ Created {len(draft_ids)} drafts in your Gmail")
    
    # Step 3: List all drafts
    print("\n" + "="*70)
    print("STEP 3: List All Drafts")
    print("="*70)
    drafts = await gmail_list_drafts(user_id)
    print(f"✅ Total drafts in your account: {drafts['count']}")
    
    # Step 4: Review drafts in Gmail
    print("\n" + "="*70)
    print("STEP 4: Review Drafts")
    print("="*70)
    print("📧 Please check your Gmail web interface:")
    print("   https://mail.google.com/mail/u/0/#drafts")
    print("\n   You should see 3 new drafts:")
    for tone, draft_id in zip(tones, draft_ids):
        print(f"   - {tone.capitalize()} reply (ID: {draft_id})")
    
    input("\n👉 Press ENTER after reviewing drafts...")
    
    # Step 5: Ask if user wants to send one (optional)
    print("\n" + "="*70)
    print("STEP 5: Send Draft (Optional)")
    print("="*70)
    send_draft = input("❓ Do you want to SEND one draft? (y/n): ").strip().lower()
    
    if send_draft == 'y':
        print("\nWhich draft do you want to send?")
        for idx, tone in enumerate(tones, 1):
            print(f"  {idx}. {tone.capitalize()} reply")
        
        while True:
            try:
                choice = int(input(f"\n👉 Select draft (1-{len(tones)}) or 0 to skip: ").strip())
                if choice == 0:
                    print("⏭️  Skipped sending")
                    break
                elif 1 <= choice <= len(tones):
                    chosen_idx = choice - 1
                    chosen_draft = draft_ids[chosen_idx]
                    
                    confirm_send = input(f"\n⚠️  REALLY send {tones[chosen_idx]} draft? (yes/no): ").strip().lower()
                    if confirm_send == 'yes':
                        print(f"\n📤 Sending {tones[chosen_idx]} draft...")
                        send_result = await gmail_send_draft(user_id, chosen_draft)
                        print(f"✅ Sent! {send_result}")
                        # Remove from draft_ids so we don't delete it
                        draft_ids.pop(chosen_idx)
                    else:
                        print("Send cancelled")
                    break
            except (ValueError, IndexError):
                print("Invalid choice")
    
    # Step 6: Add label
    print("\n" + "="*70)
    print("STEP 6: Add Label")
    print("="*70)
    print("🏷️  Adding 'strowger-test' label to original email...")
    label_result = await gmail_add_label(user_id, email_id, "strowger-test")
    print(f"✅ Label added: {label_result['label_name']}")
    
    # Step 7: Mark as read
    print("\n" + "="*70)
    print("STEP 7: Mark as Read")
    print("="*70)
    print("👁️  Marking email as read...")
    read_result = await gmail_mark_as_read(user_id, email_id)
    print(f"✅ Marked as read")
    
    # Step 8: Archive (optional)
    print("\n" + "="*70)
    print("STEP 8: Archive Email (Optional)")
    print("="*70)
    do_archive = input("❓ Archive this email? (y/n): ").strip().lower()
    
    if do_archive == 'y':
        print("📦 Archiving email...")
        archive_result = await gmail_archive(user_id, email_id)
        print(f"✅ Archived (removed from INBOX, kept in All Mail)")
    else:
        print("⏭️  Skipped archiving")
    
    # Step 9: Cleanup drafts
    print("\n" + "="*70)
    print("STEP 9: Cleanup Test Drafts")
    print("="*70)
    
    if draft_ids:
        print(f"🧹 Deleting {len(draft_ids)} test drafts...")
        for draft_id in draft_ids:
            delete_result = await gmail_delete_draft(user_id, draft_id)
            print(f"✅ Deleted draft: {draft_id}")
    else:
        print("✅ No drafts to clean up")
    
    # Final summary
    print("\n" + "="*70)
    print("✅ COMPLETE WORKFLOW TEST FINISHED")
    print("="*70)
    print("\n📋 Summary:")
    print(f"   - Tested with: {selected_email['subject']}")
    print(f"   - Created: 3 reply drafts")
    print(f"   - Added label: strowger-test")
    print(f"   - Marked as read: Yes")
    print(f"   - Archived: {'Yes' if do_archive == 'y' else 'No'}")
    print(f"   - Cleaned up: {len(draft_ids)} drafts")
    print("\n✅ All Gmail operations working perfectly!")


if __name__ == "__main__":
    # Check prerequisites
    print("\n🔍 Checking prerequisites...")
    
    if not os.path.exists("credentials.json"):
        print("❌ ERROR: credentials.json not found!")
        print("   Download OAuth2 credentials from Google Cloud Console")
        print("   and save as credentials.json in project root")
        sys.exit(1)
    
    print("✅ credentials.json found")
    
    if os.getenv("STROWGER_MODE") != "real":
        print("⚠️  Setting STROWGER_MODE=real")
        os.environ["STROWGER_MODE"] = "real"
    
    print("✅ STROWGER_MODE=real")
    
    print("\n🚀 Starting Real Gmail Workflow Test...")
    print("⚠️  This will interact with your actual Gmail account!")
    
    asyncio.run(test_complete_workflow_real())
