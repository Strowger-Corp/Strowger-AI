"""
Agent LLM intelligent pour gérer les événements Google Calendar
"""
import json
import re
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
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
    
    def _get_current_date_info(self) -> str:
        """Retourne les informations de date actuelles pour les prompts"""
        today = datetime.now()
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
                "start": {"dateTime": "2026-02-04T14:00:00+01:00", "timeZone": "Africa/Tunis"},
                "end": {"dateTime": "2026-02-04T15:00:00+01:00", "timeZone": "Africa/Tunis"}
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
  "startDate": "{(datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')}",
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
  "startDate": "{(datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')}",
  "endDate": "{(datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')}",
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
                start_date = datetime.now().strftime("%Y-%m-%d")
        except ValueError:
            print(f"[ERROR] Format de date invalide: {start_date}, utilisation de aujourd'hui")
            start_date = datetime.now().strftime("%Y-%m-%d")

        # Si pas d'heure de fin, ajouter 1h
        if not end_time:
            start_hour, start_min = map(int, start_time.split(":"))
            end_hour = (start_hour + 1) % 24
            end_time = f"{end_hour:02d}:{start_min:02d}"

        start_datetime = f"{start_date}T{start_time}:00+01:00"
        end_datetime = f"{start_date}T{end_time}:00+01:00"

        params = {
            "calendarId": "primary",
            "summary": extracted.get("summary", "Événement sans titre"),
            "start": {
                "dateTime": start_datetime,
                "timeZone": "Africa/Tunis"
            },
            "end": {
                "dateTime": end_datetime,
                "timeZone": "Africa/Tunis"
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

        # Validation finale: vérifier que les dates sont en 2026
        for date_str, date_name in [(start_date, "startDate"), (end_date, "endDate")]:
            try:
                date_obj = datetime.strptime(date_str, "%Y-%m-%d")
                if date_obj.year < 2026:
                    print(f"[ERROR] {date_name} invalide après parsing: {date_str}, correction forcée")
                    if date_name == "startDate":
                        start_date = datetime.now().strftime("%Y-%m-%d")
                    else:
                        end_date = datetime.now().strftime("%Y-%m-%d")
            except ValueError:
                print(f"[ERROR] Format de {date_name} invalide: {date_str}")

        params = {
            "calendarId": "primary",
            "timeMin": f"{start_date}T00:00:00+01:00",
            "timeMax": f"{end_date}T23:59:59+01:00",
            "maxResults": extracted.get("maxResults", 10)
        }

        print(f"[DEBUG] Final params for LIST: {params}")
        return params
    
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

        if "newStartDate" in extracted or "newStartTime" in extracted:
            date = self._parse_date(extracted.get("newStartDate", "aujourd'hui"))
            time = extracted.get("newStartTime", "09:00")
            params["start"] = {
                "dateTime": f"{date}T{time}:00+01:00",
                "timeZone": "Africa/Tunis"
            }

            # Ajouter automatiquement l'heure de fin (+1h) si non fournie
            if "newEndTime" not in extracted:
                start_hour, start_min = map(int, time.split(":"))
                end_hour = (start_hour + 1) % 24
                end_time = f"{end_hour:02d}:{start_min:02d}"
                params["end"] = {
                    "dateTime": f"{date}T{end_time}:00+01:00",
                    "timeZone": "Africa/Tunis"
                }
                print(f"[DEBUG] Auto-generated end time: {end_time}")

        if "newEndTime" in extracted:
            date = self._parse_date(extracted.get("newStartDate", "aujourd'hui"))
            time = extracted["newEndTime"]
            params["end"] = {
                "dateTime": f"{date}T{time}:00+01:00",
                "timeZone": "Africa/Tunis"
            }

        print(f"[DEBUG] Final params for UPDATE: {params}")
        return params
    
    def _parse_date(self, date_str: str) -> str:
        """Parse une date en format YYYY-MM-DD avec validation stricte"""
        today = datetime.now()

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