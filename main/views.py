from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from .models import BackgroundImage, QuoteImage, GalleryImage, Video, AboutPage, FeaturedYouTubeVideo, Category, TiredPage, UsefulResource, VideoCategory, YouTubeCategory, ArticlePost, ArticleCategory, ArticleRating, SiteText, SiteTextTranslation, ContentTranslation, StateGlossaryEntry
import random
from django.views.decorators.cache import never_cache, cache_page
import json
from django.core.cache import cache
from django.db import connection
from django.db.models import Count, Q, F
from django.db.utils import OperationalError
from django.db import transaction, IntegrityError
from django.views.generic import ListView
from django.utils.decorators import method_decorator
from .forms import TiredFeedbackForm
from django.core.mail import EmailMessage
from .emails import send_unified_email
from django.contrib import messages
from django.core.exceptions import FieldError
from django.conf import settings
from django.utils import timezone
from django.template.response import TemplateResponse
from django.contrib.admin.views.decorators import staff_member_required
from django.core.management import call_command
import io
from django.utils.translation import get_language
from django.core.paginator import Paginator
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont
import logging
import secrets
from urllib.parse import urlparse
import threading
import re
import requests
logger = logging.getLogger(__name__)


def _ua_short(request, max_len=200):
    return (request.META.get('HTTP_USER_AGENT') or '')[:max_len]


def _log_form_event(request, event, *, endpoint, reason=None, slug=None, email=None, err=None):
    ip = _get_client_ip(request)
    email_norm = _normalize_email(email or '') if email else ''
    logger.info(
        "form_event event=%s endpoint=%s reason=%s ip=%s slug=%s email=%s ua=%s err=%s",
        event,
        endpoint,
        reason or '',
        ip,
        slug or '',
        email_norm,
        _ua_short(request),
        err or '',
    )


def _get_client_ip(request):
    cf_ip = (request.META.get('HTTP_CF_CONNECTING_IP') or '').strip()
    if cf_ip:
        return cf_ip

    true_client_ip = (request.META.get('HTTP_TRUE_CLIENT_IP') or '').strip()
    if true_client_ip:
        return true_client_ip

    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded:
        return forwarded.split(',')[0].strip()

    return request.META.get('REMOTE_ADDR', 'unknown')


def is_rate_limited(request, prefix, limit, window_seconds):
    if limit <= 0 or window_seconds <= 0:
        return False
    ip = _get_client_ip(request)
    key = f"ratelimit:{prefix}:{ip}"
    try:
        added = cache.add(key, 1, window_seconds)
        if added:
            return False
        current = cache.incr(key)
        return current > limit
    except Exception as exc:
        logger.warning("Rate limit check failed: %s", exc)
        return False


def _normalize_email(value: str) -> str:
    try:
        return (value or '').strip().lower()
    except Exception:
        return ''


def _count_links(text: str) -> int:
    try:
        t = (text or '').lower()
        return len(re.findall(r"https?://|www\.", t))
    except Exception:
        return 0


def _verify_turnstile(request):
    """Verify Cloudflare Turnstile token. Returns (ok: bool, error_code: str)."""
    try:
        if not getattr(settings, 'TURNSTILE_ENABLED', False):
            return True, ''
        secret = (getattr(settings, 'TURNSTILE_SECRET_KEY', '') or '').strip()
        if not secret:
            return False, 'missing_secret'

        token = (request.POST.get('cf-turnstile-response') or '').strip()
        if not token:
            return False, 'missing_token'

        ip = _get_client_ip(request)
        resp = requests.post(
            'https://challenges.cloudflare.com/turnstile/v0/siteverify',
            data={'secret': secret, 'response': token, 'remoteip': ip},
            timeout=5,
        )
        data = resp.json() if resp is not None else {}
        ok = bool(data.get('success'))
        if ok:
            return True, ''
        codes = data.get('error-codes') or []
        code = codes[0] if isinstance(codes, list) and codes else 'failed'
        return False, str(code)
    except Exception as e:
        logger.warning('Turnstile verify failed: %s', e)
        return False, 'verify_error'


def _is_same_origin_request(request):
    """Best-effort origin validation for CSRF-exempt endpoints.
    Accept if Origin/Referer host matches current host.
    """
    try:
        sec_fetch_site = (request.headers.get('Sec-Fetch-Site') or '').strip().lower()
        if sec_fetch_site in {'same-origin', 'same-site'}:
            return True

        host = (request.get_host() or '').split(':')[0]
        origin = (request.headers.get('Origin') or '').strip()
        referer = (request.headers.get('Referer') or '').strip()

        if origin:
            parsed = urlparse(origin)
            return parsed.hostname == host

        if referer:
            parsed = urlparse(referer)
            return parsed.hostname == host

        return False
    except Exception:
        return False


@cache_page(300, key_prefix='home')
def home(request):
    """Main home page"""
    background_images = (
        BackgroundImage.objects
        .filter(is_active=True)
        .only('id', 'image', 'blur_intensity')
        .order_by('-created_at')
    )
    random_quote = QuoteImage.get_random_quote_image()

    # Prepare safe background images (skip entries with missing files)
    safe_backgrounds = []
    for bg in background_images[:8]:
        try:
            # Accessing .url may raise if file missing; guard it
            _ = bg.image.url
            safe_backgrounds.append(bg)
        except Exception:
            continue

    # Prepare safe quote image URL
    quote_image_url = None
    if random_quote and getattr(random_quote, 'image', None):
        try:
            quote_image_url = random_quote.image.url
        except Exception:
            quote_image_url = None

    context = {
        'background_images': safe_backgrounds,
        'random_quote': random_quote,
        'quote_image_url': quote_image_url,
    }
    return render(request, 'main/home.html', context)


def get_random_quote(request):
    quote = QuoteImage.get_random_quote_image()
    if quote:
        # Resolve translated text via SiteText registry (same logic as template tag)
        lang = (get_language() or 'en').split('-')[0]
        key_text = f"quote.{quote.pk}.text"
        text_value = None
        try:
            st = SiteText.objects.filter(key=key_text).only('id', 'default_en').first()
            if st:
                if lang != 'en':
                    tr = SiteTextTranslation.objects.filter(site_text=st, lang=lang).only('text').first()
                    if tr and tr.text:
                        text_value = tr.text
                if not text_value:
                    text_value = st.default_en or quote.quote_text or key_text
            else:
                st = SiteText.objects.create(key=key_text, default_en=quote.quote_text or '')
                text_value = st.default_en or quote.quote_text or key_text
        except Exception:
            text_value = quote.quote_text or key_text

        response_data = {
            'text': text_value,
            'author': quote.quote_author,
            'font_family': quote.font_family,
            'font_size': quote.font_size,
            'text_color': quote.text_color,
        }

        # Add image URL if available
        if quote.image:
            response_data['image_url'] = quote.image.url

        resp = JsonResponse(response_data)
        resp["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        resp["Pragma"] = "no-cache"
        return resp
    return JsonResponse({'error': 'No quotes available'})


def get_youtube_embed_url(request, pk):
    """API endpoint to get YouTube embed URL for a video"""
    try:
        video = get_object_or_404(FeaturedYouTubeVideo, pk=pk, is_active=True)
        embed_url = video.get_embed_url_with_params(autoplay=1, rel=0, modestbranding=1)
        
        if embed_url:
            return JsonResponse({
                'success': True,
                'embed_url': embed_url,
                'title': video.title,
                'video_id': video.extract_youtube_id(video.youtube_url)
            })
        else:
            return JsonResponse({
                'success': False,
                'error': 'Could not generate embed URL'
            })
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        })


@cache_page(600, key_prefix='video_gallery')
def video_gallery(request):
    category_slug = request.GET.get('category')
    page_number = request.GET.get('page')
    try:
        page_size = int(request.GET.get('page_size') or 48)
    except (TypeError, ValueError):
        page_size = 48
    page_size = max(12, min(96, page_size))
    videos = (
        Video.objects
        .filter(is_active=True)
        .prefetch_related('categories')
    )
    # Ensure no duplicate categories appear in the filter menu
    # distinct('slug') requires PostgreSQL; falls back gracefully if not supported
    try:
        try:
            categories = VideoCategory.objects.filter(is_active=True).order_by('slug').distinct('slug')
        except FieldError:
            categories = VideoCategory.objects.order_by('slug').distinct('slug')
    except Exception:
        try:
            categories = VideoCategory.objects.filter(is_active=True).order_by('slug').distinct()
        except FieldError:
            categories = VideoCategory.objects.order_by('slug').distinct()
    if category_slug:
        videos = videos.filter(categories__slug=category_slug)

    paginator = Paginator(videos, page_size)
    page_obj = paginator.get_page(page_number)
    return render(request, 'main/video_gallery.html', {
        'videos': page_obj.object_list,
        'page_obj': page_obj,
        'paginator': paginator,
        'categories': categories,
        'active_category': category_slug,
        'page_size': page_size,
    })


@cache_page(1800, key_prefix='about')
def about(request):
    about_page = AboutPage.objects.first()
    return render(request, 'main/about.html', {'about_page': about_page})


@cache_page(1800, key_prefix='support')
def support(request):
    about_page = AboutPage.objects.first()
    return render(request, 'main/support.html', {'about_page': about_page})


def _get_field_translation(entry, field_name, lang, fallback=None):
    """Helper to get translated text for a glossary entry field."""
    qs = ContentTranslation.objects.filter(
        model='stateglossaryentry',
        object_id=entry.pk,
        field=field_name,
        lang=lang
    )
    # Prefer verified translations
    tr = qs.filter(verified=True).first()
    if tr and tr.text:
        return tr.text
    # Fallback to any translation
    tr = qs.first()
    if tr and tr.text:
        return tr.text
    return fallback


def glossary_list(request):
    """View for listing all glossary entries."""
    from django.utils.translation import get_language
    lang = get_language()
    entries = StateGlossaryEntry.objects.filter(is_published=True)

    # Pre-fetch translations if not in English
    if lang != 'en':
        translated_entries = []
        for entry in entries:
            t_term = _get_field_translation(entry, 'term', lang, entry.term)
            t_def = _get_field_translation(entry, 'definition', lang, entry.definition)
            translated_entries.append({
                'term': t_term,
                'slug': entry.slug,
                'definition': t_def,
                'original': entry
            })
        entries = translated_entries

    return render(request, 'main/glossary_list.html', {
        'entries': entries,
    })


def glossary_detail(request, slug):
    """View for a single glossary entry."""
    from django.utils.translation import get_language
    entry = get_object_or_404(StateGlossaryEntry, slug=slug, is_published=True)
    lang = get_language()

    term = entry.term
    definition = entry.definition
    content = entry.detailed_content
    seo_t = entry.seo_title or entry.get_default_seo_title()
    seo_d = entry.seo_description

    if lang != 'en':
        term = _get_field_translation(entry, 'term', lang, term)
        definition = _get_field_translation(entry, 'definition', lang, definition)
        content = _get_field_translation(entry, 'detailed_content', lang, content)
        seo_t = _get_field_translation(entry, 'seo_title', lang, seo_t)
        seo_d = _get_field_translation(entry, 'seo_description', lang, seo_d)

    return render(request, 'main/glossary_detail.html', {
        'entry': entry,
        'term': term,
        'definition': definition,
        'content': content,
        'seo_title': seo_t,
        'seo_description': seo_d,
    })


def health_check(request):
    """
    Health check endpoint for monitoring the application status.
    Checks database connection and cache.
    """
    if request.method not in ('GET', 'HEAD'):
        return HttpResponse('Method Not Allowed', status=405)
    try:
        # Check database connection
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        
        # Check Redis cache
        cache.set('health_check', 'ok', 1)
        cache_result = cache.get('health_check')
        
        if cache_result != 'ok':
            return HttpResponse('Cache Error', status=500)
            
        return HttpResponse('OK', status=200)
    except OperationalError:
        return HttpResponse('Database Error', status=500)
    except Exception as e:
        return HttpResponse(f'Error: {str(e)}', status=500)


@cache_page(900, key_prefix='background_detail')
def background_detail(request, pk):
    background = get_object_or_404(BackgroundImage, pk=pk, is_active=True)
    return render(request, 'main/background_detail.html', {'background': background})


@cache_page(900, key_prefix='quote_detail')
def quote_detail(request, pk):
    quote = get_object_or_404(QuoteImage, pk=pk, is_active=True)
    # Get related quotes for better SEO
    related_quotes = QuoteImage.objects.filter(is_active=True).exclude(pk=pk)[:3]
    return render(request, 'main/quote_detail.html', {
        'quote': quote,
        'related_quotes': related_quotes
    })


@cache_page(900, key_prefix='gallery_detail')
def gallery_detail(request, pk):
    gallery_image = get_object_or_404(GalleryImage, pk=pk, is_active=True)
    # Get related gallery images
    related_images = GalleryImage.objects.filter(is_active=True).exclude(pk=pk)[:3]
    return render(request, 'main/gallery_detail.html', {
        'gallery_image': gallery_image,
        'related_images': related_images
    })


@cache_page(900, key_prefix='video_detail')
def video_detail(request, pk):
    video = get_object_or_404(Video, pk=pk, is_active=True)
    # Get related videos
    related_videos = Video.objects.filter(is_active=True).exclude(pk=pk)[:6]
    ctx = {
        'video': video,
        'related_videos': related_videos,
    }
    if request.user.is_authenticated and request.user.is_staff:
        try:
            ctx['all_video_categories'] = VideoCategory.objects.filter(is_active=True).order_by('name')
        except Exception:
            ctx['all_video_categories'] = []
    return render(request, 'main/video_detail.html', ctx)


@cache_page(900, key_prefix='youtube_video_detail')
def youtube_video_detail(request, pk):
    video = get_object_or_404(FeaturedYouTubeVideo, pk=pk, is_active=True)
    # Get related YouTube videos
    related_videos = FeaturedYouTubeVideo.objects.filter(is_active=True).exclude(pk=pk)[:3]
    return render(request, 'main/youtube_video_detail.html', {
        'video': video,
        'related_videos': related_videos
    })


# ===== INLINE EDIT API (staff only) =====

@never_cache
@staff_member_required
def inline_edit(request):
    """Staff-only endpoint to update content inline from the site.
    Accepts text updates and file uploads.

    POST params (text):
      - model: one of [articlepost, usefulresource, video, sitetext]
      - object_id: integer (not required when sitetext with key)
      - field: model field name or 'default_en' for SiteText
      - value: new text value
      - lang: optional language code. If provided and != 'en', writes to ContentTranslation (or SiteTextTranslation)

    POST (file):
      - file: uploaded file for image fields (cover_image/image/thumbnail)
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'POST required'}, status=405)

    model_key = (request.POST.get('model') or '').strip().lower()
    field = (request.POST.get('field') or '').strip()
    lang = (request.POST.get('lang') or '').strip() or 'en'
    value = request.POST.get('value')  # may be None for file
    st_key = (request.POST.get('key') or '').strip()  # for SiteText by key

    MODEL_MAP = {
        'articlepost': ArticlePost,
        'usefulresource': UsefulResource,
        'video': Video,
        'sitetext': SiteText,
    }

    TEXT_FIELDS = {
        'articlepost': {'title', 'excerpt', 'content', 'seo_title', 'seo_description', 'seo_keywords'},
        'usefulresource': {'title', 'description', 'url', 'tags', 'seo_title', 'seo_description', 'seo_keywords'},
        'video': {'title', 'description', 'seo_title', 'seo_description', 'seo_keywords'},
        'sitetext': {'default_en'},
    }
    FILE_FIELDS = {
        'articlepost': {'cover_image'},
        'usefulresource': {'image'},
        'video': {'thumbnail'},
    }

    if model_key not in MODEL_MAP:
        return JsonResponse({'success': False, 'error': 'Unknown model'}, status=400)

    is_file_update = bool(request.FILES)

    # Handle SiteText separately (by key or object_id)
    if model_key == 'sitetext':
        if is_file_update:
            return JsonResponse({'success': False, 'error': 'Files not supported for SiteText'}, status=400)
        if field not in TEXT_FIELDS['sitetext'] and lang == 'en':
            return JsonResponse({'success': False, 'error': 'Field not allowed for SiteText'}, status=400)
        if not (st_key or request.POST.get('object_id')):
            return JsonResponse({'success': False, 'error': 'key or object_id required for SiteText'}, status=400)
        try:
            if st_key:
                st_obj, _ = SiteText.objects.get_or_create(key=st_key)
            else:
                st_obj = SiteText.objects.get(pk=int(request.POST.get('object_id')))
        except Exception:
            return JsonResponse({'success': False, 'error': 'SiteText not found'}, status=404)

        # lang-specific translation
        if lang and lang != 'en':
            if not value:
                return JsonResponse({'success': False, 'error': 'Value required'}, status=400)
            tr, _ = SiteTextTranslation.objects.update_or_create(
                site_text=st_obj, lang=lang, defaults={'text': value}
            )
            return JsonResponse({'success': True, 'data': {'key': st_obj.key, 'lang': lang, 'text': tr.text}})
        # default_en update
        if field not in TEXT_FIELDS['sitetext']:
            return JsonResponse({'success': False, 'error': 'Invalid field for SiteText'}, status=400)
        setattr(st_obj, 'default_en', value or '')
        st_obj.save(update_fields=['default_en'])
        return JsonResponse({'success': True, 'data': {'key': st_obj.key, 'default_en': st_obj.default_en}})

    # Non-SiteText models
    ModelCls = MODEL_MAP[model_key]
    try:
        obj_id = int(request.POST.get('object_id') or '0')
        instance = ModelCls.objects.get(pk=obj_id)
    except Exception:
        return JsonResponse({'success': False, 'error': 'Object not found'}, status=404)

    if is_file_update:
        if field not in FILE_FIELDS.get(model_key, set()):
            return JsonResponse({'success': False, 'error': 'File field not allowed'}, status=400)
        up = request.FILES.get('file')
        if not up:
            return JsonResponse({'success': False, 'error': 'No file provided'}, status=400)
        try:
            setattr(instance, field, up)
            instance.save()
            # Return new URL if available
            file_field = getattr(instance, field)
            url = getattr(file_field, 'url', '') if file_field else ''
            return JsonResponse({'success': True, 'data': {'url': url}})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=400)

    # Text update
    if lang and lang != 'en':
        # Write to ContentTranslation bucket
        if field not in TEXT_FIELDS.get(model_key, set()):
            return JsonResponse({'success': False, 'error': 'Field not allowed'}, status=400)
        if value is None:
            return JsonResponse({'success': False, 'error': 'Value required'}, status=400)
        ct, _ = ContentTranslation.objects.update_or_create(
            model=model_key, object_id=instance.pk, field=field, lang=lang,
            defaults={'text': value, 'is_ai': False, 'verified': True}
        )
        return JsonResponse({'success': True, 'data': {'text': ct.text, 'lang': lang}})

    # English/base field update
    if field == 'categories' and model_key == 'video':
        # Update Video.categories by comma-separated slugs
        from .models import VideoCategory
        slugs = [s.strip() for s in (value or '').split(',') if s.strip()]
        if not slugs:
            # Clear all if empty value passed
            instance.categories.clear()
            return JsonResponse({'success': True, 'data': {'categories': []}})
        cats = list(VideoCategory.objects.filter(slug__in=slugs))
        # Only set found categories; ignore unknown to avoid accidental spam creation
        instance.categories.set(cats)
        return JsonResponse({'success': True, 'data': {'categories': [c.slug for c in cats]}})

    if field not in (TEXT_FIELDS.get(model_key, set()) | FILE_FIELDS.get(model_key, set()) | {'categories'}):
        return JsonResponse({'success': False, 'error': 'Field not allowed'}, status=400)
    try:
        setattr(instance, field, value or '')
        instance.save(update_fields=[field, 'updated_at'] if hasattr(instance, 'updated_at') else [field])
        return JsonResponse({'success': True, 'data': {field: getattr(instance, field)}})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=400)

@method_decorator(cache_page(600, key_prefix='youtube_favorites_v3'), name='dispatch')
class YouTubeFavoritesView(ListView):
    model = FeaturedYouTubeVideo
    template_name = 'main/youtube_favorites.html'
    context_object_name = 'videos'

    def get_queryset(self):
        qs = FeaturedYouTubeVideo.objects.filter(is_active=True).order_by('order', '-created_at')
        category_slug = self.request.GET.get('category')
        if category_slug:
            qs = qs.filter(categories__slug=category_slug)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Deduplicate YouTube categories for the filter menu
        try:
            context['categories'] = YouTubeCategory.objects.order_by('slug').distinct('slug')
        except Exception:
            context['categories'] = YouTubeCategory.objects.order_by('slug').distinct()
        context['active_category'] = self.request.GET.get('category')
        return context

def tired_view(request):
    tired_page = TiredPage.objects.first()
    sent = False
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    turnstile_enabled = bool(getattr(settings, 'TURNSTILE_ENABLED', False))
    turnstile_site_key = (getattr(settings, 'TURNSTILE_SITE_KEY', '') or '').strip()

    def _form_errors_payload(f):
        data = f.errors.get_json_data()
        non_field = [e.get('message', '') for e in data.pop('__all__', [])]
        errors = {k: [e.get('message', '') for e in v] for k, v in data.items()}
        return errors, non_field

    if request.method == "POST":
        ok_ts, ts_err = _verify_turnstile(request)
        if not ok_ts:
            _log_form_event(request, 'blocked', endpoint='tired', reason='turnstile_failed', err=ts_err)
            if is_ajax:
                return JsonResponse(
                    {'success': False, 'non_field_errors': ['Anti-bot check failed. Please try again.']},
                    status=400,
                )
            form = TiredFeedbackForm(request.POST)
            form.add_error(None, 'Anti-bot check failed. Please try again.')
            return render(request, "main/tired.html", {
                "form": form,
                "sent": False,
                "tired_page": tired_page,
                "turnstile_enabled": turnstile_enabled,
                "turnstile_site_key": turnstile_site_key,
            })

        limited_minute = is_rate_limited(request, 'tired-feedback-minute', 2, 60)
        limited_hour = is_rate_limited(request, 'tired-feedback-hour', 6, 3600)
        if limited_minute or limited_hour:
            _log_form_event(request, 'blocked', endpoint='tired', reason='rate_limited')
            if is_ajax:
                return JsonResponse(
                    {'success': False, 'non_field_errors': ['Too many messages. Please try again later.']},
                    status=429,
                )
            form = TiredFeedbackForm(request.POST)
            form.add_error(None, 'Too many messages. Please try again later.')
            return render(request, "main/tired.html", {
                "form": form,
                "sent": False,
                "tired_page": tired_page,
                "turnstile_enabled": turnstile_enabled,
                "turnstile_site_key": turnstile_site_key,
            })

        if (request.POST.get('contact_url') or '').strip():
            _log_form_event(request, 'dropped', endpoint='tired', reason='honeypot')
            if is_ajax:
                return JsonResponse({'success': True})
            sent = True
            form = TiredFeedbackForm()
            return render(request, "main/tired.html", {
                "form": form,
                "sent": sent,
                "tired_page": tired_page,
                "turnstile_enabled": turnstile_enabled,
                "turnstile_site_key": turnstile_site_key,
            })

        guard_value = (request.POST.get('form_guard') or '').strip()
        if guard_value != 'human-ready':
            _log_form_event(request, 'blocked', endpoint='tired', reason='guard_failed')
            if is_ajax:
                return JsonResponse(
                    {'success': False, 'non_field_errors': ['Spam protection triggered. Please enable JavaScript and try again.']},
                    status=400,
                )
            form = TiredFeedbackForm(request.POST)
            form.add_error(None, 'Spam protection triggered. Please enable JavaScript and try again.')
            return render(request, "main/tired.html", {
                "form": form,
                "sent": False,
                "tired_page": tired_page,
                "turnstile_enabled": turnstile_enabled,
                "turnstile_site_key": turnstile_site_key,
            })

        form = TiredFeedbackForm(request.POST)
        if form.is_valid():
            email_norm = _normalize_email(getattr(form.instance, 'email', '') or request.POST.get('email') or '')
            if email_norm:
                limited_email = is_rate_limited(request, f"tired-email:{email_norm}", 3, 3600)
                if limited_email:
                    _log_form_event(request, 'blocked', endpoint='tired', reason='email_rate_limited', email=email_norm)
                    if is_ajax:
                        return JsonResponse({'success': False, 'non_field_errors': ['Too many messages. Please try again later.']}, status=429)
                    form.add_error(None, 'Too many messages. Please try again later.')
                    return render(request, "main/tired.html", {"form": form, "sent": False, "tired_page": tired_page, "turnstile_enabled": turnstile_enabled, "turnstile_site_key": turnstile_site_key})

            msg_text = (getattr(form.instance, 'message', '') or request.POST.get('message') or '')
            if _count_links(msg_text) >= 2:
                _log_form_event(request, 'dropped', endpoint='tired', reason='linky', email=email_norm)
                if is_ajax:
                    return JsonResponse({'success': True})
                sent = True
                form = TiredFeedbackForm()
                return render(request, "main/tired.html", {"form": form, "sent": sent, "tired_page": tired_page, "turnstile_enabled": turnstile_enabled, "turnstile_site_key": turnstile_site_key})

            feedback = form.save()
            _log_form_event(request, 'accepted', endpoint='tired', email=getattr(feedback, 'email', '') or email_norm)
            # Send email to admin (support form) asynchronously to avoid blocking on SMTP.
            subject = "[Mindwaves] Support form (Tired)"
            message = f"Email: {feedback.email or 'Anonymous'}\n\nMessage:\n{feedback.message}"

            def _send_mail_async():
                reply = [feedback.email] if feedback.email else ["orion@mindwaves.life"]
                send_unified_email("orion@mindwaves.life", subject, message, reply_to=reply)

            threading.Thread(target=_send_mail_async, daemon=True).start()
            sent = True
            if is_ajax:
                return JsonResponse({'success': True})
            form = TiredFeedbackForm()
        elif is_ajax:
            errors, non_field = _form_errors_payload(form)
            return JsonResponse(
                {
                    'success': False,
                    'errors': errors,
                    'non_field_errors': non_field,
                },
                status=400,
            )
    else:
        form = TiredFeedbackForm()
    return render(request, "main/tired.html", {
        "form": form,
        "sent": sent,
        "tired_page": tired_page,
        "turnstile_enabled": turnstile_enabled,
        "turnstile_site_key": turnstile_site_key,
    })

@cache_page(900, key_prefix='useful_resources')
def useful_resources(request):
    resources = (
        UsefulResource.objects
        .filter(is_active=True)
        .only('id', 'title', 'description', 'image', 'url', 'seo_title', 'seo_description', 'seo_keywords', 'order', 'created_at')
        .order_by('order', '-created_at')
    )
    # SEO meta: take from the first resource if available, otherwise use default
    seo_title = "Useful Resources | Mindwaves"
    seo_description = "Curated collection of helpful links, Telegram bots, and digital tools for inspiration, productivity, and support."
    seo_keywords = "resources, links, tools, Telegram bots, productivity, support, Mindwaves"
    first = resources.first()
    if first:
        if first.seo_title:
            seo_title = first.seo_title
        if first.seo_description:
            seo_description = first.seo_description
        if first.seo_keywords:
            seo_keywords = first.seo_keywords
    context = {
        'resources': resources,
        'seo_title': seo_title,
        'seo_description': seo_description,
        'seo_keywords': seo_keywords,
    }
    return render(request, 'main/useful_resources.html', context)

@never_cache
def useful_resource_detail(request, pk):
    resource = get_object_or_404(UsefulResource, pk=pk, is_active=True)
    # SEO fallbacks
    seo_title = resource.seo_title or f"{resource.title} | Useful Resource | MindWaves"
    seo_description = resource.seo_description or (resource.description[:280] if resource.description else "Useful resource on MindWaves")
    seo_keywords = resource.seo_keywords or "useful, resource, link, tools, mindwaves"

    # Precompute SiteText keys to avoid template concatenation issues
    st_key_title = f"resource.{resource.pk}.title"
    st_key_text = f"resource.{resource.pk}.text"

    context = {
        'resource': resource,
        'seo_title': seo_title,
        'seo_description': seo_description,
        'seo_keywords': seo_keywords,
        'st_key_title': st_key_title,
        'st_key_text': st_key_text,
    }
    return render(request, 'main/resource_detail.html', context)


# ===== BLOG VIEWS =====

@cache_page(600, key_prefix='articles_list')
def articles_list(request):
    """Articles listing with category filter via ?category=slug"""
    category_slug = request.GET.get('category')
    # If query param is used, redirect to clean URL for SEO
    if category_slug:
        return redirect('main:articles_by_category', slug=category_slug, permanent=True)

    qs = (
        ArticlePost.objects
        .filter(is_published=True)
        .prefetch_related('categories')
        .only('id', 'slug', 'title', 'excerpt', 'content', 'cover_image', 'published_at', 'created_at')
        .order_by('-published_at', '-created_at')
    )
    categories = (
        ArticleCategory.objects
        .annotate(num_posts=Count('articles', filter=Q(articles__is_published=True)))
        .order_by('name')
    )
    # SEO defaults for list
    context = {
        'articles': qs,
        'categories': categories,
        'active_category': category_slug,
        'is_article_filter': True,
        'seo_title': 'Articles | MindWaves',
        'seo_description': 'Thoughts, psychology notes, stories and tales from MindWaves.',
        'seo_keywords': 'articles, psychology, stories, mindwaves',
    }
    return render(request, 'main/articles_list.html', context)


# ===== DYNAMIC SOCIAL CARDS =====

def _load_font(size: int):
    try:
        # Try common system font
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)
    except Exception:
        try:
            return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size)
        except Exception:
            return ImageFont.load_default()


def _draw_wrapped_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int, start_xy: tuple, line_height: int, fill=(255, 255, 255)):
    words = (text or '').split()
    line = ''
    x, y = start_xy
    for w in words:
        test = (line + ' ' + w).strip()
        # Use textbbox instead of deprecated textsize
        bbox = draw.textbbox((0, 0), test, font=font)
        w_len = bbox[2] - bbox[0]
        if w_len <= max_width:
            line = test
        else:
            draw.text((x, y), line, font=font, fill=fill)
            y += line_height
            line = w
    if line:
        draw.text((x, y), line, font=font, fill=fill)


@cache_page(3600, key_prefix='social_card_article')
def social_card_article(request, slug):
    try:
        article = get_object_or_404(ArticlePost, slug=slug, is_published=True)
        width, height = 1200, 630
        card = Image.new('RGB', (width, height), (58, 28, 113))
        try:
            if article.cover_image and article.cover_image.path:
                with Image.open(article.cover_image.path) as bg:
                    bg = bg.convert('RGB').resize((width, height))
                    card.paste(bg)
        except Exception:
            pass
        draw = ImageDraw.Draw(card, 'RGBA')
        draw.rectangle([(0, 0), (width, height)], fill=(0, 0, 0, 110))
        title_font = _load_font(64)
        sub_font = _load_font(28)
        padding = 60
        max_text_width = width - padding * 2
        title_text = getattr(article, 'seo_title', None) or getattr(article, 'title', None) or 'MindWaves Article'
        _draw_wrapped_text(draw, title_text, title_font, max_text_width, (padding, padding), 72)
        site_text = "MindWaves — mindwaves.life"
        bbox = draw.textbbox((0, 0), site_text, font=sub_font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text((width - padding - tw, height - padding - th), site_text, font=sub_font, fill=(255, 255, 255, 230))
        buf = BytesIO()
        card.save(buf, format='PNG')
        return HttpResponse(buf.getvalue(), content_type='image/png')
    except Exception as e:
        logger.exception("social_card_article failed: %s", e)
        # Minimal fallback 1200x630 PNG
        fallback = Image.new('RGB', (1200, 630), (58, 28, 113))
        d = ImageDraw.Draw(fallback)
        f = _load_font(48)
        d.text((60, 60), "MindWaves", font=f, fill=(255, 255, 255))
        buf = BytesIO(); fallback.save(buf, format='PNG')
        return HttpResponse(buf.getvalue(), content_type='image/png')


@cache_page(3600, key_prefix='social_card_video')
def social_card_video(request, pk):
    try:
        video = get_object_or_404(Video, pk=pk, is_active=True)
        width, height = 1200, 630
        card = Image.new('RGB', (width, height), (58, 28, 113))
        try:
            if video.thumbnail and video.thumbnail.path:
                with Image.open(video.thumbnail.path) as bg:
                    bg = bg.convert('RGB').resize((width, height))
                    card.paste(bg)
        except Exception:
            pass
        draw = ImageDraw.Draw(card, 'RGBA')
        draw.rectangle([(0, 0), (width, height)], fill=(0, 0, 0, 110))
        title_font = _load_font(56)
        sub_font = _load_font(26)
        padding = 60
        max_text_width = width - padding * 2
        title = getattr(video, 'title', None) or 'Relaxing Video'
        _draw_wrapped_text(draw, title, title_font, max_text_width, (padding, padding), 64)
        site_text = "MindWaves — mindwaves.life"
        bbox = draw.textbbox((0, 0), site_text, font=sub_font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text((width - padding - tw, height - padding - th), site_text, font=sub_font, fill=(255, 255, 255, 230))
        buf = BytesIO(); card.save(buf, format='PNG')
        return HttpResponse(buf.getvalue(), content_type='image/png')
    except Exception as e:
        logger.exception("social_card_video failed: %s", e)
        fallback = Image.new('RGB', (1200, 630), (58, 28, 113))
        d = ImageDraw.Draw(fallback); f = _load_font(48)
        d.text((60, 60), "MindWaves Video", font=f, fill=(255, 255, 255))
        buf = BytesIO(); fallback.save(buf, format='PNG')
        return HttpResponse(buf.getvalue(), content_type='image/png')


@cache_page(3600, key_prefix='social_card_youtube')
def social_card_youtube(request, pk):
    try:
        video = get_object_or_404(FeaturedYouTubeVideo, pk=pk, is_active=True)
        width, height = 1200, 630
        card = Image.new('RGB', (width, height), (58, 28, 113))
        try:
            if video.manual_thumbnail and video.manual_thumbnail.path:
                with Image.open(video.manual_thumbnail.path) as bg:
                    bg = bg.convert('RGB').resize((width, height))
                    card.paste(bg)
        except Exception:
            pass
        draw = ImageDraw.Draw(card, 'RGBA')
        draw.rectangle([(0, 0), (width, height)], fill=(0, 0, 0, 110))
        title_font = _load_font(56)
        sub_font = _load_font(26)
        padding = 60
        max_text_width = width - padding * 2
        title = getattr(video, 'title', None) or 'Curated YouTube Video'
        _draw_wrapped_text(draw, title, title_font, max_text_width, (padding, padding), 64)
        site_text = "MindWaves — mindwaves.life"
        bbox = draw.textbbox((0, 0), site_text, font=sub_font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text((width - padding - tw, height - padding - th), site_text, font=sub_font, fill=(255, 255, 255, 230))
        buf = BytesIO(); card.save(buf, format='PNG')
        return HttpResponse(buf.getvalue(), content_type='image/png')
    except Exception as e:
        logger.exception("social_card_youtube failed: %s", e)
        fallback = Image.new('RGB', (1200, 630), (58, 28, 113))
        d = ImageDraw.Draw(fallback); f = _load_font(48)
        d.text((60, 60), "MindWaves Video", font=f, fill=(255, 255, 255))
        buf = BytesIO(); fallback.save(buf, format='PNG')
        return HttpResponse(buf.getvalue(), content_type='image/png')
@cache_page(3600, key_prefix='social_card_quote')
def social_card_quote(request, pk):
    try:
        quote = get_object_or_404(QuoteImage, pk=pk, is_active=True)
        width, height = 1200, 630
        card = Image.new('RGB', (width, height), (58, 28, 113))
        try:
            if quote.image and quote.image.path:
                with Image.open(quote.image.path) as bg:
                    bg = bg.convert('RGB').resize((width, height))
                    card.paste(bg)
        except Exception:
            pass
        draw = ImageDraw.Draw(card, 'RGBA')
        draw.rectangle([(0, 0), (width, height)], fill=(0, 0, 0, 120))
        title_font = _load_font(52)
        author_font = _load_font(32)
        padding = 70
        max_text_width = width - padding * 2
        text = f"\u201C{(quote.quote_text or '').strip()}\u201D"
        _draw_wrapped_text(draw, text, title_font, max_text_width, (padding, padding), 64)
        author = f"— {quote.quote_author}" if quote.quote_author else "— MindWaves"
        bbox = draw.textbbox((0, 0), author, font=author_font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text((padding, height - padding - th), author, font=author_font, fill=(255, 255, 255, 230))
        buf = BytesIO(); card.save(buf, format='PNG')
        return HttpResponse(buf.getvalue(), content_type='image/png')
    except Exception as e:
        logger.exception("social_card_quote failed: %s", e)
        fallback = Image.new('RGB', (1200, 630), (58, 28, 113))
        d = ImageDraw.Draw(fallback); f = _load_font(48)
        d.text((60, 60), "MindWaves Quote", font=f, fill=(255, 255, 255))
        buf = BytesIO(); fallback.save(buf, format='PNG')
        return HttpResponse(buf.getvalue(), content_type='image/png')
@cache_page(3600, key_prefix='social_card_resource')
def social_card_resource(request, pk):
    resource = get_object_or_404(UsefulResource, pk=pk, is_active=True)
    width, height = 1200, 630
    card = Image.new('RGB', (width, height), (58, 28, 113))

    try:
        if resource.image and resource.image.path:
            with Image.open(resource.image.path) as bg:
                bg = bg.convert('RGB')
                bg = bg.resize((width, height))
                card.paste(bg)
    except Exception:
        pass

    draw = ImageDraw.Draw(card, 'RGBA')
    draw.rectangle([(0, 0), (width, height)], fill=(0, 0, 0, 110))

    title_font = _load_font(56)
    sub_font = _load_font(26)

    padding = 60
    max_text_width = width - padding * 2
    title = resource.seo_title or resource.title or 'Useful Resource'
    _draw_wrapped_text(draw, title, title_font, max_text_width, (padding, padding), 64)

    site_text = "MindWaves — mindwaves.life"
    bbox = draw.textbbox((0, 0), site_text, font=sub_font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text((width - padding - tw, height - padding - th), site_text, font=sub_font, fill=(255, 255, 255, 230))

    buf = BytesIO()
    card.save(buf, format='PNG')
    return HttpResponse(buf.getvalue(), content_type='image/png')


def article_detail(request, slug):
    article = get_object_or_404(ArticlePost, slug=slug, is_published=True)
    # related articles by shared categories
    related = ArticlePost.objects.filter(is_published=True).exclude(id=article.id)
    if article.categories.exists():
        related = related.filter(categories__in=article.categories.all()).distinct()
    related = related[:3]

    # Prev/Next articles by published_at (fallback to created_at ordering)
    prev_article = (
        ArticlePost.objects
        .filter(is_published=True, published_at__lt=article.published_at)
        .order_by('-published_at', '-created_at')
        .first()
    )
    next_article = (
        ArticlePost.objects
        .filter(is_published=True, published_at__gt=article.published_at)
        .order_by('published_at', 'created_at')
        .first()
    )

    seo_title = article.seo_title or article.get_default_seo_title()
    seo_description = article.get_default_seo_description()
    seo_keywords = article.seo_keywords or 'article, psychology, story, mindwaves'

    # Categories for floating filter (same as list pages)
    categories = (
        ArticleCategory.objects
        .annotate(num_posts=Count('articles', filter=Q(articles__is_published=True)))
        .order_by('name')
    )

    # Safe cover image URL (avoid template breaking when file missing)
    cover_url = None
    if getattr(article, 'cover_image', None):
        try:
            cover_url = article.cover_image.url
        except Exception:
            cover_url = None

    context = {
        'article': article,
        'related_articles': related,
        'prev_article': prev_article,
        'next_article': next_article,
        'seo_title': seo_title,
        'seo_description': seo_description,
        'seo_keywords': seo_keywords,
        'cover_url': cover_url,
        'categories': categories,
        'active_category': None,
        'is_article_filter': True,
        'turnstile_enabled': bool(getattr(settings, 'TURNSTILE_ENABLED', False)),
        'turnstile_site_key': (getattr(settings, 'TURNSTILE_SITE_KEY', '') or '').strip(),
    }
    return render(request, 'main/article_detail.html', context)


@never_cache
def article_rate(request, slug):
    article = get_object_or_404(ArticlePost, slug=slug, is_published=True)
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    if not is_ajax:
        return JsonResponse({'success': False}, status=400)

    anon_id = (request.COOKIES.get('mw_anon_id') or '').strip()
    new_cookie = False
    if not anon_id:
        anon_id = secrets.token_hex(16)
        new_cookie = True

    if request.method == 'GET':
        your_rating = (
            ArticleRating.objects
            .filter(article=article, anon_id=anon_id)
            .values_list('value', flat=True)
            .first()
        )
        resp = JsonResponse({
            'success': True,
            'avg': round(article.rating_avg, 2),
            'count': article.rating_count,
            'already_rated': your_rating is not None,
            'your_rating': your_rating,
        })
        if new_cookie:
            resp.set_cookie('mw_anon_id', anon_id, max_age=60 * 60 * 24 * 365 * 5, samesite='Lax')
        return resp

    if request.method != 'POST':
        return JsonResponse({'success': False}, status=405)

    try:
        value = int(request.POST.get('value') or 0)
    except Exception:
        value = 0
    if value < 1 or value > 5:
        return JsonResponse({'success': False, 'error': 'invalid_value'}, status=400)

    limited_minute = is_rate_limited(request, 'article-rate-minute', 20, 60)
    if limited_minute:
        return JsonResponse({'success': False, 'error': 'rate_limited'}, status=429)

    try:
        with transaction.atomic():
            ArticleRating.objects.create(article=article, anon_id=anon_id, value=value)
            ArticlePost.objects.filter(pk=article.pk).update(
                rating_sum=F('rating_sum') + value,
                rating_count=F('rating_count') + 1,
            )
        article.refresh_from_db(fields=['rating_sum', 'rating_count'])
        resp = JsonResponse({
            'success': True,
            'avg': round(article.rating_avg, 2),
            'count': article.rating_count,
            'your_rating': value,
        })
        if new_cookie:
            resp.set_cookie('mw_anon_id', anon_id, max_age=60 * 60 * 24 * 365 * 5, samesite='Lax')
        return resp
    except IntegrityError:
        article.refresh_from_db(fields=['rating_sum', 'rating_count'])
        resp = JsonResponse({
            'success': False,
            'already_rated': True,
            'avg': round(article.rating_avg, 2),
            'count': article.rating_count,
        }, status=409)
        if new_cookie:
            resp.set_cookie('mw_anon_id', anon_id, max_age=60 * 60 * 24 * 365 * 5, samesite='Lax')
        return resp


def article_feedback(request, slug):
    """Handle contact form submissions from the article page."""
    if request.method != 'POST':
        return redirect('main:article_detail', slug=slug)

    ok_ts, ts_err = _verify_turnstile(request)
    if not ok_ts:
        _log_form_event(request, 'blocked', endpoint='article_feedback', reason='turnstile_failed', slug=slug, err=ts_err)
        messages.error(request, 'Anti-bot check failed. Please try again.')
        return redirect('main:article_detail', slug=slug)

    # Honeypot: real users leave this empty; bots often fill everything
    if (request.POST.get('contact_url') or '').strip():
        _log_form_event(request, 'dropped', endpoint='article_feedback', reason='honeypot', slug=slug)
        # Behave like success but drop silently
        messages.success(request, 'Thank you for your message! I will get back to you soon.')
        return redirect('main:article_detail', slug=slug)

    limited_minute = is_rate_limited(request, 'article-feedback-minute', 3, 60)
    limited_hour = is_rate_limited(request, 'article-feedback-hour', 10, 3600)
    if limited_minute or limited_hour:
        _log_form_event(request, 'blocked', endpoint='article_feedback', reason='rate_limited', slug=slug)
        messages.error(request, 'Too many messages. Please try again later.')
        return redirect('main:article_detail', slug=slug)

    guard_value = (request.POST.get('form_guard') or '').strip()
    if guard_value != 'human-ready':
        _log_form_event(request, 'blocked', endpoint='article_feedback', reason='guard_failed', slug=slug)
        messages.error(request, 'Spam protection triggered. Please try again in a moment.')
        return redirect('main:article_detail', slug=slug)

    email = (request.POST.get('email') or '').strip()
    message_text = (request.POST.get('message') or '').strip()

    email_norm = _normalize_email(email)
    if email_norm:
        limited_email = is_rate_limited(request, f"article-feedback-email:{email_norm}", 3, 3600)
        if limited_email:
            _log_form_event(request, 'blocked', endpoint='article_feedback', reason='email_rate_limited', slug=slug, email=email_norm)
            messages.error(request, 'Too many messages. Please try again later.')
            return redirect('main:article_detail', slug=slug)

    if _count_links(message_text) >= 2:
        _log_form_event(request, 'dropped', endpoint='article_feedback', reason='linky', slug=slug, email=email_norm)
        messages.success(request, 'Thank you for your message! I will get back to you soon.')
        return redirect('main:article_detail', slug=slug)

    if not email:
        _log_form_event(request, 'blocked', endpoint='article_feedback', reason='missing_email', slug=slug)
        messages.error(request, 'Email is required.')
        return redirect('main:article_detail', slug=slug)

    if not message_text:
        _log_form_event(request, 'blocked', endpoint='article_feedback', reason='missing_message', slug=slug, email=email)
        messages.error(request, 'Message is required.')
        return redirect('main:article_detail', slug=slug)

    subject = f"[MindWaves] Article feedback: {slug}"
    body = f"Article: {slug}\nFrom: {email or 'Anonymous'}\n\nMessage:\n{message_text}"

    # Show success immediately; send email asynchronously to avoid blocking page load.
    messages.success(request, 'Thank you for your message! I will get back to you soon.')
    _log_form_event(request, 'accepted', endpoint='article_feedback', slug=slug, email=email)

    def _send_mail_async():
        reply = [email] if email else None
        send_unified_email("orion@mindwaves.life", subject, body, reply_to=reply)

    threading.Thread(target=_send_mail_async, daemon=True).start()
    return redirect('main:article_detail', slug=slug)


@cache_page(600, key_prefix='articles_by_category')
def articles_by_category(request, slug):
    """Clean URL for category: /articles/category/<slug>/"""
    category = get_object_or_404(ArticleCategory, slug=slug)
    qs = (
        ArticlePost.objects
        .filter(is_published=True, categories__slug=slug)
        .order_by('-published_at', '-created_at')
    )
    categories = (
        ArticleCategory.objects
        .annotate(num_posts=Count('articles', filter=Q(articles__is_published=True)))
        .order_by('name')
    )

    seo_title = f"{category.name} Articles | MindWaves"
    seo_description = f"Posts in {category.name} on MindWaves: thoughts, psychology notes, and stories."

    context = {
        'articles': qs,
        'categories': categories,
        'active_category': slug,
        'current_category': category,
        'is_article_filter': True,
        'seo_title': seo_title,
        'seo_description': seo_description,
        'seo_keywords': 'articles, psychology, stories, mindwaves',
    }
    return render(request, 'main/articles_list.html', context)



# ===== TELEGRAM BOT FUNCTIONS =====

def send_telegram_analytics_report(report_type='daily', date=None):
    """Sends analytics report to Telegram"""
    import requests
    from datetime import timedelta
    from django.conf import settings
    from django.utils import timezone
    from .models import DailyStats, TelegramReport
    
    # Check settings
    token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
    chat_id = getattr(settings, 'TELEGRAM_CHAT_ID', '')
    
    if not token or not chat_id:
        return False
    
    try:
        if report_type == 'daily':
            date = timezone.now().date() - timedelta(days=1)
            
            # Check if report has already been sent
            existing_report = TelegramReport.objects.filter(
                report_type='daily',
                report_date=date
            ).first()
            
            if existing_report and existing_report.success:
                return True
            
            # Get statistics for current day and previous day
            stats = DailyStats.calculate_daily_stats(date)
            previous_stats = DailyStats.calculate_daily_stats(date - timedelta(days=1))
            
            # Add previous day data to stats for comparison
            stats['previous_unique_visitors'] = previous_stats.get('unique_visitors', 0)
            stats['previous_total_visitors'] = previous_stats.get('total_visitors', 0)
            stats['previous_page_views'] = previous_stats.get('page_views', 0)
            
            # Format message
            message = format_daily_telegram_report(stats, date)
            
            # Send message
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            data = {
                'chat_id': chat_id,
                'text': message,
                'parse_mode': 'HTML'
            }
            
            response = requests.post(url, data=data, timeout=10)
            success = response.status_code == 200
            
            # Record result
            TelegramReport.objects.create(
                report_type='daily',
                report_date=date,
                success=success,
                message_id=str(response.json().get('result', {}).get('message_id', '')) if success else '',
                error_message='' if success else str(response.text)
            )
            
            return success
            
    except Exception as e:
        TelegramReport.objects.create(
            report_type=report_type,
            report_date=timezone.now().date(),
            success=False,
            error_message=str(e)
        )
        return False
    
    return False


def format_daily_telegram_report(stats, date):
    """Formats daily report for Telegram"""
    date_str = stats['date'].strftime('%d.%m.%Y')
    
    # Trends
    def get_trend_emoji(current, previous):
        if current > previous:
            return "📈"
        elif current < previous:
            return "📉"
        else:
            return "➡️"
    
    def format_change(current, previous):
        if previous == 0:
            return "∞%" if current > 0 else "0%"
        change = ((current - previous) / previous) * 100
        sign = "+" if change > 0 else ""
        return f"{sign}{change:.1f}%"
    
    unique_trend = get_trend_emoji(stats['unique_visitors'], stats['previous_unique_visitors'])
    visitors_trend = get_trend_emoji(stats['total_visitors'], stats['previous_total_visitors'])
    views_trend = get_trend_emoji(stats['page_views'], stats['previous_page_views'])
    
    unique_change = format_change(stats['unique_visitors'], stats['previous_unique_visitors'])
    visitors_change = format_change(stats['total_visitors'], stats['previous_total_visitors'])
    views_change = format_change(stats['page_views'], stats['previous_page_views'])
    
    message = f"""📊 <b>MindWaves Daily Statistics</b>
📅 <b>{date_str}</b>

👥 <b>Visitors:</b>
{unique_trend} Unique: <b>{stats['unique_visitors']:,}</b> ({unique_change})
{visitors_trend} Total: <b>{stats['total_visitors']:,}</b> ({visitors_change})

📄 <b>Page views:</b>
{views_trend} <b>{stats['page_views']:,}</b> ({views_change})

📊 <b>Metrics:</b>
⚡ Bounce rate: <b>{stats['bounce_rate']}%</b>
⏱ Average session time: <b>{format_duration(stats['avg_session_duration'])}</b>
"""
    
    # Top pages
    if stats['top_pages']:
        message += "\n\n📄 Top pages:\n"
        for page, count in list(stats['top_pages'].items())[:5]:
            page_name = get_page_name(page)
            message += f"• {page_name}: {count}\n"
    
    # Devices
    if stats['device_breakdown']:
        message += "\n\n📱 Devices:\n"
        for device, count in stats['device_breakdown'].items():
            message += f"• {device.title()}: {count}\n"
    
    return message


def format_duration(seconds):
    """Formats duration in readable format"""
    if seconds < 60:
        return f"{seconds}s"
    elif seconds < 3600:
        minutes = seconds // 60
        return f"{minutes}m {seconds % 60}s"
    else:
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        return f"{hours}h {minutes}m"


def get_page_name(url):
    """Gets readable page name"""
    page_names = {
        '/': 'Home',
        '/video-gallery/': 'Video Gallery',
        '/youtube-favorites/': 'YouTube Favorites',
        '/about/': 'About',
        '/tired/': 'Tired',
        '/useful-resources/': 'Useful Resources',
    }
    return page_names.get(url, url)


@cache_page(86400, key_prefix='sitemap_xml')
def sitemap_xml(request):
    """Generate sitemap.xml for SEO"""
    quotes = QuoteImage.objects.filter(is_active=True)
    videos = Video.objects.filter(is_active=True)
    youtube_videos = FeaturedYouTubeVideo.objects.filter(is_active=True)
    
    context = {
        'current_date': timezone.now(),
        'quotes': quotes,
        'videos': videos,
        'youtube_videos': youtube_videos,
    }
    
    response = TemplateResponse(request, 'sitemap.xml', context, content_type='application/xml')
    return response


@cache_page(86400, key_prefix='robots_txt')
def robots_txt(request):
    """Generate robots.txt for SEO"""
    lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /admin/",
        "Disallow: /api/",
        "Disallow: /health/",
        "",
        "Sitemap: https://mindwaves.life/sitemap.xml",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain")


# ===== Admin: Translation Manager =====
@staff_member_required
def translations_admin(request):
    """Simple admin-only page to run content translations from UI."""
    # Defaults
    languages = [
        ("de", "German"), ("fr", "French"), ("es", "Spanish"), ("it", "Italian"),
        ("pt", "Portuguese"), ("nl", "Dutch"), ("pl", "Polish"), ("uk", "Ukrainian"),
    ]
    context = {
        "title": "Translation Manager",
        "languages": languages,
        "last_output": None,
    }

    if request.method == "POST":
        action = request.POST.get("action") or "run_single"
        lang = request.POST.get("lang", "de")
        models = request.POST.getlist("models") or ["articles"]
        include_content = request.POST.get("include_content") == "on"
        max_chars = int(request.POST.get("max_chars") or 3500)
        overwrite = request.POST.get("overwrite") == "on"
        continue_on_errors = request.POST.get("continue_on_errors") == "on"
        limit = int(request.POST.get("limit") or 0)
        clear_all = request.POST.get("clear_all") == "on"
        also_translate = request.POST.get("also_translate") == "on"
        translate_missing = request.POST.get("translate_missing") == "on"
        buf = io.StringIO()
        try:
            if action == "clear_all_batch":
                # Clear all translations for all languages and both models
                all_lang_codes = [code for code, _ in languages]
                for code in all_lang_codes:
                    call_command(
                        "translate_content_translations",
                        stdout=buf,
                        stderr=buf,
                        langs=code,
                        models="resources,articles",
                        clear_all=True,
                    )
                context["last_output"] = buf.getvalue()
            elif action == "clear_and_translate_all":
                # First clear all, then translate all incrementally (single click)
                all_lang_codes = [code for code, _ in languages]
                for code in all_lang_codes:
                    call_command(
                        "translate_content_translations",
                        stdout=buf,
                        stderr=buf,
                        langs=code,
                        models="resources,articles",
                        clear_all=True,
                    )
                for code in all_lang_codes:
                    call_command(
                        "translate_content_translations",
                        stdout=buf,
                        stderr=buf,
                        langs=code,
                        models="resources,articles",
                        include_content=include_content,
                        max_content_chars=max_chars,
                        overwrite_all=False,
                        continue_on_errors=continue_on_errors,
                        limit=limit,
                        translate_missing=True,
                    )
                context["last_output"] = buf.getvalue()
            elif action == "translate_all_incremental":
                # Translate missing for all languages, both models
                all_lang_codes = [code for code, _ in languages]
                for code in all_lang_codes:
                    call_command(
                        "translate_content_translations",
                        stdout=buf,
                        stderr=buf,
                        langs=code,
                        models="resources,articles",
                        include_content=include_content,
                        max_content_chars=max_chars,
                        overwrite_all=False,
                        continue_on_errors=continue_on_errors,
                        limit=limit,
                        translate_missing=True,
                    )
                context["last_output"] = buf.getvalue()
            else:
                # Single-run according to the form
                args = {
                    "langs": lang,
                    "models": ",".join(models),
                    "include_content": include_content,
                    "max_content_chars": max_chars,
                    "overwrite_all": overwrite,
                    "continue_on_errors": continue_on_errors,
                    "limit": limit,
                    "clear_all": clear_all,
                    "also_translate": also_translate,
                    "translate_missing": translate_missing,
                }
                call_command("translate_content_translations", stdout=buf, stderr=buf, **args)
                context["last_output"] = buf.getvalue()
        except Exception as e:
            context["last_output"] = f"ERROR: {e}\n\n" + buf.getvalue()

    return TemplateResponse(request, "admin/translations.html", context)

# ===== Analytics: client-reported time on page =====
@csrf_exempt
def track_time(request):
    """Accepts sendBeacon/POST with {"duration": <seconds>, "path": <url>} and
    updates time_on_page for the last PageView of current analytics session (mv_sid).
    """
    try:
        if request.method != 'POST':
            return JsonResponse({'ok': False, 'error': 'method'}, status=405)

        # CSRF is intentionally disabled for sendBeacon, so we validate origin.
        if not _is_same_origin_request(request):
            logger.info(
                "track_time blocked_origin ip=%s ua=%s origin=%s referer=%s",
                _get_client_ip(request),
                _ua_short(request),
                (request.META.get('HTTP_ORIGIN') or '')[:200],
                (request.META.get('HTTP_REFERER') or '')[:200],
            )
            return JsonResponse({'ok': False, 'error': 'origin'}, status=403)

        limited = is_rate_limited(request, 'track-time-minute', 120, 60)
        if limited:
            logger.info("track_time rate_limited ip=%s ua=%s", _get_client_ip(request), _ua_short(request))
            return JsonResponse({'ok': False, 'error': 'rate_limited'}, status=429)

        # Identify analytics session by mv_sid cookie
        sid = request.COOKIES.get('mv_sid')
        if not sid:
            return JsonResponse({'ok': False, 'error': 'no_sid'}, status=200)

        # Parse body (JSON or form)
        duration = None
        path = request.POST.get('path') or ''
        if request.body and not request.POST:
            try:
                payload = json.loads(request.body.decode('utf-8'))
                duration = payload.get('duration')
                path = payload.get('path') or path
            except Exception:
                pass
        path = (path or '')
        if len(path) > 500:
            path = path[:500]
        if duration is None:
            try:
                duration = int(request.POST.get('duration') or 0)
            except Exception:
                duration = 0

        # Clamp duration
        if duration < 1:
            duration = 1
        elif duration > 1800:
            duration = 1800

        # Find visitor session and its last page view
        from .models import VisitorSession, PageView
        session = VisitorSession.objects.filter(session_id=sid).first()
        if not session:
            return JsonResponse({'ok': False, 'error': 'no_session'}, status=200)
        if session.is_bot:
            return JsonResponse({'ok': False, 'error': 'bot'}, status=200)

        try:
            session.last_visit = timezone.now()
            session.save(update_fields=['last_visit'])
        except Exception:
            pass

        pv = PageView.objects.filter(session=session).order_by('-timestamp').first()
        if not pv:
            return JsonResponse({'ok': False, 'error': 'no_pv'}, status=200)

        # Update time_on_page if not set or smaller than reported
        new_val = max(int(pv.time_on_page or 0), int(duration))
        if new_val != pv.time_on_page:
            pv.time_on_page = new_val
            pv.save(update_fields=['time_on_page'])

        return JsonResponse({'ok': True, 'duration': new_val, 'path': path})
    except Exception as e:
        logger.exception("track_time failed: %s", e)
        return JsonResponse({'ok': False}, status=200)


def _love_signals_questions():
    return [
        {'id': 'q01', 'axis': 'words', 'text': 'I feel loved when I hear clear appreciation.'},
        {'id': 'q02', 'axis': 'time', 'text': 'I feel closest with undistracted time together.'},
        {'id': 'q03', 'axis': 'help', 'text': 'Practical help calms me more than promises.'},
        {'id': 'q04', 'axis': 'touch', 'text': 'Touch is a direct signal of safety for me.'},
        {'id': 'q05', 'axis': 'gifts', 'text': 'Small thoughtful signs matter more than price.'},
    ]


def quiz(request, slug):
    from .models import InteractiveTest, InteractiveTestQuestion
    test = get_object_or_404(InteractiveTest, slug=slug, is_published=True)
    questions = list(InteractiveTestQuestion.objects.filter(test_id=test.id).only('id', 'text').order_by('order', 'id'))
    if request.method == 'POST':
        answers = {f"q{q.id}": (int(request.POST.get(f"q{q.id}") or 0) if 1 <= int(request.POST.get(f"q{q.id}") or 0) <= 5 else 0) for q in questions}
        request.session[f'quiz_{slug}_answers'] = answers
        request.session.modified = True
        return redirect('main:quiz_result', slug=slug)
    return render(request, 'main/quiz.html', {'test': test, 'questions': questions})


def quiz_result(request, slug):
    from .models import InteractiveTest, InteractiveTestAxis, InteractiveTestQuestion
    test = get_object_or_404(InteractiveTest, slug=slug, is_published=True)
    answers = request.session.get(f'quiz_{slug}_answers') or {}
    axes = list(InteractiveTestAxis.objects.filter(test_id=test.id).only('key', 'title', 'order').order_by('order', 'key'))
    qs = list(InteractiveTestQuestion.objects.filter(test_id=test.id).only('id', 'weights', 'reverse').order_by('order', 'id'))
    ssum, wsum = {}, {}
    for q in qs:
        v = min(5, max(1, int(answers.get(f"q{q.id}", 0))))
        if q.reverse: v = 6 - v
        for k, w in (q.weights or {}).items():
            try:
                ww = float(w)
                if ww: ssum[k] = ssum.get(k, 0) + v * ww; wsum[k] = wsum.get(k, 0) + abs(ww)
            except: pass
    avg = {k: ssum.get(k, 0) / wsum.get(k, 1) for k in set(list(ssum.keys()) + [a.key for a in axes])}
    ranked = sorted(avg.items(), key=lambda x: x[1], reverse=True)
    axis_by_key = {a.key: a for a in axes}
    primary_key = ranked[0][0] if ranked else ''
    secondary_key = ranked[1][0] if len(ranked) > 1 else ''
    axis_rows = [{'key': a.key, 'axis': a, 'value': avg.get(a.key, 0)} for a in axes]
    return render(
        request,
        'main/quiz_result.html',
        {
            'test': test,
            'primary': primary_key,
            'secondary': secondary_key,
            'primary_axis': axis_by_key.get(primary_key),
            'secondary_axis': axis_by_key.get(secondary_key),
            'axis_rows': axis_rows,
        }
    )

