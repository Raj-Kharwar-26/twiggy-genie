"""Read-only, user-scoped preferences derived from order history."""
import re

from sqlalchemy import text

from app.db import engine


MEMORY = re.compile(
    r"\b(?:(?:my|the|your) usual(?! budget)|usual (?:order|from)|"
    r"(?:my |the )?(?:last|previous|past) (?:meal|order|orders)|"
    r"what (?:do i usually|did i last) order|same as (?:last time|before)|"
    r"order again|reorder|my favou?rites?|mera usual|pichli baar|पिछली बार)\b"
)


def history(user_id, request):
    """Return ranked catalogue IDs only. No addresses, order text or model context."""
    with engine.connect() as db:
        rows = db.execute(text("""
            SELECT r.source_id AS venue, r.name, d.source_id AS dish,
                   count(DISTINCT o.id) AS times, max(o.placed_at) AS recent
            FROM orders o
            JOIN order_items i ON i.order_id=o.id
            JOIN dishes d ON d.id=i.dish_id
            JOIN restaurants r ON r.id=o.restaurant_id AND d.restaurant_id=r.id
            JOIN user_profiles p ON p.user_id=o.user_id AND p.city=r.city
            WHERE o.user_id=:uid AND o.status <> 'CANCELLED'
            GROUP BY r.source_id, r.name, d.source_id
            ORDER BY times DESC, recent DESC, d.source_id
        """), {"uid": user_id}).all()
    venue = re.search(r"\b(?:from|at)\s+(.+?)(?:\s+(?:under|below|without|with|up to)\b|$)", request)
    if venue:
        name = venue[1].strip(" ,")
        rows = [row for row in rows if name in row.name.casefold()]
    if re.search(r"\b(?:last|previous|same as|reorder|order again|pichli baar|पिछली बार)\b", request) and rows:
        newest = max(row.recent for row in rows)
        rows = [row for row in rows if row.recent == newest]
    return rows
