import os
import json
import base64
import datetime
import asyncio
import re
from typing import Dict, Any, List, Optional
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from app.services.mcp.server import get_mcp_server
from app.utils.logger import get_logger
from dotenv import load_dotenv

load_dotenv() 
logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
SCOPES = [os.getenv("GOOGLE_CALENDAR_SCOPES", "https://www.googleapis.com/auth/calendar")]
CREDENTIALS_JSON_B64 = os.getenv("GOOGLE_CALENDAR_CREDENTIALS_JSON_BASE64")
print(f"[CALENDAR] Loaded CREDENTIALS_JSON_B64: {'✓' if CREDENTIALS_JSON_B64 else '✗'}")
TOKEN_JSON_B64 = os.getenv("GOOGLE_CALENDAR_TOKEN_JSON_BASE64")

CREDENTIALS_JSON = None
TOKEN_JSON = None

if CREDENTIALS_JSON_B64:
    try:
        CREDENTIALS_JSON = base64.b64decode(CREDENTIALS_JSON_B64).decode('utf-8')
    except Exception as e:
        logger.error(f"[CALENDAR] Failed to decode CREDENTIALS_JSON_BASE64: {e}")

if TOKEN_JSON_B64:
    try:
        TOKEN_JSON = base64.b64decode(TOKEN_JSON_B64).decode('utf-8')
    except Exception as e:
        logger.error(f"[CALENDAR] Failed to decode TOKEN_JSON_BASE64: {e}")

# Project root for .env updates
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
ENV_PATH = os.path.join(PROJECT_ROOT, ".env")

# Diagnostic: Log env var status at module load
logger.info("[CALENDAR] Configuration loaded from base64 env vars:")
logger.info(f"  - Credentials: {'✓ loaded' if CREDENTIALS_JSON else '✗ failed'} ({len(CREDENTIALS_JSON) if CREDENTIALS_JSON else 0} chars)")
logger.info(f"  - Token: {'✓ loaded' if TOKEN_JSON else '✗ failed'} ({len(TOKEN_JSON) if TOKEN_JSON else 0} chars)")


def _update_token_in_env(new_token_json: str) -> bool:
    """
    Update GOOGLE_CALENDAR_TOKEN_JSON_BASE64 in .env file with new token.
    Encodes the token to base64 before saving.

    Returns True if successful, False otherwise.
    """
    if not os.path.exists(ENV_PATH):
        logger.warning(f"[CALENDAR] .env file not found at {ENV_PATH}, cannot auto-save token")
        return False

    try:
        with open(ENV_PATH, 'r') as f:
            env_content = f.read()

        # Encode token to base64
        token_b64 = base64.b64encode(new_token_json.encode('utf-8')).decode('utf-8')

        # Replace the GOOGLE_CALENDAR_TOKEN_JSON_BASE64 line
        pattern = r'GOOGLE_CALENDAR_TOKEN_JSON_BASE64=.*'
        replacement = f"GOOGLE_CALENDAR_TOKEN_JSON_BASE64={token_b64}"

        if re.search(pattern, env_content):
            new_content = re.sub(pattern, replacement, env_content)
            with open(ENV_PATH, 'w') as f:
                f.write(new_content)
            logger.info("[CALENDAR] ✓ Token auto-saved to .env as base64 (restart server to use)")
            return True
        else:
            logger.warning("[CALENDAR] GOOGLE_CALENDAR_TOKEN_JSON_BASE64 not found in .env, cannot auto-update")
            return False
    except Exception as e:
        logger.error(f"[CALENDAR] Failed to auto-save token to .env: {e}")
        return False


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
def _get_calendar_service():
    """
    Authenticate and return a Google Calendar service object.

    Loads base64-encoded credentials from env vars:
    - GOOGLE_CALENDAR_CREDENTIALS_JSON_BASE64
    - GOOGLE_CALENDAR_TOKEN_JSON_BASE64

    First run: opens browser for OAuth consent.
    Subsequent runs: uses saved token (auto-refreshed if expired).

    Why this pattern:
    - OAuth 2.0 requires user consent the first time
    - Token (refresh token) is stored for subsequent calls
    - Refresh happens automatically when token expires
    - No external files needed - everything in .env
    """
    creds = None

    # Load token from env var (base64-decoded JSON)
    if TOKEN_JSON:
        try:
            token_data = json.loads(TOKEN_JSON)
            creds = Credentials.from_authorized_user_info(token_data, SCOPES)
            logger.info("[CALENDAR] Token loaded from .env")
        except (json.JSONDecodeError, ValueError) as e:
            logger.warning(f"[CALENDAR] Failed to parse token: {e}")

    # If no valid credentials, authenticate
    token_was_refreshed = False
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            # Token expired but we have refresh token → refresh
            logger.info("[CALENDAR] Refreshing expired token...")
            creds.refresh(Request())
            token_was_refreshed = True
        else:
            # No token → full OAuth flow (opens browser)
            logger.info("[CALENDAR] No valid token, starting OAuth flow...")

            # Load credentials from env var (base64-decoded JSON)
            if CREDENTIALS_JSON:
                try:
                    creds_data = json.loads(CREDENTIALS_JSON)
                    flow = InstalledAppFlow.from_client_config(creds_data, SCOPES)
                    logger.info("[CALENDAR] Credentials loaded from .env")
                except (json.JSONDecodeError, ValueError) as e:
                    raise ValueError(f"Invalid credentials in .env: {e}")
            else:
                raise FileNotFoundError(
                    "No Google Calendar credentials found in .env. "
                    "Please set GOOGLE_CALENDAR_CREDENTIALS_JSON_BASE64. "
                    "See .env.example for details."
                )

            creds = flow.run_local_server(port=0, access_type='offline', prompt='consent')
            logger.info("[CALENDAR] OAuth flow completed successfully")
            token_was_refreshed = True

        # Save the token for next time (auto-save to .env as base64)
        if token_was_refreshed:
            new_token_json = creds.to_json()

            if _update_token_in_env(new_token_json):
                logger.info("[CALENDAR] ✓ Token auto-saved to .env (restart server to reload)")
            else:
                logger.warning("[CALENDAR] ⚠ Auto-save failed. Encode token manually:")
                logger.info(f"[CALENDAR] Run: echo -n '{new_token_json}' | base64 -w 0")
                logger.info("[CALENDAR] Then update token in .env")

    return build("calendar", "v3", credentials=creds)


# ---------------------------------------------------------------------------
# Helper Functions
# ---------------------------------------------------------------------------
def _extract_event_title(message: str) -> str:
    """
    Extract event title from natural language message.

    Patterns (French + English):
    - "intitulé X" → X
    - "appelé X" → X
    - "titled X" → X
    - "called X" → X

    Fallback: first 5 words if no pattern matches

    Args:
        message: Natural language message

    Returns:
        Extracted title (cleaned, no trailing punctuation, preserves original case)
    """
    # Pattern: intitulé/appelé/titled/called followed by title
    # Capture until common time/date markers (le, à, pour, on, at, for, tomorrow, etc.)
    patterns = [
        r"intitulé\s+([^,\.]+?)(?:\s+(?:le|à|pour|demain|aujourd|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)|$)",
        r"appelé\s+([^,\.]+?)(?:\s+(?:le|à|pour|demain|aujourd|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)|$)",
        r"titled\s+([^,\.]+?)(?:\s+(?:on|at|for|tomorrow|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday)|$)",
        r"called\s+([^,\.]+?)(?:\s+(?:on|at|for|tomorrow|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday)|$)",
    ]

    for pattern in patterns:
        # Search with IGNORECASE flag to handle any case, extract from original message
        match = re.search(pattern, message, re.IGNORECASE)
        if match:
            title = match.group(1).strip()
            # Remove trailing punctuation
            title = re.sub(r'[,;:.!?]+$', '', title)
            return title

    # Fallback: first 5 words
    words = message.split()
    title = ' '.join(words[:5])
    # Remove trailing punctuation
    title = re.sub(r'[,;:.!?]+$', '', title)
    return title


def _parse_datetime(date_str: str) -> datetime.datetime:
    """
    Parse various date formats into datetime.

    Supported formats (French + English):

    Relative days:
    - aujourd'hui, today → today 09:00
    - demain, tomorrow → tomorrow 09:00
    - après-demain, day after tomorrow → +2 days
    - hier, yesterday → yesterday 09:00
    - avant-hier, day before yesterday → -2 days

    Weekdays:
    - lundi, monday → next Monday (or today if already Monday)
    - lundi prochain, next monday → next Monday (always forward)
    - lundi dernier, last monday → last Monday (backwards)
    - ce lundi, this monday → this week's Monday
    - mercredi à 15h30 → next Wednesday at 15:30

    Week/Weekend:
    - cette semaine, this week → today
    - semaine prochaine, next week → next Monday
    - semaine dernière, last week → last Monday
    - dans une semaine, in a week → +7 days
    - dans deux semaines, in two weeks → +14 days
    - ce week-end, this weekend → next Saturday
    - le week-end prochain, next weekend → next Saturday (forward)

    Numeric relative:
    - dans 3 jours, in 3 days → +3 days
    - dans 2 semaines, in 2 weeks → +2 weeks
    - dans 1 mois, in 1 month → +1 month

    Time only:
    - 14h, 14h30, 2pm, 2:30pm → today at that time (or tomorrow if passed)

    Absolute:
    - 2026-03-15 → date only (assumes 09:00)
    - 2026-03-15 14:30 → date + time
    - 2026-03-15T14:30:00 → ISO format

    Why flexible parsing:
    - Users write dates in many formats
    - LLMs output dates in various formats
    - Reduces LLM date calculation errors
    """
    

    date_str = date_str.strip().lower()
    now = datetime.datetime.now()

    # "demain à 14h" or "demain a 14h" or "demain at 14h30" or "aujourd'hui à 10h"
    match = re.match(r"(demain|aujourd'hui|today|tomorrow)\s*(?:à|a|at)?\s*(\d{1,2})h(\d{2})?", date_str)
    if match:
        day_word, hour, minute = match.groups()
        hour = int(hour)
        minute = int(minute) if minute else 0
        if day_word in ("demain", "tomorrow"):
            base = now + datetime.timedelta(days=1)
        else:
            base = now
        return base.replace(hour=hour, minute=minute, second=0, microsecond=0)

    # Relative dates (French + English) - simple form without time
    if date_str in ("aujourd'hui", "today"):
        return now.replace(hour=9, minute=0, second=0)
    if date_str in ("demain", "tomorrow"):
        return now.replace(hour=9, minute=0, second=0) + datetime.timedelta(days=1)
    if date_str in ("après-demain", "after tomorrow", "day after tomorrow"):
        return now.replace(hour=9, minute=0, second=0) + datetime.timedelta(days=2)
    if date_str in ("hier", "yesterday"):
        return now.replace(hour=9, minute=0, second=0) + datetime.timedelta(days=-1)
    if date_str in ("avant-hier", "day before yesterday"):
        return now.replace(hour=9, minute=0, second=0) + datetime.timedelta(days=-2)

    # Week-related
    if date_str in ("cette semaine", "this week"):
        # Return start of today (beginning of "this week" period)
        return now.replace(hour=0, minute=0, second=0)
    if date_str in ("semaine prochaine", "la semaine prochaine", "next week"):
        # Next Monday
        days_until_monday = (7 - now.weekday()) % 7
        if days_until_monday == 0:
            days_until_monday = 7
        return now.replace(hour=9, minute=0, second=0) + datetime.timedelta(days=days_until_monday)
    if date_str in ("semaine dernière", "la semaine dernière", "last week"):
        # Last Monday
        days_since_monday = now.weekday()
        return now.replace(hour=9, minute=0, second=0) + datetime.timedelta(days=-days_since_monday - 7)
    if date_str in ("dans une semaine", "in a week", "in one week"):
        return now.replace(hour=9, minute=0, second=0) + datetime.timedelta(days=7)
    if date_str in ("dans deux semaines", "in two weeks"):
        return now.replace(hour=9, minute=0, second=0) + datetime.timedelta(days=14)

    # Weekend
    if date_str in ("ce week-end", "ce weekend", "this weekend"):
        # Next Saturday
        days_until_saturday = (5 - now.weekday()) % 7
        if days_until_saturday == 0 and now.hour < 9:
            days_until_saturday = 0  # Today if it's Saturday morning
        return now.replace(hour=9, minute=0, second=0) + datetime.timedelta(days=days_until_saturday)
    if date_str in ("le week-end prochain", "le weekend prochain", "next weekend"):
        # Next Saturday (always forward)
        days_until_saturday = (5 - now.weekday()) % 7
        if days_until_saturday <= 1:  # If it's Friday or Saturday, go to next week
            days_until_saturday += 7
        return now.replace(hour=9, minute=0, second=0) + datetime.timedelta(days=days_until_saturday)
    if date_str in ("ce mois", "ce mois-ci", "this month"):
        return now.replace(day=1, hour=0, minute=0, second=0)
    if date_str in ("le mois prochain", "mois prochain", "next month"):
        # First day of next month
        if now.month == 12:
            return now.replace(year=now.year + 1, month=1, day=1, hour=9, minute=0, second=0)
        return now.replace(month=now.month + 1, day=1, hour=9, minute=0, second=0)

    # "dans X jours" / "in X days"
    match = re.match(r"(?:dans|in)\s+(\d+)\s+(?:jours?|days?)", date_str)
    if match:
        days = int(match.group(1))
        return now.replace(hour=9, minute=0, second=0) + datetime.timedelta(days=days)

    # "dans X semaines" / "in X weeks"
    match = re.match(r"(?:dans|in)\s+(\d+)\s+(?:semaines?|weeks?)", date_str)
    if match:
        weeks = int(match.group(1))
        return now.replace(hour=9, minute=0, second=0) + datetime.timedelta(weeks=weeks)

    # "dans X mois" / "in X months"
    match = re.match(r"(?:dans|in)\s+(\d+)\s+(?:mois|months?)", date_str)
    if match:
        months = int(match.group(1))
        target_month = now.month + months
        target_year = now.year + (target_month - 1) // 12
        target_month = ((target_month - 1) % 12) + 1
        return now.replace(year=target_year, month=target_month, hour=9, minute=0, second=0)

    # Weekday names: "lundi prochain", "mercredi", "next monday", etc.
    weekday_map = {
        "lundi": 0, "monday": 0,
        "mardi": 1, "tuesday": 1,
        "mercredi": 2, "wednesday": 2,
        "jeudi": 3, "thursday": 3,
        "vendredi": 4, "friday": 4,
        "samedi": 5, "saturday": 5,
        "dimanche": 6, "sunday": 6,
    }

    # Weekday names with optional modifiers
    # Patterns: "lundi prochain à 15h30", "ce mercredi", "next friday at 2pm", "mardi dernier"
    weekday_pattern = r"(?:ce\s+|le\s+|this\s+|next\s+|prochain\s+|dernier\s+|last\s+)?" \
                      r"(lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|monday|tuesday|wednesday|thursday|friday|saturday|sunday)" \
                      r"(?:\s+(?:prochain|next|dernier|last))?" \
                      r"(?:\s+(?:à|a|at)\s+(\d{1,2})(?:h|:)?(\d{2})?)?"

    match = re.match(weekday_pattern, date_str)
    if match:
        weekday_name, hour_str, minute_str = match.groups()
        target_weekday = weekday_map[weekday_name]
        current_weekday = now.weekday()

        # Determine if we want "this" occurrence or "next"
        is_next = "prochain" in date_str or "next" in date_str
        is_last = "dernier" in date_str or "last" in date_str

        if is_last:
            # Go backwards to last occurrence
            days_back = (current_weekday - target_weekday) % 7
            if days_back == 0:
                days_back = 7
            target_date = now - datetime.timedelta(days=days_back)
        else:
            # Go forward
            days_ahead = (target_weekday - current_weekday) % 7
            if days_ahead == 0:
                # Same day - if "prochain/next", go to next week
                if is_next:
                    days_ahead = 7
            target_date = now + datetime.timedelta(days=days_ahead)

        if hour_str:
            hour = int(hour_str)
            minute = int(minute_str) if minute_str else 0
            return target_date.replace(hour=hour, minute=minute, second=0, microsecond=0)
        else:
            return target_date.replace(hour=9, minute=0, second=0, microsecond=0)

    # Time only: "14h", "14h30", "2pm", "2:30pm" → today or tomorrow at that time
    time_only_match = re.match(r"^(\d{1,2})(?:h|:)?(\d{2})?\s*(?:pm|am)?$", date_str)
    if time_only_match:
        hour_str, minute_str = time_only_match.groups()
        hour = int(hour_str)
        minute = int(minute_str) if minute_str else 0

        # Handle PM/AM
        if "pm" in date_str and hour < 12:
            hour += 12
        elif "am" in date_str and hour == 12:
            hour = 0

        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        # If time has already passed today, use tomorrow
        if target < now:
            target += datetime.timedelta(days=1)
        return target

    # ISO format with T (lowercased to 't' by line 82)
    if "t" in date_str and ":" in date_str:
        # fromisoformat needs uppercase T, so convert back
        iso_str = date_str.replace("t", "T").replace("z", "Z")
        if iso_str.endswith("Z"):
            iso_str = iso_str[:-1] + "+00:00"
        return datetime.datetime.fromisoformat(iso_str)

    # Date + time with space
    if " " in date_str and ":" in date_str:
        return datetime.datetime.strptime(date_str, "%Y-%m-%d %H:%M")

    # Date only → default to 09:00
    return datetime.datetime.strptime(date_str, "%Y-%m-%d").replace(hour=9, minute=0)


def _format_event(event: Dict) -> str:
    """
    Format a calendar event for display.

    Why this format:
    - Consistent output for the LLM to read
    - Includes all relevant fields
    - Handles missing fields gracefully
    """
    start = event.get("start", {}).get("dateTime") or event.get("start", {}).get("date", "")
    end = event.get("end", {}).get("dateTime") or event.get("end", {}).get("date", "")

    return (
        f"- {event.get('summary', 'Sans titre')}\n"
        f"  Début: {start}\n"
        f"  Fin: {end}\n"
        f"  Lieu: {event.get('location', 'Non spécifié')}\n"
        f"  Description: {event.get('description', '')[:100]}..."
    )


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------
async def calendar_list_events(
    time_min: str = None,
    time_max: str = None,
    max_results: int = 10
) -> str:
    """
    List upcoming events from the user's calendar.

    Args:
        time_min: Start of time range (ISO format or "demain", "dans 3 jours")
        time_max: End of time range (optional)
        max_results: Maximum number of events to return

    Why async wrapper:
    - Google API is sync, but our system is async
    - We use the same pattern as web_search: wrap in asyncio.to_thread
    - This keeps the event loop free
    """


    def _list():
        service = _get_calendar_service()

        # Default: from now to 30 days ahead
        if time_min:
            start = _parse_datetime(time_min).isoformat() + "Z"
        else:
            start = datetime.datetime.utcnow().isoformat() + "Z"

        if time_max:
            end = _parse_datetime(time_max).isoformat() + "Z"
        else:
            end = (datetime.datetime.utcnow() + datetime.timedelta(days=30)).isoformat() + "Z"

        events_result = service.events().list(
            calendarId="primary",
            timeMin=start,
            timeMax=end,
            maxResults=max_results,
            singleEvents=True,
            orderBy="startTime"
        ).execute()

        events = events_result.get("items", [])

        if not events:
            return "Aucun événement trouvé dans cette période."

        formatted = [_format_event(e) for e in events]
        return f"Événements trouvés ({len(events)}):\n\n" + "\n\n".join(formatted)

    try:
        result = await asyncio.to_thread(_list)
        logger.info(f"[CALENDAR] Listed {max_results} events")
        return result
    except Exception as e:
        logger.error(f"[CALENDAR] List failed: {e}")
        return f"Erreur lors de la récupération des événements: {str(e)}"


async def calendar_create_event(
    summary: str,
    start_time: str,
    end_time: str = None,
    description: str = "",
    location: str = ""
) -> str:
    """
    Create a new calendar event.

    Args:
        summary: Event title (required)
        start_time: When the event starts (required)
        end_time: When it ends (optional, defaults to 1 hour after start)
        description: Event description
        location: Event location

    Why these parameters:
    - summary + start_time are the minimum to create an event
    - end_time defaults to 1 hour (most meetings are 1 hour)
    - description can contain context from web_search results
    - location is useful for conferences/meetings
    """
    

    def _create():
        service = _get_calendar_service()

        start_dt = _parse_datetime(start_time)
        if end_time:
            end_dt = _parse_datetime(end_time)
        else:
            end_dt = start_dt + datetime.timedelta(hours=1)

        event = {
            "summary": summary,
            "location": location,
            "description": description,
            "start": {
                "dateTime": start_dt.isoformat(),
                "timeZone": "Europe/Paris",
            },
            "end": {
                "dateTime": end_dt.isoformat(),
                "timeZone": "Europe/Paris",
            },
        }

        created = service.events().insert(calendarId="primary", body=event).execute()
        return f"Événement créé: {created.get('summary')}\nLien: {created.get('htmlLink')}"

    try:
        result = await asyncio.to_thread(_create)
        logger.info(f"[CALENDAR] Created event: {summary}")
        return result
    except Exception as e:
        logger.error(f"[CALENDAR] Create failed: {e}")
        return f"Erreur lors de la création de l'événement: {str(e)}"


async def calendar_delete_event(
    event_id: str = None,
    summary: str = None,
    time_min: str = None,
    start_time: str = None,
    **_extra,
) -> str:
    """
    Delete a calendar event by ID, or by summary (auto-search).

    If event_id is provided, delete directly.
    If only summary is provided, search for a matching event and delete it.
    time_min / start_time narrow the search window.
    """

    def _delete_by_id(eid: str):
        service = _get_calendar_service()
        service.events().delete(calendarId="primary", eventId=eid).execute()
        return eid

    def _find_and_delete(search_summary: str, date_hint: str = None):
        service = _get_calendar_service()
        now = datetime.datetime.utcnow()

        if date_hint:
            try:
                start = _parse_datetime(date_hint)
                t_min = start.replace(hour=0, minute=0, second=0).isoformat() + "Z"
                t_max = (start.replace(hour=0, minute=0, second=0)
                         + datetime.timedelta(days=1)).isoformat() + "Z"
            except Exception:
                t_min = now.isoformat() + "Z"
                t_max = (now + datetime.timedelta(days=30)).isoformat() + "Z"
        else:
            t_min = now.isoformat() + "Z"
            t_max = (now + datetime.timedelta(days=30)).isoformat() + "Z"

        events_result = service.events().list(
            calendarId="primary",
            timeMin=t_min,
            timeMax=t_max,
            maxResults=10,
            singleEvents=True,
            orderBy="startTime",
            q=search_summary,
        ).execute()

        events = events_result.get("items", [])
        if not events:
            return None, f"Aucun événement trouvé pour '{search_summary}'."

        # Delete the first matching event
        target = events[0]
        eid = target["id"]
        title = target.get("summary", "Sans titre")
        service.events().delete(calendarId="primary", eventId=eid).execute()
        return eid, f"Événement supprimé: {title} (ID: {eid})"

    try:
        if event_id:
            eid = await asyncio.to_thread(_delete_by_id, event_id)
            logger.info(f"[CALENDAR] Deleted event: {eid}")
            return f"Événement supprimé (ID: {eid})"

        if summary:
            date_hint = time_min or start_time
            eid, msg = await asyncio.to_thread(_find_and_delete, summary, date_hint)
            if eid:
                logger.info(f"[CALENDAR] Deleted event by summary '{summary}': {eid}")
            else:
                logger.warning(f"[CALENDAR] No event found for '{summary}'")
            return msg

        return "Erreur: il faut fournir un event_id ou un summary pour supprimer."

    except Exception as e:
        logger.error(f"[CALENDAR] Delete failed: {e}")
        return f"Erreur lors de la suppression: {str(e)}"


async def calendar_search_events(query: str, max_results: int = 10) -> str:
    """
    Search events by keyword.

    Why this handler:
    - "quand est ma réunion avec Pierre ?"
    - Searches in event titles and descriptions
    - Returns matching events in the next 30 days
    """


    def _search():
        service = _get_calendar_service()

        now = datetime.datetime.utcnow().isoformat() + "Z"
        end = (datetime.datetime.utcnow() + datetime.timedelta(days=30)).isoformat() + "Z"

        events_result = service.events().list(
            calendarId="primary",
            timeMin=now,
            timeMax=end,
            maxResults=max_results,
            singleEvents=True,
            orderBy="startTime",
            q=query  # ← The search query
        ).execute()

        events = events_result.get("items", [])

        if not events:
            return f"Aucun événement trouvé pour '{query}'."

        formatted = [_format_event(e) for e in events]
        return f"Événements correspondant à '{query}':\n\n" + "\n\n".join(formatted)

    try:
        result = await asyncio.to_thread(_search)
        logger.info(f"[CALENDAR] Search for: {query}")
        return result
    except Exception as e:
        logger.error(f"[CALENDAR] Search failed: {e}")
        return f"Erreur lors de la recherche: {str(e)}"


async def calendar_update_event(
    summary: str,
    start_time: str = None,
    end_time: str = None,
    description: str = None,
    location: str = None,
    **_extra,
) -> str:
    """
    Update a calendar event found by summary.

    Searches for the event by title, then patches the fields provided.
    Only non-None fields are updated.
    """

    def _find_and_update():
        service = _get_calendar_service()
        now = datetime.datetime.utcnow()
        t_min = now.isoformat() + "Z"
        t_max = (now + datetime.timedelta(days=30)).isoformat() + "Z"

        events_result = service.events().list(
            calendarId="primary",
            timeMin=t_min,
            timeMax=t_max,
            maxResults=10,
            singleEvents=True,
            orderBy="startTime",
            q=summary,
        ).execute()

        events = events_result.get("items", [])
        if not events:
            return f"Aucun événement trouvé pour '{summary}'."

        target = events[0]
        event_id = target["id"]

        # Build patch body with only provided fields
        patch_body = {}
        if start_time:
            new_start = _parse_datetime(start_time)
            patch_body["start"] = {
                "dateTime": new_start.isoformat(),
                "timeZone": "Europe/Paris",
            }
            if end_time:
                new_end = _parse_datetime(end_time)
            else:
                new_end = new_start + datetime.timedelta(hours=1)
            patch_body["end"] = {
                "dateTime": new_end.isoformat(),
                "timeZone": "Europe/Paris",
            }
        if description is not None:
            patch_body["description"] = description
        if location is not None:
            patch_body["location"] = location

        if not patch_body:
            return f"Rien à modifier pour '{target.get('summary', summary)}'."

        updated = service.events().patch(
            calendarId="primary",
            eventId=event_id,
            body=patch_body,
        ).execute()

        title = updated.get("summary", summary)
        new_start_str = updated.get("start", {}).get("dateTime", "")
        return f"Événement modifié: {title}\nNouveau début: {new_start_str}\nLien: {updated.get('htmlLink', '')}"

    try:
        result = await asyncio.to_thread(_find_and_update)
        logger.info(f"[CALENDAR] Updated event: {summary}")
        return result
    except Exception as e:
        logger.error(f"[CALENDAR] Update failed: {e}")
        return f"Erreur lors de la modification: {str(e)}"


def _calculate_priority_score(event: dict) -> int:
    """
    Calculate a priority score (0-100) for a calendar event.

    Factors:
    - High-priority keywords in summary (+20 per keyword, max 40)
    - Number of attendees (+5 per attendee, max 30)
    - Duration > 1h (+15), > 2h (+25)
    - Time proximity: within 24h (+10), within 2h (+20)

    Returns:
        int: Score 0-100, clamped.
    """
    score = 10  # base score for any event

    summary = (event.get("summary") or "").lower()

    # --- Factor 1: High-priority keywords ---
    high_priority_keywords = [
        "urgent", "ceo", "critical", "emergency",
        "deadline", "important", "prioritaire", "critique",
        "board", "investor", "client", "review",
    ]
    keyword_bonus = 0
    for kw in high_priority_keywords:
        if kw in summary:
            keyword_bonus += 20
    score += min(keyword_bonus, 40)  # cap at 40

    # --- Factor 2: Attendee count ---
    attendees = event.get("attendees") or []
    attendee_bonus = len(attendees) * 5
    score += min(attendee_bonus, 30)  # cap at 30

    # --- Factor 3: Duration ---
    start_str = (event.get("start") or {}).get("dateTime")
    end_str = (event.get("end") or {}).get("dateTime")
    if start_str and end_str:
        try:
            start_dt = datetime.datetime.fromisoformat(start_str.replace("Z", "+00:00"))
            end_dt = datetime.datetime.fromisoformat(end_str.replace("Z", "+00:00"))
            duration_minutes = (end_dt - start_dt).total_seconds() / 60
            if duration_minutes >= 120:
                score += 25
            elif duration_minutes >= 60:
                score += 15
        except (ValueError, TypeError):
            pass

    # --- Factor 4: Time proximity ---
    if start_str:
        try:
            start_dt = datetime.datetime.fromisoformat(start_str.replace("Z", "+00:00"))
            now = datetime.datetime.now(datetime.timezone.utc)
            hours_until = (start_dt - now).total_seconds() / 3600
            if 0 < hours_until <= 2:
                score += 20
            elif 0 < hours_until <= 24:
                score += 10
        except (ValueError, TypeError):
            pass

    return max(0, min(score, 100))


def _format_prioritized_events(events: list) -> str:
    """
    Format events with priority emoji and score, sorted by priority (highest first).

    Emoji mapping:
    - score >= 70 : rouge (haute priorite)
    - score >= 40 : orange (moyenne)
    - score < 40  : vert (basse)
    """
    # Sort by priority_score descending
    sorted_events = sorted(events, key=lambda e: e.get("priority_score", 0), reverse=True)

    lines = []
    for event in sorted_events:
        score = event.get("priority_score", 0)
        summary = event.get("summary", "Sans titre")

        # Emoji based on score
        if score >= 70:
            emoji = "\U0001f534"   # rouge
        elif score >= 40:
            emoji = "\U0001f7e0"   # orange
        else:
            emoji = "\U0001f7e2"   # vert

        # Start date/time
        start = event.get("start", {})
        start_display = start.get("dateTime", start.get("date", "?"))

        # Priority reason
        reason = event.get("priority_reason", "")
        reason_text = f" -- {reason}" if reason else ""

        lines.append(f"{emoji} [{score}/100] {summary} | {start_display}{reason_text}")

    header = "\U0001f4ca \u00c9v\u00e9nements prioris\u00e9s :\n"
    return header + "\n".join(lines)


def _build_priority_reason(event: dict, score: int) -> str:
    """Generate a short human-readable reason for the priority score."""
    reasons = []
    summary = (event.get("summary") or "").lower()

    # Keywords
    for kw in ["urgent", "ceo", "critical", "deadline", "client", "investor"]:
        if kw in summary:
            reasons.append(f"mot-cle: {kw}")
            break

    # Attendees
    attendees = event.get("attendees") or []
    if len(attendees) >= 5:
        reasons.append(f"{len(attendees)} participants")

    # Duration
    start_str = (event.get("start") or {}).get("dateTime")
    end_str = (event.get("end") or {}).get("dateTime")
    if start_str and end_str:
        try:
            s = datetime.datetime.fromisoformat(start_str.replace("Z", "+00:00"))
            e = datetime.datetime.fromisoformat(end_str.replace("Z", "+00:00"))
            mins = (e - s).total_seconds() / 60
            if mins >= 120:
                reasons.append(f"duree: {int(mins)}min")
        except (ValueError, TypeError):
            pass

    if not reasons:
        reasons.append("evenement standard")

    return ", ".join(reasons)


async def calendar_prioritize_handler(
    time_min: str = None,
    time_max: str = None,
    max_results: int = 10,
) -> str:
    """
    Fetch calendar events, score each by priority, return sorted list.
    """

    def _prioritize():
        service = _get_calendar_service()

        # Parse dates (reuse existing _parse_datetime)
        if time_min:
            start = _parse_datetime(time_min).isoformat() + "Z"
        else:
            start = datetime.datetime.utcnow().isoformat() + "Z"

        if time_max:
            end = _parse_datetime(time_max).isoformat() + "Z"
        else:
            end = (datetime.datetime.utcnow() + datetime.timedelta(days=7)).isoformat() + "Z"

        events_result = service.events().list(
            calendarId="primary",
            timeMin=start,
            timeMax=end,
            maxResults=max_results,
            singleEvents=True,
            orderBy="startTime",
        ).execute()

        events = events_result.get("items", [])
        if not events:
            return "Aucun evenement trouve pour cette periode."

        # Score each event
        for event in events:
            score = _calculate_priority_score(event)
            event["priority_score"] = score
            event["priority_reason"] = _build_priority_reason(event, score)

        return _format_prioritized_events(events)

    try:
        result = await asyncio.to_thread(_prioritize)
        logger.info(f"[CALENDAR] Prioritized {max_results} events")
        return result
    except Exception as e:
        logger.error(f"[CALENDAR] Prioritize failed: {e}")
        return f"Erreur lors de la priorisation: {str(e)}"
    

def _get_upcoming_events(hours_ahead: float = 2.0, max_results: int = 10) -> list:
    """
    Fetch events starting within the next `hours_ahead` hours.
    Returns list of event dicts enriched with priority_score and priority_reason.

    Sync function — meant to be called inside asyncio.to_thread().
    """
    service = _get_calendar_service()
    now = datetime.datetime.now(datetime.timezone.utc)
    time_min = now.isoformat()
    time_max = (now + datetime.timedelta(hours=hours_ahead)).isoformat()

    events_result = service.events().list(
        calendarId="primary",
        timeMin=time_min,
        timeMax=time_max,
        maxResults=max_results,
        singleEvents=True,
        orderBy="startTime",
    ).execute()

    events = events_result.get("items", [])

    for event in events:
        event["priority_score"] = _calculate_priority_score(event)
        event["priority_reason"] = _build_priority_reason(event, event["priority_score"])

    # Sort by start time (soonest first), then by priority
    events.sort(key=lambda e: (-e["priority_score"], e.get("start", {}).get("dateTime", "")))
    return events


def _format_reminder(event: dict) -> str:
    summary = event.get("summary", "Sans titre")
    score = event.get("priority_score", 0)
    reason = event.get("priority_reason", "")

    # Emoji priority
    if score >= 70:
        priority_emoji = "\U0001f534"       # rouge
    elif score >= 40:
        priority_emoji = "\U0001f7e0"       # orange
    else:
        priority_emoji = "\U0001f7e2"       # vert

    # Time until event
    start_str = (event.get("start") or {}).get("dateTime")
    if start_str:
        try:
            start_dt = datetime.datetime.fromisoformat(start_str.replace("Z", "+00:00"))
            now = datetime.datetime.now(datetime.timezone.utc)
            delta = start_dt - now
            minutes_until = int(delta.total_seconds() / 60)
            if minutes_until <= 0:
                time_text = "maintenant"
            elif minutes_until < 60:
                time_text = f"dans {minutes_until} min"
            else:
                hours = minutes_until // 60
                mins = minutes_until % 60
                time_text = f"dans {hours}h{mins:02d}"
        except (ValueError, TypeError):
            time_text = "bient\u00f4t"
    else:
        time_text = "bient\u00f4t"

    lines = [f"\u23f0 {time_text} \u2014 {summary} ({priority_emoji} {score}/100)"]

    # Attendees
    attendees = event.get("attendees") or []
    if attendees:
        emails = [a.get("email", "?") for a in attendees[:3]]
        suffix = f" +{len(attendees) - 3} autres" if len(attendees) > 3 else ""
        lines.append(f"\U0001f465 {len(attendees)} participants ({', '.join(emails)}{suffix})")

    # Location
    location = event.get("location")
    if location:
        lines.append(f"\U0001f4cd {location}")

    # Description (first 100 chars)
    description = event.get("description", "")
    if description:
        desc_short = description[:100] + ("..." if len(description) > 100 else "")
        lines.append(f"\U0001f4dd {desc_short}")

    # Priority reason
    if reason and reason != "evenement standard":
        lines.append(f"\U0001f4a1 Priorit\u00e9: {reason}")

    return "\n".join(lines)



async def calendar_reminder_handler(
    hours_ahead: float = 2.0,
    max_results: int = 5,
) -> str:
    """
    Check for meetings in the next `hours_ahead` hours and return
    contextual reminders sorted by priority.
    """

    def _check():
        events = _get_upcoming_events(hours_ahead=hours_ahead, max_results=max_results)
        if not events:
            return f"Aucune r\u00e9union dans les {hours_ahead:.0f} prochaines heures."

        reminders = [_format_reminder(e) for e in events]
        header = f"\U0001f514 {len(events)} r\u00e9union(s) dans les {hours_ahead:.0f}h \u00e0 venir :\n"
        return header + "\n\n".join(reminders)

    try:
        result = await asyncio.to_thread(_check)
        logger.info(f"[CALENDAR] Reminder check: {hours_ahead}h ahead")
        return result
    except Exception as e:
        logger.error(f"[CALENDAR] Reminder check failed: {e}")
        return f"Erreur lors de la v\u00e9rification des rappels: {str(e)}"
# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------
_LIST_SCHEMA = {
    "type": "object",
    "properties": {
        "time_min": {"type": "string", "description": "Start date (ISO or 'demain', 'dans 3 jours')"},
        "time_max": {"type": "string", "description": "End date (optional)"},
        "max_results": {"type": "integer", "description": "Max events to return (default 10)"}
    },
    "required": []
}

_CREATE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "Event title"},
        "start_time": {"type": "string", "description": "Start time (ISO or relative)"},
        "end_time": {"type": "string", "description": "End time (optional, defaults +1h)"},
        "description": {"type": "string", "description": "Event description"},
        "location": {"type": "string", "description": "Event location"}
    },
    "required": ["summary", "start_time"]
}

_DELETE_SCHEMA = {
    "type": "object",
    "properties": {
        "event_id": {"type": "string", "description": "The event ID to delete (if known)"},
        "summary": {"type": "string", "description": "Event title to search and delete"},
        "time_min": {"type": "string", "description": "Date hint to narrow search (YYYY-MM-DD)"},
        "start_time": {"type": "string", "description": "Start time hint (YYYY-MM-DD HH:MM)"},
    },
    "required": []
}

_SEARCH_SCHEMA = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "description": "Search keywords"},
        "max_results": {"type": "integer", "description": "Max results (default 10)"}
    },
    "required": ["query"]
}

_UPDATE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "Event title to find and update"},
        "start_time": {"type": "string", "description": "New start time (YYYY-MM-DD HH:MM)"},
        "end_time": {"type": "string", "description": "New end time (optional)"},
        "description": {"type": "string", "description": "New description"},
        "location": {"type": "string", "description": "New location"},
    },
    "required": ["summary"]
}

_PRIORITIZE_SCHEMA = {
    "type": "object",
    "properties": {
        "time_min": {"type": "string", "description": "Start date (ISO or relative: 'demain', 'cette semaine')"},
        "time_max": {"type": "string", "description": "End date (optional)"},
        "max_results": {"type": "integer", "description": "Max events to prioritize (default 10)"}
    },
    "required": []
}

_REMINDER_SCHEMA = {
    "type": "object",
    "properties": {
        "hours_ahead": {
            "type": "number",
            "description": "How many hours ahead to check (default 2.0)"
        },
        "max_results": {
            "type": "integer",
            "description": "Max events to show (default 5)"
        }
    },
    "required": []
}
# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------
def setup_google_calendar():
    """
    Register all calendar tools on MCPServer.

    Called by orchestrator.py at startup, same pattern as setup_web_search().

    Why 5 handlers:
    - list: "montre mon agenda de demain"
    - create: "ajoute une réunion lundi à 14h"
    - update: "modifier le temps de la réunion à 19h"
    - delete: "annule mon rendez-vous"
    - search: "quand est ma réunion avec Pierre ?"
    """
    server = get_mcp_server()

    server.register_tool(
        name="calendar_list",
        description="List calendar events for a specific date range or period (today, this week, next month). Use when user wants to VIEW their full agenda or schedule.",
        handler=calendar_list_events,
        input_schema=_LIST_SCHEMA
    )

    server.register_tool(
        name="calendar_create",
        description="Create a new calendar event. Use when user wants to add something to their agenda.",
        handler=calendar_create_event,
        input_schema=_CREATE_SCHEMA
    )

    server.register_tool(
        name="calendar_delete",
        description="Delete a calendar event. Use when user wants to cancel/remove an event.",
        handler=calendar_delete_event,
        input_schema=_DELETE_SCHEMA
    )

    server.register_tool(
        name="calendar_update",
        description="Update/modify an existing calendar event. Use when user wants to change time, location, or details.",
        handler=calendar_update_event,
        input_schema=_UPDATE_SCHEMA
    )

    server.register_tool(
        name="calendar_search",
        description="Search calendar events by keyword. Use when user asks about a specific event.",
        handler=calendar_search_events,
        input_schema=_SEARCH_SCHEMA
    )

    server.register_tool(
        name="calendar_prioritize",
        description="Prioritize calendar events by importance. Use when user asks which meetings are most important.",
        handler=calendar_prioritize_handler,
        input_schema=_PRIORITIZE_SCHEMA
    )

    server.register_tool(
        name="calendar_reminder",
        description="Get IMMINENT meetings (next 2 hours) with smart context: priority, participants, location. Use when user asks 'what's SOON/NEXT/BIENTÔT', 'upcoming meetings', 'what do I have coming up', 'reminder'. NOT for viewing full agenda.",
        handler=calendar_reminder_handler,
        input_schema=_REMINDER_SCHEMA
    )
