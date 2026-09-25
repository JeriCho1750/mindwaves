from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Sequence

from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandParser
from django.core.management import call_command
from django.db.models import Q
from django.conf import settings

from main.models import SiteText, SiteTextTranslation


DEFAULT_PREFIXES: tuple[str, ...] = (
    # Core pages/seo
    "base.", "nav.", "home.", "about.",
    # Content namespaces
    "quote.", "video.", "youtube.video.", "resource.", "background.",
    # Articles
    "articles.list.", "article.post.",
)


@dataclass
class GapStat:
    key: str
    missing_langs: list[str]


class Command(BaseCommand):
    help = (
        "Audit SiteText translations, auto-fix common issues, translate missing texts, "
        "and clear caches. Produces a detailed report."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--langs",
            nargs="*",
            default=None,
            help="Languages to target (default: settings.LANGUAGES, excluding 'en').",
        )
        parser.add_argument(
            "--prefixes",
            nargs="*",
            default=None,
            help="Key prefixes to include (default: a curated set: base., nav., home., about., quote., video., youtube.video., resource., background., articles.list., article.post.).",
        )
        parser.add_argument(
            "--provider-order",
            default="libre,mymemory",
            help="Comma-separated providers order to pass into translate_site_texts (default: libre,mymemory).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Do not modify anything, only show report and planned actions.",
        )
        parser.add_argument(
            "--force-titles",
            action="store_true",
            help="Force sync of resource titles from model (overwrites suspicious and non-suspicious default_en).",
        )
        parser.add_argument(
            "--skip-register",
            action="store_true",
            help="Skip register_model_texts step (quotes/videos/youtube/resources).",
        )
        parser.add_argument(
            "--skip-sync",
            action="store_true",
            help="Skip resource titles sync step.",
        )
        parser.add_argument(
            "--skip-translate",
            action="store_true",
            help="Skip translate step (only audit).",
        )
        parser.add_argument(
            "--clear-cache",
            action="store_true",
            help="Clear translation cache for affected keys after changes.",
        )
        parser.add_argument(
            "--only-missing",
            action="store_true",
            help=(
                "Keep legacy behavior: skip keys that already have ANY translation. "
                "By default, we now fill per-language gaps even if some translations exist."
            ),
        )

    def handle(self, *args, **opts):
        # Resolve langs
        langs: List[str]
        if opts.get("langs"):
            langs = [c.split("-")[0] for c in opts["langs"]]
        else:
            langs = [code for code, _ in getattr(settings, "LANGUAGES", [("en", "English")])]
            langs = [c for c in langs if c != "en"]
        if not langs:
            self.stdout.write(self.style.WARNING("No target languages (excluding 'en'). Nothing to do."))
            return

        # Resolve prefixes
        prefixes: Sequence[str] = tuple(opts.get("prefixes") or DEFAULT_PREFIXES)
        provider_order: str = opts.get("provider_order") or "libre,mymemory"
        dry_run: bool = bool(opts.get("dry_run"))
        force_titles: bool = bool(opts.get("force_titles"))
        skip_register: bool = bool(opts.get("skip_register"))
        skip_sync: bool = bool(opts.get("skip_sync"))
        skip_translate: bool = bool(opts.get("skip_translate"))
        clear_cache_flag: bool = bool(opts.get("clear_cache"))
        only_missing_flag: bool = bool(opts.get("only_missing"))

        self.stdout.write(self.style.NOTICE(f"Audit languages: {', '.join(langs)}"))
        self.stdout.write(self.style.NOTICE(f"Prefixes: {', '.join(prefixes)}"))

        # 1) Ensure keys exist for models (quotes/videos/youtube/resources)
        if not skip_register:
            if dry_run:
                self.stdout.write(self.style.WARNING("[dry-run] register_model_texts --only quotes,videos,youtube,resources"))
            else:
                call_command("register_model_texts", only="quotes,videos,youtube,resources")

        # 2) Sync resource titles from model (fixes 'Vid 999904')
        if not skip_sync:
            sync_args = {"clear_cache": True}
            if force_titles:
                sync_args["force"] = True
            if dry_run:
                self.stdout.write(self.style.WARNING(f"[dry-run] sync_resource_titles {'--force ' if force_titles else ''}--clear-cache"))
            else:
                call_command("sync_resource_titles", **sync_args)

        # 3) Audit current gaps
        all_keys = list(self._iter_keys(prefixes))
        gaps: list[GapStat] = []
        for key in all_keys:
            missing = self._missing_langs(key, langs)
            if missing:
                gaps.append(GapStat(key=key, missing_langs=missing))
        self._print_gaps_report(gaps)

        # 4) Translate missing (per prefix) using existing translate_site_texts command
        if not skip_translate and gaps and not dry_run:
            langs_str = ",".join(langs)
            for prefix in sorted({p for p in prefixes}):
                try:
                    call_command(
                        "translate_site_texts",
                        langs=langs_str,
                        provider_order=provider_order,
                        prefix=prefix,
                        # Important: fill missing langs even if some translations already exist for a key
                        skip_existing=only_missing_flag,
                        verbose_log=True,
                    )
                except Exception as e:
                    self.stdout.write(self.style.WARNING(f"translate_site_texts failed for prefix '{prefix}': {e}"))
        elif not skip_translate and dry_run:
            self.stdout.write(self.style.WARNING("[dry-run] translate_site_texts would be executed per prefix with --skip-existing"))

        # 5) Re-scan and clear cache if requested
        affected_keys = sorted({g.key for g in gaps})
        if clear_cache_flag and affected_keys:
            self._clear_cache_for_keys(affected_keys, langs + ["en"])  # also clear en fallback

        # 6) Final report
        final_gaps: list[GapStat] = []
        for key in affected_keys or all_keys:
            missing = self._missing_langs(key, langs)
            if missing:
                final_gaps.append(GapStat(key=key, missing_langs=missing))
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("=== Summary ==="))
        self.stdout.write(self.style.SUCCESS(f"Checked keys: {len(all_keys)}"))
        self.stdout.write(self.style.SUCCESS(f"Initial gaps: {len(gaps)} keys"))
        self.stdout.write(self.style.SUCCESS(f"Remaining gaps: {len(final_gaps)} keys"))
        if final_gaps:
            self.stdout.write("Examples of remaining gaps:")
            for g in final_gaps[:20]:
                self.stdout.write(f" - {g.key}: missing {', '.join(g.missing_langs)}")
            if len(final_gaps) > 20:
                self.stdout.write(f" ... and {len(final_gaps)-20} more")

    # ===== Helpers =====
    def _iter_keys(self, prefixes: Sequence[str]) -> Iterable[str]:
        q: Q | None = None
        for p in prefixes:
            clause = Q(key__startswith=p)
            q = clause if q is None else (q | clause)
        qs = SiteText.objects.all()
        if q is not None:
            qs = qs.filter(q)
        return qs.values_list("key", flat=True)

    def _missing_langs(self, key: str, langs: Sequence[str]) -> list[str]:
        try:
            st = SiteText.objects.filter(key=key).only("id").first()
            if not st:
                return list(langs)
            have = set(
                SiteTextTranslation.objects.filter(site_text=st, lang__in=langs).values_list("lang", flat=True)
            )
            return [l for l in langs if l not in have]
        except Exception:
            return list(langs)

    def _print_gaps_report(self, gaps: Sequence[GapStat]) -> None:
        self.stdout.write("")
        self.stdout.write(self.style.NOTICE("=== Audit: Missing translations ==="))
        if not gaps:
            self.stdout.write(self.style.SUCCESS("No gaps found for selected prefixes/languages."))
            return
        self.stdout.write(self.style.WARNING(f"Keys with missing translations: {len(gaps)}"))
        for g in gaps[:30]:
            self.stdout.write(f" - {g.key}: missing {', '.join(g.missing_langs)}")
        if len(gaps) > 30:
            self.stdout.write(f" ... and {len(gaps)-30} more")

    def _clear_cache_for_keys(self, keys: Sequence[str], langs: Sequence[str]) -> None:
        for key in keys:
            for l in langs:
                cache.delete(f"site_text:{l}:{key}")
        self.stdout.write(self.style.SUCCESS(f"Cleared cache for {len(keys)} keys across {len(langs)} langs."))
