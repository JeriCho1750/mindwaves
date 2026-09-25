"""Newsletter subscription views - double opt-in lead magnet."""
import logging
import threading
import requests
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.conf import settings
from django.utils import timezone
from .models import NewsletterSubscriber

logger = logging.getLogger(__name__)


def _get_client_ip(request):
    """Extract client IP from request."""
    x_forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if x_forwarded:
        return x_forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '')


def is_rate_limited(request, key_prefix, max_attempts, window_seconds):
    """Simple rate limiting using cache."""
    from django.core.cache import cache
    ip = _get_client_ip(request)
    key = f"{key_prefix}:{ip}"
    attempts = cache.get(key, 0)
    if attempts >= max_attempts:
        return True
    cache.set(key, attempts + 1, window_seconds)
    return False


def guide_7days(request):
    """7 Days to Calm - Lead magnet guide page with email capture."""
    lang = (request.LANGUAGE_CODE or 'en').split('-')[0]
    has_access = request.session.get('guide_access_granted', False)
    subscriber = None
    token = request.GET.get('token')
    confirmed = request.GET.get('confirmed') == '1'
    
    if token:
        subscriber = NewsletterSubscriber.objects.filter(confirm_token=token).first()
        if subscriber and subscriber.is_confirmed:
            has_access = True
            request.session['guide_access_granted'] = True
            request.session['subscriber_id'] = subscriber.id
    
    return render(request, 'main/guide_7days.html', {
        'has_access': has_access,
        'subscriber': subscriber,
        'lang': lang,
        'confirmed': confirmed,
    })


def newsletter_subscribe(request):
    """Handle newsletter subscription with double opt-in."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'POST required'}, status=405)
    
    # Rate limiting: 3 attempts per 5 minutes
    if is_rate_limited(request, 'newsletter_subscribe', 3, 300):
        return JsonResponse({
            'success': False,
            'error': 'Too many attempts. Please try again later.'
        }, status=429)
    
    email = (request.POST.get('email') or '').strip().lower()
    consent = request.POST.get('consent') == '1'
    honeypot = (request.POST.get('website') or '').strip()  # Honeypot field
    lang = (request.POST.get('lang') or request.LANGUAGE_CODE or 'en').split('-')[0]
    
    # Honeypot check - silently accept but don't save
    if honeypot:
        return JsonResponse({'success': True, 'message': 'Please check your email.'})
    
    # Validate email
    if not email or '@' not in email or '.' not in email.split('@')[-1]:
        return JsonResponse({
            'success': False,
            'error': 'Please enter a valid email address.'
        }, status=400)
    
    # Validate consent (GDPR requirement)
    if not consent:
        return JsonResponse({
            'success': False,
            'error': 'Please agree to receive emails.'
        }, status=400)
    
    # Check if already subscribed
    existing = NewsletterSubscriber.objects.filter(email=email).first()
    if existing:
        if existing.is_confirmed:
            return JsonResponse({
                'success': True,
                'already_subscribed': True,
                'message': 'You are already subscribed! Check your email for the guide.'
            })
        else:
            # Resend confirmation email
            _send_confirmation_email(request, existing)
            return JsonResponse({
                'success': True,
                'message': 'Please check your email to confirm your subscription.'
            })
    
    # Create new subscriber
    subscriber = NewsletterSubscriber.objects.create(
        email=email,
        lang=lang,
        ip_address=_get_client_ip(request),
    )
    
    # Send confirmation email
    _send_confirmation_email(request, subscriber)
    
    return JsonResponse({
        'success': True,
        'message': 'Please check your email to confirm your subscription and receive the guide.'
    })


from .emails import send_unified_email

def _send_via_brevo_api(to_email, subject, content, reply_to=None):
    """
    Helper to send email via Brevo Transactional API (HTTP).
    Bypasses SMTP port blocks.
    """
    return send_unified_email(to_email, subject, content, reply_to)


def _sync_to_brevo(subscriber):
    api_key = getattr(settings, 'BREVO_API_KEY', None)
    if not api_key or not subscriber.is_confirmed:
        return
    try:
        resp = requests.post(
            "https://api.brevo.com/v3/contacts",
            json={
                "email": subscriber.email,
                "updateEnabled": True,
                "attributes": {"LANG": (subscriber.lang or "en").upper(), "SIGNUP_IP": subscriber.ip_address or ""},
            },
            headers={"accept": "application/json", "content-type": "application/json", "api-key": api_key},
            timeout=10,
        )
        if resp.status_code in (200, 201, 204):
            subscriber.brevo_synced = timezone.now()
            subscriber.save(update_fields=['brevo_synced'])
        else:
            logger.error(f"Brevo Contacts API error: {resp.status_code} - {resp.text}")
    except Exception:
        logger.exception(f"Failed to sync {subscriber.email} to Brevo Contacts")


def _send_confirmation_email(request, subscriber):
    """Send double opt-in confirmation email."""
    confirm_url = subscriber.get_confirm_url(request)
    
    subject = "Confirm your subscription - MindWaves"
    
    message = f"""Hi there,

Thank you for your interest in MindWaves and our "7 Days to Calm" guide.

To complete your subscription and receive your guide, please confirm your email address by clicking this link:
{confirm_url}

After confirmation, you'll receive:
- Printable "7 Days to Calm" guide (PDF) in your preferred language
- Occasional updates with new articles (1-2 times per month)
- Full access to the online guide with all 9 days of practices

This is a genuine offer for practices that really work. No infomercials, just helpful content.

If you didn't request this, simply ignore this email. You won't be subscribed.

Best regards,
MindWaves Team
mindwaves.live"""
    
    def _send_confirmation_async():
        success = _send_via_brevo_api(subscriber.email, subject, message)
        if not success:
            logger.error(f"newsletter confirmation email failed (API) for {subscriber.email}")
    
    threading.Thread(target=_send_confirmation_async, daemon=True).start()


def _send_welcome_email(request, subscriber):
    """Send welcome email with direct PDF link after confirmation."""
    guide_url = f"https://mindwaves.live/{subscriber.lang}/guide/7-days-to-calm/?token={subscriber.confirm_token}"
    pdf_url = f"https://mindwaves.live/static/guides/7-days-to-calm-{subscriber.lang}.html"
    unsub_url = subscriber.get_unsub_url(request)
    
    subject = "Your 7 Days to Calm guide is ready - MindWaves"
    
    message = f"""Hi there,

Welcome to MindWaves! Your subscription is now confirmed.

📥 DOWNLOAD YOUR GUIDE:
PDF (printable): {pdf_url}
Online version: {guide_url}

The guide includes 9 evidence-based techniques:
- Days 1-7: Core practices (breathing, grounding, muscle relaxation, worry window, body scan, self-compassion)
- Day 8: Sound as Medicine (nature sounds, binaural beats, music therapy)
- Day 9: Visual Journeys (nature immersion, aerial views, guided imagery)

WHAT'S NEXT:
- You'll receive occasional updates (1-2 times per month) with new articles
- Your guide is available online anytime using the link above
- All future emails include an unsubscribe link

Thank you for joining us on this journey to calm.

Best regards,
MindWaves Team
mindwaves.live

---
To unsubscribe: {unsub_url}"""
    
    def _send_welcome_async():
        success = _send_via_brevo_api(subscriber.email, subject, message)
        if not success:
            logger.error(f"welcome email failed (API) for {subscriber.email}")
    
    threading.Thread(target=_send_welcome_async, daemon=True).start()


def newsletter_confirm(request, token):
    """Handle confirmation link click (double opt-in)."""
    subscriber = get_object_or_404(NewsletterSubscriber, confirm_token=token)
    
    if not subscriber.is_confirmed:
        subscriber.confirm()
        # Mark access in session immediately
        request.session['guide_access_granted'] = True
        request.session['subscriber_id'] = subscriber.id
        
        # Async actions
        _send_welcome_email(request, subscriber)
        _sync_to_brevo(subscriber)
    else:
        # Already confirmed, but make sure session is set
        request.session['guide_access_granted'] = True
        request.session['subscriber_id'] = subscriber.id

    # Redirect to the guide page with the token to show success
    return redirect(f"/{subscriber.lang}/guide/7-days-to-calm/?token={token}&confirmed=1")


def newsletter_unsubscribe(request, token):
    """Handle unsubscribe request."""
    subscriber = get_object_or_404(NewsletterSubscriber, unsub_token=token)
    email = subscriber.email

    # Sync unsubscribe to Brevo (mark contact as unsubscribed)
    api_key = getattr(settings, 'BREVO_API_KEY', None)
    if api_key:
        try:
            # For marking as unsubscribed in Brevo, we use a PUT request to /contacts/{email}
            # setting emailBlacklisted to True
            url = f"https://api.brevo.com/v3/contacts/{requests.utils.quote(email)}"
            headers = {
                "accept": "application/json",
                "content-type": "application/json",
                "api-key": api_key
            }
            data = {
                "emailBlacklisted": True
            }
            resp = requests.put(url, json=data, headers=headers, timeout=10)
            if resp.status_code in (204, 200):
                logger.info(f"Marked contact {email} as unsubscribed (blacklisted) in Brevo")
            elif resp.status_code == 404:
                logger.info(f"Contact {email} not found in Brevo during unsubscribe")
            else:
                logger.error(f"Brevo unsubscribe error: {resp.status_code} - {resp.text}")
        except Exception:
            logger.exception(f"Failed to sync unsubscribe for {email} to Brevo")

    subscriber.delete()
    return render(request, 'main/newsletter_unsubscribed.html', {'email': email})
