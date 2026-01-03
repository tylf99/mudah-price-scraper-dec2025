import logging
import time
from datetime import datetime
from typing import List, Optional, Dict, Any
import json
from playwright.sync_api import sync_playwright

from db import get_listing_by_id, insert_listing, insert_price, insert_heartbeat
from utils import clean_price

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Constants
API_BASE_URL = "https://search.mudah.my/v1/search"
CATEGORY_ID = "1040" # Motorcycles
PRICE_FILTER = "20000-" # min price 20000
TYPE = "sell"
BATCH_SIZE = 40

def fetch_batch_api(page, offset: int = 0) -> Dict[str, Any]:
    """
    Fetches a batch of listings from the internal API using Playwright context.
    """
    url = f"{API_BASE_URL}?category={CATEGORY_ID}&from={offset}&include=extra_images%2Cbody&limit={BATCH_SIZE}&price={PRICE_FILTER}&type={TYPE}"
    logging.info(f"Fetching API Batch: Offset {offset}")
    
    try:
        response = page.goto(url, timeout=30000)
        if not response:
            return {}
        
        status = response.status
        if status != 200:
            logging.error(f"API Error: Status {status}")
            return {}
            
        data = response.json()
        return data
    except Exception as e:
        logging.error(f"Failed to fetch API batch at offset {offset}: {e}")
        return {}

def process_item(item: Dict[str, Any], dry_run: bool) -> bool:
    """
    Process a single item from the API response.
    Returns True if the item is NEW (not previously in DB), False if existing.
    """
    try:
        attrs = item.get('attributes', {})
        listing_id = attrs.get('list_id') or str(item.get('id'))
        
        if not listing_id:
            return False
            
        # Check existing
        is_existing = False
        if not dry_run:
            is_existing = get_listing_by_id(listing_id)
            
        today_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        # Use 'date' (latest bump/update) to match website display, fallback to 'orig_date'
        raw_date = attrs.get('date') or attrs.get('orig_date')
        if raw_date:
            listing_date = str(raw_date).split(' ')[0]
        else:
            listing_date = datetime.now().strftime('%Y-%m-%d')
        
        # Extract Price
        raw_price = attrs.get('price')
        price_val = clean_price(str(raw_price)) if raw_price else None
        
        if is_existing:
            logging.info(f"Existing Listing {listing_id}.")
            # Update price if exists
            if not dry_run and price_val:
                insert_price(listing_id, price_val, today_str, listing_date)
            return False
        
        # New Listing - Prepare Data
        # Mapping from API fields to DB schema
        new_listing = {
            "listing_id": listing_id,
            "url": item.get('url') or f"https://www.mudah.my/vi/{listing_id}.htm",
            "title": attrs.get('subject'),
            "brand": attrs.get('motorcycle_make_name') or attrs.get('make_name'),
            "model": attrs.get('motorcycle_model_name') or attrs.get('model_name'),
            "year_manufactured": str(attrs.get('manufactured_year', '')),
            "condition": attrs.get('condition_name'),
            "location": f"{attrs.get('region_name')} - {attrs.get('subarea_name')}",
            "description_text": attrs.get('body'), # Description is often in 'body' with include param
            "created_at": today_str,
            "updated_at": today_str
        }
        
        # Image Handling
        image_paths = []
        if attrs.get('image'):
            image_paths.append(attrs.get('image'))
        
        extra_imgs = attrs.get('extra_images')
        if extra_imgs and isinstance(extra_imgs, list):
            image_paths.extend(extra_imgs)
            
        # Deduplicate and format
        seen_imgs = set()
        formatted_images = []
        for path in image_paths:
            if path not in seen_imgs:
                # Prepend CDN domain if path is relative
                if path.startswith('/'):
                    formatted_images.append(f"https://img.rnudah.com/images{path}")
                elif path.startswith('http'):
                    formatted_images.append(path)
                seen_imgs.add(path)
                
        new_listing["image_urls"] = formatted_images
        new_listing["mileage_ai"] = None
        
        if dry_run:
            logging.info(f"[Dry Run] Scraped: {new_listing['title'][:30]}... | Price: {price_val}")
        else:
            success = insert_listing(new_listing)
            if success:
                logging.info(f"Inserted Listing {listing_id}")
            
            if price_val:
                insert_price(listing_id, price_val, today_str, listing_date)
                
        return True
        
    except Exception as e:
        logging.error(f"Error processing item {item.get('id', 'unknown')}: {e}")
        return False

def run(dry_run: bool = False, limit: int = 100, max_consecutive: int = 50):
    logging.info(f"Starting API Scraper... (Dry Run: {dry_run}, Limit: {limit}, Max Consecutive: {max_consecutive})")
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = context.new_page()
        
        offset = 0
        total_processed = 0
        consecutive_existing_count = 0
        LIMIT_CONSECUTIVE_EXISTING = max_consecutive
        
        while True:
            # Check Limit
            if limit > 0 and total_processed >= limit:
                logging.info(f"Hit limit of {limit} items.")
                break
                
            # Fetch Batch
            try:
                data = fetch_batch_api(page, offset)
            except Exception as e:
                logging.error(f"Critical API failure: {e}")
                break
                
            items = data.get('data', [])
            if not items:
                logging.info("No items returned from API. Reached end of results.")
                break
                
            logging.info(f"Processing batch of {len(items)} items...")
            
            batch_new_count = 0
            
            for item in items:
                # Check limit inside batch
                if limit > 0 and total_processed >= limit:
                    break
                    
                is_new = process_item(item, dry_run)
                total_processed += 1
                
                if is_new:
                    consecutive_existing_count = 0
                    batch_new_count += 1
                else:
                    consecutive_existing_count += 1
            
            logging.info(f"Batch Complete. New: {batch_new_count}, Existing Consecutive: {consecutive_existing_count}")
            
            # Check Stop Condition (if scraping specifically for new items)
            # If dry_run, we might want to continue deeper? Or stick to logic.
            # Allowing a wider buffer because API order might shuffle slightly.
            if not dry_run and consecutive_existing_count >= LIMIT_CONSECUTIVE_EXISTING:
                 logging.info("Too many consecutive existing items. Stopping.")
                 break
            
            offset += BATCH_SIZE
            time.sleep(1) # Gentle rate limit
            
        browser.close()
        logging.info(f"Scrape completed. Total processed: {total_processed}")
        
        if not dry_run:
            insert_heartbeat(total_processed)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Motorcycle Price Scraper (API Mode)")
    parser.add_argument("--dry-run", action="store_true", help="Run in dry-run mode (no DB saving)")
    parser.add_argument("--limit", type=int, default=100, help="Limit the number of listings to scrape (0 for unlimited)")
    parser.add_argument("--max-consecutive", type=int, default=50, help="Stop after N consecutive existing items")
    
    args = parser.parse_args()
    run(dry_run=args.dry_run, limit=args.limit, max_consecutive=args.max_consecutive)
