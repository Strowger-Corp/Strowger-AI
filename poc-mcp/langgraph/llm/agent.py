"""
Agent LLM intelligent pour gérer les événements Google Calendar
"""
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from llm.providers import LLMWrapper
from llm.config import LLMConfig


class CalendarLLMAgent:
    """
    Agent LLM qui comprend les instructions en langage naturel
    et extrait les paramètres nécessaires pour les opérations Calendar
    """
    
    def __init__(self, config: LLMConfig):
        self.llm = LLMWrapper(config)
        self.config = config
        self.calendar_timezone_name = config.calendar_timezone or "UTC"
        try:
            self.calendar_timezone = ZoneInfo(self.calendar_timezone_name)
        except ZoneInfoNotFoundError:
            print(f"[WARN] Invalid CALENDAR_TIMEZONE '{self.calendar_timezone_name}', fallback to UTC")
            self.calendar_timezone_name = "UTC"
            self.calendar_timezone = timezone.utc

    def _now_local(self) -> datetime:
        return datetime.now(self.calendar_timezone)
    
    def _get_current_date_info(self) -> str:
        """Retourne les informations de date actuelles pour les prompts"""
        today = self._now_local()
        tomorrow = today + timedelta(days=1)
        return f"""Date actuelle: {today.strftime('%Y-%m-%d')} ({today.strftime('%A %d %B %Y')})
Date de demain: {tomorrow.strftime('%Y-%m-%d')} ({tomorrow.strftime('%A %d %B %Y')})"""
    
    async def parse_create_event(self, instruction: str) -> Dict[str, Any]:
        """
        Parse une instruction de création d'événement
        
        Exemple: "Crée un événement demain à 14h intitulé Réunion d'équipe jusqu'à 15h"
        
        Returns:
            {
                "calendarId": "primary",
                "summary": "Réunion d'équipe",
                "start": {"dateTime": "2026-02-04T14:00:00+01:00", "timeZone": self.calendar_timezone_name},
                "end": {"dateTime": "2026-02-04T15:00:00+01:00", "timeZone": self.calendar_timezone_name}
            }
        """
        date_info = self._get_current_date_info()
        
        system_prompt = f"""Tu es un assistant qui extrait les informations d'événements de calendrier.

⚠️ CONTEXTE TEMPOREL ACTUEL (OBLIGATOIRE À RESPECTER):
{date_info}

Extrais les informations suivantes d'une instruction en français:
- summary: Titre de l'événement
- startDate: Date de début (format YYYY-MM-DD)
- startTime: Heure de début (format HH:MM)
- endTime: Heure de fin (format HH:MM, optionnel, par défaut +1h)
- description: Description (optionnel)

🚨 RÈGLES CRITIQUES (AUCUNE EXCEPTION PERMISE):
1. Utilise EXCLUSIVEMENT les dates ci-dessus pour "aujourd'hui" et "demain"
2. L'année DOIT être 2026 (nous sommes en 2026, PAS en 2024 ou 2025)
3. REFUSE toute date avant 2026-01-01
4. Si pas d'heure de fin, ajoute 1 heure à l'heure de début
5. Format de sortie: JSON uniquement, AUCUN texte avant ou après

✅ EXEMPLE CORRECT pour "demain à 14h":
{{
  "summary": "Réunion d'équipe",
  "startDate": "{(self._now_local() + timedelta(days=1)).strftime('%Y-%m-%d')}",
  "startTime": "14:00",
  "endTime": "15:00"
}}

❌ INTERDIT: Dates comme 2024-XX-XX, 2025-XX-XX (années passées)"""
        
        user_prompt = f"Instruction: {instruction}\n\nRéponds uniquement avec le JSON, sans texte avant ou après."
        
        response = await self.llm.invoke([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ])

        print(f"[DEBUG] LLM raw response for CREATE: {response}")

        # Extraire le JSON de la réponse
        extracted = self._extract_json(response)
        print(f"[DEBUG] Extracted JSON: {extracted}")

        # Convertir en format Google Calendar
        return self._format_create_params(extracted)
    
    async def parse_list_events(self, instruction: str) -> Dict[str, Any]:
        """
        Parse une instruction de liste d'événements
        
        Exemple: "Liste mes événements de demain"
        
        Returns:
            {
                "calendarId": "primary",
                "timeMin": "2026-02-04T00:00:00+01:00",
                "timeMax": "2026-02-04T23:59:59+01:00",
                "maxResults": 10
            }
        """
        date_info = self._get_current_date_info()
        
        system_prompt = f"""Tu es un assistant qui extrait les critères de recherche d'événements.

⚠️ CONTEXTE TEMPOREL ACTUEL (OBLIGATOIRE À RESPECTER):
{date_info}

Extrais:
- startDate: Date de début de recherche (YYYY-MM-DD)
- endDate: Date de fin de recherche (YYYY-MM-DD, optionnel, par défaut = startDate)
- maxResults: Nombre max de résultats (optionnel, par défaut 10)

🚨 RÈGLES CRITIQUES (AUCUNE EXCEPTION PERMISE):
1. Utilise EXCLUSIVEMENT les dates ci-dessus pour "aujourd'hui" et "demain"
2. L'année DOIT être 2026 (nous sommes en 2026, PAS en 2024 ou 2025)
3. REFUSE toute date avant 2026-01-01
4. "cette semaine" = du lundi au dimanche de la semaine courante
5. Si pas de dates, cherche à partir d'aujourd'hui
6. Format de sortie: JSON uniquement, AUCUN texte avant ou après

✅ EXEMPLE CORRECT pour "demain":
{{
  "startDate": "{(self._now_local() + timedelta(days=1)).strftime('%Y-%m-%d')}",
  "endDate": "{(self._now_local() + timedelta(days=1)).strftime('%Y-%m-%d')}",
  "maxResults": 10
}}

❌ INTERDIT: Dates comme 2024-XX-XX, 2025-XX-XX (années passées)"""
        
        user_prompt = f"Instruction: {instruction}\n\nRéponds uniquement avec le JSON."
        
        response = await self.llm.invoke([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ])

        print(f"[DEBUG] LLM raw response for LIST: {response}")

        extracted = self._extract_json(response)
        extracted["partOfDay"] = self._detect_part_of_day(instruction)
        print(f"[DEBUG] Extracted JSON: {extracted}")

        return self._format_list_params(extracted)
    
    async def parse_delete_event(self, instruction: str, events_context: Optional[str] = None) -> Dict[str, Any]:
        """
        Parse une instruction de suppression d'événement
        
        Exemple: "Supprime l'événement Réunion d'équipe"
        
        Returns:
            {
                "calendarId": "primary",
                "eventId": "abc123..."
            }
        """
        context = f"\n\nContexte des événements disponibles:\n{events_context}" if events_context else ""
        
        system_prompt = f"""Tu es un assistant qui identifie quel événement supprimer.

Extrais:
- eventTitle: Titre de l'événement à supprimer
- eventId: ID de l'événement (si fourni dans le contexte)

{context}

Format de sortie: JSON uniquement.

Exemple: "Supprime l'événement Réunion d'équipe"
Sortie:
{{
  "eventTitle": "Réunion d'équipe",
  "eventId": "abc123"
}}"""
        
        user_prompt = f"Instruction: {instruction}\n\nRéponds uniquement avec le JSON."
        
        response = await self.llm.invoke([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ])
        
        extracted = self._extract_json(response)
        return self._format_delete_params(extracted)
    
    async def parse_update_event(self, instruction: str, events_context: Optional[str] = None) -> Dict[str, Any]:
        """
        Parse une instruction de modification d'événement
        
        Exemple: "Change l'heure de Réunion d'équipe à 16h"
        
        Returns:
            {
                "calendarId": "primary",
                "eventId": "abc123",
                "summary": "Réunion d'équipe",  # optionnel
                "start": {...},                 # optionnel
                "end": {...}                    # optionnel
            }
        """
        date_info = self._get_current_date_info()
        context = f"\n\nContexte des événements disponibles:\n{events_context}" if events_context else ""
        
        system_prompt = f"""Tu es un assistant qui identifie les modifications à apporter à un événement.

{date_info}

Extrais:
- eventTitle: Titre de l'événement à modifier
- eventId: ID de l'événement (si fourni)
- newSummary: Nouveau titre (optionnel)
- newStartDate: Nouvelle date de début (YYYY-MM-DD, optionnel)
- newStartTime: Nouvelle heure de début (HH:MM, optionnel)
- newEndTime: Nouvelle heure de fin (HH:MM, optionnel)

{context}

Règles IMPORTANTES:
- Utilise TOUJOURS les dates ci-dessus pour "aujourd'hui" et "demain"
- JAMAIS de dates en 2024 ou années passées

Format de sortie: JSON uniquement.

Exemple: "Change l'heure de Réunion d'équipe à 16h"
Sortie:
{{
  "eventTitle": "Réunion d'équipe",
  "newStartTime": "16:00"
}}"""
        
        user_prompt = f"Instruction: {instruction}\n\nRéponds uniquement avec le JSON."
        
        response = await self.llm.invoke([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ])
        
        extracted = self._extract_json(response)
        return self._format_update_params(extracted)
    
    async def format_response(self, result: Dict[str, Any], operation: str) -> str:
        """
        Formate le résultat d'une opération en texte convivial
        
        Args:
            result: Résultat de l'opération MCP
            operation: Type d'opération ("create", "list", "delete", "update")
        
        Returns:
            Message formaté en français
        """
        system_prompt = f"""Tu es un assistant qui présente les résultats d'opérations de calendrier.

Opération effectuée: {operation}

Présente le résultat de manière conviviale en français, en une ou deux phrases courtes.
Sois concis et direct."""
        
        user_prompt = f"Résultat de l'opération:\n{json.dumps(result, indent=2, ensure_ascii=False)}\n\nPrésente ce résultat de manière conviviale."
        
        response = await self.llm.invoke([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ])
        
        return response.strip()
    
    # === Méthodes utilitaires ===
    
    def _extract_json(self, text: str) -> Dict[str, Any]:
        """Extrait le JSON d'une réponse LLM"""
        # Chercher un bloc JSON entre ```json et ``` ou entre { et }
        json_match = re.search(r'```json\s*(\{.*?\})\s*```', text, re.DOTALL)
        if json_match:
            json_str = json_match.group(1)
        else:
            json_match = re.search(r'\{.*\}', text, re.DOTALL)
            if json_match:
                json_str = json_match.group(0)
            else:
                raise ValueError(f"Impossible d'extraire le JSON de: {text}")
        
        try:
            return json.loads(json_str)
        except json.JSONDecodeError as e:
            raise ValueError(f"JSON invalide: {json_str}") from e
    
    def _format_create_params(self, extracted: Dict[str, Any]) -> Dict[str, Any]:
        """Convertit les paramètres extraits en format Google Calendar"""
        # Gérer les dates relatives avec validation stricte
        start_date = self._parse_date(extracted.get("startDate", "aujourd'hui"))
        start_time = extracted.get("startTime", "09:00")
        end_time = extracted.get("endTime")

        # Validation finale: vérifier que start_date est en 2026
        try:
            date_obj = datetime.strptime(start_date, "%Y-%m-%d")
            if date_obj.year < 2026:
                print(f"[ERROR] Date invalide après parsing: {start_date}, correction forcée")
                start_date = self._now_local().strftime("%Y-%m-%d")
        except ValueError:
            print(f"[ERROR] Format de date invalide: {start_date}, utilisation de aujourd'hui")
            start_date = self._now_local().strftime("%Y-%m-%d")

        # Si pas d'heure de fin, ajouter 1h
        if not end_time:
            start_hour, start_min = map(int, start_time.split(":"))
            end_hour = (start_hour + 1) % 24
            end_time = f"{end_hour:02d}:{start_min:02d}"

        start_datetime = self._to_calendar_datetime(start_date, start_time)
        end_datetime = self._to_calendar_datetime(start_date, end_time)

        params = {
            "calendarId": "primary",
            "summary": extracted.get("summary", "Événement sans titre"),
            "start": {
                "dateTime": start_datetime,
                "timeZone": self.calendar_timezone_name
            },
            "end": {
                "dateTime": end_datetime,
                "timeZone": self.calendar_timezone_name
            }
        }

        # Ajouter description seulement si elle existe
        if extracted.get("description"):
            params["description"] = extracted["description"]

        print(f"[DEBUG] Final params for CREATE: {params}")
        return params
    
    def _format_list_params(self, extracted: Dict[str, Any]) -> Dict[str, Any]:
        """Format les paramètres de liste avec validation stricte"""
        start_date = self._parse_date(extracted.get("startDate", "aujourd'hui"))
        end_date = self._parse_date(extracted.get("endDate", start_date))
        part_of_day = extracted.get("partOfDay")

        # Validation finale: vérifier que les dates sont en 2026
        for date_str, date_name in [(start_date, "startDate"), (end_date, "endDate")]:
            try:
                date_obj = datetime.strptime(date_str, "%Y-%m-%d")
                if date_obj.year < 2026:
                    print(f"[ERROR] {date_name} invalide après parsing: {date_str}, correction forcée")
                    if date_name == "startDate":
                        start_date = self._now_local().strftime("%Y-%m-%d")
                    else:
                        end_date = self._now_local().strftime("%Y-%m-%d")
            except ValueError:
                print(f"[ERROR] Format de {date_name} invalide: {date_str}")

        time_min_suffix = "00:00:00"
        time_max_suffix = "23:59:59"
        if part_of_day == "morning":
            time_min_suffix = "06:00:00"
            time_max_suffix = "11:59:59"
        elif part_of_day == "afternoon":
            time_min_suffix = "12:00:00"
            time_max_suffix = "17:59:59"
        elif part_of_day == "evening":
            time_min_suffix = "18:00:00"
            time_max_suffix = "23:59:59"

        params = {
            "calendarId": "primary",
            "timeMin": self._to_calendar_datetime(start_date, time_min_suffix[:5], seconds=time_min_suffix[6:]),
            "timeMax": self._to_calendar_datetime(end_date, time_max_suffix[:5], seconds=time_max_suffix[6:]),
            "maxResults": extracted.get("maxResults", 10)
        }

        print(f"[DEBUG] Final params for LIST: {params}")
        return params

    def _detect_part_of_day(self, instruction: str) -> str:
        """Detecte la plage horaire demandee dans l'instruction."""
        text = instruction.lower()

        if "apres-midi" in text or "après-midi" in text or "apres midi" in text or "après midi" in text:
            return "afternoon"
        if "matin" in text or "matinee" in text or "matinée" in text:
            return "morning"
        if "soir" in text or "soirée" in text or "soiree" in text:
            return "evening"
        return "all_day"
    
    def _format_delete_params(self, extracted: Dict[str, Any]) -> Dict[str, Any]:
        """Format les paramètres de suppression"""
        return {
            "calendarId": "primary",
            "eventId": extracted.get("eventId", ""),
            "eventTitle": extracted.get("eventTitle", "")
        }
    
    def _format_update_params(self, extracted: Dict[str, Any]) -> Dict[str, Any]:
        """Format les paramètres de mise à jour"""
        params = {
            "calendarId": "primary",
            "eventId": extracted.get("eventId", ""),
            "eventTitle": extracted.get("eventTitle", "")
        }

        # Ajouter les champs à modifier
        if "newSummary" in extracted:
            params["summary"] = extracted["newSummary"]

        has_new_start_date = "newStartDate" in extracted
        has_new_start_time = "newStartTime" in extracted
        has_new_end_time = "newEndTime" in extracted

        # Si seule l'heure est fournie, la date sera alignée sur l'événement trouvé plus tard.
        if has_new_start_time and not has_new_start_date:
            params["newStartTimeOnly"] = extracted["newStartTime"]
            if has_new_end_time:
                params["newEndTimeOnly"] = extracted["newEndTime"]
        elif has_new_start_date or has_new_start_time:
            date = self._parse_date(extracted.get("newStartDate", "aujourd'hui"))
            time = extracted.get("newStartTime", "09:00")
            params["start"] = {
                "dateTime": self._to_calendar_datetime(date, time),
                "timeZone": self.calendar_timezone_name
            }

            # Ajouter automatiquement l'heure de fin (+1h) si non fournie
            if not has_new_end_time:
                start_hour, start_min = map(int, time.split(":"))
                end_hour = (start_hour + 1) % 24
                end_time = f"{end_hour:02d}:{start_min:02d}"
                params["end"] = {
                    "dateTime": self._to_calendar_datetime(date, end_time),
                    "timeZone": self.calendar_timezone_name
                }
                print(f"[DEBUG] Auto-generated end time: {end_time}")

        if has_new_end_time and has_new_start_date:
            date = self._parse_date(extracted.get("newStartDate", "aujourd'hui"))
            time = extracted["newEndTime"]
            params["end"] = {
                "dateTime": self._to_calendar_datetime(date, time),
                "timeZone": self.calendar_timezone_name
            }

        print(f"[DEBUG] Final params for UPDATE: {params}")
        return params
    
    def _parse_date(self, date_str: str) -> str:
        """Parse une date en format YYYY-MM-DD avec validation stricte"""
        today = self._now_local().replace(tzinfo=None)

        if date_str == "aujourd'hui" or date_str == "today":
            return today.strftime("%Y-%m-%d")
        elif date_str == "demain" or date_str == "tomorrow":
            tomorrow = today + timedelta(days=1)
            return tomorrow.strftime("%Y-%m-%d")
        else:
            # Vérifier si c'est une date au format YYYY-MM-DD
            try:
                # Parser la date pour vérifier qu'elle est valide
                parsed_date = datetime.strptime(date_str, "%Y-%m-%d")

                # Validation stricte: la date doit être dans le futur ou aujourd'hui
                if parsed_date.year < 2025:
                    print(f"[WARN] Date dans le passé détectée: {date_str} (année < 2025), correction vers aujourd'hui")
                    return today.strftime("%Y-%m-%d")

                # Vérifier que la date n'est pas trop ancienne (avant aujourd'hui - 7 jours)
                seven_days_ago = today - timedelta(days=7)
                if parsed_date < seven_days_ago.replace(hour=0, minute=0, second=0, microsecond=0):
                    print(f"[WARN] Date trop ancienne détectée: {date_str}, correction vers aujourd'hui")
                    return today.strftime("%Y-%m-%d")

                return date_str
            except ValueError:
                # Si le format est invalide, utiliser aujourd'hui
                print(f"[WARN] Format de date invalide: {date_str}, utilisation de aujourd'hui")
                return today.strftime("%Y-%m-%d")


    def _to_calendar_datetime(self, date_str: str, time_str: str, seconds: str = "00") -> str:
        """Construit un datetime ISO-8601 avec timezone configuree."""
        naive_dt = datetime.strptime(f"{date_str}T{time_str}:{seconds}", "%Y-%m-%dT%H:%M:%S")
        aware_dt = naive_dt.replace(tzinfo=self.calendar_timezone)
        return aware_dt.isoformat(timespec="seconds")
