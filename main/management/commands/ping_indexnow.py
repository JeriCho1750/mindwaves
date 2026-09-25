from django.core.management.base import BaseCommand
from django.conf import settings
import requests


class Command(BaseCommand):
    help = 'Ping IndexNow (Bing) with updated URLs for faster indexing'

    def add_arguments(self, parser):
        parser.add_argument(
            '--url',
            action='append',
            default=[],
            help='URL to submit (can be repeated)',
        )
        parser.add_argument(
            '--file',
            type=str,
            default='',
            help='Path to a text file with one URL per line',
        )
        parser.add_argument(
            '--host',
            type=str,
            default='',
            help='Override host (defaults to INDEXNOW_HOST from settings)',
        )

    def handle(self, *args, **options):
        if not getattr(settings, 'INDEXNOW_ENABLED', False):
            self.stdout.write(self.style.ERROR('INDEXNOW is disabled (INDEXNOW_ENABLED=false).'))
            return

        key = (getattr(settings, 'INDEXNOW_KEY', '') or '').strip()
        if not key:
            self.stdout.write(self.style.ERROR('Missing INDEXNOW_KEY.'))
            return

        host = (options.get('host') or getattr(settings, 'INDEXNOW_HOST', '') or '').strip()
        if not host:
            self.stdout.write(self.style.ERROR('Missing INDEXNOW_HOST (e.g. mindwaves.live).'))
            return

        urls = []
        urls.extend([u.strip() for u in (options.get('url') or []) if (u or '').strip()])

        file_path = (options.get('file') or '').strip()
        if file_path:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    for line in f:
                        line = (line or '').strip()
                        if not line or line.startswith('#'):
                            continue
                        urls.append(line)
            except Exception as e:
                self.stdout.write(self.style.ERROR(f'Could not read --file: {e}'))
                return

        # de-duplicate while preserving order
        seen = set()
        urls = [u for u in urls if not (u in seen or seen.add(u))]

        if not urls:
            self.stdout.write(self.style.ERROR('No URLs provided. Use --url and/or --file.'))
            return

        key_location = f'https://{host}/{key}.txt'

        payload = {
            'host': host,
            'key': key,
            'keyLocation': key_location,
            'urlList': urls,
        }

        api_url = 'https://api.indexnow.org/indexnow'

        try:
            resp = requests.post(api_url, json=payload, timeout=20)
            if 200 <= resp.status_code < 300:
                self.stdout.write(self.style.SUCCESS(f'IndexNow OK ({resp.status_code}). Submitted {len(urls)} URLs.'))
                return
            self.stdout.write(self.style.ERROR(f'IndexNow failed ({resp.status_code}): {resp.text}'))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'IndexNow request error: {e}'))
