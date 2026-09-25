from django import template
from django.core.cache import cache
from django.utils.translation import get_language
from django.utils.text import slugify
import json
from main.models import ContentTranslation

register = template.Library()

CACHE_TIMEOUT = 60 * 10  # 10 minutes


def _ck(model: str, obj_id: int, field: str, lang: str, allow_unverified: bool) -> str:
    return f"ct:{model}:{obj_id}:{field}:{lang}:{'u' if allow_unverified else 'v'}"


@register.simple_tag(takes_context=True)
def trans_field(context, obj, field: str, allow_unverified: bool = False):
    """
    Fetch translated text for a model instance field using ContentTranslation.
    Fallback order:
      - Verified translation for current lang
      - If allow_unverified=True: any translation for current lang
      - Original value from the object (English)
    Bypass cache when ?_stc=1 is present.

    Usage:
      {% trans_field article 'title' as t_title %}
      {{ t_title|default:article.title }}
      or inline:
      {{ trans_field article 'title' }}
    """
    if not obj:
        return ''

    lang = (get_language() or 'en').split('-')[0]
    model = obj._meta.model_name
    obj_id = getattr(obj, 'pk', None) or getattr(obj, 'id', None)
    if obj_id is None:
        return getattr(obj, field, '')

    request = context.get('request')
    skip_cache = bool(request and request.GET.get('_stc') == '1')

    ck = _ck(model, obj_id, field, lang, allow_unverified)
    if not skip_cache:
        cached = cache.get(ck)
        if cached is not None:
            return cached

    value = None
    # Prefer verified, but if отсутствует — мягкий фоллбек к любой записи перевода
    qs = ContentTranslation.objects.filter(model=model, object_id=obj_id, field=field, lang=lang)
    tr = qs.filter(verified=True).only('text').first()
    if tr and tr.text:
        value = tr.text
    if not value:
        # Если нет верифицированного — вернуть любой перевод (даже если allow_unverified=False)
        # Это обеспечивает отображение перевода по умолчанию, пока модерация не выполнена.
        tr = qs.only('text').first()
        if tr and tr.text:
            value = tr.text

    if not value:
        value = getattr(obj, field, '')

    if not skip_cache:
        cache.set(ck, value, CACHE_TIMEOUT)
    return value


@register.simple_tag(takes_context=True)
def trans_faq(context, article):
    """Return translated FAQ as a list of {q,a} if available, else fallback to article.faq."""
    if not article:
        return []

    lang = (get_language() or 'en').split('-')[0]
    if lang == 'en':
        return getattr(article, 'faq', []) or []

    obj_id = getattr(article, 'pk', None) or getattr(article, 'id', None)
    if obj_id is None:
        return getattr(article, 'faq', []) or []

    request = context.get('request')
    skip_cache = bool(request and request.GET.get('_stc') == '1')
    ck = _ck('articlepost', obj_id, 'faq', lang, True)
    if not skip_cache:
        cached = cache.get(ck)
        if cached is not None:
            return cached

    tr = ContentTranslation.objects.filter(
        model='articlepost', object_id=obj_id, field='faq', lang=lang
    ).only('text', 'verified').first()

    if tr and tr.text:
        try:
            val = json.loads(tr.text)
            if isinstance(val, list):
                if not skip_cache:
                    cache.set(ck, val, CACHE_TIMEOUT)
                return val
        except Exception:
            pass

    val = getattr(article, 'faq', []) or []
    if not skip_cache:
        cache.set(ck, val, CACHE_TIMEOUT)
    return val
