import logging
import time
from typing import List, Tuple
import json

from django.core.management.base import BaseCommand, CommandError
from django.conf import settings

from main.models import (
    ContentTranslation,
    ArticlePost,
    UsefulResource,
    TranslationCache,
    SiteTextTranslation,
    Video,
    ArticleCategory,
    VideoCategory,
    YouTubeCategory,
)
from django.core.cache import cache
from main.services.translation_service import translate_text as hf_translate, remaining_budget, get_spent_chars, get_last_error, get_last_context

logger = logging.getLogger(__name__)


ARTICLE_FIELDS: List[str] = [
    "title",
    "excerpt", 
    "seo_title",
    "seo_description",
    "seo_keywords",
]

RESOURCE_FIELDS: List[str] = [
    "title",
    "description",
    "seo_title", 
    "seo_description",
    "seo_keywords",
]


class Command(BaseCommand):
    help = (
        "Translate content fields for Articles and Resources using HuggingFace only, "
        "with --overwrite-all support and graceful stop when budget is exhausted."
    )
    def add_arguments(self, parser):
        parser.add_argument(
            "--models",
            type=str,
            default="resources,articles",
            help=(
                "Comma-separated list of models: resources, articles, videos, "
                "article_categories, video_categories, youtube_categories"
            ),
        )
        parser.add_argument(
            "--langs",
            type=str,
            default="",
            help="Comma-separated list of target languages (e.g., de,fr)"
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
        )
        parser.add_argument(
            "--overwrite-all",
            action="store_true",
            help="Overwrite existing ContentTranslation entries (otherwise incremental)",
        )
        parser.add_argument(
            "--translate-missing",
            action="store_true",
            help="Translate only missing fields (forces incremental mode)",
        )
        parser.add_argument(
            "--include-content",
            action="store_true",
            help="Include ArticlePost.content field (can be truncated by max chars)",
        )
        parser.add_argument(
            "--seo-only",
            action="store_true",
            help="Translate only SEO-related fields (title/seo_title/seo_description/seo_keywords)",
        )
        parser.add_argument(
            "--max-content-chars",
            type=int,
            default=0,
            help="Max characters of article content to translate (0 = unlimited)",
        )
        parser.add_argument(
            "--continue-on-errors",
            action="store_true",
            help="Do not stop on provider failures; skip and continue",
        )
        parser.add_argument(
            "--global-backoff-seconds",
            type=int,
            default=1800,
            help="When failures streak hits max-fail-streak, pause this many seconds",
        )
        parser.add_argument(
            "--max-fail-streak",
            type=int,
            default=30,
            help="How many consecutive failures before applying global backoff",
        )
        parser.add_argument(
            "--sleep-ms",
            type=int,
            default=0,
            help="Sleep this many milliseconds between field calls",
        )
        parser.add_argument(
            "--clear-all",
            action="store_true",
            help="Clear existing translations before translating",
        )
        parser.add_argument(
            "--also-translate",
            action="store_true",
            help="After clear-all, proceed with translation (missing-only)",
        )
        parser.add_argument(
            "--clear-cache",
            action="store_true",
            help="Also clear TranslationCache rows for selected langs",
        )
        parser.add_argument(
            "--clear-site-texts",
            action="store_true",
            help="Also clear SiteTextTranslation rows for selected langs",
        )
        parser.add_argument(
            "--verbose-log",
            action="store_true",
            help="Print per-field success lines and attempts summary",
        )

    def handle(self, *args, **options):
        # Parse models
        models_arg = (options.get("models") or "").strip().lower()
        # Normalize quotes if the shell passed quoted strings
        models_arg = models_arg.strip("\"'")
        models = [m.strip().strip("\"'") for m in models_arg.split(",") if m.strip()]
        if not models:
            models = ["resources", "articles"]

        # Parse languages
        langs_arg = (options.get("langs") or "").strip()
        langs_arg = langs_arg.strip("\"'")
        langs = [l.strip().strip("\"'").lower() for l in langs_arg.split(",") if l.strip()]
        if not langs:
            raise CommandError("--langs is required (comma-separated, e.g., de,fr)")

        # Common options
        limit = int(options.get("limit") or 0)
        overwrite_all = bool(options.get("overwrite_all"))
        verbose = bool(options.get("verbose_log"))
        include_content = bool(options.get("include_content"))
        max_content_chars = int(options.get("max_content_chars") or 0)
        continue_on_errors = bool(options.get("continue_on_errors"))
        clear_all = bool(options.get("clear_all"))
        also_translate = bool(options.get("also_translate"))
        translate_missing = bool(options.get("translate_missing"))
        seo_only = bool(options.get("seo_only"))
        global_backoff = int(options.get("global_backoff_seconds") or 1800)
        max_fail_streak = int(options.get("max_fail_streak") or 30)
        clear_cache = bool(options.get("clear_cache"))
        clear_site_texts = bool(options.get("clear_site_texts"))
        sleep_ms = int(options.get("sleep_ms") or 0)
        self._sleep_seconds = max(0.0, sleep_ms / 1000.0)

        # Build target models set and start timer
        target_models = set(models)
        start_time = time.time()

        # internal counters
        self._last_failed = False
        self._counters = {
            "created": 0,
            "overwritten": 0,
            "skipped_exists": 0,
            "skipped_empty": 0,
            "failed_provider": 0,
        }

        # Option: Clear translations and optionally translate
        if clear_all:
            self._clear_translations(langs, target_models, clear_cache, clear_site_texts)
            self.stdout.write(self.style.WARNING("🧹 Cleared ContentTranslation records for selected models/languages."))
            if not also_translate:
                return
            # After clear, proceed to translation (effectively missing-only)
            overwrite_all = False  # already cleared
            self.stdout.write("Proceeding to translation after clear (missing-only)…")

        # Explicit missing-only mode forces incremental (no overwrite)
        if translate_missing:
            overwrite_all = False

        # Calculate totals for progress
        total_resources = UsefulResource.objects.count() if "resources" in target_models else 0
        total_articles = ArticlePost.objects.count() if "articles" in target_models else 0
        total_videos = Video.objects.count() if "videos" in target_models else 0
        total_acats = ArticleCategory.objects.count() if "article_categories" in target_models else 0
        total_vcats = VideoCategory.objects.count() if "video_categories" in target_models else 0
        total_ycats = YouTubeCategory.objects.count() if "youtube_categories" in target_models else 0
        if limit:
            total_resources = min(total_resources, limit) if total_resources else 0
            total_articles = min(total_articles, limit) if total_articles else 0
            total_videos = min(total_videos, limit) if total_videos else 0
            total_acats = min(total_acats, limit) if total_acats else 0
            total_vcats = min(total_vcats, limit) if total_vcats else 0
            total_ycats = min(total_ycats, limit) if total_ycats else 0
        
        total_objects_planned = (
            total_resources + total_articles + total_videos + total_acats + total_vcats + total_ycats
        )

        # Initial status
        self.stdout.write(self.style.SUCCESS(f"🌊 MindWaves Translation System - Content"))
        self.stdout.write(
            f"📊 Resources: {total_resources}, Articles: {total_articles}, "
            f"Videos(SEO): {total_videos}, ArticleCats: {total_acats}, VideoCats: {total_vcats}, YouTubeCats: {total_ycats}"
        )
        self.stdout.write(f"🌐 Target languages: {', '.join(langs)}")
        self.stdout.write(f"💰 Initial budget: {remaining_budget():,} chars")
        self.stdout.write(f"⚙️  Mode: {'OVERWRITE ALL' if overwrite_all else 'INCREMENTAL'}")
        if include_content:
            if max_content_chars == 0:
                self.stdout.write("📄 Including article content (no limit)")
            else:
                self.stdout.write(f"📄 Including article content (max {max_content_chars} chars)")
        self.stdout.write("─" * 60)

        total_objects = 0
        total_ct_updates = 0

        if "resources" in target_models:
            self.stdout.write(f"🔗 Processing Resources...")
            updated, obj_count = self._process_resources(langs, overwrite_all, limit, verbose, continue_on_errors, start_time, total_objects_planned, max_fail_streak, global_backoff, seo_only)
            total_ct_updates += updated
            total_objects += obj_count
            
        if "articles" in target_models:
            self.stdout.write(f"📝 Processing Articles...")
            updated, obj_count = self._process_articles(langs, overwrite_all, limit, verbose, include_content, max_content_chars, continue_on_errors, start_time, total_objects_planned, total_objects, max_fail_streak, global_backoff, seo_only)
            total_ct_updates += updated
            total_objects += obj_count

        if "videos" in target_models:
            self.stdout.write(f"🎬 Processing Videos (SEO only)...")
            updated, obj_count = self._process_videos(langs, overwrite_all, limit, verbose, continue_on_errors, start_time, total_objects_planned, total_objects, max_fail_streak, global_backoff)
            total_ct_updates += updated
            total_objects += obj_count

        if "article_categories" in target_models or "video_categories" in target_models or "youtube_categories" in target_models:
            self.stdout.write(f"🏷️  Processing Categories...")
            updated, obj_count = self._process_categories(langs, overwrite_all, limit, verbose, continue_on_errors, start_time, total_objects_planned, total_objects, max_fail_streak, global_backoff, target_models)
            total_ct_updates += updated
            total_objects += obj_count

        # Final status
        elapsed_total = time.time() - start_time
        spent_chars = get_spent_chars()
        
        self.stdout.write("")
        self.stdout.write("─" * 60)
        self.stdout.write(self.style.SUCCESS(f"🎉 Content translation completed!"))
        self.stdout.write(f"📊 Objects processed: {total_objects}")
        self.stdout.write(f"✅ ContentTranslation upserts: {total_ct_updates}")
        self.stdout.write(f"➕ Created: {self._counters['created']} | 🔁 Overwritten: {self._counters['overwritten']}")
        self.stdout.write(f"⏭️ Skipped existing: {self._counters['skipped_exists']} | ⭕ Skipped empty: {self._counters['skipped_empty']}")
        self.stdout.write(f"⚠️ Provider failures (skipped due to --continue-on-errors): {self._counters['failed_provider']}")
        self.stdout.write(f"⏱️  Total time: {elapsed_total:.1f}s")
        self.stdout.write(f"💰 Budget used today: {spent_chars:,} chars")
        self.stdout.write(f"💰 Budget remaining: {remaining_budget():,} chars")

    # ===== Helpers =====

    def _clear_translations(self, langs: List[str], target_models: set, clear_cache: bool, clear_site_texts: bool) -> None:
        """Delete ContentTranslation rows (and optionally TranslationCache and SiteTextTranslation) for selected models/languages."""
        models_map = []
        if "articles" in target_models:
            models_map.append("articlepost")
        if "resources" in target_models:
            models_map.append("usefulresource")
        if "videos" in target_models:
            models_map.append("video")
        if "article_categories" in target_models:
            models_map.append("articlecategory")
        if "video_categories" in target_models:
            models_map.append("videocategory")
        if "youtube_categories" in target_models:
            models_map.append("youtubecategory")
        if not models_map:
            return
        # Do not delete manually locked translations
        qs = ContentTranslation.objects.filter(model__in=models_map, lang__in=langs).exclude(locked=True)
        deleted = qs.count()
        qs.delete()
        logger.info("Cleared %s ContentTranslation rows for models=%s langs=%s", deleted, ",".join(models_map), ",".join(langs))
        # Best-effort: clear cache by prefix if backend supports it
        try:
            if hasattr(cache, 'delete_pattern'):
                cache.delete_pattern('ct:*')
        except Exception:
            pass
        if clear_site_texts:
            # Do not delete manually locked site text translations
            st_qs = SiteTextTranslation.objects.filter(lang__in=langs).exclude(locked=True)
            st_deleted = st_qs.count()
            st_qs.delete()
            logger.info("Cleared %s SiteTextTranslation rows for langs=%s", st_deleted, ",".join(langs))
            try:
                if hasattr(cache, 'delete_pattern'):
                    cache.delete_pattern('st:*')
            except Exception:
                pass
        if clear_cache:
            cache_qs = TranslationCache.objects.filter(lang__in=langs)
            cache_deleted = cache_qs.count()
            cache_qs.delete()
            logger.info("Cleared %s TranslationCache rows for langs=%s", cache_deleted, ",".join(langs))

    def _translate_field(self, model_name: str, obj_id: int, field: str, src_text: str, lang: str, overwrite_all: bool, continue_on_errors: bool) -> int:
        if not (src_text or "").strip():
            self._counters["skipped_empty"] += 1
            return 0
        existing_qs = ContentTranslation.objects.filter(model=model_name, object_id=obj_id, field=field, lang=lang)
        existed = existing_qs.exists()
        # Respect manual lock: never change or delete
        if existed:
            row = existing_qs.first()
            if row.locked:
                self._counters["skipped_exists"] += 1
                return 0
            # Allow replacing stub (not AI, not verified) even without --overwrite-all
            if not overwrite_all and (row.is_ai or row.verified):
                self._counters["skipped_exists"] += 1
                return 0
            if overwrite_all:
                self._counters["overwritten"] += 1
                existing_qs.exclude(locked=True).delete()

        translated = hf_translate(src_text, src="en", tgt=lang)
        if translated is None:
            # Budget exhausted or provider unavailable or token missing
            if continue_on_errors:
                reason = get_last_error() or "unknown"
                ctx = get_last_context()
                prov = ctx.get("provider") or "?"
                mdl = ctx.get("model") or "?"
                status = ctx.get("http_status") or "?"
                logger.warning(
                    "Skip %s.%s id=%s lang=%s: provider unavailable or budget exhausted (reason=%s, provider=%s, model=%s, http=%s)",
                    model_name, field, obj_id, lang, reason, prov, mdl, status
                )
                self._last_failed = True
                self._counters["failed_provider"] += 1
                return 0
            # Stop entire run by default (previous behavior)
            raise StopIteration
        # success
        self._last_failed = False
        # Avoid updating locked rows: fetch and update manually
        row = ContentTranslation.objects.filter(model=model_name, object_id=obj_id, field=field, lang=lang).first()
        if row:
            if row.locked:
                self._counters["skipped_exists"] += 1
                return 0
            row.text = translated
            row.is_ai = True
            # keep existing verified flag as-is (editor may have set it)
            row.save()
            created = False
        else:
            ContentTranslation.objects.create(
                model=model_name,
                object_id=obj_id,
                field=field,
                lang=lang,
                text=translated,
                is_ai=True,
                verified=False,
            )
            created = True
        if created:
            self._counters["created"] += 1
        # Optional delay
        if self._sleep_seconds:
            time.sleep(self._sleep_seconds)
        return 1

    def _process_videos(self, langs: List[str], overwrite_all: bool, limit: int, verbose: bool, continue_on_errors: bool, start_time: float, total_planned: int, processed_so_far: int, max_fail_streak: int, global_backoff: int) -> Tuple[int, int]:
        qs = Video.objects.all().order_by("-created_at")
        if limit:
            qs = qs[:limit]
        obj_count = 0
        updates = 0
        fail_streak = 0
        fields = ["seo_title", "seo_description", "seo_keywords"]
        for v in qs.iterator():
            obj_count += 1
            progress = ((processed_so_far + obj_count) / total_planned) * 100 if total_planned > 0 else 0
            elapsed = time.time() - start_time
            self.stdout.write(f"\r🎬 [{progress:5.1f}%] Video: {v.title[:25]:<25} | Budget: {remaining_budget():,} | Time: {elapsed:.0f}s", ending='')
            self.stdout.flush()
            for lang in langs:
                for field in fields:
                    src_text = getattr(v, field, "")
                    try:
                        updates += self._translate_field("video", v.id, field, src_text, lang, overwrite_all, continue_on_errors)
                        if verbose and src_text:
                            self.stdout.write("")
                            self.stdout.write(f"✅ video {v.id}.{field} en→{lang}: {(src_text[:50] + '…') if len(src_text) > 50 else src_text}")
                    except StopIteration:
                        self.stdout.write("")
                        self.stdout.write(self.style.WARNING(
                            f"🛑 STOP: Provider unavailable or budget exhausted at video id={v.id}, field='{field}', lang='{lang}'"
                        ))
                        return updates, obj_count
                    if continue_on_errors and getattr(self, "_last_failed", False):
                        fail_streak += 1
                        if fail_streak >= max_fail_streak:
                            self.stdout.write("")
                            self.stdout.write(self.style.WARNING(f"⏳ Provider unavailable. Pausing for {global_backoff}s and will resume…"))
                            time.sleep(global_backoff)
                            fail_streak = 0
        self.stdout.write("")
        return updates, obj_count

    def _process_categories(self, langs: List[str], overwrite_all: bool, limit: int, verbose: bool, continue_on_errors: bool, start_time: float, total_planned: int, processed_so_far: int, max_fail_streak: int, global_backoff: int, target_models: set) -> Tuple[int, int]:
        groups = []
        if "article_categories" in target_models:
            groups.append(("articlecategory", ArticleCategory.objects.all().order_by("name")))
        if "video_categories" in target_models:
            groups.append(("videocategory", VideoCategory.objects.all().order_by("name")))
        if "youtube_categories" in target_models:
            groups.append(("youtubecategory", YouTubeCategory.objects.all().order_by("name")))
        obj_count = 0
        updates = 0
        fail_streak = 0
        for model_name, qs in groups:
            if limit:
                qs = qs[:limit]
            for c in qs.iterator():
                obj_count += 1
                progress = ((processed_so_far + obj_count) / total_planned) * 100 if total_planned > 0 else 0
                elapsed = time.time() - start_time
                self.stdout.write(f"\r🏷️  [{progress:5.1f}%] Category: {c.name[:25]:<25} | Budget: {remaining_budget():,} | Time: {elapsed:.0f}s", ending='')
                self.stdout.flush()
                for lang in langs:
                    field = "name"
                    src_text = getattr(c, field, "")
                    try:
                        updates += self._translate_field(model_name, c.id, field, src_text, lang, overwrite_all, continue_on_errors)
                        if verbose and src_text:
                            self.stdout.write("")
                            self.stdout.write(f"✅ {model_name} {c.id}.{field} en→{lang}: {(src_text[:50] + '…') if len(src_text) > 50 else src_text}")
                    except StopIteration:
                        self.stdout.write("")
                        self.stdout.write(self.style.WARNING(
                            f"🛑 STOP: Provider unavailable or budget exhausted at {model_name} id={c.id}, field='{field}', lang='{lang}'"
                        ))
                        return updates, obj_count
                    if continue_on_errors and getattr(self, "_last_failed", False):
                        fail_streak += 1
                        if fail_streak >= max_fail_streak:
                            self.stdout.write("")
                            self.stdout.write(self.style.WARNING(f"⏳ Provider unavailable. Pausing for {global_backoff}s and will resume…"))
                            time.sleep(global_backoff)
                            fail_streak = 0
        self.stdout.write("")
        return updates, obj_count

    def _process_resources(self, langs: List[str], overwrite_all: bool, limit: int, verbose: bool, continue_on_errors: bool, start_time: float, total_planned: int, max_fail_streak: int, global_backoff: int, seo_only: bool) -> Tuple[int, int]:
        qs = UsefulResource.objects.all().order_by("-created_at")
        if limit:
            qs = qs[:limit]
        obj_count = 0
        updates = 0
        fail_streak = 0
        for r in qs.iterator():
            obj_count += 1
            progress = (obj_count / total_planned) * 100 if total_planned > 0 else 0
            elapsed = time.time() - start_time
            
            self.stdout.write(f"\r🔗 [{progress:5.1f}%] Resource: {r.title[:25]:<25} | Budget: {remaining_budget():,} | Time: {elapsed:.0f}s", ending='')
            self.stdout.flush()
            
            for lang in langs:
                fields = ["title", "seo_title", "seo_description", "seo_keywords"] if seo_only else RESOURCE_FIELDS
                for field in fields:
                    src_text = getattr(r, field, "")
                    try:
                        updates += self._translate_field("usefulresource", r.id, field, src_text, lang, overwrite_all, continue_on_errors)
                        if verbose and src_text:
                            self.stdout.write("")  # New line
                            self.stdout.write(f"✅ resource {r.id}.{field} en→{lang}: {(src_text[:50] + '…') if len(src_text) > 50 else src_text}")
                            # Aggregate provider attempts summary
                            ctx = get_last_context()
                            at = ctx.get("attempts") or []
                            tried = ", ".join(
                                f"{a.get('provider')}:{a.get('model')}({a.get('status')})" for a in at if a.get('status') != '200'
                            ) or "-"
                            success = f"{ctx.get('provider')}({ctx.get('model')})"
                            self.stdout.write(f"↪ tried: {tried} → success: {success}")
                    except StopIteration:
                        self.stdout.write("")  # New line
                        self.stdout.write(self.style.WARNING(
                            f"🛑 STOP: Provider unavailable or budget exhausted at resource id={r.id}, field='{field}', lang='{lang}'"
                        ))
                        return updates, obj_count
                    # global backoff handler
                    if continue_on_errors and getattr(self, "_last_failed", False):
                        fail_streak += 1
                        if fail_streak >= max_fail_streak:
                            self.stdout.write("")
                            self.stdout.write(self.style.WARNING(f"⏳ Provider unavailable. Pausing for {global_backoff}s and will resume…"))
                            time.sleep(global_backoff)
                            fail_streak = 0
        self.stdout.write("")  # New line
        return updates, obj_count

    def _process_articles(self, langs: List[str], overwrite_all: bool, limit: int, verbose: bool, include_content: bool, max_content_chars: int, continue_on_errors: bool, start_time: float, total_planned: int, processed_so_far: int, max_fail_streak: int, global_backoff: int, seo_only: bool) -> Tuple[int, int]:
        qs = ArticlePost.objects.all().order_by("-created_at")
        if limit:
            qs = qs[:limit]
        obj_count = 0
        updates = 0
        fail_streak = 0
        for a in qs.iterator():
            obj_count += 1
            progress = ((processed_so_far + obj_count) / total_planned) * 100 if total_planned > 0 else 0
            elapsed = time.time() - start_time
            
            self.stdout.write(f"\r📝 [{progress:5.1f}%] Article: {a.title[:25]:<25} | Budget: {remaining_budget():,} | Time: {elapsed:.0f}s", ending='')
            self.stdout.flush()
            
            for lang in langs:
                # Standard fields
                fields = ["title", "seo_title", "seo_description", "seo_keywords"] if seo_only else ARTICLE_FIELDS
                for field in fields:
                    src_text = getattr(a, field, "")
                    try:
                        updates += self._translate_field("articlepost", a.id, field, src_text, lang, overwrite_all, continue_on_errors)
                        if verbose and src_text:
                            self.stdout.write("")  # New line
                            self.stdout.write(f"✅ article {a.id}.{field} en→{lang}: {(src_text[:50] + '…') if len(src_text) > 50 else src_text}")
                            # Aggregate provider attempts summary
                            ctx = get_last_context()
                            at = ctx.get("attempts") or []
                            tried = ", ".join(
                                f"{a.get('provider')}:{a.get('model')}({a.get('status')})" for a in at if a.get('status') != '200'
                            ) or "-"
                            success = f"{ctx.get('provider')}({ctx.get('model')})"
                            self.stdout.write(f"↪ tried: {tried} → success: {success}")
                    except StopIteration:
                        self.stdout.write("")  # New line
                        self.stdout.write(self.style.WARNING(
                            f"🛑 STOP: Provider unavailable or budget exhausted at article id={a.id}, field='{field}', lang='{lang}'"
                        ))
                        return updates, obj_count
                    if continue_on_errors and getattr(self, "_last_failed", False):
                        fail_streak += 1
                        if fail_streak >= max_fail_streak:
                            self.stdout.write("")
                            self.stdout.write(self.style.WARNING(f"⏳ Provider unavailable. Pausing for {global_backoff}s and will resume…"))
                            time.sleep(global_backoff)
                            fail_streak = 0
                
                # Optional content field
                if include_content:
                    content = getattr(a, "content", "")
                    if content:
                        if max_content_chars and len(content) > max_content_chars:
                            content = content[:max_content_chars] + "..."
                        try:
                            updates += self._translate_field("articlepost", a.id, "content", content, lang, overwrite_all, continue_on_errors)
                            if verbose:
                                self.stdout.write("")  # New line
                                self.stdout.write(f"✅ article {a.id}.content en→{lang}: {len(content)} chars")
                                # Aggregate provider attempts summary
                                ctx = get_last_context()
                                at = ctx.get("attempts") or []
                                tried = ", ".join(
                                    f"{a.get('provider')}:{a.get('model')}({a.get('status')})" for a in at if a.get('status') != '200'
                                ) or "-"
                                success = f"{ctx.get('provider')}({ctx.get('model')})"
                                self.stdout.write(f"↪ tried: {tried} → success: {success}")
                        except StopIteration:
                            self.stdout.write("")  # New line
                            self.stdout.write(self.style.WARNING(
                                f"🛑 STOP: Provider unavailable or budget exhausted at article id={a.id}, field='content', lang='{lang}'"
                            ))
                            return updates, obj_count

                # FAQ field (JSON)
                faq_src = getattr(a, "faq", None) or []
                if isinstance(faq_src, list) and faq_src:
                    try:
                        out = []
                        for item in faq_src:
                            if not isinstance(item, dict):
                                continue
                            q_src = (item.get("q") or "").strip()
                            a_src = (item.get("a") or "").strip()
                            if not q_src and not a_src:
                                continue
                            q_tr = hf_translate(q_src, src="en", tgt=lang) if q_src else ""
                            a_tr = hf_translate(a_src, src="en", tgt=lang) if a_src else ""
                            out.append({"q": q_tr or q_src, "a": a_tr or a_src})

                        if out:
                            # Respect locks: update or create unless locked
                            existing = ContentTranslation.objects.filter(
                                model="articlepost", object_id=a.id, field="faq", lang=lang
                            ).first()
                            if existing and existing.locked:
                                self._counters["skipped_exists"] += 1
                            else:
                                ContentTranslation.objects.update_or_create(
                                    model="articlepost",
                                    object_id=a.id,
                                    field="faq",
                                    lang=lang,
                                    defaults={"text": json.dumps(out, ensure_ascii=False), "is_ai": True, "verified": False},
                                )
                                updates += 1
                                try:
                                    cache.delete(f"ct:articlepost:{a.id}:faq:{lang}:u")
                                    cache.delete(f"ct:articlepost:{a.id}:faq:{lang}:v")
                                except Exception:
                                    pass
                    except Exception:
                        if not continue_on_errors:
                            raise
        self.stdout.write("")  # New line at the end of articles loop
        return updates, obj_count