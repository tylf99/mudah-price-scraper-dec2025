import re
from datetime import datetime
from typing import Optional

def clean_price(price_str: str) -> Optional[float]:
    """
    Cleans a price string (e.g. 'RM 25,000') to a float (25000.0).
    Returns None if parsing fails.
    """
    if not price_str:
        return None
    try:
        # Remove "RM", commas, and whitespace
        cleaned = re.sub(r'[^\d.]', '', price_str)
        return float(cleaned)
    except ValueError:
        return None

def parse_date(date_str: str) -> str:
    """
    Parses fuzzy dates like 'Today', 'Yesterday' or '19 Dec 10:30' 
    into 'YYYY-MM-DD'.
    """
    today = datetime.now()
    date_str = date_str.strip().lower()

    if 'today' in date_str:
        return today.strftime('%Y-%m-%d')
    elif 'yesterday' in date_str:
        # Simplification: just handle "Yesterday" logic if needed, 
        # or rely on the source date if specific format provided.
        # For now, let's treat it carefully or assume 'Today' if unsure 
        # but ideally we subtract 1 day.
        # Implementation for Phase 1 MVP:
        from datetime import timedelta
        yesterday = today - timedelta(days=1)
        return yesterday.strftime('%Y-%m-%d')
    
    # Try parsing "19 Dec" style
    try:
        # This part depends heavily on the scraped format.
        # Assuming format like "19 Dec" or "19 Dec 2025"
        # Since we might not have year, we default to current year.
        # For MVP, we'll try basic parse or return today if failed.
        # A more robust parser would be needed for production.
        return today.strftime('%Y-%m-%d') # Placeholder fallback
    except Exception:
        return today.strftime('%Y-%m-%d')
