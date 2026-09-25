#!/usr/bin/env python3
"""Script for automatic sitemap submission to Google Search Console
Requires Google Search Console API setup
"""

import os
import sys
import django
from pathlib import Path

# Add project path
project_root = Path(__file__).parent.parent
sys.path.append(str(project_root))

# Django setup
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mindwaves.settings')
django.setup()

import requests
from google.oauth2 import service_account
from googleapiclient.discovery import build
from django.conf import settings

class GoogleSearchConsoleAPI:
    def __init__(self, credentials_file=None):
        """
        Initialize Google Search Console API
        
        Args:
            credentials_file (str): Path to the service account credentials file
        """
        self.credentials_file = credentials_file
        self.service = None
        
    def authenticate(self):
        """Authenticate with Google Search Console API"""
        try:
            if self.credentials_file and os.path.exists(self.credentials_file):
                credentials = service_account.Credentials.from_service_account_file(
                    self.credentials_file,
                    scopes=['https://www.googleapis.com/auth/indexing']
                )
                self.service = build('searchconsole', 'v1', credentials=credentials)
                return True
            else:
                print("Credentials file not found. Use manual sitemap submission.")
                return False
        except Exception as e:
            print(f"Authentication error: {e}")
            return False
    
    def submit_sitemap(self, site_url, sitemap_url):
        """
        Submit sitemap to Google Search Console
        
        Args:
            site_url (str): Site URL (e.g., https://mindwaves.life)
            sitemap_url (str): Sitemap URL (e.g., https://mindwaves.life/sitemap.xml)
        """
        if not self.service:
            print("Service not initialized. Please authenticate first.")
            return False
        
        try:
            # Build API URL
            api_url = f"https://www.googleapis.com/webmasters/v3/sites/{site_url}/sitemaps"
            
            # Send request
            response = requests.post(
                api_url,
                headers={
                    'Authorization': f'Bearer {self.service._credentials.token}',
                    'Content-Type': 'application/json'
                },
                json={'sitemapUri': sitemap_url}
            )
            
            if response.status_code == 200:
                print(f"✅ Sitemap successfully submitted: {sitemap_url}")
                return True
            else:
                print(f"❌ Sitemap submission error: {response.status_code} - {response.text}")
                return False
                
        except Exception as e:
            print(f"❌ Error during sitemap submission: {e}")
            return False
    
    def get_sitemap_status(self, site_url, sitemap_url):
        """
        Check sitemap status in Google Search Console
        
        Args:
            site_url (str): Site URL
            sitemap_url (str): Sitemap URL
        """
        if not self.service:
            print("Service not initialized.")
            return None
        
        try:
            # Get sitemap info
            api_url = f"https://www.googleapis.com/webmasters/v3/sites/{site_url}/sitemaps/{sitemap_url}"
            
            response = requests.get(
                api_url,
                headers={
                    'Authorization': f'Bearer {self.service._credentials.token}',
                    'Content-Type': 'application/json'
                }
            )
            
            if response.status_code == 200:
                data = response.json()
                print(f"📊 Sitemap status: {data}")
                return data
            else:
                print(f"❌ Status retrieval error: {response.status_code}")
                return None
                
        except Exception as e:
            print(f"❌ Error retrieving status: {e}")
            return None

def manual_sitemap_submission():
    """
    Manual sitemap submission instructions
    """
    print("\n" + "="*60)
    print("�� MANUAL SITEMAP SUBMISSION TO GOOGLE SEARCH CONSOLE")
    print("="*60)
    
    print("\n1️⃣ Open Google Search Console:")
    print("   https://search.google.com/search-console")
    
    print("\n2️⃣ Select your site: mindwaves.life")
    
    print("\n3️⃣ In the left menu, go to 'Sitemaps'")
    
    print("\n4️⃣ In the 'Add a new sitemap' field, enter:")
    print("   sitemap.xml")
    
    print("\n5️⃣ Click 'Submit'")
    
    print("\n6️⃣ Check the submission status")
    
    print("\n7️⃣ Repeat the process for all sitemaps:")
    print("   - sitemap.xml (main)")
    print("   - /sitemap.xml (alternative)")
    
    print("\n" + "="*60)

def check_sitemap_availability():
    """
    Check sitemap availability
    """
    import requests
    
    sitemap_url = "https://mindwaves.life/sitemap.xml"
    
    try:
        response = requests.get(sitemap_url, timeout=10)
        if response.status_code == 200:
            print(f"✅ Sitemap available: {sitemap_url}")
            print(f"📄 Size: {len(response.content)} bytes")
            return True
        else:
            print(f"❌ Sitemap not available: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ Sitemap check error: {e}")
        return False

def main():
    """Main function"""
    print("🚀 Google Search Console setup for MindWaves.life")
    print("="*60)
    
    # Check sitemap availability
    print("\n1️⃣ Checking sitemap availability...")
    if not check_sitemap_availability():
        print("❌ Sitemap not available. Check server settings.")
        return
    
    # Try to use API
    api = GoogleSearchConsoleAPI()
    if api.authenticate():
        print("\n2️⃣ Submitting sitemap via API...")
        success = api.submit_sitemap(
            site_url="https://mindwaves.life",
            sitemap_url="https://mindwaves.life/sitemap.xml"
        )
        
        if success:
            print("\n3️⃣ Checking status...")
            api.get_sitemap_status(
                site_url="https://mindwaves.life",
                sitemap_url="https://mindwaves.life/sitemap.xml"
            )
    else:
        print("\n2️⃣ API not available, use manual submission...")
        manual_sitemap_submission()
    
    print("\n✅ Setup complete!")
    print("\n📋 Next steps:")
    print("   - Check status in Google Search Console")
    print("   - Set up notifications")
    print("   - Add keywords for tracking")

if __name__ == "__main__":
    main() 