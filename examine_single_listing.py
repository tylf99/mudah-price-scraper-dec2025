from playwright.sync_api import sync_playwright
import json

URL = "https://www.mudah.my/cfmoto-450sr-n2-v3-ready-stock-promo-full-loan-113299545.htm"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    
    print(f"Fetching Page: {URL}")
    page.goto(URL, timeout=60000)
    
    # Extract NEXT_DATA
    data = page.evaluate("() => window.__NEXT_DATA__")
    
    if data:
        try:
            if isinstance(data, str):
                print("Data is string, attempting to parse JSON...")
                import json
                data = json.loads(data)
                
            props = data.get('props', {})
            page_props = props.get('pageProps', {})
            # Try different potential paths
            ad_data = None
            if 'adDetails' in page_props:
                ad_data = page_props['adDetails'].get('ad')
            elif 'ad' in page_props:
                ad_data = page_props.get('ad')
                
            if ad_data:
                attributes = ad_data.get('attributes', {})
                print("\n--- Date Fields Debug ---")
                print(f"Subject: {attributes.get('subject')}")
                print(f"orig_date: {attributes.get('orig_date')}")
                print(f"date: {attributes.get('date')}")
                print(f"list_time: {attributes.get('list_time')}")
                print(f"modified_at: {attributes.get('modified_at')}")
                
            else:
                print("Could not find 'ad' or 'adDetails' in pageProps.")
                print(f"Top keys in pageProps: {list(page_props.keys())}")
            
        except Exception as e:
            print(f"Error parsing structure: {e}")
            import traceback
            traceback.print_exc()
    else:
        print("No NEXT_DATA found.")
        
    browser.close()
