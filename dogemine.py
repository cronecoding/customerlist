import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from bs4 import BeautifulSoup
from datetime import datetime
import pandas as pd
import time
import os
import subprocess
import sys

# Constants
BASE_URL = "https://doge.gov/payments"
TIMESTAMP = datetime.now().strftime("%Y-%m-%d")
DATA_DIR = f"doge_data/{TIMESTAMP}"
os.makedirs(DATA_DIR, exist_ok=True)

def setup_chrome_driver():
    """Setup Chrome driver with proper configuration for different environments"""
    
    # Try to find Chrome binary
    chrome_paths = [
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable", 
        "/usr/bin/chromium-browser",
        "/snap/bin/chromium",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",  # macOS
        "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",   # Windows
        "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe"
    ]
    
    chrome_binary = None
    for path in chrome_paths:
        if os.path.exists(path):
            chrome_binary = path
            print(f"✅ Found Chrome at: {path}")
            break
    
    if not chrome_binary:
        print("❌ Chrome not found. Trying to detect with 'which' command...")
        try:
            result = subprocess.run(['which', 'google-chrome'], capture_output=True, text=True)
            if result.returncode == 0:
                chrome_binary = result.stdout.strip()
                print(f"✅ Found Chrome via 'which': {chrome_binary}")
        except:
            pass
    
    # Setup Chrome options
    options = Options()
    
    # For Codespaces/headless environments
    if os.environ.get('CODESPACES'):
        print("🔧 Detected GitHub Codespaces environment")
        options.add_argument('--headless')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-gpu')
        options.add_argument('--remote-debugging-port=9222')
    else:
        # For local development
        options.add_argument('--no-sandbox')
    
    options.add_argument('--disable-blink-features=AutomationControlled')
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option('useAutomationExtension', False)
    options.add_argument('--window-size=1920,1080')
    
    # Set binary location if found
    if chrome_binary is not None:
        options.binary_location = chrome_binary
    
    try:
        # Try with undetected_chromedriver first
        driver = uc.Chrome(options=options, version_main=None)
        print("✅ Successfully started undetected Chrome driver")
        return driver
    except Exception as e:
        print(f"⚠️ undetected_chromedriver failed: {e}")
        
        # Fallback to regular Selenium WebDriver
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.service import Service
            from webdriver_manager.chrome import ChromeDriverManager
            
            print("🔄 Trying regular Selenium with ChromeDriverManager...")
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=options)
            print("✅ Successfully started regular Chrome driver")
            return driver
        except Exception as e2:
            print(f"❌ Regular WebDriver also failed: {e2}")
            raise Exception("Could not start Chrome driver with any method")

def scrape_doge_payments():
    """Main scraping function"""
    driver = None
    try:
        # Start browser
        print("🚀 Starting Chrome browser...")
        driver = setup_chrome_driver()
        
        # Set user agent to avoid detection
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        print(f"🌐 Navigating to {BASE_URL}...")
        driver.get(BASE_URL)
        wait = WebDriverWait(driver, 20)
        time.sleep(5)
        
        # Get all clickable funding items
        print("🔍 Finding funding categories...")
        try:
            funding_divs = driver.find_elements(By.XPATH, '//div[contains(@class, "cursor-pointer")]')
            funding_names = [div.text.strip() for div in funding_divs if div.text.strip() and len(div.text.strip()) > 4]
            print(f"📋 Found {len(funding_names)} funding categories: {funding_names}")
        except Exception as e:
            print(f"❌ Error finding funding categories: {e}")
            # Take screenshot for debugging
            driver.save_screenshot(f"{DATA_DIR}/error_screenshot.png")
            return
        
        if not funding_names:
            print("⚠️ No funding categories found. Taking screenshot for debugging...")
            driver.save_screenshot(f"{DATA_DIR}/no_categories_screenshot.png")
            with open(f"{DATA_DIR}/page_source.html", "w", encoding="utf-8") as f:
                f.write(driver.page_source)
            return
        
        # Process each funding category
        for i, name in enumerate(funding_names):
            try:
                print(f"🔍 Processing {i+1}/{len(funding_names)}: {name}")
                
                # Find and click the category
                div = wait.until(EC.element_to_be_clickable((
                    By.XPATH,
                    f'//div[contains(@class, "cursor-pointer") and contains(., "{name}")]'
                )))
                ActionChains(driver).move_to_element(div).click().perform()
                time.sleep(3)
                
                # Try to click "View All" if it exists
                try:
                    view_all = wait.until(EC.element_to_be_clickable((
                        By.XPATH,
                        '//*[contains(@class, "cursor-pointer") and contains(., "View All")]'
                    )))
                    ActionChains(driver).move_to_element(view_all).click().perform()
                    time.sleep(3)
                    print("✅ Clicked 'View All'")
                except Exception as e:
                    print(f"⚠️ View All not found for {name}: {e}")
                
                # Collect all data with pagination
                all_rows = []
                headers = None
                page_count = 0
                
                while True:
                    page_count += 1
                    print(f"📄 Processing page {page_count}")
                    
                    soup = BeautifulSoup(driver.page_source, 'html.parser')
                    tables = soup.find_all("table")
                    
                    if not tables:
                        print("❌ No tables found.")
                        break
                    
                    table = tables[0]
                    
                    # Get headers from first page
                    if not headers:
                        headers = [th.get_text(strip=True) for th in table.find_all('th')]
                        print(f"📊 Table headers: {headers}")
                    
                    # Get data rows
                    rows_on_page = 0
                    for tr in table.find_all('tr')[1:]:  # Skip header row
                        cells = [td.get_text(strip=True) for td in tr.find_all('td')]
                        if cells:
                            all_rows.append(cells)
                            rows_on_page += 1
                    
                    print(f"📊 Collected {rows_on_page} rows from page {page_count}")
                    
                    # Try to go to next page
                    try:
                        next_button = driver.find_element(By.XPATH, '//button[contains(., "Next") and not(@disabled)]')
                        ActionChains(driver).move_to_element(next_button).click().perform()
                        time.sleep(3)
                    except:
                        print("✅ No more pages or next button not found.")
                        break
                
                # Save data if we found any
                if all_rows and headers:
                    df = pd.DataFrame(all_rows, columns=headers)
                    df["Scrape Date"] = TIMESTAMP
                    df["Category"] = name
                    filename = f"{DATA_DIR}/{name.replace('/', '_').replace(' ', '_')}.csv"
                    df.to_csv(filename, index=False)
                    print(f"📁 Saved {len(df)} rows to {filename}")
                else:
                    print(f"⚠️ No data found for {name}.")
                
                # Reset for next category
                print(f"🔄 Returning to main page...")
                driver.get(BASE_URL)
                time.sleep(5)
                
                # Refresh the funding categories list
                funding_divs = driver.find_elements(By.XPATH, '//div[contains(@class, "cursor-pointer")]')
                funding_names = [div.text.strip() for div in funding_divs if div.text.strip() and len(div.text.strip()) > 4]
                
            except Exception as e:
                print(f"❌ Failed to process {name}: {e}")
                # Save screenshot for debugging
                driver.save_screenshot(f"{DATA_DIR}/error_{name.replace('/', '_')}.png")
                continue
        
        print("🎉 Scraping completed successfully!")
        
    except Exception as e:
        print(f"❌ Fatal error: {e}")
        if driver:
            driver.save_screenshot(f"{DATA_DIR}/fatal_error.png")
    finally:
        if driver:
            print("🔒 Closing browser...")
            driver.quit()

if __name__ == "__main__":
    scrape_doge_payments()