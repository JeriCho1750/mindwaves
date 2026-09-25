from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta, datetime
from main.models import DailyStats
import logging

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Обновляет ежедневную статистику аналитики'

    def add_arguments(self, parser):
        parser.add_argument(
            '--date',
            type=str,
            help='Дата для обновления статистики в формате YYYY-MM-DD (по умолчанию вчера)',
        )
        parser.add_argument(
            '--days',
            type=int,
            help='Количество дней назад для обновления статистики',
        )

    def handle(self, *args, **options):
        if options['date']:
            try:
                target_date = datetime.strptime(options['date'], '%Y-%m-%d').date()
                self.update_stats_for_date(target_date)
            except ValueError:
                self.stdout.write(
                    self.style.ERROR('Неверный формат даты. Используйте YYYY-MM-DD')
                )
                return
        elif options['days']:
            # Обновляем статистику за последние N дней
            for i in range(options['days']):
                target_date = timezone.now().date() - timedelta(days=i+1)
                self.update_stats_for_date(target_date)
        else:
            # По умолчанию обновляем статистику за вчера
            target_date = timezone.now().date() - timedelta(days=1)
            self.update_stats_for_date(target_date)

    def update_stats_for_date(self, date):
        """Updates statistics for specific date"""
        self.stdout.write(f'Updating statistics for {date}...')
        
        try:
            daily_stat = DailyStats.save_daily_stats(date)
            
            self.stdout.write(
                self.style.SUCCESS(
                    f'Statistics for {date} updated:\n'
                    f'  - Unique visitors: {daily_stat.unique_visitors}\n'
                    f'  - Total visitors: {daily_stat.total_visitors}\n'
                    f'  - Page views: {daily_stat.page_views}\n'
                    f'  - Bounce rate: {daily_stat.bounce_rate}%'
                )
            )
            
        except Exception as e:
            logger.error(f'Error updating statistics for {date}: {e}')
            self.stdout.write(
                self.style.ERROR(f'Error updating statistics for {date}: {e}')
            )
