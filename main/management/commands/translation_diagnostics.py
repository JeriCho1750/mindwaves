import json
import time
from typing import Dict, List

import requests
from django.core.management.base import BaseCommand
from django.conf import settings


HF_API = "https://api-inference.huggingface.co/models/{model}"
GROQ_API = "https://api.groq.com/openai/v1/chat/completions"


class Command(BaseCommand):
    help = "Probe translation providers (HF and Groq): tokens, models availability, HTTP codes, and latency. Safe: does not modify DB or budget."

    def add_arguments(self, parser):
        parser.add_argument(
            "--langs",
            type=str,
            default="de,fr,es,it,pt,nl,pl,uk",
            help="Comma-separated languages to probe."
        )
        parser.add_argument(
            "--timeout",
            type=int,
            default=20,
            help="HTTP timeout seconds per request"
        )

    def handle(self, *args, **options):
        langs = [x.strip() for x in (options["langs"] or "").split(",") if x.strip()]
        timeout = int(options["timeout"]) or 20

        self.stdout.write("🌐 Translation Providers Diagnostics")
        self.stdout.write("─" * 60)

        # Tokens presence
        hf_token = bool(getattr(settings, "HUGGINGFACE_API_TOKEN", ""))
        groq_key = bool(getattr(settings, "GROQ_API_KEY", ""))
        self.stdout.write(f"HF token: {'present' if hf_token else 'missing'}")
        self.stdout.write(f"Groq key: {'present' if groq_key else 'missing'}")
        self.stdout.write("")

        # HuggingFace probe
        self.stdout.write("▶ HuggingFace models probe")
        for lang in langs:
            models: List[str] = _get_hf_models(lang)
            if not models:
                self.stdout.write(f"  [{lang}] no models configured")
                continue
            for m in models:
                code, ms = self._probe_hf(m, timeout)
                self.stdout.write(f"  [{lang}] {m}: http={code}, {ms:.0f}ms")
        self.stdout.write("")

        # Groq probe
        self.stdout.write("▶ Groq models probe")
        if not groq_key:
            self.stdout.write("  skipped: GROQ_API_KEY missing")
        else:
            gmodels: List[str] = list(getattr(settings, "GROQ_MODELS", []) or [])
            if not gmodels:
                self.stdout.write("  no GROQ_MODELS configured")
            else:
                for m in gmodels:
                    code, ms = self._probe_groq(m, timeout)
                    self.stdout.write(f"  {m}: http={code}, {ms:.0f}ms")

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Diagnostics complete."))

    def _probe_hf(self, model: str, timeout: int) -> (int, float):
        token = getattr(settings, "HUGGINGFACE_API_TOKEN", "")
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        payload: Dict = {"inputs": "ping"}
        t0 = time.time()
        try:
            r = requests.post(HF_API.format(model=model), json=payload, headers=headers, timeout=timeout)
            return r.status_code, (time.time() - t0) * 1000
        except Exception:
            return -1, (time.time() - t0) * 1000

    def _probe_groq(self, model: str, timeout: int) -> (int, float):
        key = getattr(settings, "GROQ_API_KEY", "")
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": "You are a translator."},
                {"role": "user", "content": "ping"},
            ],
            "temperature": 0.0,
            "max_tokens": 5,
        }
        t0 = time.time()
        try:
            r = requests.post(GROQ_API, json=body, headers=headers, timeout=timeout)
            return r.status_code, (time.time() - t0) * 1000
        except Exception:
            return -1, (time.time() - t0) * 1000


def _get_hf_models(lang: str) -> List[str]:
    try:
        overrides = getattr(settings, "HUGGINGFACE_MODELS", {}) or {}
        lst = overrides.get(lang) or []
        if isinstance(lst, (list, tuple)):
            return [str(x) for x in lst if str(x).strip()]
    except Exception:
        pass
    return []
