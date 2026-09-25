#!/usr/bin/env python3
"""
Template for generating FAQs for all 48 articles.
Run: docker compose exec web python manage.py generate_faqs_template > /tmp/faq_template.json
Then edit the JSON file with your FAQs and run: docker compose exec web python manage.py add_faqs_from_file /tmp/faq_template.json
"""
import json
from django.core.management.base import BaseCommand
from main.models import ArticlePost

class Command(BaseCommand):
    help = "Generate FAQ template for all articles"

    def handle(self, *args, **options):
        articles = ArticlePost.objects.filter(is_published=True).order_by('-published_at')
        template = {}
        for art in articles:
            slug = art.slug[:60]
            template[slug] = [
                {"q": f"Question about {art.title[:40]}...", "a": "Answer here..."},
                {"q": f"Another question...", "a": "Answer here..."},
                {"q": f"Third question...", "a": "Answer here..."},
            ]
        print(json.dumps(template, indent=2, ensure_ascii=False))
