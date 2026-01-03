import os
import logging
from supabase import create_client, Client
from dotenv import load_dotenv
from typing import Optional, Dict, Any

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    logging.warning("Supabase credentials not found in env.")

def get_client() -> Client:
    try:
        return create_client(SUPABASE_URL, SUPABASE_KEY)
    except Exception as e:
        logging.error(f"Failed to initialize Supabase client: {e}")
        raise

def get_listing_by_id(listing_id: str) -> Optional[Dict[str, Any]]:
    """Checks if a listing exists in the DB."""
    supabase = get_client()
    try:
        response = supabase.table("listings").select("*").eq("listing_id", listing_id).execute()
        if response.data and len(response.data) > 0:
            return response.data[0]
        return None
    except Exception as e:
        logging.error(f"Error fetching listing {listing_id}: {e}")
        return None

def insert_listing(listing_data: Dict[str, Any]) -> bool:
    """Inserts a new listing into the listings table."""
    supabase = get_client()
    try:
        supabase.table("listings").insert(listing_data).execute()
        return True
    except Exception as e:
        logging.error(f"Error inserting listing {listing_data.get('listing_id')}: {e}")
        return False

def insert_price(listing_id: str, price: float, scrape_date: str, listing_date: str) -> bool:
    """Inserts a price record into listing_prices."""
    supabase = get_client()
    data = {
        "listing_id": listing_id,
        "price": price,
        "scrape_date": scrape_date,
        "listing_date": listing_date
    }
    try:
        supabase.table("listing_prices").insert(data).execute()
        return True
    except Exception as e:
        logging.error(f"Error inserting price for {listing_id}: {e}")
        return False

def insert_heartbeat(total_processed: int) -> bool:
    """Inserts a heartbeat record into scraper_heartbeats."""
    supabase = get_client()
    data = {
        "total_processed": total_processed,
        "status": "success"
    }
    try:
        supabase.table("scraper_heartbeats").insert(data).execute()
        return True
    except Exception as e:
        logging.error(f"Error inserting heartbeat: {e}")
        return False
