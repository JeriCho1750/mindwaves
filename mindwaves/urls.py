from django.contrib import admin
from django.urls import path, include, re_path
from main.admin import admin_site
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.sitemaps.views import sitemap, x_robots_tag
from .sitemaps import (
    BackgroundImageSitemap, 
    QuoteImageSitemap, 
    GalleryImageSitemap, 
    VideoSitemap, 
    UsefulResourceSitemap,
    StaticViewSitemap,
    ArticleSitemap,
    InteractiveTestSitemap
)
from django.http import HttpResponse
from django.http import Http404
from django.http import HttpResponsePermanentRedirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import translation
from django.views.decorators.http import require_GET
from django.views.generic import RedirectView
from django.conf.urls.i18n import i18n_patterns, set_language

@require_GET
def robots_txt(request):
    proto = (request.META.get("HTTP_X_FORWARDED_PROTO") or request.scheme or "https").split(",")[0].strip()
    host = request.get_host()
    lines = [
        "User-Agent: *",
        "Allow: /",
        "Allow: /video/",
        "Allow: /about/",
        "Allow: /articles/",
        "Allow: /resources/",
        "Allow: /youtube-favorites/",
        "Allow: /bay/",
        f"Sitemap: {proto}://{host}/sitemap_index.xml",
        "",
        "# Disallow admin and private areas",
        "Disallow: /admin/",
        "Disallow: /gramm/",
        "Disallow: /accounts/",
        "Disallow: /api/",
        "Disallow: /health/",
        "",
        "# Crawl-delay for respectful crawling",
        "Crawl-delay: 1",
        "",
        "# Allow all major search engines",
        "User-Agent: Googlebot",
        "Allow: /",
        "",
        "User-Agent: Bingbot",
        "Allow: /",
        "",
        "User-Agent: Slurp",
        "Allow: /",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain")


@require_GET
def indexnow_key_txt(request, key: str):
    if not getattr(settings, 'INDEXNOW_ENABLED', False):
        raise Http404("Not found")
    configured_key = (getattr(settings, 'INDEXNOW_KEY', '') or '').strip()
    if not configured_key or key != configured_key:
        raise Http404("Not found")
    return HttpResponse(configured_key, content_type="text/plain")


def _is_supported_lang(lang: str) -> bool:
    return lang in dict(settings.LANGUAGES)


def lang_prefix_redirect(request, lang: str):
    if not _is_supported_lang(lang):
        raise Http404("Unsupported language")
    target = f"/{lang}/"
    qs = request.META.get("QUERY_STRING")
    if qs:
        target = f"{target}?{qs}"
    return HttpResponsePermanentRedirect(target)


def _get_sitemap_obj(site):
    return site() if callable(site) else site


@x_robots_tag
def sitemap_index_languages(request):
    proto = request.scheme
    host = request.get_host()

    items = []
    for lang_code, _lang_name in settings.LANGUAGES:
        loc_path = reverse("sitemap_dispatch", kwargs={"key": lang_code})
        absolute_url = f"{proto}://{host}{loc_path}"
        items.append({"location": absolute_url, "lastmod": None})

    return TemplateResponse(
        request,
        "sitemap_index.xml",
        {"sitemaps": items},
        content_type="application/xml",
    )


@x_robots_tag
def sitemap_index_language_sections(request, lang: str):
    if not _is_supported_lang(lang):
        raise Http404("No sitemap available for language: %r" % lang)

    proto = request.scheme
    host = request.get_host()

    items = []
    for section, site in sitemaps.items():
        site_obj = _get_sitemap_obj(site)
        lastmod = site_obj.get_latest_lastmod()

        loc_path = reverse("sitemap_lang_section", kwargs={"lang": lang, "section": section})
        absolute_url = f"{proto}://{host}{loc_path}"
        items.append({"location": absolute_url, "lastmod": lastmod})

        for page in range(2, site_obj.paginator.num_pages + 1):
            items.append({"location": f"{absolute_url}?p={page}", "lastmod": lastmod})

    return TemplateResponse(
        request,
        "sitemap_index.xml",
        {"sitemaps": items},
        content_type="application/xml",
    )


def sitemap_lang_section(request, lang: str, section: str):
    if not _is_supported_lang(lang):
        raise Http404("No sitemap available for language: %r" % lang)

    with translation.override(lang):
        return sitemap(request, sitemaps, section=section)


def sitemap_default_language(request):
    default_lang = (settings.LANGUAGE_CODE or "en").split("-")[0]
    with translation.override(default_lang):
        return sitemap(request, sitemaps)


def sitemap_dispatch(request, key: str):
    if _is_supported_lang(key):
        return sitemap_index_language_sections(request, lang=key)
    return sitemap(request, sitemaps, section=key)

# Define sitemaps BEFORE urlpatterns
sitemaps = {
    'static': StaticViewSitemap,
    'resources': UsefulResourceSitemap,
    'articles': ArticleSitemap,
    'quizzes': InteractiveTestSitemap,
}

urlpatterns = [
    # Redirect bare root to default language (/en/)
    path('', RedirectView.as_view(url='/en/', permanent=True), name='root-redirect'),
    # Redirect bare language prefixes without trailing slash (e.g. /uk -> /uk/)
    re_path(r'^(?P<lang>[a-z]{2})$', lang_prefix_redirect, name='lang-prefix-redirect'),
    path('<str:key>.txt', indexnow_key_txt, name='indexnow-key'),
    # Favicon redirect to an existing PNG under static to avoid 404s
    path('favicon.ico', RedirectView.as_view(url='/static/images/favicon-32x32.png', permanent=True)),
    # Admin (not localized)
    path(f'{settings.ADMIN_URL}/', admin_site.urls),
    # CKEditor 5 uploader and browse routes (not localized)
    path('ckeditor5/', include('django_ckeditor_5.urls')),
    path('sitemap.xml', sitemap_default_language, name='sitemap'),
    path('sitemap_index.xml', sitemap_index_languages, name='sitemap_index'),
    path('sitemap-<str:lang>-<section>.xml', sitemap_lang_section, name='sitemap_lang_section'),
    path('sitemap-<str:key>.xml', sitemap_dispatch, name='sitemap_dispatch'),
    path("robots.txt", robots_txt),
    # Language change endpoint
    path('i18n/setlang/', set_language, name='set_language'),
]

# Language-prefixed public site
urlpatterns += i18n_patterns(
    path('bay/', include('game.urls')),
    path('', include('main.urls')),  # will be served as /<lang>/...
    prefix_default_language=True,
)

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)