from django.contrib.sitemaps import Sitemap
from django.urls import reverse
from django.utils import timezone
from datetime import datetime
from django.conf import settings
from main.models import BackgroundImage, QuoteImage, GalleryImage, Video, UsefulResource, ArticlePost, InteractiveTest

# Get all supported languages
ALL_LANGUAGES = [lang[0] for lang in settings.LANGUAGES]

class BackgroundImageSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.6
    i18n = True
    
    def items(self):
        return BackgroundImage.objects.filter(is_active=True).order_by('-created_at')
    
    def lastmod(self, obj):
        return obj.created_at
    
    def location(self, obj):
        return reverse('main:background_detail', args=[obj.pk])

class QuoteImageSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.8
    i18n = True
    
    def items(self):
        return QuoteImage.objects.filter(is_active=True).order_by('-created_at')
    
    def lastmod(self, obj):
        return obj.created_at
    
    def location(self, obj):
        return reverse('main:quote_detail', args=[obj.pk])

class GalleryImageSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.7
    i18n = True
    
    def items(self):
        return GalleryImage.objects.filter(is_active=True).order_by('-created_at')
    
    def lastmod(self, obj):
        return obj.created_at
    
    def location(self, obj):
        return reverse('main:gallery_detail', args=[obj.pk])

class VideoSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.8
    i18n = True
    
    def items(self):
        return Video.objects.filter(is_active=True).order_by('-created_at')
    
    def lastmod(self, obj):
        return obj.created_at
    
    def location(self, obj):
        return reverse('main:video_detail', args=[obj.pk])

class ArticleSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.7
    i18n = True  # Enable built-in Django i18n support for hreflang tags
    
    def items(self):
        return ArticlePost.objects.filter(is_published=True).order_by('-updated_at')
    
    def lastmod(self, obj):
        return obj.updated_at
    
    def location(self, obj):
        return reverse('main:article_detail', args=[obj.slug])

class UsefulResourceSitemap(Sitemap):
    changefreq = "monthly"
    priority = 0.7
    i18n = True
    
    def items(self):
        return UsefulResource.objects.filter(is_active=True).order_by('-updated_at')
    
    def lastmod(self, obj):
        return obj.updated_at
    
    def location(self, obj):
        return reverse('main:useful_resource_detail', args=[obj.pk])


class InteractiveTestSitemap(Sitemap):
    changefreq = "monthly"
    priority = 0.8
    i18n = True

    def items(self):
        return InteractiveTest.objects.filter(is_published=True).order_by('-updated_at')

    def lastmod(self, obj):
        return obj.updated_at

    def location(self, obj):
        return reverse('main:quiz', args=[obj.slug])

class StaticViewSitemap(Sitemap):
    priority = 0.5
    changefreq = 'monthly'
    i18n = True
    
    def items(self):
        return ['tired', 'useful_resources', 'video_gallery', 'about', 'youtube_favorites', 'articles', 'game:index']
    
    def lastmod(self, item):
        # Use a fixed date (project launch or similar) for static pages to avoid constant re-indexing
        return datetime(2025, 1, 1, tzinfo=timezone.get_current_timezone())
    
    def location(self, item):
        if ':' in item:
            return reverse(item)
        return reverse(f'main:{item}')