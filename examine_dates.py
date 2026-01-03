from playwright.sync_api import sync_playwright
import json

API_URL = "https://search.mudah.my/v1/search?category=1040&from=0&include=extra_images%2Cbody&limit=5&price=20000-&type=sell"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    
    print(f"Fetching API: {API_URL}")
    response = page.goto(API_URL)
    
    if response.status == 200:
        data = response.json()
        items = data.get('data', [])
        print(f"Found {len(items)} items.\n")
        for i, item in enumerate(items):
            attrs = item.get('attributes', {})
            print(f"Item {i+1}: {attrs.get('subject')}")
            print(f"  date: {attrs.get('date')}")
            print(f"  orig_date: {attrs.get('orig_date')}")
            print(f"  list_time: {attrs.get('list_time')}")
            print(f"  modified_at: {attrs.get('modified_at')}")
            print("-" * 20)
    else:
        print(f"Error: {response.status}")
        
    browser.close()
