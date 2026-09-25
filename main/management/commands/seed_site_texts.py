import json
from typing import Dict, Any, Iterable

from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction
from django.conf import settings
from pathlib import Path

from main.models import SiteText, SiteTextTranslation


# Built-in minimal seed you can extend later
BUILTIN_SEED = {
    "home.meta.title": {
        "default_en": "MindWaves — Healing Words, Visual Therapy & Quotes",
        "translations": {}
    },
    "home.meta.h1": {
        "default_en": "MindWaves — Healing Words and Visual Therapy for Inner Calm",
        "translations": {}
    },
    "home.meta.description": {
        "default_en": "Find gentle words and visual therapy to restore inner calm. Motivational quotes, relaxing visuals, and mindful content for mental wellness.",
        "translations": {}
    },
    "home.inspiration.text": {
        "default_en": "Find the perfect words to light your path forward. Discover inspiration that speaks to your soul.",
        "translations": {}
    },
    "home.inspiration.tagline": {
        "default_en": "Transform your mindset with powerful quotes",
        "translations": {}
    },
    "home.intro.title": {"default_en": "What is MindWaves", "translations": {}},
    "home.intro.sub": {"default_en": "A calm, clutter‑free space to pause, breathe, and reset.", "translations": {}},
    "home.intro.desc": {"default_en": "We curate gentle words, soothing visuals, and simple tools to ease tension and support your day. Nothing loud — just small moments that help you feel a little better.", "translations": {}},
    "home.intro.cta.videos": {"default_en": "Watch Calming Videos", "translations": {}},
    "home.intro.cta.youtube": {"default_en": "YouTube Favorites", "translations": {}},
    "home.intro.cta.resources": {"default_en": "Explore Resources", "translations": {}},
    "home.intro.cta.articles": {"default_en": "Read Articles", "translations": {}},
    "home.cards.videos.title": {"default_en": "Video Gallery", "translations": {}},
    "home.cards.videos.text": {"default_en": "Curated visuals and gentle motion designed to relax your eyes and ease your mind — a quick reset when you feel overwhelmed.", "translations": {}},
    "home.cards.youtube.title": {"default_en": "YouTube Favorites", "translations": {}},
    "home.cards.youtube.text": {"default_en": "A handpicked list of talks, ambient music, and study-friendly sounds to accompany work, rest, or mindful breaks.", "translations": {}},
    "home.cards.resources.title": {"default_en": "Useful Resources", "translations": {}},
    "home.cards.resources.text": {"default_en": "Practical links and simple tools — from focus helpers to gentle reminders — all in one calm, clutter‑free place.", "translations": {}},
    "home.cards.articles.title": {"default_en": "Articles", "translations": {}},
    "home.cards.articles.text": {"default_en": "Psychology notes, thoughts and stories. Short reads crafted to support calm and clarity.", "translations": {}},
    "home.quote.default": {"default_en": "Welcome to MindWaves", "translations": {}},
    "home.quote.author": {"default_en": "Your Journey Begins Here", "translations": {}},
    "home.quote.button": {"default_en": "waves", "translations": {}},
    "home.scroll.indicator": {"default_en": "Scroll", "translations": {}},
    # Placeholders for other pages — you can extend/translate later
    "video.gallery.title": {"default_en": "Video Gallery", "translations": {}},
    "youtube.favorites.title": {"default_en": "YouTube Favorites", "translations": {}},
    "resources.title": {"default_en": "Useful Resources", "translations": {}},
    "articles.list.title": {"default_en": "Articles", "translations": {}},
    "articles.detail.read_more": {"default_en": "Read more", "translations": {}},
    "about.title": {"default_en": "About", "translations": {}},
    "tired.title": {"default_en": "When You're Tired", "translations": {}},
}


class Command(BaseCommand):
    help = "Seed SiteText keys and translations from a JSON file or built-in defaults."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--file", dest="file", default=None,
                            help="Path to JSON file with keys and translations.")
        parser.add_argument("--lang", nargs="*", dest="langs", default=None,
                            help="Restrict import to these languages (e.g. --lang de fr uk). If omitted, import all present.")
        parser.add_argument("--dry-run", action="store_true", help="Do not write to DB, only print changes.")

    def handle(self, *args, **options):
        file_path = options.get("file")
        langs: Iterable[str] | None = options.get("langs")
        dry_run: bool = options.get("dry_run")

        data: Dict[str, Dict[str, Any]]

        # Resolve default file if not provided: BASE_DIR/site_texts_full.json
        if not file_path:
            candidate = Path(settings.BASE_DIR) / "site_texts_full.json"
            if candidate.exists():
                file_path = str(candidate)

        if file_path:
            with open(file_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            # Accept either {"keys": {...}} or a flat dict
            data = payload.get("keys", payload)
            self.stdout.write(self.style.NOTICE(f"Loaded {len(data)} keys from {file_path}"))
        else:
            data = BUILTIN_SEED
            self.stdout.write(self.style.NOTICE(f"Using built-in seed with {len(data)} keys"))

        created_keys = 0
        updated_keys = 0
        created_tr = 0
        updated_tr = 0

        @transaction.atomic
        def _apply():
            nonlocal created_keys, updated_keys, created_tr, updated_tr
            for key, meta in data.items():
                default_en = (meta or {}).get("default_en", "")
                translations = (meta or {}).get("translations", {}) or {}

                st, was_created = SiteText.objects.get_or_create(key=key, defaults={"default_en": default_en})
                if was_created:
                    created_keys += 1
                else:
                    if default_en and st.default_en != default_en:
                        st.default_en = default_en
                        st.save(update_fields=["default_en", "updated_at"])
                        updated_keys += 1

                for lang_code, text in translations.items():
                    if langs and lang_code not in langs:
                        continue
                    if not text:
                        continue
                    tr, tr_created = SiteTextTranslation.objects.get_or_create(
                        site_text=st, lang=lang_code, defaults={"text": text}
                    )
                    if tr_created:
                        created_tr += 1
                    else:
                        if tr.text != text:
                            tr.text = text
                            tr.save(update_fields=["text", "updated_at"])
                            updated_tr += 1

        if dry_run:
            self.stdout.write(self.style.WARNING("Dry run: no changes will be written."))
            # Wrap in atomic and then rollback by raising
            try:
                _apply()
                raise transaction.TransactionManagementError("Dry run rollback")
            except transaction.TransactionManagementError:
                pass
        else:
            _apply()

        self.stdout.write(self.style.SUCCESS(
            f"Keys: +{created_keys} created, ~{updated_keys} updated; "
            f"Translations: +{created_tr} created, ~{updated_tr} updated"
        ))

        self.stdout.write(self.style.NOTICE("Done. Check admin: Site Text Keys."))
