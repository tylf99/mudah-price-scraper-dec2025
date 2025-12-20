import logging
import time
from datetime import datetime
from typing import List, Optional
import re
from playwright.sync_api import sync_playwright
import json
from bs4 import BeautifulSoup

from db import get_listing_by_id, insert_listing, insert_price
from utils import clean_price, parse_date

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

BASE_URL = "https://www.mudah.my/malaysia/motorcycles-for-sale?o=3&price=20000-"

def extract_listing_details(page, url):
    """
    Visit listing page and extract full metadata.
    """
    try:
        page.goto(url, timeout=60000)
        # Scroll to ensure elements load
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        time.sleep(2)
        
        data = {}
        
        # 1. Price
        # Try finding RM text in likely price containers
        try:
            # Common pattern: div with class containing 'price' or huge text.
            # Using text locator for "RM" might be broad, but safe if we look for the main one.
            # Let's try likely class names from observation or generic 'RM'
            price_el = page.locator('div[class*="price"], h2:has-text("RM")').first
            if price_el.is_visible():
                data['price'] = clean_price(price_el.text_content())
        except:
            pass

        # 2. Location & Condition
        # Look for labels "Location", "Condition"
        try:
            loc_label = page.locator('div:has-text("Location")').last
            # Sibling or parent->child logic. Often: <div>Label</div><div>Value</div>
            # Or table row
            if loc_label.is_visible():
                 # Try next sibling
                 # Assuming layout: Label [Sibling] Value
                 # Or Label [Parent] -> [Children]
                 # Let's try getting the text of the container if it's small, or sibling.
                 # Heuristic: Get the element after the label.
                 # Playwright: locator('..').locator('text=Value')? No.
                 # Let's try standard sibling: assuming simple grid/flex
                 # Fallback: specific classes found in inspection: sc-bYoSoL...
                 # But classes are dynamic. 
                 # Let's try: div that contains "Location" -> parent -> text content?
                 pass
            
            # Robust generic approach: 
            # Get all text, regex for "Location\n(.*)"
            body_text = page.locator('body').text_content()
            
            loc_match = re.search(r'Location\s+(.+)', body_text)
            if loc_match:
                data['location'] = loc_match.group(1).strip().split('\n')[0]
                
            cond_match = re.search(r'Condition\s+(.+)', body_text)
            if cond_match:
                data['condition'] = cond_match.group(1).strip().split('\n')[0]

        except:
            pass
            
        # 3. JSON Extraction (Next.js __NEXT_DATA__)
        # This is the most robust method as it bypasses DOM structure variations.
        try:
            # We look for the strict ID first
            next_data_el = page.locator('#__NEXT_DATA__')
            json_text = ""
            
            if next_data_el.count() > 0:
                json_text = next_data_el.text_content()
            else:
                # Fallback: scan scripts for "initialState" if ID is missing (sometimes happens in variants)
                scripts = page.locator('script').all()
                for s in scripts:
                    txt = s.text_content()
                    if txt and '"initialState"' in txt and '"adDetails"' in txt:
                        json_text = txt
                        break
            
            if json_text:
                try:
                    data_json = json.loads(json_text)
                    initial_state = data_json.get('props', {}).get('initialState', {})
                    ad_details_map = initial_state.get('adDetails', {}).get('byID', {})
                    
                    # Identify the correct ID from URL or take the first key
                    target_id = None
                    match = re.search(r'-(\d+)\.htm', url)
                    if match:
                        target_id = match.group(1)
                    
                    listing_data = None
                    if target_id and target_id in ad_details_map:
                        listing_data = ad_details_map[target_id]
                    elif ad_details_map:
                        listing_data = list(ad_details_map.values())[0]
                        
                    if listing_data:
                        attrs = listing_data.get('attributes', {})
                        
                        # Parse categoryParams which is a list: [{"id": "motorcycle_make", "value": "Yamaha"}, ...]
                        cat_params_list = attrs.get('categoryParams', [])
                        cat_params = {}
                        if isinstance(cat_params_list, list):
                            for p in cat_params_list:
                                if isinstance(p, dict) and 'id' in p:
                                    cat_params[p['id']] = p.get('value')
                        
                        # Populate standardized fields
                        data['brand'] = attrs.get('motorcycle_make') or attrs.get('make') or cat_params.get('motorcycle_make') or cat_params.get('make')
                        data['model'] = attrs.get('motorcycle_model') or attrs.get('model') or cat_params.get('motorcycle_model') or cat_params.get('model')
                        
                        val_year = attrs.get('manufactured_year') or cat_params.get('manufactured_date') or cat_params.get('manufactured_year')
                        if val_year:
                             # Clean up year if it has extra text
                            data['year_manufactured'] = str(val_year)
                            
                        data['condition'] = attrs.get('condition') or cat_params.get('condition')
                        data['location'] = attrs.get('location_label') or cat_params.get('location') or f"{attrs.get('region_name', '')} - {attrs.get('subarea_name', '')}"
                        
                        raw_body = attrs.get('body')
                        if raw_body:
                            # Clean HTML tags from description
                            data['description_text'] = BeautifulSoup(raw_body, "html.parser").get_text(separator="\n").strip()
                        else:
                            data['description_text'] = None
                        
                        # Images
                        raw_imgs = listing_data.get('image_hd') or listing_data.get('image') or attrs.get('image_hd') or attrs.get('image') or []
                        data['image_urls'] = raw_imgs
                        
                        logging.info(f"Successfully scraped structured JSON for {target_id or 'unknown'}")
                        return data
                except json.JSONDecodeError:
                    pass
        except Exception as e:
            logging.warning(f"JSON extraction attempt failed: {e}")

        # --- FALLBACK: Legacy DOM Scraping ---
        # Only reached if JSON extraction completely fails (e.g. no script tag found)
        logging.info("Falling back to DOM scraping...")
        
        # Click "Specification" if visible to expand
        try:
            candidates = page.locator('div, h2, h3, button, span, li').filter(has_text=re.compile(r"Specification", re.IGNORECASE)).all()
            for cand in candidates:
                txt = cand.text_content().strip()
                if "specification" in txt.lower() and len(txt) < 30 and cand.is_visible():
                    cand.click(timeout=1000)
                    time.sleep(0.5)
                    break
        except:
            pass

        body_text_full = page.locator('body').text_content()
        
        if not data.get('brand'):
             brand_match = re.search(r'Brand[\s\n:]+([A-Za-z0-9\s\-\.\(\)]+)', body_text_full, re.IGNORECASE)
             if brand_match:
                 val = brand_match.group(1).strip()
                 if len(val) < 50 and '[' not in val:
                    data['brand'] = val
                 
        if not data.get('model'):
             model_match = re.search(r'Model[\s\n:]+([A-Za-z0-9\s\-\.\(\)]+)', body_text_full, re.IGNORECASE)
             if model_match:
                 val = model_match.group(1).strip()
                 if len(val) < 50 and '[' not in val:
                    data['model'] = val
                 
        if not data.get('year_manufactured'):
             year_match = re.search(r'Mfg\.?\s*Year[\s\n:]+(\d+)', body_text_full, re.IGNORECASE)
             if year_match:
                 try:
                    data['year_manufactured'] = str(year_match.group(1).strip())
                 except:
                    pass

        return data
    except Exception as e:
        logging.error(f"Error extracting details from {url}: {e}")
        return {}

def run(dry_run: bool = False, limit: int = 100):
    logging.info(f"Starting scrape run with Playwright... (Dry Run: {dry_run}, Item Limit: {limit})")
    
    with sync_playwright() as p:
        # Launch browser (headless for CI/CD)
        browser = p.chromium.launch(headless=True)
        # Use a real user agent to avoid basic blocking
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = context.new_page()
        
        # Anti-detection stealth adjustments could be added here if needed
        
        current_url = BASE_URL
        page_count = 0
        consecutive_existing_count = 0
        
        LIMIT_CONSECUTIVE_EXISTING = 20
        LIMIT_PAGES_MIN = 5
        total_processed_items = 0
        
        while current_url:
            page_count += 1
            logging.info(f"Scraping Page {page_count}: {current_url}")
            
            try:
                response = page.goto(current_url, timeout=60000)
                
                # Rate Limit / Block Detection
                if response:
                    status = response.status
                    if status in [403, 429]:
                        logging.error(f"CRITICAL: Rate limited or blocked (Status {status}). Terminating run.")
                        break
                
                # Check for soft blocks (Cloudflare challenge titles)
                title = page.title()
                if "Just a moment" in title or "Access denied" in title or "Cloudflare" in title:
                     logging.error(f"CRITICAL: Cloudflare/Soft block detected (Title: {title}). Terminating run.")
                     break
                
                # Scroll to bottom to trigger lazy loading
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                time.sleep(5) # Increased wait for lazy load
                
                # Wait for listings to load (increased timeout)
                page.wait_for_selector('a[href*=".htm"]', timeout=30000)
            except Exception as e:
                logging.error(f"Error loading page {current_url}: {e}")
                # Capture screenshot for debug
                screenshot_path = f"debug_error_page_{page_count}.png"
                page.screenshot(path=screenshot_path)
                logging.info(f"Saved debug screenshot to {screenshot_path}")
                break
            
            # Select listing links
            # We select all 'a' tags that end in .htm and contain 'motorcycles-for-sale' logic if possible
            # But the URL filter is usually done by checking href content
            
            # Get all anchor elements with .htm
            links = page.locator('a[href*=".htm"]').all()
            
            listing_data = []
            for link in links:
                try:
                    href = link.get_attribute('href')
                    if not href:
                         continue
                    # Basic validation: must be an .htm link
                    if ".htm" not in href: 
                        continue
                    title = link.get_attribute('title') or link.text_content().strip()
                    
                    # Parent card for price
                    # Playwright locator parenting is a bit different, 
                    # but we can resolve element handle or use xpath
                    # Easier: iterate list items if we had a list item selector.
                    # Since we are iterating links, let's try to get the card text from parent.
                    # 'element_handle' API or 'locator.locator("..")'
                    
                    # Let's get listing ID first
                    listing_id_match = re.search(r'-(\d+)\.htm', href)
                    if not listing_id_match:
                        continue
                    listing_id = listing_id_match.group(1)
                    
                    # For price, specific hack: 
                    # We assume it's near the Title. 
                    # In the dry run earlier, the agent noticed Price was text after H2.
                    # Let's try to grab the card text.
                    card = link.locator("xpath=./ancestor::div[1]") 
                    # Just go up one level. If not enough, go up 2.
                    # Safety check:
                    card_text = card.text_content()
                    
                    price_val = None
                    price_match = re.search(r'RM\s?([\d,]+)', card_text)
                    if price_match:
                        price_val = clean_price(price_match.group(0))
                        
                    listing_data.append({
                        "id": listing_id,
                        "href": href,
                        "title": title,
                        "price": price_val
                    })
                except Exception:
                    continue
            
            # Deduplicate by ID in this page batch
            unique_listings = {}
            for item in listing_data:
                unique_listings[item['id']] = item
            
            items = list(unique_listings.values())
            
            if not items:
                logging.warning("No listings found on page.")
                break
                
            logging.info(f"Found {len(items)} items on page {page_count}.")
            
            for item in items:
                listing_id = item['id']
                
                is_existing = False
                if not dry_run:
                    is_existing = get_listing_by_id(listing_id)
                
                if is_existing:
                    consecutive_existing_count += 1
                    logging.info(f"Existing {listing_id}. Consecutive: {consecutive_existing_count}")
                    # If existing, we might want to check for price changes even if we don't re-scrape details
                    # For MVP, we use the price from the card check earlier
                    if not dry_run and item['price']:
                         today_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                         listing_date = datetime.now().strftime('%Y-%m-%d')
                         insert_price(listing_id, item['price'], today_str, listing_date)
                else:
                    consecutive_existing_count = 0
                    
                    # Visit detail page for full metadata (Run in dry_run too for verification)
                    detail_url = item['href']
                    if not detail_url.startswith('http'):
                        detail_url = "https://www.mudah.my" + detail_url
                        
                    logging.info(f"Visiting detail page: {detail_url}")
                    try:
                        detail_page = context.new_page()
                        detail_data = extract_listing_details(detail_page, detail_url)
                        detail_page.close()
                        
                        # Merge card data (like ID) with detail data
                        detail_data['listing_id'] = listing_id
                        detail_data['url'] = detail_url
                        # If detailed price failed, fallback to card price
                        if not detail_data.get('price') and item['price']:
                            detail_data['price'] = item['price']  # logic handling in insert
                            
                        today_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                        
                        # Prepare final object for DB
                        new_listing = {
                            "listing_id": listing_id,
                            "url": detail_url,
                            "title": detail_data.get('title') or item['title'],
                            "brand": detail_data.get('brand'),
                            "model": detail_data.get('model'),
                            "year_manufactured": detail_data.get('year_manufactured'),
                            "condition": detail_data.get('condition'),
                            "location": detail_data.get('location'),
                            "description_text": detail_data.get('description_text'),
                            "image_urls": detail_data.get('image_urls'),
                            "mileage_ai": None,
                            "created_at": today_str,
                            "updated_at": today_str
                        }
                        
                        if dry_run:
                            logging.info(f"[Dry Run] Scraped Detail: {new_listing['title'][:20]}... | Brand: {new_listing['brand']} | Model: {new_listing['model']} | Year: {new_listing['year_manufactured']}")
                            if new_listing.get('description_text'):
                                 logging.info(f"[Dry Run] Description Preview: {new_listing['description_text'][:50]}...")
                        else:
                            success = insert_listing(new_listing)
                            if success:
                                logging.info(f"Inserted Listing {listing_id}")
                                
                            # Insert Price
                            final_price = detail_data.get('price') or item['price']
                            if final_price:
                                listing_date = datetime.now().strftime('%Y-%m-%d') # Placeholder
                                insert_price(listing_id, final_price, today_str, listing_date)
                                logging.info(f"Inserted Price {final_price} for {listing_id}")
                        
                        total_processed_items += 1

                    except Exception as e:
                        logging.error(f"Failed to process detail page {detail_url}: {e}")
                        pass

            # Termination
                # Check item limit
                if limit and total_processed_items >= limit:
                     logging.info(f"Item limit ({limit}) reached.")
                     return

            if limit and total_processed_items >= limit:
                break

            if not dry_run and page_count >= LIMIT_PAGES_MIN and consecutive_existing_count >= LIMIT_CONSECUTIVE_EXISTING:
                logging.info(f"Termination limit reached.")
                break
                
            # Next Page
            next_btn = page.locator('a[title="Next page"], button:has-text("Next")').first
            
            if next_btn.is_visible():
                # If it's an anchor with href, prefer grabbing href
                tag_name = next_btn.evaluate("el => el.tagName")
                if tag_name == "A":
                     next_href = next_btn.get_attribute("href")
                     if next_href:
                         current_url = next_href if next_href.startswith("http") else "https://www.mudah.my" + next_href
                     else:
                         logging.warning("Next link 'A' tag found but no href.")
                         break
                else:
                    # Button click (SPA navigation)
                    logging.info("Clicking Next button (SPA)...")
                    try:
                        old_url = page.url
                        next_btn.click()
                        
                        # Wait for URL to update (SPA history push)
                        # We accept any URL change
                        try:
                            page.wait_for_function(f"window.location.href !== '{old_url}'", timeout=15000)
                            current_url = page.url
                            logging.info(f"Pagination successful. New URL: {current_url}")
                        except Exception:
                            logging.warning("URL did not change after Next click. Content might have updated in-place.")
                            logging.error("Terminating: Pagination failed (URL did not change).")
                            break
                            
                    except Exception as e:
                        logging.warning(f"Pagination click failed: {e}")
                        break
            else:
                logging.info("No next page button visible.")
                break
            

                
            time.sleep(1) # Polite delay
            
        browser.close()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Motorcycle Price Scraper")
    parser.add_argument("--dry-run", action="store_true", help="Run in dry-run mode (no DB saving)")
    parser.add_argument("--limit", type=int, default=100, help="Limit the number of listings to scrape (0 for unlimited)")
    
    args = parser.parse_args()
    run(dry_run=args.dry_run, limit=args.limit)
