#!/usr/bin/env python3
"""Add FAQs to all articles - reads from external data file"""
import json
from pathlib import Path
from django.core.management.base import BaseCommand
from main.models import ArticlePost


class Command(BaseCommand):
    help = "Bulk add FAQs to all articles from JSON file"

    def handle(self, *args, **options):
        # Load FAQ data
        data_path = Path(__file__).parent / "all_faqs.json"
        
        if not data_path.exists():
            self.stdout.write(self.style.ERROR(f"FAQ data file not found: {data_path}"))
            self.stdout.write("Create all_faqs.json with article FAQs first.")
            return
        
        with open(data_path, 'r', encoding='utf-8') as f:
            faqs_data = json.load(f)
        
        updated = 0
        skipped = 0
        
        for slug, faqs in faqs_data.items():
            art = ArticlePost.objects.filter(slug=slug).first()
            if not art:
                self.stdout.write(self.style.WARNING(f"Article not found: {slug}"))
                skipped += 1
                continue
            
            # Only add if FAQ is empty
            if art.faq and len(art.faq) > 0:
                self.stdout.write(f"Already has FAQ: {slug}")
                skipped += 1
                continue
            
            art.faq = faqs
            art.save(update_fields=['faq'])
            self.stdout.write(self.style.SUCCESS(f"Added {len(faqs)} FAQs to {slug[:50]}"))
            updated += 1
        
        self.stdout.write(self.style.SUCCESS(f"\nDone: {updated} updated, {skipped} skipped"))
