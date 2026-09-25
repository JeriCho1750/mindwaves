from django.core.management.base import BaseCommand, CommandParser
from django.core.cache import cache
from django.db import transaction
from typing import Iterable, List

from main.models import UsefulResource, SiteText


class Command(BaseCommand):
    help = (
        "Sync SiteText default_en for resource.{id}.text with UsefulResource.description. "
        "Use when descriptions were seeded wrong or need refresh."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--only-ids",
            nargs="*",
            type=int,
            default=None,
            help="Restrict to specific resource IDs (space-separated)",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Overwrite default_en even if it is already non-empty.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Do not write to DB, only print planned changes.",
        )
        parser.add_argument(
            "--clear-cache",
            action="store_true",
            help="Clear site_text cache entries for affected keys after sync.",
        )

    def handle(self, *args, **opts):
        only_ids: List[int] | None = opts.get("only_ids")
        force: bool = bool(opts.get("force"))
        dry_run: bool = bool(opts.get("dry_run"))
        clear_cache: bool = bool(opts.get("clear_cache"))

        qs = UsefulResource.objects.all()
        if only_ids:
            qs = qs.filter(id__in=only_ids)

        updates = []

        for r in qs:
            key = f"resource.{r.pk}.text"
            model_val = (r.description or "").strip()
            st = SiteText.objects.filter(key=key).first()
            if not st:
                updates.append(("create", key, "", model_val))
            else:
                # Update if forced or default_en differs from model description
                if force or ((st.default_en or "").strip() != model_val):
                    updates.append(("update", key, st.default_en, model_val))

        if not updates:
            self.stdout.write(self.style.SUCCESS("No changes needed. Resource .text keys are up-to-date."))
            return

        self.stdout.write(self.style.NOTICE(f"Planned changes: {len(updates)} keys"))
        for action, key, old, new in updates[:20]:
            self.stdout.write(f" - {action}: {key} -> '{(old or '')[:60]}' => '{(new or '')[:60]}'")
        if len(updates) > 20:
            self.stdout.write(f" ... and {len(updates) - 20} more")

        if dry_run:
            self.stdout.write(self.style.WARNING("Dry run: no changes written."))
            return

        affected_keys: list[str] = []

        @transaction.atomic
        def _apply():
            nonlocal affected_keys
            for action, key, old, new in updates:
                st = SiteText.objects.filter(key=key).first()
                if not st:
                    st = SiteText.objects.create(key=key, default_en=new or "")
                else:
                    st.default_en = new or ""
                    st.save(update_fields=["default_en", "updated_at"])
                affected_keys.append(key)

        _apply()

        if clear_cache and affected_keys:
            from django.conf import settings
            langs: Iterable[tuple[str, str]] = getattr(settings, "LANGUAGES", [("en", "English")])
            for key in affected_keys:
                for code, _ in langs:
                    cache.delete(f"site_text:{code}:{key}")

        self.stdout.write(self.style.SUCCESS(f"Applied {len(updates)} changes. {'Cache cleared.' if clear_cache else ''}"))
