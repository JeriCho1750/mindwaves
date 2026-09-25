import time
import logging
from typing import List

from django.core.management.base import BaseCommand
from django.db import transaction

from main.models import TranslationJob, ContentTranslation
from main.services.translation_service import translate_text, remaining_budget, get_last_error, get_last_context

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Process queued translation jobs using DeepL, respecting monthly budget"

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100, help="Max jobs to process per run")
        parser.add_argument("--sleep-ms", type=int, default=0, help="Sleep between fields (ms)")

    def handle(self, *args, **options):
        limit = int(options.get("limit") or 100)
        sleep_seconds = max(0.0, (int(options.get("sleep_ms") or 0) / 1000.0))
        processed = 0

        qs = (
            TranslationJob.objects
            .filter(status='pending')
            .order_by('priority', 'created_at')
        )
        jobs: List[TranslationJob] = list(qs[:limit])
        if not jobs:
            self.stdout.write("No pending jobs.")
            return

        for job in jobs:
            if remaining_budget() <= 0:
                self.stdout.write(self.style.WARNING("Budget exhausted, stopping."))
                break
            try:
                with transaction.atomic():
                    job.status = 'processing'
                    job.attempts += 1
                    job.save(update_fields=['status', 'attempts', 'updated_at'])

                # model routing
                if job.model not in ("articlepost", "usefulresource"):
                    job.status = 'failed'
                    job.last_error = 'unsupported_model'
                    job.save(update_fields=['status', 'last_error', 'updated_at'])
                    continue

                # fetch CT rows and translate
                fields = list(job.fields or [])
                updated_any = False
                for field in fields:
                    ct = ContentTranslation.objects.filter(model=job.model, object_id=job.object_id, field=field, lang=job.lang).first()
                    if not ct:
                        continue
                    if ct.locked:
                        continue
                    if ct.is_ai and ct.verified:
                        continue
                    src_text = ct.text or ''
                    if not src_text.strip():
                        continue
                    tr = translate_text(src_text, src='en', tgt=job.lang)
                    if tr is None:
                        # provider unavailable or budget issue; stop processing further
                        job.status = 'pending'
                        job.last_error = get_last_error() or 'provider_unavailable'
                        job.save(update_fields=['status', 'last_error', 'updated_at'])
                        break
                    ct.text = tr
                    ct.is_ai = True
                    ct.save(update_fields=['text', 'is_ai'])
                    updated_any = True
                    if sleep_seconds:
                        time.sleep(sleep_seconds)
                else:
                    # completed loop without break
                    job.status = 'done' if updated_any else 'failed'
                    job.last_error = '' if updated_any else 'no_fields_updated'
                    job.save(update_fields=['status', 'last_error', 'updated_at'])
                    processed += 1
                    continue

            except Exception as e:
                logger.exception("process_translation_jobs error: %s", e)
                job.status = 'failed'
                job.last_error = str(e)[:250]
                job.save(update_fields=['status', 'last_error', 'updated_at'])

        self.stdout.write(self.style.SUCCESS(f"Processed: {processed}"))
