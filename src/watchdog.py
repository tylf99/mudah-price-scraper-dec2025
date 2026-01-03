import os
import resend
import logging
from datetime import datetime, timezone, timedelta
from db import get_client
from dotenv import load_dotenv

load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

RESEND_API_KEY = os.getenv("RESEND_API_KEY")
ALERT_EMAIL = os.getenv("ALERT_EMAIL")

def check_heartbeat_today():
    """Checks if a successful heartbeat exists for the current UTC day."""
    supabase = get_client()
    
    # Get current date in UTC (GitHub Actions run in UTC)
    # We look for heartbeats in the last 24 hours
    now = datetime.now(timezone.utc)
    one_day_ago = (now - timedelta(days=1)).isoformat()
    
    try:
        response = supabase.table("scraper_heartbeats") \
            .select("*") \
            .filter("status", "eq", "success") \
            .filter("scraped_at", "gte", one_day_ago) \
            .execute()
            
        return len(response.data) > 0
    except Exception as e:
        logging.error(f"Error checking heartbeat: {e}")
        return False

def send_alert():
    """Sends an alert email via Resend."""
    if not RESEND_API_KEY or not ALERT_EMAIL:
        logging.error("Missing RESEND_API_KEY or ALERT_EMAIL environment variables.")
        return

    resend.api_key = RESEND_API_KEY
    
    try:
        params = {
            "from": "Mudah Scraper Watchdog <onboarding@resend.dev>",
            "to": [ALERT_EMAIL],
            "subject": "⚠️ MUDAH BIKE SCRAPER FAILURE ALERT",
            "html": f"""
                <h2>Scraper Heartbeat Missing</h2>
                <p>The Mudah Price Scraper did not record a successful run in the last 24 hours.</p>
                <p><strong>Time checked:</strong> {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC</p>
                <p>Please check the GitHub Actions logs for details.</p>
            """
        }
        resend.Emails.send(params)
        logging.info("Alert email sent successfully.")
    except Exception as e:
        logging.error(f"Failed to send alert email: {e}")

def main():
    logging.info("Starting watchdog check...")
    if check_heartbeat_today():
        logging.info("Success: Heartbeat found for today. No alert needed.")
    else:
        logging.warning("Failure: No heartbeat found! Sending alert...")
        send_alert()

if __name__ == "__main__":
    main()
