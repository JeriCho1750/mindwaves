import time
import logging
from typing import List

from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from django.db import transaction

from main.models import SiteText, SiteTextTranslation
from main.services.translation_service import translate_text as do_translate, remaining_budget, get_spent_chars, get_last_error, get_last_context

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Mass-translate SiteText keys into specified languages using DeepL (via translation_service)."

    def add_arguments(self, parser):
        parser.add_argument("--lang", type=str, default="", help="Single target language (e.g. de, fr, es). If not specified, will process all languages one by one.")
        parser.add_argument("--langs", type=str, default="", help="Comma-separated target languages (e.g. de,fr,es). Defaults to settings.LANGUAGES (excluding en).")
        parser.add_argument("--prefix", type=str, default="", help="Only process keys starting with this prefix (optional)")
        parser.add_argument("--exclude-prefixes", type=str, default="", help="Comma-separated list of prefixes to exclude (e.g. 'video.,youtube.')")
        parser.add_argument("--limit", type=int, default=0, help="Maximum number of keys to translate (0 = no limit)")
        parser.add_argument("--skip-existing", action="store_true", default=False, help="Skip keys that already have any translation records (faster)")
        parser.add_argument("--overwrite-all", action="store_true", default=False, help="Delete and recreate translations for target languages (dangerous)")
        parser.add_argument("--dry-run", action="store_true", default=False, help="Do not write translations, just show what would be done")
        parser.add_argument("--verbose-log", action="store_true", default=False, help="Print every translation line to stdout")
        parser.add_argument("--continue-on-errors", action="store_true", default=False, help="Do not stop on provider failures; skip and continue")
        parser.add_argument("--global-backoff-seconds", type=int, default=1800, help="Pause this many seconds after a streak of failures")
        parser.add_argument("--max-fail-streak", type=int, default=30, help="How many consecutive failures before backoff kicks in")
        parser.add_argument("--sleep-ms", type=int, default=0, help="Sleep this many milliseconds between translations")
        parser.add_argument("--seo-only", action="store_true", default=False, help="Translate only SEO-related keys (uses key prefix 'seo_')")

    def handle(self, *args, **options):
        start_time = time.time()
        
        # Single language mode
        single_lang = (options.get("lang") or "").strip()
        if single_lang:
            if single_lang == "en":
                raise CommandError("Cannot translate to English (source language).")
            targets = [single_lang]
        else:
            # Multiple languages mode
            langs_opt = (options.get("langs") or "").strip()
            if langs_opt:
                targets = [x.strip() for x in langs_opt.split(",") if x.strip() and x.strip() != "en"]
            else:
                targets = [code for code, _ in getattr(settings, "LANGUAGES", [("en", "English")]) if code != "en"]
        
        if not targets:
            raise CommandError("No target languages provided (use --lang, --langs or settings.LANGUAGES).")
        
        # Process each language separately to avoid API conflicts
        for lang_idx, target_lang in enumerate(targets):
            self._translate_single_language(target_lang, lang_idx + 1, len(targets), options, start_time)
    
    def _translate_single_language(self, target_lang, lang_num, total_langs, options, start_time):

        if options.get("verbose_log"):
            logger.setLevel(logging.INFO)

        prefix = options.get("prefix") or ""
        exclude_prefixes_raw = options.get("exclude_prefixes") or ""
        limit = int(options.get("limit") or 0)
        skip_existing = bool(options.get("skip_existing"))
        overwrite_all = bool(options.get("overwrite_all"))
        dry_run = bool(options.get("dry_run"))
        continue_on_errors = bool(options.get("continue_on_errors"))
        global_backoff = int(options.get("global_backoff_seconds") or 1800)
        max_fail_streak = int(options.get("max_fail_streak") or 30)
        sleep_ms = int(options.get("sleep_ms") or 0)
        sleep_seconds = max(0.0, sleep_ms / 1000.0)

        qs = SiteText.objects.all().order_by("key")
        if prefix:
            qs = qs.filter(key__startswith=prefix)
        # Apply exclusions
        if exclude_prefixes_raw:
            for p in [x.strip() for x in exclude_prefixes_raw.split(",") if x.strip()]:
                qs = qs.exclude(key__startswith=p)

        total_keys = qs.count()
        if limit and limit < total_keys:
            total_keys = limit

        # Language-specific status
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS(f"🌊 MindWaves Translation - Language {lang_num}/{total_langs}: {target_lang.upper()}"))
        self.stdout.write(f"📊 Total keys: {total_keys}")
        self.stdout.write(f"💰 Budget: {remaining_budget():,} chars")
        self.stdout.write(f"⚙️  Mode: {'DRY RUN' if dry_run else 'OVERWRITE ALL' if overwrite_all else 'INCREMENTAL'}")
        self.stdout.write("─" * 60)

        processed = 0
        created_count = 0
        skipped = 0
        fail_streak = 0

        # Optional SEO-only filter by prefix
        if options.get("seo_only") and not prefix:
            prefix = "seo_"

        for st in qs.iterator(chunk_size=200):
            if limit and processed >= limit:
                break
            default_en = (st.default_en or "").strip()
            if not default_en:
                skipped += 1
                continue

            if skip_existing and st.translations.exists():
                skipped += 1
                continue

            # Check if this specific language already exists
            if not overwrite_all and st.translations.filter(lang=target_lang).exists():
                skipped += 1
                continue

            # Progress display
            progress = (processed / total_keys) * 100 if total_keys > 0 else 0
            elapsed = time.time() - start_time
            
            self.stdout.write(f"\r🔄 [{progress:5.1f}%] Key: {st.key[:25]:<25} → {target_lang} | Budget: {remaining_budget():,} | Time: {elapsed:.0f}s", ending='')
            self.stdout.flush()

            if overwrite_all and not dry_run:
                # delete existing to fully regenerate
                SiteTextTranslation.objects.filter(site_text=st, lang=target_lang).delete()

            translated = do_translate(default_en, src="en", tgt=target_lang)
            if translated is None:
                if continue_on_errors:
                    # Log reason and continue
                    reason = get_last_error() or "unknown"
                    ctx = get_last_context()
                    prov = ctx.get("provider") or "?"
                    mdl = ctx.get("model") or "?"
                    status = ctx.get("http_status") or "?"
                    logger.warning(
                        "Skip sitetext %s lang=%s: provider unavailable or budget exhausted (reason=%s, provider=%s, model=%s, http=%s)",
                        st.key, target_lang, reason, prov, mdl, status
                    )
                    fail_streak += 1
                    if fail_streak >= max_fail_streak:
                        self.stdout.write("")
                        self.stdout.write(self.style.WARNING(f"⏳ Provider unavailable. Pausing for {global_backoff}s and will resume…"))
                        time.sleep(global_backoff)
                        fail_streak = 0
                    # continue to next key
                    continue
                # Stop gracefully (default legacy behavior)
                self.stdout.write("")  # New line
                self.stdout.write(self.style.WARNING(
                    f"🛑 STOP: Budget exhausted or provider unavailable"
                ))
                self.stdout.write(self.style.WARNING(
                    f"   Last key: '{st.key}' for lang '{target_lang}'"
                ))
                break
            
            if options.get("verbose_log"):
                self.stdout.write("")  # New line
                self.stdout.write(f"✅ {st.key} [en→{target_lang}]: {translated[:60]}{'…' if len(translated)>60 else ''}")

            if not dry_run:
                with transaction.atomic():
                    SiteTextTranslation.objects.update_or_create(
                        site_text=st,
                        lang=target_lang,
                        defaults={
                            "text": translated,
                            "ai_generated": True,
                            "verified": False,
                        },
                    )
                    created_count += 1

            processed += 1
            # Reset fail streak and optional delay
            fail_streak = 0
            if sleep_seconds:
                time.sleep(sleep_seconds)

        # Language completion status
        self.stdout.write("")  # New line
        elapsed_lang = time.time() - start_time
        spent_chars = get_spent_chars()
        
        self.stdout.write(self.style.SUCCESS(f"✅ {target_lang.upper()} completed!"))
        self.stdout.write(f"📊 Keys processed: {processed}/{total_keys}")
        self.stdout.write(f"✅ Translations created/updated: {created_count}")
        self.stdout.write(f"⏭️  Skipped: {skipped}")
        self.stdout.write(f"⏱️  Time for {target_lang}: {elapsed_lang:.1f}s")
        self.stdout.write(f"💰 Budget remaining: {remaining_budget():,} chars")
        
        if lang_num < total_langs:
            self.stdout.write(f"⏳ Waiting 30s before next language...")
            time.sleep(30)  # Pause between languages
