#!/usr/bin/env python3
"""Script for monitoring SEO metrics of MindWaves.life"""

import os
import sys
import django
from pathlib import Path
import requests
import json
from datetime import datetime, timedelta
import csv

# Add project path
project_root = Path(__file__).parent.parent
sys.path.append(str(project_root))

# Django setup
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mindwaves.settings')
django.setup()

from main.models import DailyStats, PageView, VisitorSession

class SEOMonitor:
    def __init__(self):
        self.site_url = "https://mindwaves.life"
        self.keywords = [
            "inspirational quotes",
            "mental health quotes", 
            "mindfulness quotes",
            "healing words",
            "positive thinking quotes",
            "mental wellness",
            "self-care quotes",
            "motivational quotes",
            "mindwaves",
            "inspiration quotes"
        ]
    
    def check_site_health(self):
        """Site health check"""
        print("🔍 Site health check...")
        
        health_checks = {
            "Home page": f"{self.site_url}/",
            "Sitemap": f"{self.site_url}/sitemap.xml",
            "Robots.txt": f"{self.site_url}/robots.txt",
            "Quote page": f"{self.site_url}/quote/1/",
            "Resources page": f"{self.site_url}/resources/",
            "Tired page": f"{self.site_url}/tired/",
            "About us": f"{self.site_url}/about/"
        }
        
        results = {}
        
        for name, url in health_checks.items():
            try:
                response = requests.get(url, timeout=10)
                status = "✅" if response.status_code == 200 else "❌"
                results[name] = {
                    "status": response.status_code,
                    "response_time": response.elapsed.total_seconds(),
                    "size": len(response.content)
                }
                print(f"{status} {name}: {response.status_code} ({response.elapsed.total_seconds():.2f}s)")
            except Exception as e:
                results[name] = {"error": str(e)}
                print(f"❌ {name}: Error - {e}")
        
        return results
    
    def check_seo_elements(self):
        """SEO elements check"""
        print("\n🔍 SEO elements check...")
        
        try:
            response = requests.get(f"{self.site_url}/", timeout=10)
            html = response.text
            
            seo_checks = {
                "Title tag": "<title>" in html,
                "Meta description": 'name="description"' in html,
                "Meta keywords": 'name="keywords"' in html,
                "Canonical URL": 'rel="canonical"' in html,
                "Open Graph": 'property="og:' in html,
                "Twitter Cards": 'name="twitter:' in html,
                "Structured Data": 'application/ld+json' in html,
                "H1 tags": html.count("<h1>"),
                "Images with alt": 'alt=' in html,
                "Internal links": html.count('href="/'),
                "External links": html.count('href="http'),
            }
            
            for element, present in seo_checks.items():
                status = "✅" if present else "❌"
                print(f"{status} {element}")
            
            return seo_checks
            
        except Exception as e:
            print(f"❌ SEO elements check error: {e}")
            return {}
    
    def analyze_analytics_data(self):
        """Analytics data analysis"""
        print("\n📊 Analytics data analysis...")
        
        try:
            # Get data for the last 30 days
            end_date = datetime.now().date()
            start_date = end_date - timedelta(days=30)
            
            # Visit statistics
            sessions = VisitorSession.objects.filter(
                first_visit__date__gte=start_date,
                first_visit__date__lte=end_date,
                is_bot=False,
            )
            
            total_sessions = sessions.count()
            unique_visitors = sessions.filter(is_unique=True).count()
            
            # Page statistics
            page_views = PageView.objects.filter(
                timestamp__date__gte=start_date,
                timestamp__date__lte=end_date,
                session__is_bot=False,
            )
            
            total_page_views = page_views.count()
            
            # Top pages
            top_pages = page_views.values('url').annotate(
                count=django.db.models.Count('id')
            ).order_by('-count')[:10]
            
            print(f"📈 Statistics for the last 30 days:")
            print(f"   Sessions: {total_sessions}")
            print(f"   Unique visitors: {unique_visitors}")
            print(f"   Page views: {total_page_views}")
            
            if total_sessions > 0:
                bounce_rate = (sessions.annotate(
                    page_count=django.db.models.Count('page_views')
                ).filter(page_count=1).count() / total_sessions) * 100
                print(f"   Bounce rate: {bounce_rate:.1f}%")
            
            print(f"\n🏆 Top pages:")
            for i, page in enumerate(top_pages, 1):
                print(f"   {i}. {page['url']} - {page['count']} views")
            
            return {
                "total_sessions": total_sessions,
                "unique_visitors": unique_visitors,
                "total_page_views": total_page_views,
                "top_pages": list(top_pages)
            }
            
        except Exception as e:
            print(f"❌ Analytics data analysis error: {e}")
            return {}
    
    def generate_seo_report(self):
        """SEO report generation"""
        print("\n📋 SEO report generation...")
        
        report = {
            "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "site_url": self.site_url,
            "health_check": self.check_site_health(),
            "seo_elements": self.check_seo_elements(),
            "analytics": self.analyze_analytics_data()
        }
        
        # Save report to file
        report_file = f"seo_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        
        print(f"✅ Report saved: {report_file}")
        
        return report
    
    def check_google_indexing(self):
        """Google indexing check"""
        print("\n🔍 Google indexing check...")
        
        try:
            # Check the number of pages in Google index
            search_query = f"site:{self.site_url}"
            response = requests.get(
                "https://www.google.com/search",
                params={"q": search_query, "num": 100},
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
            )
            
            if response.status_code == 200:
                # Simple result count
                results_count = response.text.count('class="g"')
                print(f"📊 Approximate number of pages in index: {results_count}")
                
                if results_count > 0:
                    print("✅ Site is indexed by Google")
                else:
                    print("⚠️ Site may not be indexed")
            else:
                print("❌ Could not check indexing")
                
        except Exception as e:
            print(f"❌ Google indexing check error: {e}")
    
    def suggest_improvements(self, report):
        """Suggestions for improvement"""
        print("\n💡 Suggestions for SEO improvement:")
        
        suggestions = []
        
        # Health check
        health_issues = [name for name, data in report["health_check"].items() 
                        if "error" in data or data.get("status", 0) != 200]
        
        if health_issues:
            suggestions.append(f"❌ Fix issues on pages: {', '.join(health_issues)}")
        
        # SEO elements
        missing_seo = [element for element, present in report["seo_elements"].items() 
                      if not present]
        
        if missing_seo:
            suggestions.append(f"❌ Add missing SEO elements: {', '.join(missing_seo)}")
        
        # Analytics
        analytics = report.get("analytics", {})
        if analytics.get("total_sessions", 0) < 100:
            suggestions.append("📈 Increase traffic through content marketing")
        
        if analytics.get("bounce_rate", 0) > 70:
            suggestions.append("📉 Improve user experience to reduce bounce rate")
        
        # General recommendations
        suggestions.extend([
            "🔍 Add more internal links",
            "📝 Create regular content",
            "🎯 Optimize for key phrases",
            "📱 Improve mobile version",
            "⚡ Speed up page loading"
        ])
        
        for suggestion in suggestions:
            print(f"   {suggestion}")
        
        return suggestions

def main():
    """Main function"""
    print("🚀 SEO Monitoring MindWaves.life")
    print("="*60)
    
    monitor = SEOMonitor()
    
    # Generate full report
    report = monitor.generate_seo_report()
    
    # Check indexing
    monitor.check_google_indexing()
    
    # Suggest improvements
    monitor.suggest_improvements(report)
    
    print("\n✅ Monitoring completed!")
    print("\n📋 Recommendations:")
    print("   - Run monitoring weekly")
    print("   - Track changes in reports")
    print("   - Implement suggested improvements")

if __name__ == "__main__":
    main() 