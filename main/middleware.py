import re
import json
from datetime import datetime, timedelta
from django.utils import timezone
from django.utils.deprecation import MiddlewareMixin
from django.core.cache import cache
from django.conf import settings
from user_agents import parse
from .models import VisitorSession, PageView
import logging

logger = logging.getLogger(__name__)


class AnalyticsMiddleware(MiddlewareMixin):
    """Middleware for tracking visit analytics"""
    
    # Exclude service URLs from analytics
    EXCLUDED_PATHS = [
        r'^/admin/',
        r'^/[a-z]{2}/admin/',
        r'^/gramm/',
        r'^/[a-z]{2}/gramm/',
        r'^/static/',
        r'^/media/',
        r'^/favicon\.ico$',
        r'^/robots\.txt$',
        r'^/sitemap\.xml$',
        r'^/health/$',
        r'^/api/',
    ]
    
    # Exclude bots
    BOT_PATTERNS = [
        'bot', 'crawler', 'spider', 'scraper', 'facebook', 'twitter',
        'google', 'bing', 'yahoo', 'yandex', 'baidu', 'duckduckgo'
    ]
    
    def __init__(self, get_response):
        self.get_response = get_response
        self.excluded_regex = [re.compile(pattern) for pattern in self.EXCLUDED_PATHS]
        super().__init__(get_response)
    
    def process_request(self, request):
        """Process incoming request"""
        # Check if analytics is enabled
        if not getattr(settings, 'ANALYTICS_ENABLED', True):
            return None
            
        # Exclude service paths
        if self._should_exclude_path(request.path):
            return None
            
        # Get visitor data
        visitor_data = self._extract_visitor_data(request)
        
        # Check if this is a bot
        if visitor_data['device_type'] == 'bot':
            return None
            
        # Save data in request for further use
        request.analytics_data = visitor_data
        
        return None
    
    def process_response(self, request, response):
        """Process response"""
        # Check if analytics data exists
        if not hasattr(request, 'analytics_data'):
            return response
            
        # Record only successful responses
        if response.status_code >= 400:
            return response
            
        try:
            self._record_visit(request, response)
        except Exception as e:
            logger.error(f"Analytics error: {e}")

        # Set lightweight analytics cookie only if analytics consent given
        # Check for consent cookie header sent from frontend
        consent_cookie = request.COOKIES.get('mw_analytics_consent')
        analytics_allowed = consent_cookie == '1'
        
        if hasattr(request, '_set_mv_sid') and analytics_allowed:
            response.set_cookie(
                'mv_sid', request._set_mv_sid,
                max_age=60 * 60 * 24 * 30,
                path='/',
                secure=False,  # behind CF tunnel; can be toggled via SECURE in prod
                httponly=False,  # readable by client if needed for future features
                samesite='Lax',
            )
        # Always set a flag cookie indicating consent status was checked (for frontend)
        response.set_cookie(
            'mw_consent_checked', '1',
            max_age=60 * 60 * 24 * 365,
            path='/',
            secure=False,
            httponly=False,
            samesite='Lax',
        )

        return response
    
    def _should_exclude_path(self, path):
        """Checks if path should be excluded from analytics"""
        return any(regex.match(path) for regex in self.excluded_regex)
    
    def _extract_visitor_data(self, request):
        """Extracts visitor data without forcing Django session creation.
        Uses lightweight first-party cookie 'mv_sid' for analytics-only session id.
        """
        user_agent_string = request.META.get('HTTP_USER_AGENT', '')
        user_agent = parse(user_agent_string)

        # Determine device type
        device_type = 'unknown'
        if self._is_bot(user_agent_string):
            device_type = 'bot'
        elif user_agent.is_mobile:
            device_type = 'mobile'
        elif user_agent.is_tablet:
            device_type = 'tablet'
        elif user_agent.is_pc:
            device_type = 'desktop'

        # Get IP address
        ip_address = self._get_client_ip(request)

        # Lightweight analytics session id via cookie to avoid DB writes
        sid = request.COOKIES.get('mv_sid')
        if not sid:
            # Generate short, opaque id; mark to set on response
            import secrets
            sid = secrets.token_urlsafe(16)
            request._set_mv_sid = sid

        return {
            'session_id': sid,
            'ip_address': ip_address,
            'user_agent': user_agent_string,
            'device_type': device_type,
            'browser': user_agent.browser.family,
            'os': user_agent.os.family,
            'referrer': request.META.get('HTTP_REFERER', ''),
        }
    
    def _is_bot(self, user_agent_string):
        """Checks if user agent is a bot"""
        user_agent_lower = user_agent_string.lower()
        return any(bot_pattern in user_agent_lower for bot_pattern in self.BOT_PATTERNS)
    
    def _get_client_ip(self, request):
        """Gets client IP address"""
        cf_ip = (request.META.get('HTTP_CF_CONNECTING_IP') or '').strip()
        if cf_ip:
            return cf_ip

        true_client_ip = (request.META.get('HTTP_TRUE_CLIENT_IP') or '').strip()
        if true_client_ip:
            return true_client_ip

        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            return x_forwarded_for.split(',')[0].strip()

        return request.META.get('REMOTE_ADDR')
    
    def _record_visit(self, request, response):
        """Records visit to database"""
        visitor_data = request.analytics_data
        
        # Get or create visitor session
        session, created = VisitorSession.objects.get_or_create(
            session_id=visitor_data['session_id'],
            defaults={
                'ip_address': visitor_data['ip_address'],
                'user_agent': visitor_data['user_agent'],
                'device_type': visitor_data['device_type'],
                'browser': visitor_data['browser'],
                'os': visitor_data['os'],
                'is_unique': True,
                'is_bot': visitor_data['device_type'] == 'bot',
            }
        )

        is_bot = visitor_data['device_type'] == 'bot'

        # Update session metadata
        update_fields = []
        session.last_visit = timezone.now()
        update_fields.append('last_visit')
        if is_bot and not session.is_bot:
            session.is_bot = True
            update_fields.append('is_bot')
        if update_fields:
            session.save(update_fields=update_fields)

        if is_bot:
            return

        if not created:
            # Check if this is a unique visitor (by IP in last 24 hours)
            yesterday = timezone.now() - timedelta(days=1)
            existing_unique = VisitorSession.objects.filter(
                ip_address=visitor_data['ip_address'],
                first_visit__gte=yesterday,
                is_unique=True
            ).exclude(id=session.id).exists()

            if existing_unique and session.is_unique:
                session.is_unique = False
                session.save(update_fields=['is_unique'])

        # Record page view
        # 1) Before creating a new PageView, update time_on_page of the previous one (same session)
        try:
            prev = PageView.objects.filter(session=session).order_by('-timestamp').first()
            if prev:
                now = timezone.now()
                delta = int((now - prev.timestamp).total_seconds())
                # Clamp to sane bounds: 1s..30min to avoid anomalies
                if delta < 1:
                    delta = 1
                elif delta > 1800:
                    delta = 1800
                if prev.time_on_page != delta:
                    prev.time_on_page = delta
                    prev.save(update_fields=['time_on_page'])
        except Exception:
            # Never break response due to analytics
            pass

        # 2) Create a new PageView for current request
        # Truncate page_title to model max_length (200) to avoid DB errors
        title = (self._extract_page_title(response) or '')
        if len(title) > 200:
            title = title[:200]
        page_view = PageView.objects.create(
            session=session,
            url=request.path,
            page_title=title,
            referrer=visitor_data['referrer'],
        )
        
        # Update cache for quick access to statistics
        self._update_cache_stats(session, page_view)
    
    def _extract_page_title(self, response):
        """Extracts page title from HTML"""
        if response.get('Content-Type', '').startswith('text/html'):
            try:
                content = response.content.decode('utf-8')
                title_match = re.search(r'<title[^>]*>([^<]+)</title>', content, re.IGNORECASE)
                if title_match:
                    return title_match.group(1).strip()
            except:
                pass
        return ''
    
    def _update_cache_stats(self, session, page_view):
        """Updates cached statistics"""
        today = timezone.now().date()
        cache_key = f'analytics_daily_{today}'
        
        # Get current statistics from cache
        daily_stats = cache.get(cache_key, {
            'unique_visitors': set(),
            'total_visitors': 0,
            'page_views': 0,
        })
        
        # Update statistics
        if session.is_unique:
            daily_stats['unique_visitors'].add(session.ip_address)
        daily_stats['total_visitors'] += 1
        daily_stats['page_views'] += 1
        
        # Save to cache for 25 hours
        cache.set(cache_key, daily_stats, 60 * 60 * 25)
