from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from main.views import send_telegram_analytics_report
from main.models import DailyStats
import logging

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Sends daily analytics report to Telegram'

    def add_arguments(self, parser):
        parser.add_argument(
            '--date',
            type=str,
            help='Date for report in YYYY-MM-DD format (default: yesterday)',
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='Force send even if report was already sent',
        )
        parser.add_argument(
            '--test',
            action='store_true',
            help='Test mode - send report for today instead of yesterday',
        )

    def handle(self, *args, **options):
        # Determine date for report
        if options['date']:
            try:
                report_date = timezone.datetime.strptime(options['date'], '%Y-%m-%d').date()
            except ValueError:
                self.stdout.write(
                    self.style.ERROR('Invalid date format. Use YYYY-MM-DD')
                )
                return
        elif options['test']:
            # Test mode - use today's date
            report_date = timezone.now().date()
        else:
            # Default report for yesterday
            report_date = timezone.now().date() - timedelta(days=1)

        self.stdout.write(f'Sending report for {report_date}...')

        try:
            # First save statistics to database
            daily_stat = DailyStats.save_daily_stats(report_date)
            self.stdout.write(
                self.style.SUCCESS(f'Statistics for {report_date} saved to database')
            )
            
            # Send report to Telegram
            success = send_telegram_analytics_report('daily')
            
            if success:
                self.stdout.write(
                    self.style.SUCCESS(f'Daily report for {report_date} sent successfully!')
                )
            else:
                self.stdout.write(
                    self.style.ERROR(f'Error sending report for {report_date}')
                )
                
        except Exception as e:
            logger.error(f'Error sending daily report: {e}')
            self.stdout.write(
                self.style.ERROR(f'Error: {e}')
            )
