from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from main.models import VisitorSession, PageView, DailyStats
from django.conf import settings
import logging

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Cleans old analytics data according to retention settings'

    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            help='Number of days to keep data (default from settings)',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what will be deleted without actually deleting',
        )

    def handle(self, *args, **options):
        # Determine number of days to keep data
        days_to_keep = options.get('days') or getattr(settings, 'ANALYTICS_DATA_RETENTION_DAYS', 365)
        cutoff_date = timezone.now() - timedelta(days=days_to_keep)
        
        self.stdout.write(f'Cleaning analytics data older than {days_to_keep} days (before {cutoff_date.date()})')
        
        # Count what will be deleted
        old_page_views = PageView.objects.filter(timestamp__lt=cutoff_date)
        page_views_count = old_page_views.count()
        
        old_sessions = VisitorSession.objects.filter(
            first_visit__lt=cutoff_date,
            page_views__isnull=True
        )
        sessions_count = old_sessions.count()
        
        # For DailyStats keep more data (2 years)
        daily_stats_cutoff = timezone.now() - timedelta(days=days_to_keep * 2)
        old_daily_stats = DailyStats.objects.filter(date__lt=daily_stats_cutoff.date())
        daily_stats_count = old_daily_stats.count()
        
        self.stdout.write(f'Will be deleted:')
        self.stdout.write(f'  - Page views: {page_views_count}')
        self.stdout.write(f'  - Empty sessions: {sessions_count}')
        self.stdout.write(f'  - Daily statistics: {daily_stats_count}')
        
        if options['dry_run']:
            self.stdout.write(self.style.WARNING('Dry-run mode: data NOT deleted'))
            return
        
        # Delete data
        try:
            deleted_page_views = old_page_views.delete()[0]
            deleted_sessions = old_sessions.delete()[0]
            deleted_daily_stats = old_daily_stats.delete()[0]
            
            self.stdout.write(self.style.SUCCESS(f'Successfully deleted:'))
            self.stdout.write(f'  - Page views: {deleted_page_views}')
            self.stdout.write(f'  - Empty sessions: {deleted_sessions}')
            self.stdout.write(f'  - Daily statistics: {deleted_daily_stats}')
            
        except Exception as e:
            logger.error(f'Error cleaning analytics data: {e}')
            self.stdout.write(
                self.style.ERROR(f'Error during cleanup: {e}')
            )
