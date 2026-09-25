from django.db import models
from django.db.models.signals import post_delete, pre_save, post_save
from django.dispatch import receiver
import random
import os
import secrets
from django.utils import timezone
import re
from django.core.cache import cache
from io import BytesIO
from PIL import Image
from django.conf import settings


def strip_image_metadata(field_file) -> None:
    """Re-save an ImageField file to strip EXIF/XMP metadata.
    Operates in-place. If image can't be processed, silently skips.
    """
    try:
        if not field_file:
            return
        path = field_file.path if hasattr(field_file, 'path') else None
        if not path or not os.path.exists(path):
            return
        with Image.open(path) as img:
            img_format = img.format or 'JPEG'
            data = list(img.getdata()) if hasattr(img, 'getdata') else None
            # Create a new Image to drop metadata
            img_no_exif = Image.new(img.mode, img.size)
            if data is not None:
                img_no_exif.putdata(data)
            else:
                img_no_exif = img.copy()
            # Ensure RGB for JPEG/WebP when possible
            if img_format in ('JPEG', 'JPG') and img_no_exif.mode in ('RGBA', 'P'):
                img_no_exif = img_no_exif.convert('RGB')
            # Save back without EXIF
            buf = BytesIO()
            save_kwargs = {}
            if img_format in ('JPEG', 'JPG'):
                save_kwargs.update({'optimize': True, 'quality': 90})
            elif img_format == 'WEBP':
                save_kwargs.update({'method': 6, 'quality': 90})
            img_no_exif.save(buf, format=img_format, **save_kwargs)
            with open(path, 'wb') as f:
                f.write(buf.getvalue())
    except Exception:
        # Best-effort; skip on any error
        pass

class Category(models.Model):
    name = models.CharField(max_length=64, unique=True)
    slug = models.SlugField(max_length=64, unique=True)

    def __str__(self):
        return self.name

class BackgroundImage(models.Model):
    title = models.CharField(max_length=200)
    image = models.ImageField(upload_to='backgrounds/')
    blur_intensity = models.IntegerField(default=5, help_text="Blur intensity (0-20)")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title

    class Meta:
        ordering = ['-created_at']
    
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        try:
            if self.image:
                strip_image_metadata(self.image)
        except Exception:
            pass

class QuoteImage(models.Model):
    title = models.CharField(max_length=200)
    image = models.ImageField(upload_to='quote_images/')
    quote_text = models.TextField()
    quote_author = models.CharField(max_length=200, blank=True)
    font_family = models.CharField(
        max_length=100,
        default='serif',
        choices=[
            ('serif', 'Serif'),
            ('sans-serif', 'Sans Serif'),
            ('cursive', 'Cursive'),
            ('monospace', 'Monospace'),
            ('Georgia, serif', 'Georgia'),
            ('Arial, sans-serif', 'Arial'),
            ('Helvetica, sans-serif', 'Helvetica'),
            ('"Times New Roman", serif', 'Times New Roman'),
        ]
    )
    font_size = models.IntegerField(default=24, help_text="Font size in pixels")
    text_color = models.CharField(
        max_length=7,
        default='#333333',
        help_text="Hex color code (e.g., #333333)"
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.title} - {self.quote_text[:30]}..."

    @classmethod
    def get_random_quote_image(cls):
        active_quotes = cls.objects.filter(is_active=True)
        if active_quotes.exists():
            return random.choice(active_quotes)
        return None

    class Meta:
        ordering = ['-created_at']
        verbose_name = "Quote with Image"
        verbose_name_plural = "Quotes with Images"
    
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        try:
            if self.image:
                strip_image_metadata(self.image)
        except Exception:
            pass

class GalleryImage(models.Model):
    title = models.CharField(max_length=200)
    image = models.ImageField(upload_to='gallery/')
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    order = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title

    class Meta:
        ordering = ['order', '-created_at']

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        try:
            if self.image:
                strip_image_metadata(self.image)
        except Exception:
            pass

class VideoCategory(models.Model):
    name = models.CharField(max_length=64, unique=True)
    slug = models.SlugField(max_length=64, unique=True)

    def __str__(self):
        return self.name

class YouTubeCategory(models.Model):
    name = models.CharField(max_length=64, unique=True)
    slug = models.SlugField(max_length=64, unique=True)

    def __str__(self):
        return self.name

class Video(models.Model):
    title = models.CharField(max_length=200)
    video_file = models.FileField(upload_to='videos/')
    thumbnail = models.ImageField(upload_to='video_thumbnails/', blank=True)
    description = models.TextField(blank=True)
    # Short meta fields for SEO
    seo_description = models.CharField(max_length=300, blank=True, default='')
    seo_title = models.CharField(max_length=255, blank=True, default='')
    seo_keywords = models.CharField(max_length=300, blank=True, default='')
    is_active = models.BooleanField(default=True)
    order = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    categories = models.ManyToManyField('VideoCategory', blank=True, related_name='videos')

    def save(self, *args, **kwargs):
        # Ensure the upload_to directory for thumbnails exists
        if self.thumbnail and hasattr(self.thumbnail, 'name'):
            thumb_dir = os.path.join(self.thumbnail.storage.location, 'video_thumbnails')
            os.makedirs(thumb_dir, exist_ok=True)
        super().save(*args, **kwargs)
        try:
            if self.thumbnail:
                strip_image_metadata(self.thumbnail)
        except Exception:
            pass

    def __str__(self):
        return self.title

    def restore_thumbnail(self):
        """Restores thumbnail by matching the file name (without extension) with a file in media/video_thumbnails/"""
        import os
        from django.conf import settings
        if not self.thumbnail:
            base = os.path.splitext(os.path.basename(self.video_file.name))[0]
            thumbs_dir = os.path.join(settings.MEDIA_ROOT, 'video_thumbnails')
            for ext in ['.jpg', '.jpeg', '.png', '.webp']:
                thumb_path = os.path.join(thumbs_dir, base + ext)
                if os.path.exists(thumb_path):
                    self.thumbnail = f'video_thumbnails/{base}{ext}'
                    self.save()
                    break

    class Meta:
        ordering = ['order', '-created_at']

# ===== File cleanup for Video files (delete from storage) =====
@receiver(post_delete, sender=Video)
def _video_post_delete_cleanup(sender, instance, **kwargs):
    """Ensure files are removed from storage when a Video is deleted (also works for admin bulk delete)."""
    try:
        for f in [getattr(instance, 'video_file', None), getattr(instance, 'thumbnail', None)]:
            if f and getattr(f, 'name', None):
                storage = f.storage
                if storage and storage.exists(f.name):
                    storage.delete(f.name)
    except Exception:
        # Best-effort; never break delete
        pass

@receiver(pre_save, sender=Video)
def _video_pre_save_delete_replaced_files(sender, instance, **kwargs):
    """If file fields are changed/replaced, remove old files from storage to avoid orphans."""
    if not instance.pk:
        return
    try:
        old = Video.objects.get(pk=instance.pk)
    except Video.DoesNotExist:
        return
    try:
        for field_name in ['video_file', 'thumbnail']:
            old_f = getattr(old, field_name, None)
            new_f = getattr(instance, field_name, None)
            old_name = getattr(old_f, 'name', None)
            new_name = getattr(new_f, 'name', None)
            if old_name and old_name != new_name:
                storage = old_f.storage
                if storage and storage.exists(old_name):
                    storage.delete(old_name)
    except Exception:
        # Best-effort
        pass

class AboutPage(models.Model):
    title = models.CharField(max_length=200, default="About Me")
    content = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = "About Page"
        verbose_name_plural = "About Page"

YOUTUBE_CATEGORIES = [
    ("chill", "Chill Music"),
    ("meditation", "Meditation Music"),
    ("study", "Study/Focus Music"),
    ("classical", "Classical Music"),
    ("lecture", "Lectures/Science Films"),
    ("other", "Other"),
]

class FeaturedYouTubeVideo(models.Model):
    title = models.CharField(max_length=255, blank=True)
    youtube_url = models.URLField(unique=True)
    preview_url = models.URLField(blank=True)
    manual_thumbnail = models.ImageField(upload_to='youtube_thumbnails/', blank=True, null=True)
    categories = models.ManyToManyField('YouTubeCategory', blank=True, related_name='youtube_videos')
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    def get_preview_url(self):
        if self.manual_thumbnail:
            return self.manual_thumbnail.url
        return self.preview_url

    def save(self, *args, **kwargs):
        video_id = self.extract_youtube_id(self.youtube_url)
        if video_id:
            self.preview_url = f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg"
        super().save(*args, **kwargs)
        try:
            if self.manual_thumbnail:
                strip_image_metadata(self.manual_thumbnail)
        except Exception:
            pass

    @staticmethod
    def extract_youtube_id(url):
        """Extract YouTube video ID from various YouTube URL formats"""
        if not url:
            return None
            
        # Handle different YouTube URL formats
        patterns = [
            r'(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/|youtube\.com\/v\/|youtube\.com\/live\/)([\w-]{11})',
            r'youtube\.com\/watch\?.*v=([\w-]{11})',
            r'youtu\.be\/([\w-]{11})',
            r'youtube\.com\/embed\/([\w-]{11})',
            r'youtube\.com\/v\/([\w-]{11})',
            r'youtube\.com\/live\/([\w-]{11})'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        
        # Fallback for /live/ links
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            if parsed.path.startswith('/live/'):
                return parsed.path.split('/live/')[1][:11]
        except:
            pass
            
        return None

    def get_embed_url(self):
        """Get YouTube embed URL for the video"""
        video_id = self.extract_youtube_id(self.youtube_url)
        if video_id:
            return f"https://www.youtube-nocookie.com/embed/{video_id}"
        return None

    def get_embed_url_with_params(self, autoplay=1, rel=0, modestbranding=1):
        """Get YouTube embed URL with additional parameters"""
        video_id = self.extract_youtube_id(self.youtube_url)
        if video_id:
            # Updated parameters for 2026 - modestbranding is deprecated
            params = f"autoplay={autoplay}&rel={rel}&playsinline=1&enablejsapi=1&fs=1&cc_load_policy=1"
            return f"https://www.youtube-nocookie.com/embed/{video_id}?{params}"
        return None

    def __str__(self):
        return self.title or self.youtube_url

class TiredPage(models.Model):
    content = models.TextField("Description for the Tired page", blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Tired Page ({self.updated_at.strftime('%Y-%m-%d %H:%M') if self.updated_at else 'No date'})"

class TiredFeedback(models.Model):
    email = models.EmailField("Email", blank=True)
    message = models.TextField("Message")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Feedback from {self.email or 'Anonymous'}"


class UsefulResource(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    url = models.URLField(max_length=500)
    image = models.ImageField(upload_to='useful_resources/', blank=True, null=True)
    related_test = models.ForeignKey('InteractiveTest', on_delete=models.SET_NULL, null=True, blank=True, related_name='related_resources', help_text="Optional interactive test to display for this resource.")
    tags = models.CharField(max_length=300, blank=True, help_text="Comma-separated tags for SEO and filtering")
    seo_title = models.CharField(max_length=255, blank=True, help_text="Custom SEO title (optional)")
    seo_description = models.CharField(max_length=300, blank=True, help_text="SEO meta description (optional)")
    seo_keywords = models.CharField(max_length=300, blank=True, help_text="SEO keywords, comma-separated (optional)")
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['order', '-created_at']
        verbose_name = "Useful Resource"
        verbose_name_plural = "Useful Resources"

    def __str__(self):
        return self.title


# ===== SITE TEXT TRANSLATIONS (DB-backed) =====

class SiteText(models.Model):
    """Registry of site text keys used in templates.
    Stores default English text; translations are in SiteTextTranslation.
    """
    key = models.SlugField(max_length=200, unique=True, help_text="Unique key, e.g. home.intro.title")
    default_en = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Site Text Key"
        verbose_name_plural = "Site Text Keys"

    def __str__(self) -> str:
        return self.key


class SiteTextTranslation(models.Model):
    site_text = models.ForeignKey(SiteText, on_delete=models.CASCADE, related_name='translations')
    lang = models.CharField(max_length=10, db_index=True)
    text = models.TextField()
    ai_generated = models.BooleanField(default=False)
    verified = models.BooleanField(default=False)
    # When locked=True, management commands must never alter or delete this row
    locked = models.BooleanField(default=False, help_text="Do not auto-update or delete (manually edited)")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("site_text", "lang")
        indexes = [
            models.Index(fields=["lang"]),
        ]
        verbose_name = "Site Text Translation"
        verbose_name_plural = "Site Text Translations"

    def __str__(self) -> str:
        return f"{self.site_text.key} [{self.lang}]"


# ===== CONTENT TRANSLATIONS (NEW) =====

class ContentTranslation(models.Model):
    """Generic content translation bucket for any model field."""
    model = models.CharField(max_length=100, db_index=True)
    object_id = models.PositiveIntegerField(db_index=True)
    field = models.CharField(max_length=100, db_index=True)
    lang = models.CharField(max_length=10, db_index=True)

    text = models.TextField()
    is_ai = models.BooleanField(default=True)
    verified = models.BooleanField(default=False)
    # When locked=True, management commands must never alter or delete this row
    locked = models.BooleanField(default=False, help_text="Do not auto-update or delete (manually edited)")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("model", "object_id", "field", "lang")
        indexes = [
            models.Index(fields=["model", "object_id"]),
            models.Index(fields=["lang", "verified"]),
        ]
        verbose_name = "Content Translation"
        verbose_name_plural = "Content Translations"

    def __str__(self):
        return f"{self.model}:{self.object_id}:{self.field}[{self.lang}]"

    # --- Cache invalidation for template tag 'trans_field' ---
    def _cache_keys(self):
        # Keys used by trans_field: ct:{model}:{obj_id}:{field}:{lang}:{u|v}
        base = f"ct:{self.model}:{self.object_id}:{self.field}:{self.lang}:"
        return [base + 'u', base + 'v']

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Bust both verified/unverified cache entries
        for k in self._cache_keys():
            cache.delete(k)

    def delete(self, *args, **kwargs):
        keys = self._cache_keys()
        super().delete(*args, **kwargs)
        for k in keys:
            cache.delete(k)


class TranslationCache(models.Model):
    """DB cache for heavy translations to reduce hits to external APIs."""
    key = models.CharField(max_length=255, unique=True)
    lang = models.CharField(max_length=10, db_index=True)
    value = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Translation Cache"
        verbose_name_plural = "Translation Cache"


class Glossary(models.Model):
    name = models.CharField(max_length=100, unique=True)
    source_lang = models.CharField(max_length=10, default='en')
    target_lang = models.CharField(max_length=10)
    deepl_glossary_id = models.CharField(max_length=64, blank=True, help_text="ID in DeepL")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('source_lang', 'target_lang', 'name')
        verbose_name = "Glossary"
        verbose_name_plural = "Glossaries"

    def __str__(self):
        return f"{self.name} ({self.source_lang}->{self.target_lang})"


class GlossaryEntry(models.Model):
    glossary = models.ForeignKey(Glossary, related_name='entries', on_delete=models.CASCADE)
    source_term = models.CharField(max_length=200)
    target_term = models.CharField(max_length=200)

    class Meta:
        unique_together = ('glossary', 'source_term')
        verbose_name = "Glossary Entry"
        verbose_name_plural = "Glossary Entries"

    def __str__(self):
        return f"{self.source_term} -> {self.target_term}"


class StateGlossaryEntry(models.Model):
    """Model for Glossary of States (SEO-focused definitions)"""
    term = models.CharField(max_length=200, unique=True)
    slug = models.SlugField(max_length=220, unique=True)
    definition = models.TextField(help_text="The core definition of the state")
    detailed_content = models.TextField(help_text="Detailed neurobiological/psychological explanation (HTML allowed)", blank=True)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # SEO fields
    seo_title = models.CharField(max_length=255, blank=True)
    seo_description = models.CharField(max_length=300, blank=True)
    seo_keywords = models.CharField(max_length=300, blank=True, help_text="Comma-separated keywords")

    class Meta:
        verbose_name = "State Glossary Entry"
        verbose_name_plural = "State Glossary Entries"
        ordering = ['term']

    def __str__(self):
        return self.term

    def get_default_seo_title(self):
        return f"{self.term} | Glossary of States | MindWaves"


# ===== ANALYTICS MODELS =====

class VisitorSession(models.Model):
    """Model for tracking visitor sessions"""
    session_id = models.CharField(max_length=40, unique=True, db_index=True)
    ip_address = models.GenericIPAddressField()
    user_agent = models.TextField()
    first_visit = models.DateTimeField(default=timezone.now)
    last_visit = models.DateTimeField(default=timezone.now)
    is_unique = models.BooleanField(default=True)  # Unique visitor
    country = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, blank=True)
    device_type = models.CharField(max_length=20, choices=[
        ('desktop', 'Desktop'),
        ('mobile', 'Mobile'),
        ('tablet', 'Tablet'),
        ('bot', 'Bot'),
        ('unknown', 'Unknown')
    ], default='unknown')
    browser = models.CharField(max_length=50, blank=True)
    os = models.CharField(max_length=50, blank=True)
    is_bot = models.BooleanField(default=False, db_index=True)
    
    class Meta:
        db_table = 'analytics_visitor_session'
        indexes = [
            models.Index(fields=['first_visit']),
            models.Index(fields=['last_visit']),
            models.Index(fields=['is_unique']),
            models.Index(fields=['is_bot']),
        ]
        verbose_name = "Visitor Session"
        verbose_name_plural = "Visitor Sessions"

    def __str__(self):
        return f"Session {self.session_id[:8]} - {self.ip_address}"

# ... (rest of the code remains the same)

class PageView(models.Model):
    """Model for storing individual page views"""
    session = models.ForeignKey(VisitorSession, on_delete=models.CASCADE, related_name='page_views')
    url = models.CharField(max_length=500)
    page_title = models.CharField(max_length=200, blank=True)
    referrer = models.CharField(max_length=500, blank=True)
    timestamp = models.DateTimeField(default=timezone.now)
    time_on_page = models.IntegerField(default=0)

    class Meta:
        db_table = 'analytics_page_view'
        verbose_name = "Page View"
        verbose_name_plural = "Page Views"
        indexes = [
            models.Index(fields=['timestamp']),
            models.Index(fields=['url']),
        ]

    def __str__(self):
        return f"{self.url} ({self.timestamp:%Y-%m-%d %H:%M})"


class DailyStats(models.Model):
    """Model for storing daily statistics"""
    date = models.DateField(unique=True, db_index=True)
    unique_visitors = models.IntegerField(default=0)
    total_visitors = models.IntegerField(default=0)
    page_views = models.IntegerField(default=0)
    bounce_rate = models.FloatField(default=0.0)  # Bounce rate percentage
    avg_session_duration = models.IntegerField(default=0)
    top_pages = models.JSONField(default=dict)
    top_referrers = models.JSONField(default=dict)
    device_breakdown = models.JSONField(default=dict)
    browser_breakdown = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'analytics_daily_stats'
        ordering = ['-date']
        verbose_name = "Daily Analytics"
        verbose_name_plural = "Daily Analytics"

    def __str__(self):
        return f"Stats for {self.date}"
    
    @classmethod
    def calculate_daily_stats(cls, date=None):
        """Calculates daily statistics"""
        from datetime import datetime, timedelta
        from django.db.models import Count, Avg, Sum
        from django.core.cache import cache
        from django.utils import timezone
        
        if date is None:
            date = timezone.now().date()
            
        # Check cache
        cache_key = f'daily_stats_{date}'
        cached_stats = cache.get(cache_key)
        if cached_stats:
            return cached_stats
            
        # Calculate statistics with timezone-aware datetime
        start_date = timezone.make_aware(datetime.combine(date, datetime.min.time()))
        end_date = start_date + timedelta(days=1)
        
        sessions = VisitorSession.objects.filter(
            first_visit__gte=start_date,
            first_visit__lt=end_date,
            is_bot=False,
        )
        
        page_views = PageView.objects.filter(
            timestamp__gte=start_date,
            timestamp__lt=end_date,
            session__is_bot=False,
        )
        
        unique_visitors = sessions.filter(is_unique=True).count()
        total_visitors = sessions.count()
        total_page_views = page_views.count()
        
        # Bounce rate
        single_page_sessions = sessions.annotate(
            page_count=Count('page_views')
        ).filter(page_count=1).count()
        
        bounce_rate = (single_page_sessions / total_visitors * 100) if total_visitors > 0 else 0
        
        # Average session duration
        session_durations = []
        try:
            pv_rows = (
                PageView.objects
                .filter(
                    session__in=sessions,
                    session__is_bot=False,
                )
                .values('session_id')
                .annotate(total_time=Sum('time_on_page'))
            )
            pv_time_by_session = {row['session_id']: int(row['total_time'] or 0) for row in pv_rows}
        except Exception:
            pv_time_by_session = {}

        for session in sessions:
            pv_sum = int(pv_time_by_session.get(session.id) or 0)
            if pv_sum > 0:
                session_durations.append(pv_sum)
            else:
                duration = session.last_visit - session.first_visit
                session_durations.append(max(0, int(duration.total_seconds())))

        avg_session_duration = int(sum(session_durations) / len(session_durations)) if session_durations else 0
        
        # Top pages
        top_pages = dict(
            page_views.values('url').annotate(
                count=Count('id')
            ).order_by('-count')[:10].values_list('url', 'count')
        )
        
        # Top traffic sources
        top_referrers = dict(
            page_views.exclude(referrer='').values('referrer').annotate(
                count=Count('id')
            ).order_by('-count')[:10].values_list('referrer', 'count')
        )
        
        # Device breakdown
        device_breakdown = dict(
            sessions.values('device_type').annotate(
                count=Count('id')
            ).values_list('device_type', 'count')
        )
        
        # Browser breakdown
        browser_breakdown = dict(
            sessions.values('browser').annotate(
                count=Count('id')
            ).order_by('-count')[:10].values_list('browser', 'count')
        )
        
        stats = {
            'date': date,
            'unique_visitors': unique_visitors,
            'total_visitors': total_visitors,
            'page_views': total_page_views,
            'bounce_rate': round(bounce_rate, 2),
            'avg_session_duration': avg_session_duration,
            'top_pages': top_pages,
            'top_referrers': top_referrers,
            'device_breakdown': device_breakdown,
            'browser_breakdown': browser_breakdown,
        }
        
        # Cache for 1 hour
        cache.set(cache_key, stats, 3600)
        return stats
    
    @classmethod
    def save_daily_stats(cls, date=None):
        """Saves daily statistics to database"""
        from datetime import timedelta
        
        if date is None:
            date = timezone.now().date() - timedelta(days=1)
            
        stats = cls.calculate_daily_stats(date)
        
        daily_stat, created = cls.objects.get_or_create(
            date=date,
            defaults={
                'unique_visitors': stats['unique_visitors'],
                'total_visitors': stats['total_visitors'],
                'page_views': stats['page_views'],
                'bounce_rate': stats['bounce_rate'],
                'avg_session_duration': stats['avg_session_duration'],
                'top_pages': stats['top_pages'],
                'top_referrers': stats['top_referrers'],
                'device_breakdown': stats['device_breakdown'],
                'browser_breakdown': stats['browser_breakdown'],
            }
        )
        
        if not created:
            # Update existing record
            daily_stat.unique_visitors = stats['unique_visitors']
            daily_stat.total_visitors = stats['total_visitors']
            daily_stat.page_views = stats['page_views']
            daily_stat.bounce_rate = stats['bounce_rate']
            daily_stat.avg_session_duration = stats['avg_session_duration']
            daily_stat.top_pages = stats['top_pages']
            daily_stat.top_referrers = stats['top_referrers']
            daily_stat.device_breakdown = stats['device_breakdown']
            daily_stat.browser_breakdown = stats['browser_breakdown']
            daily_stat.save()
        
        return daily_stat


class TelegramReport(models.Model):
    """Model for tracking sent Telegram reports"""
    report_type = models.CharField(max_length=20, choices=[
        ('daily', 'Daily Report'),
        ('weekly', 'Weekly Report'),
        ('monthly', 'Monthly Report'),
    ])
    report_date = models.DateField()
    sent_at = models.DateTimeField(default=timezone.now)
    message_id = models.CharField(max_length=50, blank=True)
    success = models.BooleanField(default=True)
    error_message = models.TextField(blank=True)
    
    class Meta:
        db_table = 'analytics_telegram_report'
        unique_together = ['report_type', 'report_date']
        ordering = ['-sent_at']
        verbose_name = "Telegram Report"
        verbose_name_plural = "Telegram Reports"

    def __str__(self):
        return f"{self.report_type} report for {self.report_date}"


# ===== BLOG MODELS =====

class ArticleCategory(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=110, unique=True)

    class Meta:
        verbose_name = "Article Category"
        verbose_name_plural = "Article Categories"
        ordering = ["name"]

    def __str__(self):
        return self.name


class ArticlePost(models.Model):
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    def delete(self, *args, **kwargs):
        # Cascade delete translations from ContentTranslation
        ContentTranslation.objects.filter(model='articlepost', object_id=self.pk).delete()
        super().delete(*args, **kwargs)

    cover_image = models.ImageField(upload_to='articles/', blank=True, null=True)
    cover_alt = models.CharField(max_length=255, blank=True, default='', help_text="Alt text for cover image (accessibility/SEO)")
    cover_caption = models.CharField(max_length=300, blank=True, default='', help_text="Optional caption shown under cover image")
    cover_credit = models.CharField(max_length=200, blank=True, default='', help_text="Photo credit/author (optional)")
    cover_source_url = models.URLField(blank=True, default='', help_text="Source URL for the cover image (optional)")
    excerpt = models.CharField(max_length=300, blank=True, help_text="Short summary for listings and SEO")
    content = models.TextField(help_text="Article content (plain text or simple HTML)")
    faq = models.JSONField(blank=True, default=list, help_text="Optional FAQ items as a list of objects: [{\"q\": ..., \"a\": ...}]")
    categories = models.ManyToManyField('ArticleCategory', related_name='articles', blank=True)
    is_published = models.BooleanField(default=True)
    published_at = models.DateTimeField(null=True, blank=True, default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    rating_sum = models.PositiveIntegerField(default=0)
    rating_count = models.PositiveIntegerField(default=0)

    @property
    def rating_avg(self):
        if self.rating_count == 0:
            return 0.0
        return round(self.rating_sum / self.rating_count, 2)

    related_test = models.ForeignKey('InteractiveTest', on_delete=models.SET_NULL, null=True, blank=True, related_name='related_articles', help_text="Optional interactive test to display at the end of the article.")

    # Basic SEO fields (optional)
    seo_title = models.CharField(max_length=255, blank=True)
    seo_description = models.CharField(max_length=300, blank=True)
    seo_keywords = models.CharField(max_length=300, blank=True, help_text="Comma-separated keywords")

    class Meta:
        ordering = ['-published_at', '-created_at']
        verbose_name = "Article"
        verbose_name_plural = "Articles"

    def __str__(self):
        return self.title

    def get_default_seo_title(self):
        return f"{self.title} | MindWaves"

    def get_default_seo_description(self):
        if self.seo_description:
            return self.seo_description
        if self.excerpt:
            return self.excerpt[:300]
        # Fallback to first 300 chars of content without line breaks


class ArticleRating(models.Model):
    article = models.ForeignKey('ArticlePost', on_delete=models.CASCADE, related_name='ratings')
    anon_id = models.CharField(max_length=64, db_index=True)
    value = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['article', 'anon_id'], name='uniq_article_anon_rating'),
        ]


class InteractiveTest(models.Model):
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)

    cover_image = models.ImageField(upload_to='tests/', blank=True, null=True)
    cover_alt = models.CharField(max_length=255, blank=True, default='', help_text="Alt text for cover image (accessibility/SEO)")

    excerpt = models.CharField(max_length=300, blank=True, help_text="Short summary for listings and SEO")
    intro = models.TextField(blank=True, default='', help_text="Optional intro shown above questions (plain text or simple HTML)")

    is_published = models.BooleanField(default=True)
    order = models.IntegerField(default=0)
    
    # Result settings
    max_results_to_show = models.PositiveSmallIntegerField(default=2, help_text="Number of top axes to show as 'Primary', 'Secondary', etc.")
    show_all_scores = models.BooleanField(default=True, help_text="Show full breakdown of scores for all axes.")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    seo_title = models.CharField(max_length=255, blank=True)
    seo_description = models.CharField(max_length=300, blank=True)
    seo_keywords = models.CharField(max_length=300, blank=True, help_text="Comma-separated keywords")

    class Meta:
        ordering = ['order', '-created_at']
        verbose_name = "Interactive Test"
        verbose_name_plural = "Interactive Tests"

    def __str__(self):
        return self.title

    def get_default_seo_title(self):
        return f"{self.title} | MindWaves"

    def get_default_seo_description(self):
        if self.seo_description:
            return self.seo_description
        if self.excerpt:
            return self.excerpt[:300]
        return (self.intro or '').replace('\n', ' ')[:300]


class InteractiveTestAxis(models.Model):
    test = models.ForeignKey('InteractiveTest', on_delete=models.CASCADE, related_name='axes')
    key = models.SlugField(max_length=64, help_text="Result key (e.g., words, time, avoidance)")
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True, default='', help_text="Shown in results (plain text or simple HTML)")
    order = models.IntegerField(default=0)

    class Meta:
        unique_together = ['test', 'key']
        ordering = ['order', 'key']
        verbose_name = "Test Axis"
        verbose_name_plural = "Test Axes"

    def __str__(self):
        return f"{self.test.slug}:{self.key}"


class InteractiveTestQuestion(models.Model):
    TYPE_CHOICES = [
        ('likert_1_5', 'Likert 1-5'),
    ]

    test = models.ForeignKey('InteractiveTest', on_delete=models.CASCADE, related_name='questions')
    order = models.IntegerField(default=0)
    text = models.TextField()
    qtype = models.CharField(max_length=24, choices=TYPE_CHOICES, default='likert_1_5')

    # Example: {"words": 1, "time": 0.5}
    weights = models.JSONField(default=dict, blank=True, help_text='JSON map of axis->weight.')
    reverse = models.BooleanField(default=False, help_text='If enabled, answer values are reversed (1<->5).')

    class Meta:
        ordering = ['order', 'id']
        verbose_name = "Test Question"
        verbose_name_plural = "Test Questions"

    def __str__(self):
        return f"{self.test.slug} Q{self.order}"


class NewsletterSubscriber(models.Model):
    LANG_CHOICES = [
        ('en', 'English'), ('de', 'Deutsch'), ('es', 'Español'), ('fr', 'Français'),
        ('it', 'Italiano'), ('nl', 'Nederlands'), ('pl', 'Polski'), ('pt', 'Português'), ('uk', 'Українська'),
    ]
    email = models.EmailField(unique=True, db_index=True)
    lang = models.CharField(max_length=2, choices=LANG_CHOICES, default='en')
    confirm_token = models.CharField(max_length=64, unique=True, db_index=True)
    unsub_token = models.CharField(max_length=64, unique=True, db_index=True)
    is_confirmed = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    brevo_id = models.CharField(max_length=32, blank=True, db_index=True)
    brevo_synced = models.DateTimeField(null=True, blank=True)
    subscribed_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    unsubscribed_at = models.DateTimeField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    
    class Meta:
        ordering = ['-subscribed_at']
        verbose_name = "Newsletter Subscriber"
        verbose_name_plural = "Newsletter Subscribers"
    
    def __str__(self):
        return f"{self.email} ({'confirmed' if self.is_confirmed else 'pending'})"
    
    def save(self, *args, **kwargs):
        if not self.confirm_token:
            self.confirm_token = secrets.token_urlsafe(32)
        if not self.unsub_token:
            self.unsub_token = secrets.token_urlsafe(32)
        super().save(*args, **kwargs)
    
    def confirm(self):
        self.is_confirmed = True
        self.confirmed_at = timezone.now()
        self.save(update_fields=['is_confirmed', 'confirmed_at'])
    
    def unsubscribe(self):
        self.is_active = False
        self.unsubscribed_at = timezone.now()
        self.save(update_fields=['is_active', 'unsubscribed_at'])
    
    def get_confirm_url(self, request=None):
        return f"https://mindwaves.live/newsletter/confirm/{self.confirm_token}/"
    
    def get_unsub_url(self, request=None):
        return f"https://mindwaves.live/newsletter/unsubscribe/{self.unsub_token}/"


class GuideAsset(models.Model):
    """Singleton for 7 Days to Calm PDFs and modal settings."""
    pdf_en = models.FileField(upload_to='guides/pdf/', blank=True, null=True)
    pdf_de = models.FileField(upload_to='guides/pdf/', blank=True, null=True)
    pdf_es = models.FileField(upload_to='guides/pdf/', blank=True, null=True)
    pdf_fr = models.FileField(upload_to='guides/pdf/', blank=True, null=True)
    pdf_it = models.FileField(upload_to='guides/pdf/', blank=True, null=True)
    pdf_nl = models.FileField(upload_to='guides/pdf/', blank=True, null=True)
    pdf_pl = models.FileField(upload_to='guides/pdf/', blank=True, null=True)
    pdf_pt = models.FileField(upload_to='guides/pdf/', blank=True, null=True)
    pdf_uk = models.FileField(upload_to='guides/pdf/', blank=True, null=True)
    modal_enabled = models.BooleanField(default=True)
    MODAL_DELAY_CHOICES = [(i, f"{i}s") for i in range(0, 31, 5)]
    modal_delay_seconds = models.PositiveSmallIntegerField(default=0, choices=MODAL_DELAY_CHOICES)
    modal_show_on_pages = models.TextField(
        blank=True,
        default='home,video_gallery,youtube_favorites,useful_resources,articles,tired,about,support',
        help_text="URL names where modal shows. Empty = all pages except excluded. Comma-separated: home,article_list"
    )
    modal_exclude_pages = models.TextField(
        blank=True,
        default='guide_7days',
        help_text="URL names where modal NEVER shows. Comma-separated: game,video_detail"
    )
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Guide Assets (PDFs & Modal)"
        verbose_name_plural = "Guide Assets (PDFs & Modal)"
    
    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
    
    @classmethod
    def get_instance(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
    
    def get_pdf_url(self, lang='en'):
        field = getattr(self, f'pdf_{lang}', None)
        if field and field.name:
            return field.url
        return None
    
    def _get_pages_list(self, field_value):
        """Parse comma-separated page names into clean list."""
        if not field_value:
            return []
        return [p.strip() for p in field_value.split(',') if p.strip()]
    
    def should_show_modal_on(self, url_name):
        """Check if modal should show on given URL name."""
        if not self.modal_enabled:
            return False
        
        exclude_list = self._get_pages_list(self.modal_exclude_pages)
        if url_name in exclude_list:
            return False
        
        show_list = self._get_pages_list(self.modal_show_on_pages)
        if show_list:
            return url_name in show_list
        
        return True
    
    def __str__(self):
        return f"Guide Assets (updated: {self.updated_at:%Y-%m-%d})"