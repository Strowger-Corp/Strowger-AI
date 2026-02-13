"""
Gmail MCP Service - Draft Management & Email Operations

Provides MCP tools for:
- Saving email drafts suggested by email_reply_node
- Listing user drafts
- Sending emails (future enhancements)
- Managing email labels & folders

Mock mode: In-memory storage (dev)
Real mode: Gmail API via oauth2 (production)
"""

import os
import json
import uuid
from typing import Dict, Any, List, Optional
from datetime import datetime
from app.services.mcp.server import get_mcp_server
from app.utils.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
MODE = os.getenv("STROWGER_MODE", "mock")
GMAIL_CREDENTIALS_FILE = os.getenv("GMAIL_CREDENTIALS_FILE", "credentials.json")  # Use same as google_calendar
GMAIL_TOKEN_FILE = os.getenv("GMAIL_TOKEN_FILE", "gmail_token.json")
GMAIL_SCOPES = [os.getenv("GMAIL_SCOPES", "https://www.googleapis.com/auth/gmail.modify")]


# ---------------------------------------------------------------------------
# Mock Email Client (for development)
# ---------------------------------------------------------------------------
class MockEmailClient:
    """In-memory email storage for development.
    
    Structure:
    {
        "user_123": {
            "drafts": [
                {
                    "id": "draft_456",
                    "email_id": "email_789",
                    "subject": "Re: Meeting Tomorrow",
                    "body": "Thank you for...",
                    "tone": "formal",
                    "created_at": "2026-02-13T10:30:00",
                    "sent": false
                }
            ]
        }
    }
    """
    
    def __init__(self):
        self.storage: Dict[str, Dict[str, Any]] = {}
    
    def save_draft(self, user_id: str, email_id: str, draft_data: Dict[str, Any]) -> Dict[str, Any]:
        """Save an email draft for a user."""
        if user_id not in self.storage:
            self.storage[user_id] = {"drafts": []}
        
        draft_id = f"draft_{uuid.uuid4().hex[:12]}"
        draft = {
            "id": draft_id,
            "email_id": email_id,
            "subject": draft_data.get("subject", ""),
            "body": draft_data.get("body", ""),
            "tone": draft_data.get("tone", "formal"),
            "created_at": datetime.now().isoformat(),
            "sent": False
        }
        
        self.storage[user_id]["drafts"].append(draft)
        logger.info(f"GMAIL_SAVE_DRAFT user_id={user_id} draft_id={draft_id} tone={draft.get('tone')}")
        
        return draft
    
    def list_drafts(self, user_id: str) -> List[Dict[str, Any]]:
        """List all drafts for a user."""
        if user_id not in self.storage:
            return []
        
        drafts = self.storage[user_id].get("drafts", [])
        unsent = [d for d in drafts if not d.get("sent")]
        logger.info(f"GMAIL_LIST_DRAFTS user_id={user_id} count={len(unsent)}")
        
        return unsent
    
    def send_draft(self, user_id: str, draft_id: str) -> Dict[str, Any]:
        """Mark a draft as sent (simulates sending to Gmail)."""
        if user_id not in self.storage:
            return {"error": f"User {user_id} not found", "success": False}
        
        drafts = self.storage[user_id].get("drafts", [])
        for draft in drafts:
            if draft["id"] == draft_id:
                draft["sent"] = True
                draft["sent_at"] = datetime.now().isoformat()
                logger.info(f"GMAIL_SEND_DRAFT user_id={user_id} draft_id={draft_id}")
                return {
                    "success": True,
                    "draft_id": draft_id,
                    "sent_at": draft["sent_at"],
                    "sent": True
                }
        
        return {"error": f"Draft {draft_id} not found", "success": False}
    
    def delete_draft(self, user_id: str, draft_id: str) -> bool:
        """Delete a draft."""
        if user_id not in self.storage:
            return False
        
        drafts = self.storage[user_id].get("drafts", [])
        original_count = len(drafts)
        self.storage[user_id]["drafts"] = [d for d in drafts if d["id"] != draft_id]
        
        deleted = len(self.storage[user_id]["drafts"]) < original_count
        if deleted:
            logger.info(f"GMAIL_DELETE_DRAFT user_id={user_id} draft_id={draft_id}")
        
        return deleted
    
    def get_email(self, user_id: str, email_id: str) -> Dict[str, Any]:
        """Get a specific email by ID (mock version)."""
        # Mock: return a sample email structure
        email = {
            "id": email_id,
            "thread_id": f"thread_{email_id}",
            "from": "sender@example.com",
            "to": "user@example.com",
            "subject": "Mock Email Subject",
            "body": "This is a mock email body for development purposes.",
            "date": datetime.now().isoformat(),
            "labels": ["INBOX", "UNREAD"],
            "is_read": False
        }
        logger.info(f"GMAIL_GET_EMAIL user_id={user_id} email_id={email_id}")
        return email
    
    def add_label(self, user_id: str, email_id: str, label_name: str) -> Dict[str, Any]:
        """Add a label to an email (mock version)."""
        result = {
            "success": True,
            "email_id": email_id,
            "label_name": label_name,
            "label_id": f"label_{label_name}",
            "labelIds": ["INBOX", "UNREAD", label_name]
        }
        logger.info(f"GMAIL_ADD_LABEL user_id={user_id} email_id={email_id} label={label_name}")
        return result
    
    def mark_as_read(self, user_id: str, email_id: str) -> Dict[str, Any]:
        """Mark an email as read (mock version)."""
        result = {
            "success": True,
            "email_id": email_id,
            "marked_read": True,
            "labelIds": ["INBOX"]
        }
        logger.info(f"GMAIL_MARK_AS_READ user_id={user_id} email_id={email_id}")
        return result
    
    def archive(self, user_id: str, email_id: str) -> Dict[str, Any]:
        """Archive an email - removes from INBOX but keeps in All Mail (mock version)."""
        result = {
            "success": True,
            "email_id": email_id,
            "archived": True,
            "labelIds": []
        }
        logger.info(f"GMAIL_ARCHIVE user_id={user_id} email_id={email_id}")
        return result


# Global mock client instance
_mock_client = MockEmailClient()


# ---------------------------------------------------------------------------
# Real Gmail Service (OAuth2)
# ---------------------------------------------------------------------------

class RealGmailClient:
    """Real Gmail API client using oauth2."""
    
    def __init__(self):
        self.service = None
        self._ensure_service()
    
    def _ensure_service(self):
        """Initialize Gmail service if not already done."""
        if self.service is None:
            self.service = _get_gmail_service()
            if self.service:
                logger.info("Gmail service initialized successfully")
            else:
                logger.error("Failed to initialize Gmail service")
    
    def save_draft(self, user_id: str, email_id: str, draft_data: Dict[str, Any]) -> Dict[str, Any]:
        """Save an email draft to Gmail."""
        if not self.service:
            self._ensure_service()
        
        if not self.service:
            raise Exception("Gmail service not available")
        
        try:
            from email.mime.text import MIMEText
            import base64
            import re
            
            subject = draft_data.get("subject", "")
            body = draft_data.get("body", "")
            recipients = draft_data.get("recipients", [])
            tone = draft_data.get("tone", "formal")
            
            # If no recipients provided and we have an email_id, this is a reply
            # Get the original email's sender to use as recipient
            if not recipients and email_id:
                try:
                    original_msg = self.service.users().messages().get(userId='me', id=email_id).execute()
                    headers = {h['name']: h['value'] for h in original_msg.get('payload', {}).get('headers', [])}
                    from_header = headers.get('From', '')
                    
                    # Extract email address from "Name <email@domain.com>" format
                    email_match = re.search(r'<(.+?)>', from_header)
                    if email_match:
                        reply_to = email_match.group(1)
                    else:
                        reply_to = from_header.strip()
                    
                    if reply_to:
                        recipients = [reply_to]
                        logger.info(f"Auto-detected reply recipient: {reply_to}")
                except Exception as e:
                    logger.warning(f"Could not auto-detect recipient: {e}")
            
            # Create MIME message
            message = MIMEText(body)
            message['To'] = ', '.join(recipients) if recipients else ""
            message['Subject'] = subject
            
            # Add In-Reply-To header if this is a reply
            if email_id:
                try:
                    original_msg = self.service.users().messages().get(userId='me', id=email_id).execute()
                    headers = {h['name']: h['value'] for h in original_msg.get('payload', {}).get('headers', [])}
                    message_id = headers.get('Message-ID', '')
                    if message_id:
                        message['In-Reply-To'] = message_id
                        message['References'] = message_id
                except:
                    pass
            
            # Create draft
            create_message = {
                'raw': base64.urlsafe_b64encode(message.as_bytes()).decode()
            }
            
            draft = self.service.users().drafts().create(userId='me', body={'message': create_message}).execute()
            
            draft_id = draft.get('id', '')
            logger.info(f"GMAIL_SAVE_DRAFT draft_id={draft_id} tone={tone} to={recipients}")
            
            return {
                "id": draft_id,
                "email_id": email_id,
                "subject": subject,
                "body": body,
                "tone": tone,
                "created_at": datetime.now().isoformat(),
                "sent": False
            }
        
        except Exception as e:
            logger.error(f"Failed to save Gmail draft: {e}")
            raise
    
    def list_drafts(self, user_id: str) -> List[Dict[str, Any]]:
        """List all unsent drafts in Gmail."""
        if not self.service:
            self._ensure_service()
        
        if not self.service:
            return []
        
        try:
            results = self.service.users().drafts().list(userId='me', q='is:draft').execute()
            drafts = results.get('drafts', [])
            
            logger.info(f"GMAIL_LIST_DRAFTS user_id={user_id} count={len(drafts)}")
            
            # Return draft summaries (full details would require additional API calls)
            return [
                {
                    "id": d.get('id', ''),
                    "subject": "Draft",  # Would need getMessage() to get full subject
                    "tone": "unknown",
                    "sent": False
                }
                for d in drafts
            ]
        
        except Exception as e:
            logger.error(f"Failed to list Gmail drafts: {e}")
            return []
    
    def send_draft(self, user_id: str, draft_id: str) -> Dict[str, Any]:
        """Send a saved draft."""
        if not self.service:
            self._ensure_service()
        
        if not self.service:
            raise Exception("Gmail service not available")
        
        try:
            self.service.users().drafts().send(userId='me', id=draft_id).execute()
            logger.info(f"GMAIL_SEND_DRAFT draft_id={draft_id}")
            
            return {
                "success": True,
                "draft_id": draft_id,
                "sent_at": datetime.now().isoformat(),
                "sent": True
            }
        
        except Exception as e:
            logger.error(f"Failed to send Gmail draft: {e}")
            raise
    
    def delete_draft(self, user_id: str, draft_id: str) -> bool:
        """Delete a draft."""
        if not self.service:
            self._ensure_service()
        
        if not self.service:
            return False
        
        try:
            self.service.users().drafts().delete(userId='me', id=draft_id).execute()
            logger.info(f"GMAIL_DELETE_DRAFT draft_id={draft_id}")
            return True
        
        except Exception as e:
            logger.error(f"Failed to delete Gmail draft: {e}")
            return False
    
    def get_email(self, user_id: str, email_id: str) -> Dict[str, Any]:
        """Get email by ID and return its content."""
        if not self.service:
            self._ensure_service()
        
        if not self.service:
            raise Exception("Gmail service not available")
        
        try:
            import base64
            message = self.service.users().messages().get(userId='me', id=email_id, format='full').execute()
            
            # Extract headers
            headers = {h['name']: h['value'] for h in message.get('payload', {}).get('headers', [])}
            
            # Extract body
            body = ""
            if 'parts' in message['payload']:
                for part in message['payload']['parts']:
                    if part['mimeType'] == 'text/plain':
                        body_data = part.get('body', {}).get('data', '')
                        if body_data:
                            body = base64.urlsafe_b64decode(body_data).decode('utf-8')
                            break
            else:
                body_data = message['payload'].get('body', {}).get('data', '')
                if body_data:
                    body = base64.urlsafe_b64decode(body_data).decode('utf-8')
            
            email_data = {
                "id": email_id,
                "threadId": message.get('threadId'),
                "from": headers.get('From', ''),
                "to": headers.get('To', ''),
                "subject": headers.get('Subject', ''),
                "date": headers.get('Date', ''),
                "body": body,
                "snippet": message.get('snippet', ''),
                "labelIds": message.get('labelIds', [])
            }
            
            logger.info(f"GMAIL_GET_EMAIL email_id={email_id} subject={email_data['subject']}")
            return email_data
        
        except Exception as e:
            logger.error(f"Failed to get Gmail email: {e}")
            raise
    
    def add_label(self, user_id: str, email_id: str, label_name: str) -> Dict[str, Any]:
        """Add a label to an email."""
        if not self.service:
            self._ensure_service()
        
        if not self.service:
            raise Exception("Gmail service not available")
        
        try:
            # Get or create label ID
            labels = self.service.users().labels().list(userId='me').execute().get('labels', [])
            label_id = None
            
            for label in labels:
                if label['name'] == label_name:
                    label_id = label['id']
                    break
            
            # Create label if it doesn't exist
            if not label_id:
                label_object = {
                    'name': label_name,
                    'labelListVisibility': 'labelShow',
                    'messageListVisibility': 'show'
                }
                created_label = self.service.users().labels().create(userId='me', body=label_object).execute()
                label_id = created_label['id']
                logger.info(f"Created new label: {label_name} (ID: {label_id})")
            
            # Add label to message
            body = {'addLabelIds': [label_id]}
            result = self.service.users().messages().modify(userId='me', id=email_id, body=body).execute()
            
            logger.info(f"GMAIL_ADD_LABEL email_id={email_id} label={label_name}")
            return {
                "success": True,
                "email_id": email_id,
                "label_name": label_name,
                "label_id": label_id,
                "labelIds": result.get('labelIds', [])
            }
        
        except Exception as e:
            logger.error(f"Failed to add Gmail label: {e}")
            raise
    
    def mark_as_read(self, user_id: str, email_id: str) -> Dict[str, Any]:
        """Mark an email as read by removing the UNREAD label."""
        if not self.service:
            self._ensure_service()
        
        if not self.service:
            raise Exception("Gmail service not available")
        
        try:
            body = {'removeLabelIds': ['UNREAD']}
            result = self.service.users().messages().modify(userId='me', id=email_id, body=body).execute()
            
            logger.info(f"GMAIL_MARK_AS_READ email_id={email_id}")
            return {
                "success": True,
                "email_id": email_id,
                "marked_read": True,
                "labelIds": result.get('labelIds', [])
            }
        
        except Exception as e:
            logger.error(f"Failed to mark Gmail email as read: {e}")
            raise
    
    def archive(self, user_id: str, email_id: str) -> Dict[str, Any]:
        """Archive an email by removing the INBOX label."""
        if not self.service:
            self._ensure_service()
        
        if not self.service:
            raise Exception("Gmail service not available")
        
        try:
            body = {'removeLabelIds': ['INBOX']}
            result = self.service.users().messages().modify(userId='me', id=email_id, body=body).execute()
            
            logger.info(f"GMAIL_ARCHIVE email_id={email_id}")
            return {
                "success": True,
                "email_id": email_id,
                "archived": True,
                "labelIds": result.get('labelIds', [])
            }
        
        except Exception as e:
            logger.error(f"Failed to archive Gmail email: {e}")
            raise


def _get_gmail_service():
    """
    Authenticate and return a Gmail service object.
    
    Follows same pattern as google_calendar.py:
    - First run: opens browser for OAuth consent
    - Subsequent runs: uses saved gmail_token.json
    - Auto-refresh on expiry
    """
    try:
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        
        logger.info(f"Initializing Gmail service...")
        logger.info(f"Credentials file: {GMAIL_CREDENTIALS_FILE}")
        logger.info(f"Token file: {GMAIL_TOKEN_FILE}")
        logger.info(f"Scopes: {GMAIL_SCOPES}")
        
        creds = None
        
        if os.path.exists(GMAIL_TOKEN_FILE):
            logger.info(f"Found existing token file {GMAIL_TOKEN_FILE}")
            creds = Credentials.from_authorized_user_file(GMAIL_TOKEN_FILE, GMAIL_SCOPES)
        
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                logger.info("Token expired, refreshing...")
                creds.refresh(Request())
            else:
                logger.info(f"Starting OAuth2 flow with {GMAIL_CREDENTIALS_FILE}...")
                if not os.path.exists(GMAIL_CREDENTIALS_FILE):
                    logger.error(f"Credentials file not found: {GMAIL_CREDENTIALS_FILE}")
                    raise FileNotFoundError(f"Credentials file not found: {GMAIL_CREDENTIALS_FILE}")
                
                flow = InstalledAppFlow.from_client_secrets_file(GMAIL_CREDENTIALS_FILE, GMAIL_SCOPES)
                creds = flow.run_local_server(port=0, access_type='offline', prompt='consent')
            
            with open(GMAIL_TOKEN_FILE, "w") as token:
                token.write(creds.to_json())
            logger.info(f"Saved token to {GMAIL_TOKEN_FILE}")
        
        service = build("gmail", "v1", credentials=creds)
        logger.info("Gmail service initialized successfully!")
        return service
    
    except Exception as e:
        logger.error(f"Could not initialize Gmail API: {type(e).__name__}: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return None


# Global client instance (choose based on MODE)
_mock_client = MockEmailClient()
_real_client = None

def _get_client():
    """Get appropriate client (mock or real)."""
    global _real_client
    
    if MODE == "real":
        if _real_client is None:
            _real_client = RealGmailClient()
        return _real_client
    else:
        return _mock_client



# ---------------------------------------------------------------------------
# MCP Tool Implementations
# ---------------------------------------------------------------------------

async def gmail_save_draft(user_id: str, email_id: str, subject: str, body: str, tone: str = "formal", recipients: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    Save an email reply suggestion as a Gmail draft.
    
    Called by email_reply_node to persist suggested replies.
    Uses real Gmail API if STROWGER_MODE=real, otherwise mock storage.
    
    Args:
        user_id: User identifier
        email_id: Original email ID this is a reply to
        subject: Draft subject line
        body: Draft body text
        tone: Tone variant (formal, friendly, brief)
        recipients: Email addresses to send to
    
    Returns:
        Saved draft object with id, created_at, etc.
    """
    draft_data = {
        "subject": subject,
        "body": body,
        "tone": tone,
        "recipients": recipients or []
    }
    
    client = _get_client()
    draft = client.save_draft(user_id, email_id, draft_data)
    return draft


async def gmail_list_drafts(user_id: str) -> Dict[str, Any]:
    """
    List all unsent email drafts for a user.
    Uses real Gmail API if STROWGER_MODE=real, otherwise mock storage.
    
    Returns:
        List of draft objects with their metadata
    """
    client = _get_client()
    drafts = client.list_drafts(user_id)
    return {
        "user_id": user_id,
        "count": len(drafts),
        "drafts": drafts
    }


async def gmail_send_draft(user_id: str, draft_id: str) -> Dict[str, Any]:
    """
    Send a saved draft (actually send via Gmail API).
    Uses real Gmail API if STROWGER_MODE=real, otherwise marks as sent in mock.
    
    Args:
        user_id: User identifier
        draft_id: Draft to send
    
    Returns:
        Updated draft with sent_at timestamp
    """
    client = _get_client()
    result = client.send_draft(user_id, draft_id)
    return result


async def gmail_delete_draft(user_id: str, draft_id: str) -> Dict[str, bool]:
    """
    Delete a draft (don't send it).
    Uses real Gmail API if STROWGER_MODE=real, otherwise removes from mock storage.
    """
    client = _get_client()
    success = client.delete_draft(user_id, draft_id)
    return {"success": success, "user_id": user_id, "draft_id": draft_id}


async def gmail_get_email(user_id: str, email_id: str) -> Dict[str, Any]:
    """
    Get email content by ID.
    Uses real Gmail API if STROWGER_MODE=real, otherwise returns mock email.
    """
    client = _get_client()
    email_data = client.get_email(user_id, email_id)
    return email_data


async def gmail_add_label(user_id: str, email_id: str, label_name: str) -> Dict[str, Any]:
    """
    Add a label to an email.
    Uses real Gmail API if STROWGER_MODE=real, otherwise modifies mock storage.
    """
    client = _get_client()
    result = client.add_label(user_id, email_id, label_name)
    return result


async def gmail_mark_as_read(user_id: str, email_id: str) -> Dict[str, Any]:
    """
    Mark an email as read by removing the UNREAD label.
    Uses real Gmail API if STROWGER_MODE=real, otherwise modifies mock storage.
    """
    client = _get_client()
    result = client.mark_as_read(user_id, email_id)
    return result


async def gmail_archive(user_id: str, email_id: str) -> Dict[str, Any]:
    """
    Archive an email by removing the INBOX label.
    Uses real Gmail API if STROWGER_MODE=real, otherwise modifies mock storage.
    """
    client = _get_client()
    result = client.archive(user_id, email_id)
    return result


# ---------------------------------------------------------------------------
# MCP Server Registration
# ---------------------------------------------------------------------------

def setup_gmail_service():
    """Register Gmail MCP tools with the MCP server."""
    try:
        mcp = get_mcp_server()
        
        # Register tools
        mcp.register_tool(
            name="gmail_save_draft",
            description="Save an email reply suggestion as a Gmail draft",
            handler=gmail_save_draft,
            input_schema={
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "User identifier"},
                    "email_id": {"type": "string", "description": "Original email ID"},
                    "subject": {"type": "string", "description": "Draft subject line"},
                    "body": {"type": "string", "description": "Draft body text"},
                    "tone": {"type": "string", "description": "Tone variant: formal|friendly|brief"},
                    "recipients": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Email addresses to send to (optional)"
                    }
                },
                "required": ["user_id", "email_id", "subject", "body"]
            }
        )
        
        mcp.register_tool(
            name="gmail_list_drafts",
            description="List all unsent email drafts for a user",
            handler=gmail_list_drafts,
            input_schema={
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "User identifier"}
                },
                "required": ["user_id"]
            }
        )
        
        mcp.register_tool(
            name="gmail_send_draft",
            description="Send a saved draft (marks as sent, future: sends via Gmail)",
            handler=gmail_send_draft,
            input_schema={
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "User identifier"},
                    "draft_id": {"type": "string", "description": "Draft ID to send"}
                },
                "required": ["user_id", "draft_id"]
            }
        )
        
        mcp.register_tool(
            name="gmail_delete_draft",
            description="Delete a draft without sending it",
            handler=gmail_delete_draft,
            input_schema={
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "User identifier"},
                    "draft_id": {"type": "string", "description": "Draft ID to delete"}
                },
                "required": ["user_id", "draft_id"]
            }
        )
        
        mcp.register_tool(
            name="gmail_get_email",
            description="Get email content by ID",
            handler=gmail_get_email,
            input_schema={
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "User identifier"},
                    "email_id": {"type": "string", "description": "Email ID to retrieve"}
                },
                "required": ["user_id", "email_id"]
            }
        )
        
        mcp.register_tool(
            name="gmail_add_label",
            description="Add a label to an email (creates label if needed)",
            handler=gmail_add_label,
            input_schema={
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "User identifier"},
                    "email_id": {"type": "string", "description": "Email ID to label"},
                    "label_name": {"type": "string", "description": "Label name (e.g. 'replied')"}
                },
                "required": ["user_id", "email_id", "label_name"]
            }
        )
        
        mcp.register_tool(
            name="gmail_mark_as_read",
            description="Mark an email as read (removes UNREAD label)",
            handler=gmail_mark_as_read,
            input_schema={
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "User identifier"},
                    "email_id": {"type": "string", "description": "Email ID to mark as read"}
                },
                "required": ["user_id", "email_id"]
            }
        )
        
        mcp.register_tool(
            name="gmail_archive",
            description="Archive an email (removes INBOX label)",
            handler=gmail_archive,
            input_schema={
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "User identifier"},
                    "email_id": {"type": "string", "description": "Email ID to archive"}
                },
                "required": ["user_id", "email_id"]
            }
        )
        
        logger.info("Gmail MCP service registered successfully")
        
    except Exception as e:
        logger.error(f"Failed to setup Gmail MCP service: {e}")
