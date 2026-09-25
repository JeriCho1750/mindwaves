from urllib.parse import urlsplit, urlunsplit

from django import template
from django.conf import settings

register = template.Library()


def _switch_lang_in_path(path: str, lang: str) -> str:
    # path like '/en/articles/foo/' or '/articles/foo/'
    parts = [p for p in path.split('/') if p]
    if parts and len(parts[0]) == 2:
        parts[0] = lang
    else:
        parts.insert(0, lang)
    return '/' + '/'.join(parts) + '/'


@register.simple_tag(takes_context=True)
def hreflang_alternates(context):
    """
    Return a list of dicts: [{ 'lang': 'en', 'href': 'https://...'}, ...]
    Based on URL prefix strategy and current request.
    """
    request = context['request']
    languages = [code for code, _ in settings.LANGUAGES]

    scheme, netloc, path, query, fragment = urlsplit(request.build_absolute_uri())
    # Force https for public canonical/hreflang to avoid http in meta when behind proxy
    base = f"https://{netloc}"

    items = []
    for lang in languages:
        alt_path = _switch_lang_in_path(path, lang)
        href = base + alt_path
        items.append({'lang': lang, 'href': href})
    return items


@register.simple_tag(takes_context=True)
def canonical_url(context):
    """
    Return the current absolute URL without query string or fragment.
    Useful for <link rel="canonical"> and og:url.
    """
    request = context['request']
    scheme, netloc, path, _query, _fragment = urlsplit(request.build_absolute_uri())
    # Always emit https canonical for public pages
    return urlunsplit(('https', netloc, path, '', ''))
