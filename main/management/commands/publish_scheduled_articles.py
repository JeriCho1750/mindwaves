#!/usr/bin/env python3
"""Publish articles when their published_at time has arrived."""

from django.core.management.base import BaseCommand
from django.utils import timezone
from main.models import ArticlePost


class Command(BaseCommand):
    help = "Publish scheduled articles (is_published=False and published_at <= now)"

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument('--limit', type=int, default=0)

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        limit = int(options['limit'])

        qs = ArticlePost.objects.filter(is_published=False, published_at__lte=timezone.now()).order_by('published_at', 'id')
        if limit > 0:
            qs = qs[:limit]

        count = qs.count() if hasattr(qs, 'count') else len(qs)
        if dry_run:
            for a in qs:
                self.stdout.write(f"Would publish: {a.id} {a.slug} ({a.published_at.isoformat()})")
            self.stdout.write(self.style.SUCCESS(f"Dry-run: {count} would be published"))
            return

        updated = 0
        for a in qs:
            a.is_published = True
            a.save(update_fields=['is_published'])
            updated += 1
            self.stdout.write(self.style.SUCCESS(f"Published: {a.id} {a.slug}"))

        self.stdout.write(self.style.SUCCESS(f"Done: {updated} published"))
