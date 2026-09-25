import logging
import requests
from django.conf import settings
from django.core.mail import EmailMessage

logger = logging.getLogger(__name__)

def send_unified_email(to_email, subject, body, reply_to=None):
    """
    Sends an email using the best available method.
    1. Tries Brevo HTTP API (to bypass SMTP blocks and port issues).
    2. If Brevo HTTP API fails or is not configured, falls back to Django standard SMTP.
    """
    # 1. Try Brevo HTTP API
    api_key = getattr(settings, 'BREVO_API_KEY', None)
    if api_key:
        url = "https://api.brevo.com/v3/smtp/email"
        headers = {
            "accept": "application/json",
            "content-type": "application/json",
            "api-key": api_key
        }
        
        from_email_full = getattr(settings, 'DEFAULT_FROM_EMAIL', 'Mindwaves <orion@mindwaves.life>')
        if '<' in from_email_full and '>' in from_email_full:
            from_name = from_email_full.split('<')[0].strip()
            from_email = from_email_full.split('<')[1].replace('>', '').strip()
        else:
            from_name = "Mindwaves"
            from_email = from_email_full

        payload = {
            "sender": {"name": from_name, "email": from_email},
            "to": [{"email": to_email}],
            "subject": subject,
            "htmlContent": body.replace('\n', '<br>') if '<br>' not in body else body,
        }

        if reply_to:
            if isinstance(reply_to, list):
                reply_to_email = reply_to[0]
            else:
                reply_to_email = reply_to
            payload["replyTo"] = {"email": reply_to_email}

        try:
            response = requests.post(url, json=payload, headers=headers, timeout=10)
            if response.status_code in [200, 201, 202]:
                logger.info(f"Unified email successfully sent via Brevo HTTP API to {to_email}")
                return True
            elif response.status_code == 401:
                logger.error("CRITICAL: Brevo API key is invalid/unauthorized (401). Please check BREVO_API_KEY in .env!")
            else:
                logger.error(f"Brevo HTTP API failed with status {response.status_code}: {response.text}")
        except Exception:
            logger.exception(f"Exception while sending via Brevo HTTP API to {to_email}")
    else:
        logger.warning("BREVO_API_KEY is not set or empty. Skipping Brevo HTTP API.")

    # 2. Fallback to standard Django SMTP
    logger.info(f"Attempting fallback to SMTP for email to {to_email}")
    try:
        email_msg = EmailMessage(
            subject=subject,
            body=body,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', None),
            to=[to_email],
        )
        if reply_to:
            email_msg.reply_to = reply_to if isinstance(reply_to, list) else [reply_to]
        email_msg.extra_headers = {"Sender": "orion@mindwaves.life"}
        email_msg.send(fail_silently=False)
        logger.info(f"Unified email successfully sent via SMTP to {to_email}")
        return True
    except Exception:
        logger.exception(f"CRITICAL: All email sending methods failed to {to_email}!")
        return False
