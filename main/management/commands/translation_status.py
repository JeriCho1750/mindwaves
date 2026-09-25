from django.core.management.base import BaseCommand
from django.conf import settings
from main.models import SiteText, SiteTextTranslation, ContentTranslation, ArticlePost, UsefulResource
from main.services.translation_service import remaining_budget, get_spent_chars


class Command(BaseCommand):
    help = "Check translation progress and status"

    def handle(self, *args, **options):
        # Get all languages
        all_langs = [code for code, _ in getattr(settings, "LANGUAGES", [("en", "English")]) if code != "en"]
        
        self.stdout.write(self.style.SUCCESS("🌊 MindWaves Translation Status"))
        self.stdout.write("=" * 60)
        
        # Budget info
        self.stdout.write(f"💰 Budget remaining: {remaining_budget():,} chars")
        self.stdout.write(f"💰 Budget used today: {get_spent_chars():,} chars")
        self.stdout.write("")
        
        # Site texts progress
        self.stdout.write(self.style.SUCCESS("📝 Site Texts (Engine/UI/SEO)"))
        self.stdout.write("-" * 40)
        
        total_site_texts = SiteText.objects.count()
        for lang in all_langs:
            translated = SiteTextTranslation.objects.filter(lang=lang).count()
            progress = (translated / total_site_texts * 100) if total_site_texts > 0 else 0
            status = "✅" if progress >= 100 else "🔄" if progress > 0 else "⏸️"
            self.stdout.write(f"{status} {lang.upper()}: {translated}/{total_site_texts} ({progress:.1f}%)")
        
        self.stdout.write("")
        
        # Resources progress
        self.stdout.write(self.style.SUCCESS("🔗 Resources"))
        self.stdout.write("-" * 40)
        
        total_resources = UsefulResource.objects.count()
        resource_fields = ["title", "description", "seo_title", "seo_description", "seo_keywords"]
        
        for lang in all_langs:
            translated_resources = 0
            for resource in UsefulResource.objects.all():
                fields_translated = ContentTranslation.objects.filter(
                    model="usefulresource", 
                    object_id=resource.id, 
                    lang=lang,
                    field__in=resource_fields
                ).count()
                if fields_translated >= len(resource_fields):  # All fields translated
                    translated_resources += 1
            
            progress = (translated_resources / total_resources * 100) if total_resources > 0 else 0
            status = "✅" if progress >= 100 else "🔄" if progress > 0 else "⏸️"
            self.stdout.write(f"{status} {lang.upper()}: {translated_resources}/{total_resources} ({progress:.1f}%)")
        
        self.stdout.write("")
        
        # Articles progress
        self.stdout.write(self.style.SUCCESS("📰 Articles"))
        self.stdout.write("-" * 40)
        
        total_articles = ArticlePost.objects.count()
        article_fields = ["title", "excerpt", "seo_title", "seo_description", "seo_keywords"]
        
        for lang in all_langs:
            translated_articles = 0
            for article in ArticlePost.objects.all():
                fields_translated = ContentTranslation.objects.filter(
                    model="articlepost", 
                    object_id=article.id, 
                    lang=lang,
                    field__in=article_fields
                ).count()
                if fields_translated >= len(article_fields):  # All fields translated
                    translated_articles += 1
            
            progress = (translated_articles / total_articles * 100) if total_articles > 0 else 0
            status = "✅" if progress >= 100 else "🔄" if progress > 0 else "⏸️"
            self.stdout.write(f"{status} {lang.upper()}: {translated_articles}/{total_articles} ({progress:.1f}%)")
        
        self.stdout.write("")
        self.stdout.write("Legend: ✅ Complete | 🔄 In Progress | ⏸️ Not Started")
