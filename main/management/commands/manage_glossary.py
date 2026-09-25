import logging
from typing import List

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.conf import settings

import deepl

from main.models import Glossary, GlossaryEntry

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Manage DeepL glossaries: list, push (create/update remote), delete-remote, set-active"

    def add_arguments(self, parser):
        subparsers = parser.add_subparsers(dest="action", required=True)

        subparsers.add_parser("list", help="List local glossaries and their remote IDs")

        p_push = subparsers.add_parser("push", help="Create/update remote glossary from local entries")
        p_push.add_argument("name", type=str, help="Local glossary name")

        p_del = subparsers.add_parser("delete-remote", help="Delete remote glossary by local name")
        p_del.add_argument("name", type=str)

        p_active = subparsers.add_parser("set-active", help="Enable/disable a local glossary")
        p_active.add_argument("name", type=str)
        p_active.add_argument("active", type=str, choices=["on", "off"]) 

    def handle(self, *args, **opts):
        action = opts["action"]
        if action == "list":
            self._list()
        elif action == "push":
            self._push(opts["name"]) 
        elif action == "delete-remote":
            self._delete_remote(opts["name"]) 
        elif action == "set-active":
            self._set_active(opts["name"], opts["active"]) 

    def _translator(self) -> deepl.Translator:
        key = getattr(settings, "DEEPL_API_KEY", "")
        if not key:
            raise CommandError("DEEPL_API_KEY is not set")
        return deepl.Translator(key)

    def _list(self):
        rows = Glossary.objects.all().order_by("target_lang", "name")
        if not rows:
            self.stdout.write("No local glossaries.")
            return
        for g in rows:
            cnt = g.entries.count()
            self.stdout.write(f"- {g.name} en->{g.target_lang} active={g.is_active} id={g.deepl_glossary_id or '-'} entries={cnt}")

    def _push(self, name: str):
        g = Glossary.objects.filter(name=name).first()
        if not g:
            raise CommandError(f"Glossary '{name}' not found")
        if g.source_lang.lower() != "en":
            raise CommandError("Only EN source is supported in this project")
        entries_qs = GlossaryEntry.objects.filter(glossary=g)
        if entries_qs.count() == 0:
            raise CommandError("Glossary has no entries")
        if entries_qs.count() > 100:
            raise CommandError("Glossary exceeds 100 entries limit")
        # Build entries
        pairs: List[tuple[str, str]] = [(e.source_term, e.target_term) for e in entries_qs]
        translator = self._translator()
        # Recreate remote glossary (DeepL doesn't support in-place update)
        if g.deepl_glossary_id:
            try:
                translator.delete_glossary(g.deepl_glossary_id)
            except Exception:
                pass
        dl_entries = deepl.GlossaryEntries(pairs)
        remote = translator.create_glossary(name=g.name, source_lang="EN", target_lang=g.target_lang.upper(), entries=dl_entries)
        with transaction.atomic():
            g.deepl_glossary_id = remote.glossary_id
            g.save(update_fields=["deepl_glossary_id", "updated_at"])
        self.stdout.write(self.style.SUCCESS(f"Pushed glossary '{g.name}' → id={g.deepl_glossary_id}"))

    def _delete_remote(self, name: str):
        g = Glossary.objects.filter(name=name).first()
        if not g:
            raise CommandError(f"Glossary '{name}' not found")
        if not g.deepl_glossary_id:
            self.stdout.write("No remote id; nothing to delete")
            return
        translator = self._translator()
        translator.delete_glossary(g.deepl_glossary_id)
        g.deepl_glossary_id = ""
        g.save(update_fields=["deepl_glossary_id", "updated_at"])
        self.stdout.write(self.style.SUCCESS(f"Deleted remote glossary for '{g.name}'"))

    def _set_active(self, name: str, active: str):
        g = Glossary.objects.filter(name=name).first()
        if not g:
            raise CommandError(f"Glossary '{name}' not found")
        g.is_active = (active == "on")
        g.save(update_fields=["is_active", "updated_at"])
        self.stdout.write(self.style.SUCCESS(f"Glossary '{g.name}' active={g.is_active}"))




