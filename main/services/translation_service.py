import hashlib
import time
from datetime import datetime, timedelta
from typing import Optional, List, Dict

import requests
from django.conf import settings
from django.core.cache import cache
import deepl

from main.models import TranslationCache, Glossary

# ===== Budget and throttling =====
_BUDGET_KEY_PREFIX = "tr:budget:"
_LAST_HF_CALL_TS_KEY = "tr:hf:last_call_ts"
_LAST_ERROR: str = ""
_LAST_MODEL: str = ""
_LAST_HTTP_STATUS: int = 0
_LAST_PROVIDER: str = ""
_ATTEMPTS: List[Dict] = []  # [{provider, model, status}]

_DEEPL_456_COOLDOWN_KEY = "tr:deepl:cooldown_456"
_GROQ_GLOBAL_LAST_CALL_TS_KEY = "tr:groq:last_call_ts"

# ===== Health & rotation helpers =====
def _health_key(provider: str, model: str, account: str) -> str:
    return f"tr:health:{provider}:{model}:{hashlib.sha1(account.encode()).hexdigest()[:10]}"


def _set_health(provider: str, model: str, account: str, status: str, ttl: int) -> None:
    try:
        cache.set(_health_key(provider, model, account), status, timeout=max(10, ttl))
    except Exception:
        pass


def _is_deepl_in_cooldown() -> bool:
    try:
        return bool(cache.get(_DEEPL_456_COOLDOWN_KEY))
    except Exception:
        return False


def _deepl_key_backoff_key(auth_key: str) -> str:
    return f"tr:deepl:key_backoff:{hashlib.sha1((auth_key or '').encode()).hexdigest()[:10]}"


def _in_deepl_key_backoff(auth_key: str) -> bool:
    try:
        return bool(cache.get(_deepl_key_backoff_key(auth_key)))
    except Exception:
        return False


def _set_deepl_key_backoff(auth_key: str) -> None:
    try:
        ttl = int(getattr(settings, "DEEPL_456_COOLDOWN_SECONDS", 21600) or 21600)
        cache.set(_deepl_key_backoff_key(auth_key), 1, timeout=max(60, ttl))
    except Exception:
        pass


def _get_deepl_auth_keys() -> List[str]:
    """Return ordered list of DeepL auth keys.

    Supports:
    - settings.DEEPL_API_KEYS: comma/newline separated string
    - settings.DEEPL_API_KEY: single key fallback
    """
    keys: List[str] = []
    try:
        raw = getattr(settings, "DEEPL_API_KEYS", "") or ""
        if isinstance(raw, (list, tuple)):
            keys.extend([str(x).strip() for x in raw if str(x).strip()])
        else:
            # Allow both comma and newline separation
            parts = []
            for line in str(raw).replace("\r", "\n").split("\n"):
                parts.extend([p.strip() for p in line.split(",")])
            keys.extend([p for p in parts if p])
    except Exception:
        pass

    try:
        single = getattr(settings, "DEEPL_API_KEY", "") or ""
        if single and str(single).strip():
            keys.append(str(single).strip())
    except Exception:
        pass

    # de-duplicate preserving order
    seen = set()
    out: List[str] = []
    for k in keys:
        if k in seen:
            continue
        seen.add(k)
        out.append(k)
    return out


def _deepl_error_should_rotate(err: str, http_status: int) -> bool:
    e = (err or "").lower()
    if http_status in (401, 403, 429, 456):
        return True
    if "quota" in e and "exceeded" in e:
        return True
    if "authorization" in e or "auth" in e or "invalid" in e and "key" in e:
        return True
    if "456" in e:
        return True
    return False


def _set_deepl_cooldown_456() -> None:
    try:
        ttl = int(getattr(settings, "DEEPL_456_COOLDOWN_SECONDS", 21600) or 21600)
        cache.set(_DEEPL_456_COOLDOWN_KEY, 1, timeout=max(60, ttl))
    except Exception:
        pass


def _sleep_groq_global_if_needed() -> None:
    try:
        delay = float(getattr(settings, "GROQ_GLOBAL_RATE_DELAY_SECONDS", 0) or 0)
        if delay <= 0:
            return
        last_ts = float(cache.get(_GROQ_GLOBAL_LAST_CALL_TS_KEY) or 0.0)
        now = time.time()
        delta = now - last_ts
        if delta < delay:
            time.sleep(delay - delta)
        cache.set(_GROQ_GLOBAL_LAST_CALL_TS_KEY, time.time(), timeout=max(int(delay), 60))
    except Exception:
        pass


def _translate_with_deepl(text: str, src: str, tgt: str) -> Optional[str]:
    """Translate via DeepL API. Returns translated text or None."""
    global _LAST_MODEL, _LAST_HTTP_STATUS, _LAST_ERROR, _LAST_PROVIDER
    try:
        if _is_deepl_in_cooldown():
            _LAST_PROVIDER = "deepl"
            _LAST_MODEL = "deepl-api"
            _LAST_HTTP_STATUS = 456
            _LAST_ERROR = "deepl_http_456_cooldown"
            _record_attempt("deepl", "api", "456_cooldown")
            return None
        if src != "en":
            _LAST_ERROR = "unsupported_src"
            return None
        if remaining_budget() < len(text or ""):
            if stop_on_exhausted():
                _LAST_ERROR = "budget_exhausted"
                return None
        auth_keys = _get_deepl_auth_keys()
        if not auth_keys:
            _LAST_ERROR = "no_token"
            return None
        code_map = {
            "de": "DE",
            "fr": "FR",
            "es": "ES",
            "it": "IT",
            # Prefer explicit European Portuguese by default
            "pt": "PT-PT",
            "nl": "NL",
            "pl": "PL",
            "uk": "UK",
        }
        target_lang = code_map.get(tgt)
        if not target_lang:
            _LAST_ERROR = "unsupported_tgt"
            return None
        timeout = int(getattr(settings, "DEEPL_REQUEST_TIMEOUT", 30) or 30)
        # Try to locate active glossary for EN->tgt
        glossary_id = None
        try:
            gl = Glossary.objects.filter(source_lang='en', target_lang=tgt, is_active=True).only('deepl_glossary_id').first()
            if gl and gl.deepl_glossary_id:
                glossary_id = gl.deepl_glossary_id
        except Exception:
            pass
        last_err = ""
        last_status = 0

        for auth_key in auth_keys:
            if not auth_key:
                continue
            if _in_deepl_key_backoff(auth_key):
                continue

            # Use api-free endpoint when a free key (suffix :fx) is detected
            try:
                if isinstance(auth_key, str) and auth_key.endswith(":fx"):
                    translator = deepl.Translator(auth_key, server_url="https://api-free.deepl.com")
                else:
                    translator = deepl.Translator(auth_key)
            except Exception:
                translator = deepl.Translator(auth_key)

            try:
                if glossary_id:
                    res = translator.translate_text(
                        text,
                        source_lang="EN",
                        target_lang=target_lang,
                        formality=None,
                        glossary=glossary_id,
                    )
                else:
                    res = translator.translate_text(text, source_lang="EN", target_lang=target_lang, formality=None)

                out = res.text.strip() if res and getattr(res, "text", None) else None
                _LAST_PROVIDER = "deepl"
                _LAST_MODEL = "deepl-api"
                _LAST_HTTP_STATUS = 200 if out else 0
                if out:
                    if get_monthly_budget() > 0:
                        add_spent_chars(len(text))
                    _LAST_ERROR = ""
                    _record_attempt("deepl", "api", "200")
                    return out
            except deepl.DeepLException as e:
                msg = str(e) if e is not None else ""
                http_status = int(getattr(e, "http_status", 0) or 0)
                last_err = f"deepl_exception: {msg}"
                last_status = http_status

                _LAST_PROVIDER = "deepl"
                _LAST_MODEL = "deepl-api"
                _LAST_HTTP_STATUS = http_status
                _LAST_ERROR = last_err

                if http_status == 456 or "456" in msg:
                    _set_deepl_cooldown_456()
                    _set_deepl_key_backoff(auth_key)
                    _record_attempt("deepl", "api", "456")
                    continue
                if _deepl_error_should_rotate(last_err, http_status):
                    _set_deepl_key_backoff(auth_key)
                    _record_attempt("deepl", "api", f"rotate:{http_status or 'err'}")
                    continue

                # Non-rotatable error: stop immediately
                _record_attempt("deepl", "api", last_err or "failed")
                return None
            except Exception as e:
                last_err = f"exception: {str(e)}"
                last_status = 0
                _LAST_PROVIDER = "deepl"
                _LAST_MODEL = "deepl-api"
                _LAST_HTTP_STATUS = 0
                _LAST_ERROR = last_err
                # For safety rotate on generic exceptions too (e.g. temporary network issues)
                _set_deepl_key_backoff(auth_key)
                _record_attempt("deepl", "api", "rotate:exception")
                continue

        # All keys failed/are backed off
        _LAST_PROVIDER = "deepl"
        _LAST_MODEL = "deepl-api"
        _LAST_HTTP_STATUS = last_status or 456
        _LAST_ERROR = "deepl_all_keys_exhausted" if auth_keys else (last_err or "deepl_failed")
        _record_attempt("deepl", "api", _LAST_ERROR)
        return None
    except deepl.DeepLException as e:
        msg = str(e) if e is not None else ""
        http_status = getattr(e, "http_status", None)
        if http_status == 456 or "456" in msg:
            _LAST_PROVIDER = "deepl"
            _LAST_MODEL = "deepl-api"
            _LAST_HTTP_STATUS = 456
            _LAST_ERROR = "deepl_http_456"
            _set_deepl_cooldown_456()
            _record_attempt("deepl", "api", "456")
            return None
        _LAST_ERROR = f"deepl_exception: {msg}"
    except Exception as e:
        _LAST_ERROR = f"exception: {str(e)}"
    _record_attempt("deepl", "api", _LAST_ERROR or "failed")
    return None


def _get_health(provider: str, model: str, account: str) -> Optional[str]:
    try:
        return cache.get(_health_key(provider, model, account))
    except Exception:
        return None


def _account_backoff_key(provider: str, account: str) -> str:
    return f"tr:acct_backoff:{provider}:{hashlib.sha1(account.encode()).hexdigest()[:10]}"


def _acct_429_streak_key(provider: str, account: str) -> str:
    return f"tr:acct_429_streak:{provider}:{hashlib.sha1(account.encode()).hexdigest()[:10]}"


def _calc_429_backoff_seconds(provider: str, account: str) -> int:
    """Exponential backoff for repeated 429s per account."""
    try:
        # NOTE: ACCOUNT_BACKOFF_SECONDS is a generic backoff used elsewhere (often 900s).
        # For Groq 429 we want a much smaller base and exponential growth.
        base = int(getattr(settings, "GROQ_429_BACKOFF_BASE_SECONDS", 60) or 60)
        max_s = int(getattr(settings, "GROQ_429_BACKOFF_MAX_SECONDS", 900) or 900)
        # streak starts at 0
        streak = int(cache.get(_acct_429_streak_key(provider, account)) or 0)
        # Increase streak first
        streak = min(10, streak + 1)
        cache.set(_acct_429_streak_key(provider, account), streak, timeout=max_s)
        # 1x, 2x, 4x, 8x...
        backoff = base * (2 ** (streak - 1))
        return int(min(max_s, max(base, backoff)))
    except Exception:
        return int(getattr(settings, "GROQ_429_BACKOFF_BASE_SECONDS", 60) or 60)


def _reset_429_streak(provider: str, account: str) -> None:
    try:
        cache.delete(_acct_429_streak_key(provider, account))
    except Exception:
        pass


def _set_account_backoff(provider: str, account: str, seconds: int) -> None:
    try:
        cache.set(_account_backoff_key(provider, account), 1, timeout=max(10, seconds))
    except Exception:
        pass


def _in_account_backoff(provider: str, account: str) -> bool:
    try:
        return bool(cache.get(_account_backoff_key(provider, account)))
    except Exception:
        return False


def _acct_last_call_key(provider: str, account: str) -> str:
    return f"tr:acct_last:{provider}:{hashlib.sha1(account.encode()).hexdigest()[:10]}"


def _sleep_account_if_needed(provider: str, account: str) -> None:
    try:
        delay = int(getattr(settings, "ACCOUNT_RATE_DELAY_SECONDS", 0) or 0)
        if delay <= 0:
            return
        key = _acct_last_call_key(provider, account)
        last_ts = float(cache.get(key) or 0.0)
        now = time.time()
        delta = now - last_ts
        if delta < delay:
            time.sleep(delay - delta)
        cache.set(key, time.time(), timeout=max(delay, 60))
    except Exception:
        pass


def _groq_accounts() -> List[str]:
    # Prefer multiple keys from env; fallback to single GROQ_API_KEY
    keys = []
    try:
        multi = getattr(settings, "GROQ_API_KEYS", None)
        if isinstance(multi, str) and multi.strip():
            keys = [k.strip() for k in multi.split(",") if k.strip()]
    except Exception:
        pass
    if not keys:
        single = getattr(settings, "GROQ_API_KEY", "")
        if single:
            keys = [single]
    return keys


def _select_groq_accounts_for_model(model: str) -> List[str]:
    # Order: healthy first, then unknown, then unhealthy (to retry after TTL)
    accounts = _groq_accounts()
    ttl = int(getattr(settings, "MODEL_HEALTH_TTL_SECONDS", 900) or 900)
    healthy, unknown, unhealthy = [], [], []
    for acc in accounts:
        if _in_account_backoff("groq", acc):
            continue
        st = _get_health("groq", model, acc)
        if st is None:
            unknown.append(acc)
        elif st == "200":
            healthy.append(acc)
        else:
            unhealthy.append(acc)
    # Simple concatenation of preference
    ordered = healthy + unknown + unhealthy
    # If all accounts are in backoff, try to pick at least one from the full list
    # to avoid the 'groq_all_accounts_backoff' dead-end, since our inner loop 
    # now has retry logic with jitter.
    if not ordered:
        return accounts[:1]
    return ordered


def _month_key() -> str:
    return datetime.utcnow().strftime("%Y%m")


def _budget_key() -> str:
    return _BUDGET_KEY_PREFIX + _month_key()


def _parse_phase_start() -> Optional[datetime]:
    try:
        s = getattr(settings, "DEEPL_PHASE1_START_UTC", "")
        if not s:
            return None
        # Expect YYYY-MM-DD
        return datetime.strptime(s, "%Y-%m-%d")
    except Exception:
        return None


def get_monthly_budget() -> int:
    """Return current monthly budget based on phase. 0 means unlimited."""
    try:
        # Prefer explicit monthly budget if set
        explicit = int(getattr(settings, "DEEPL_MONTHLY_CHAR_BUDGET", 0) or 0)
        if explicit > 0:
            return explicit
        start = _parse_phase_start()
        if start:
            phase1_days = int(getattr(settings, "DEEPL_PHASE1_DAYS", 30) or 30)
            phase1_budget = int(getattr(settings, "DEEPL_PHASE1_DAILY_BUDGET", 0) or 0) * 30 if hasattr(settings, 'DEEPL_PHASE1_DAILY_BUDGET') else 0
            # Support monthly direct settings if provided
            phase1_month = int(getattr(settings, "DEEPL_PHASE1_MONTHLY_BUDGET", 0) or 0)
            phase2_month = int(getattr(settings, "DEEPL_PHASE2_MONTHLY_BUDGET", 0) or 0)
            now = datetime.utcnow()
            if now < start + timedelta(days=phase1_days):
                return phase1_month or (phase1_budget or int(getattr(settings, "DEEPL_DAILY_CHAR_BUDGET", 0) or 0) * 30)
            return phase2_month or int(getattr(settings, "DEEPL_PHASE2_DAILY_BUDGET", 0) or 0) * 30
        # Fallback to single monthly derived from daily
        daily = int(getattr(settings, "DEEPL_DAILY_CHAR_BUDGET", 0) or 0)
        if daily:
            return daily * 30
        return 0
    except Exception:
        return 0


def get_spent_chars() -> int:
    try:
        return int(cache.get(_budget_key()) or 0)
    except Exception:
        return 0


def add_spent_chars(n: int) -> None:
    if n <= 0:
        return
    key = _budget_key()
    try:
        cache.set(key, int(cache.get(key) or 0) + n, timeout=60 * 60 * 26)
    except Exception:
        pass


def remaining_budget() -> int:
    b = get_monthly_budget()
    if b <= 0:
        return 10**12
    return max(0, b - get_spent_chars())


def stop_on_exhausted() -> bool:
    # Default: do NOT stop on exhausted (budget disabled by default)
    val = getattr(settings, "HUGGINGFACE_STOP_ON_EXHAUSTED", False)
    if isinstance(val, str):
        return val.lower() in ("1", "true", "yes", "on")
    return bool(val)


def hf_request_delay_seconds() -> float:
    try:
        return float(getattr(settings, "HUGGINGFACE_REQUEST_DELAY_SECONDS", 60))
    except Exception:
        return 60.0


def _sleep_if_needed():
    delay = hf_request_delay_seconds()
    try:
        last_ts = float(cache.get(_LAST_HF_CALL_TS_KEY) or 0.0)
        now = time.time()
        delta = now - last_ts
        if delay > 0 and delta < delay:
            time.sleep(delay - delta)
        cache.set(_LAST_HF_CALL_TS_KEY, time.time(), timeout=60 * 60)
    except Exception:
        pass


# ===== HF models for translation =====
# Default primary models (can be overridden via settings.HUGGINGFACE_MODELS)
_HF_MODELS_DEFAULT = {
    "de": ["Helsinki-NLP/opus-mt-en-de"],
    "fr": ["Helsinki-NLP/opus-mt-en-fr"],
    "es": ["Helsinki-NLP/opus-mt-en-es"],
    "it": ["Helsinki-NLP/opus-mt-en-it"],
    "pt": ["Helsinki-NLP/opus-mt-en-pt"],
    "nl": ["Helsinki-NLP/opus-mt-en-nl"],
    "pl": ["Helsinki-NLP/opus-mt-en-pl"],
    "uk": ["Helsinki-NLP/opus-mt-en-uk"],
}


def _get_model_candidates(tgt: str) -> List[str]:
    """Return ordered list of model ids for target language.
    Allows overrides via settings.HUGGINGFACE_MODELS = { 'de': ['id1','id2'] }
    """
    try:
        overrides = getattr(settings, "HUGGINGFACE_MODELS", None)
        if isinstance(overrides, dict) and tgt in overrides:
            lst = overrides.get(tgt) or []
            if isinstance(lst, (list, tuple)):
                return [str(x) for x in lst if str(x).strip()]
    except Exception:
        pass
    return _HF_MODELS_DEFAULT.get(tgt, [])


# ===== Language code maps for advanced models =====
_NLLB_CODES: Dict[str, str] = {
    # source
    "en": "eng_Latn",
    # targets
    "de": "deu_Latn",
    "fr": "fra_Latn",
    "es": "spa_Latn",
    "it": "ita_Latn",
    "pt": "por_Latn",
    "nl": "nld_Latn",
    "pl": "pol_Latn",
    "uk": "ukr_Cyrl",
}

_M2M100_CODES: Dict[str, str] = {
    # direct ISO codes
    "en": "en",
    "de": "de",
    "fr": "fr",
    "es": "es",
    "it": "it",
    "pt": "pt",
    "nl": "nl",
    "pl": "pl",
    "uk": "uk",
}


def _db_cache_key(text: str, src: str, tgt: str) -> str:
    return f"{src}:{tgt}:{hashlib.md5((text or '').encode('utf-8')).hexdigest()}"


def _redis_cache_key(text: str, src: str, tgt: str) -> str:
    h = hashlib.sha1((src + "|" + tgt + "|" + (text or "")).encode("utf-8")).hexdigest()[:16]
    return f"tr:{src}:{tgt}:{h}"


def translate_text(text: str, src: str, tgt: str) -> Optional[str]:
    """
    Translate text from src to tgt. Checks cache, then DeepL.
    """
    global _LAST_ERROR, _LAST_MODEL, _LAST_HTTP_STATUS, _LAST_PROVIDER, _ATTEMPTS
    
    # Reset diagnostic state for each new top-level call
    _LAST_ERROR = ""
    _LAST_MODEL = ""
    _LAST_HTTP_STATUS = 0
    _LAST_PROVIDER = ""
    _ATTEMPTS = []

    if not text or src == tgt:
        return text

    # Cache (Redis)
    rkey = _redis_cache_key(text, src, tgt)
    cached = cache.get(rkey)
    if cached is not None:
        return cached

    # DB cache
    dkey = _db_cache_key(text, src, tgt)
    db_hit = TranslationCache.objects.filter(key=dkey, lang=tgt).only("value").first()
    if db_hit:
        cache.set(rkey, db_hit.value, 60 * 60 * 12)
        return db_hit.value

    # DeepL only (no fallback)
    if getattr(settings, "DEEPL_ENABLED", True) and getattr(settings, "DEEPL_API_KEY", ""):
        out = _translate_with_deepl(text, src, tgt)
        if out:
            cache.set(rkey, out, 60 * 60 * 12)
            try:
                TranslationCache.objects.update_or_create(key=dkey, lang=tgt, defaults={"value": out})
            except Exception:
                pass
            _LAST_ERROR = ""
            return out
        # Preserve DeepL error context (e.g., deepl_http_456/deepl_http_456_cooldown)
        return None

    _LAST_ERROR = "deepl_disabled_or_no_key"
    return None


def get_last_error() -> str:
    """Return the last error code/reason from translate_text().
    Examples: 'no_token', 'budget_exhausted', 'http_503', 'exception', 'no_models', 'unsupported_src'.
    """
    return _LAST_ERROR


def get_last_context() -> Dict:
    """Return last provider context for diagnostics."""
    return {"provider": _LAST_PROVIDER, "model": _LAST_MODEL, "http_status": _LAST_HTTP_STATUS, "error": _LAST_ERROR, "attempts": list(_ATTEMPTS)}

def _record_attempt(provider: str, model: str, status: str) -> None:
    try:
        _ATTEMPTS.append({"provider": provider, "model": model, "status": status})
    except Exception:
        pass


def _split_text_chunks(text: str, max_chars: int) -> List[str]:
    t = text or ""
    if max_chars <= 0 or len(t) <= max_chars:
        return [t]
    chunks: List[str] = []
    start = 0
    while start < len(t):
        end = min(len(t), start + max_chars)
        cut = t.rfind("</p>", start, end)
        if cut != -1 and cut + 4 > start:
            end = cut + 4
        piece = t[start:end].strip()
        if piece:
            chunks.append(piece)
        start = end
    return chunks


def _translate_with_groq_chunked(text: str, src: str, tgt: str) -> Optional[str]:
    """Chunk large inputs to avoid Groq 400/context limits."""
    global _LAST_ERROR
    max_chars = int(getattr(settings, "GROQ_MAX_CHUNK_CHARS", 2500) or 2500)
    parts = _split_text_chunks(text, max_chars=max_chars)
    if len(parts) <= 1:
        return _translate_with_groq(text, src, tgt)
    out_parts: List[str] = []
    for p in parts:
        tr = _translate_with_groq(p, src, tgt)
        if not tr:
            # Preserve original provider error if present; otherwise mark chunking failure.
            if not _LAST_ERROR:
                _LAST_ERROR = "groq_chunk_failed"
            return None
        out_parts.append(tr)
    return "\n".join(out_parts).strip()


def _translate_with_groq(text: str, src: str, tgt: str) -> Optional[str]:
    """Translate via Groq chat completions as a fallback. Returns translated text or None."""
    global _LAST_MODEL, _LAST_HTTP_STATUS, _LAST_ERROR, _LAST_PROVIDER
    try:
        # Collect available models and accounts
        models: List[str] = list(getattr(settings, "GROQ_MODELS", []) or [])
        if not models:
            models = ["llama-3.3-70b-versatile"]
        
        accounts = _groq_accounts()
        if not accounts:
            _LAST_ERROR = "groq_no_key"
            return None
        
        tgt_label = {
            "de": "German",
            "fr": "French",
            "es": "Spanish",
            "it": "Italian",
            "pt": "Portuguese",
            "nl": "Dutch",
            "pl": "Polish",
            "uk": "Ukrainian",
            "en": "English",
        }.get((tgt or "").strip().lower(), tgt)
        system_msg = (
            f"You are an expert translator. Translate from English to {tgt_label}. "
            f"Output MUST be in {tgt_label} language ONLY. "
            "Preserve HTML tags. Return ONLY the translated text without any preamble."
        )
        payload_base = {
            "messages": [
                {"role": "system", "content": system_msg},
                {"role": "user", "content": text},
            ],
            "temperature": 0.2,
        }
        timeout = int(getattr(settings, "GROQ_REQUEST_TIMEOUT", 60) or 60)
        
        for model in models:
            # For debugging, let's ignore health/backoff temporarily or at least ensure we try
            ordered_accounts = _select_groq_accounts_for_model(model)
            if not ordered_accounts:
                _LAST_PROVIDER = "groq"
                _LAST_MODEL = model
                _LAST_HTTP_STATUS = 429
                _LAST_ERROR = "groq_all_accounts_backoff"
                _record_attempt("groq", model, "all_accounts_backoff")
                continue

            for account in ordered_accounts:
                _sleep_account_if_needed("groq", account)
                
                headers = {
                    "Authorization": f"Bearer {account.strip()}",
                    "Content-Type": "application/json",
                }
                body = dict(payload_base)
                body["model"] = model
                
                # Maximum 3 retries per account for 429
                for retry_attempt in range(3):
                    try:
                        _sleep_groq_global_if_needed()
                        resp = requests.post(
                            "https://api.groq.com/openai/v1/chat/completions",
                            json=body,
                            headers=headers,
                            timeout=timeout,
                        )
                        _LAST_PROVIDER = "groq"
                        _LAST_MODEL = model
                        _LAST_HTTP_STATUS = resp.status_code
                        
                        if resp.status_code == 200:
                            data = resp.json()
                            choices = data.get("choices") or []
                            if choices:
                                msg = choices[0].get("message", {})
                                out = (msg.get("content") or "").strip()
                                if out:
                                    if (tgt or "").strip().lower() == "uk":
                                        cyr = sum(1 for ch in out if "\u0400" <= ch <= "\u04FF")
                                        lat = sum(1 for ch in out if "a" <= ch.lower() <= "z")
                                        if cyr <= max(10, lat):
                                            _LAST_ERROR = "groq_wrong_language"
                                            _record_attempt("groq", model, "wrong_language")
                                            break # Try next account
                                    _reset_429_streak("groq", account)
                                    _set_health("groq", model, account, "200", int(getattr(settings, "MODEL_HEALTH_TTL_SECONDS", 900) or 900))
                                    _record_attempt("groq", model, "200")
                                    return out
                        elif resp.status_code == 429:
                            _LAST_ERROR = f"groq_http_429"
                            _record_attempt("groq", model, f"429_retry_{retry_attempt}")
                            
                            if retry_attempt < 2:
                                # Short sleep with jitter before retry
                                import random
                                sleep_time = 1.0 + (retry_attempt * 2.0) + random.random()
                                time.sleep(sleep_time)
                                continue
                            
                            _set_health("groq", model, account, "429", int(getattr(settings, "MODEL_HEALTH_TTL_SECONDS", 60) or 60))
                            backoff_s = _calc_429_backoff_seconds("groq", account)
                            _set_account_backoff("groq", account, backoff_s)
                            # 429 is often per-account; try next account for the same model.
                            break 
                        else:
                            # Include response body to make 400 actionable
                            body_preview = ""
                            try:
                                body_preview = (resp.text or "").strip().replace("\n", " ")[:300]
                            except Exception:
                                body_preview = ""
                            _LAST_ERROR = f"groq_http_{resp.status_code}" + (f": {body_preview}" if body_preview else "")
                            _set_health("groq", model, account, str(resp.status_code), int(getattr(settings, "MODEL_HEALTH_TTL_SECONDS", 900) or 900))
                            _record_attempt("groq", model, str(resp.status_code))
                            break # Try next account
                    except Exception as e:
                        _LAST_ERROR = f"groq_request_error: {str(e)}"
                        _record_attempt("groq", model, "exception")
                        break # Try next account
    except Exception as e:
        _LAST_ERROR = f"groq_exception: {str(e)}"
    
    return None
