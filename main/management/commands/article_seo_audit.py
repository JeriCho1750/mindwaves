#!/usr/bin/env python3
"""SEO аудит статей MindWaves - проверка FAQ, SEO, ссылок, заголовков"""

import re
from django.core.management.base import BaseCommand
from main.models import ArticlePost


class Command(BaseCommand):
    help = "SEO audit for articles"

    def add_arguments(self, parser):
        parser.add_argument('--slug', type=str, default='')

    def handle(self, *args, **options):
        qs = ArticlePost.objects.filter(is_published=True).order_by('-published_at')
        if options['slug']:
            qs = qs.filter(slug=options['slug'])
        
        self.stdout.write(self.style.NOTICE(f"\nSEO AUDIT: {qs.count()} articles\n"))
        
        for art in qs:
            faq_count = len(art.faq) if art.faq and isinstance(art.faq, list) else 0
            has_seo_title = bool(art.seo_title)
            has_seo_desc = bool(art.seo_description)
            has_excerpt = bool(art.excerpt)
            
            content = art.content or ''
            h2 = len(re.findall(r'<h2', content, re.I))
            h3 = len(re.findall(r'<h3', content, re.I))
            links = len(re.findall(r'en/articles/', content, re.I))
            
            issues = []
            if faq_count < 3:
                issues.append(f"FAQ: only {faq_count} items (need 3-5)")
            if not has_excerpt:
                issues.append("NO excerpt")
            if h2 + h3 < 2:
                issues.append(f"Headings: {h2}H2 + {h3}H3 (TOC needs 2+)")
            if links == 0:
                issues.append("NO internal cross-links")
            
            if issues:
                self.stdout.write(f"\nID {art.id} | {art.slug[:50]}")
                self.stdout.write(f"  FAQ:{faq_count} | SEO:{has_seo_title}/{has_seo_desc} | H:{h2+h3} | Links:{links}")
                for issue in issues:
                    self.stdout.write(self.style.WARNING(f"  - {issue}"))
        
        self.stdout.write(self.style.SUCCESS("\nDone."))
