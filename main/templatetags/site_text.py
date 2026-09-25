from django import template
from django.core.cache import cache
from django.conf import settings
from django.utils.translation import get_language
import hashlib

from main.models import SiteText, SiteTextTranslation

register = template.Library()

CACHE_TIMEOUT = 60 * 10  # 10 minutes


def _cache_key(key: str, lang: str) -> str:
    return f"site_text:{lang}:{key}"


@register.simple_tag(takes_context=True)
def site_text(context, key: str, default: str = "") -> str:
    """
    Usage: {% site_text 'home.intro.title' default='What is MindWaves' %}
    Returns translated text for current language using DB-backed registry.
    Fallback order: Translation(lang) -> default_en (if set) -> provided default -> key
    """
    lang = (get_language() or 'en').split('-')[0]
    request = context.get('request')
    skip_cache = bool(request and request.GET.get('_stc') == '1')

    # Fetch SiteText first to build a content-aware cache key
    st = SiteText.objects.filter(key=key).only('id', 'default_en').order_by('-id').first()
    if st:
        de = st.default_en or ''
        de_hash = hashlib.md5(de.encode('utf-8')).hexdigest()[:8]
        ck_base = f"{st.id}:{de_hash}"
    else:
        ck_base = f"new:{key}"
    ck = _cache_key(ck_base, lang)

    if not skip_cache:
        cached = cache.get(ck)
        if cached is not None:
            return cached

    text_value = None
    try:
        if st:
            if lang != 'en':
                tr = SiteTextTranslation.objects.filter(site_text=st, lang=lang).only('text').first()
                if tr and tr.text:
                    text_value = tr.text
            if not text_value:
                text_value = st.default_en or default or key
        else:
            # Create key lazily with provided default_en
            st = SiteText.objects.create(key=key, default_en=default or "")
            text_value = st.default_en or default or key
    except Exception:
        text_value = default or key

    if not skip_cache:
        cache.set(ck, text_value, CACHE_TIMEOUT)
    return text_value


@register.simple_tag(takes_context=True)
def site_text_safe(context, key: str, default: str = "") -> str:
    """
    Safe variant: same as site_text, but if nothing is set returns empty string
    instead of the key (avoids leaking 'base.twitter.site' into markup).
    Fallback: Translation(lang) -> default_en -> provided default -> ""
    """
    lang = (get_language() or 'en').split('-')[0]
    request = context.get('request')
    skip_cache = bool(request and request.GET.get('_stc') == '1')

    st = SiteText.objects.filter(key=key).only('id', 'default_en').order_by('-id').first()
    if st:
        de = st.default_en or ''
        de_hash = hashlib.md5(de.encode('utf-8')).hexdigest()[:8]
        ck_base = f"safe:{st.id}:{de_hash}"
    else:
        ck_base = f"safe:new:{key}"
    ck = _cache_key(ck_base, lang)

    if not skip_cache:
        cached = cache.get(ck)
        if cached is not None:
            return cached

    text_value = ""
    try:
        if st:
            if lang != 'en':
                tr = SiteTextTranslation.objects.filter(site_text=st, lang=lang).only('text').first()
                if tr and tr.text:
                    text_value = tr.text
            if not text_value:
                text_value = st.default_en or default or ""
        else:
            # Do NOT create missing keys for safe variant; just return default or empty
            text_value = default or ""
    except Exception:
        text_value = default or ""

    if not skip_cache:
        cache.set(ck, text_value, CACHE_TIMEOUT)
    return text_value
