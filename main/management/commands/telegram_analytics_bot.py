from django.core.management.base import BaseCommand
from main.views import send_telegram_analytics_report
from django.conf import settings
import logging

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Sends analytics reports via Telegram bot'

    def add_arguments(self, parser):
        parser.add_argument(
            '--type',
            type=str,
            choices=['daily', 'weekly', 'monthly'],
            default='daily',
            help='Report type to send (daily, weekly, monthly)',
        )
        parser.add_argument(
            '--test',
            action='store_true',
            help='Test message sending',
        )

    def handle(self, *args, **options):
        # Check Telegram settings
        if not getattr(settings, 'TELEGRAM_BOT_TOKEN', '') or not getattr(settings, 'TELEGRAM_CHAT_ID', ''):
            self.stdout.write(
                self.style.ERROR('Telegram bot token or chat_id not configured in environment variables')
            )
            return

        if options['test']:
            # Test message
            import requests
            token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
            chat_id = getattr(settings, 'TELEGRAM_CHAT_ID', '')
            
            if token and chat_id:
                url = f"https://api.telegram.org/bot{token}/sendMessage"
                data = {
                    'chat_id': chat_id,
                    'text': "🤖 MindWaves Analytics Telegram Bot Test!\n\nBot is working correctly ✅",
                    'parse_mode': 'HTML'
                }
                try:
                    response = requests.post(url, data=data, timeout=10)
                    success = response.status_code == 200
                    if success:
                        self.stdout.write(self.style.SUCCESS('Test message sent successfully!'))
                    else:
                        self.stdout.write(self.style.ERROR('Error sending test message'))
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f'Error: {e}'))
            else:
                self.stdout.write(self.style.ERROR('Telegram settings not found'))
            return

        # Send report
        report_type = options['type']
        self.stdout.write(f'Sending {report_type} report...')
        
        try:
            success = send_telegram_analytics_report(report_type)
            
            if success:
                self.stdout.write(
                    self.style.SUCCESS(f'{report_type.capitalize()} report sent successfully!')
                )
            else:
                self.stdout.write(
                    self.style.ERROR(f'Error sending {report_type} report')
                )
                
        except Exception as e:
            logger.error(f'Error sending {report_type} report: {e}')
            self.stdout.write(
                self.style.ERROR(f'Error: {e}')
            )
