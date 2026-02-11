"""
Tests for event title extraction in Google Calendar service.
"""
import pytest
from app.services.mcp.google_calendar import _extract_event_title


def test_extract_event_title_intitule():
    """Extract title after 'intitulé'."""
    message = "ajoute moi un evenement intitulé InstaDeep le vendredi prochain"
    result = _extract_event_title(message)
    assert result == "InstaDeep"


def test_extract_event_title_intitule_multi_word():
    """Extract multi-word title after 'intitulé'."""
    message = "crée un événement intitulé Réunion avec Pierre le lundi à 14h"
    result = _extract_event_title(message)
    assert result == "Réunion avec Pierre"


def test_extract_event_title_appele():
    """Extract title after 'appelé'."""
    message = "ajoute un rappel appelé Dentiste pour demain"
    result = _extract_event_title(message)
    assert result == "Dentiste"


def test_extract_event_title_titled():
    """Extract title after 'titled' (English)."""
    message = "create an event titled Team Meeting on Friday at 2pm"
    result = _extract_event_title(message)
    assert result == "Team Meeting"


def test_extract_event_title_called():
    """Extract title after 'called' (English)."""
    message = "add a reminder called Buy Groceries for tomorrow"
    result = _extract_event_title(message)
    assert result == "Buy Groceries"


def test_extract_event_title_no_pattern():
    """Fallback to first 5 words when no pattern matches."""
    message = "ajoute une réunion demain matin à 10h avec l'équipe"
    result = _extract_event_title(message)
    assert result == "ajoute une réunion demain matin"


def test_extract_event_title_short_message():
    """Handle short messages."""
    message = "rappel demain"
    result = _extract_event_title(message)
    assert result == "rappel demain"


def test_extract_event_title_removes_punctuation():
    """Remove trailing punctuation from extracted title."""
    message = "événement intitulé Conference IA, le vendredi"
    result = _extract_event_title(message)
    assert result == "Conference IA"
