"""Meal suggestions by local time of day."""
from datetime import datetime, timedelta, timezone


def meal_suggestion():
    hour = datetime.now(timezone(timedelta(hours=5, minutes=30))).hour
    if 5 <= hour < 11:
        return "breakfast", ("idli", "dosa", "paratha")
    if 11 <= hour < 16:
        return "lunch", ("thali", "rice", "dal")
    if 16 <= hour < 19:
        return "evening snack", ("chaat", "samosa", "puri")
    return "dinner", ("biryani", "curry", "thali")
