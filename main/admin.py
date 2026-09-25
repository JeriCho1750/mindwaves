from django.contrib import admin
from django.contrib.admin import AdminSite
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User, Group
from .models import BackgroundImage, QuoteImage, GalleryImage, Video, AboutPage, FeaturedYouTubeVideo, Category, TiredPage, TiredFeedback, UsefulResource, VideoCategory, YouTubeCategory, VisitorSession, PageView, DailyStats, TelegramReport, ArticlePost, ArticleCategory, ArticleRating, SiteText, SiteTextTranslation, ContentTranslation, TranslationCache, InteractiveTest, InteractiveTestAxis, InteractiveTestQuestion, StateGlossaryEntry
from .models import Glossary, GlossaryEntry, NewsletterSubscriber, GuideAsset
from django.urls import path, reverse, get_resolver
from django.shortcuts import render, redirect
from django.contrib import messages
from .forms import BulkVideoUploadForm, BulkQuoteUploadForm
import os
from django.utils.html import format_html
from django.utils.text import slugify
import difflib
from django import forms
from django_ckeditor_5.widgets import CKEditor5Widget
from django.conf import settings
from django.db import transaction
from django.db import IntegrityError
import requests
from django.core.cache import cache
from django.contrib.admin.sites import AlreadyRegistered

# ===== SETTINGS FOR TRANSLATIONS (targets) =====
TRANSLATION_LANGS = ["de", "fr", "es", "it", "pt", "nl", "pl", "uk"]  # no 'ru'
ARTICLE_FIELDS = ["title", "excerpt", "content"]
RESOURCE_FIELDS = ["title", "description"]

# ===== Translation helper using HuggingFace service =====

from main.services.translation_service import translate_text as hf_translate

def translate_text_en(text: str, target_lang: str):
    """Translate English text to target_lang using HuggingFace service.
    Returns None if budget exhausted or provider unavailable.
    """
    if not text or target_lang == 'en':
        return text
    
    result = hf_translate(text, src="en", tgt=target_lang)
    return result

# ===== CUSTOM ADMIN SITE CONFIGURATION =====

class MindWavesAdminSite(AdminSite):
    site_header = '🌊 MindWaves Admin'
    site_title = 'MindWaves'
    index_title = 'Content Management System'
    enable_nav_sidebar = True

    class Media:
        css = {
            'all': ('admin/css/mindwaves_admin.css',)
        }
    
    def get_app_list(self, request, app_label=None):
        """Custom app list: add sections, icons and meaningful ordering"""
        app_list = super().get_app_list(request, app_label)

        hidden_model_keys = {
            # Legacy DeepL glossary models (technical), hide to avoid confusion with the public glossary of terms
            'glossary',
            'glossaryentry',
        }

        section_order = {
            'Pages': 5,
            'Articles': 10,
            'Videos': 20,
            'Tests': 25,
            'Media': 30,
            'Taxonomy': 40,
            'Translations': 50,
            'Interaction': 60,
            'Analytics': 70,
            'Auth': 80,
            'Other': 999,
        }

        # Section mapping for ordering/icons
        section_by_model = {
            # Pages (Top priority)
            'aboutpage': ('Pages', '📄'),
            'tiredpage': ('Pages', '😴'),

            # Articles
            'articlepost': ('Articles', '📝'),
            'articlecategory': ('Articles', '🗂️'),

            # Videos
            'video': ('Videos', '🎥'),
            'videocategory': ('Videos', '📁'),
            'featuredyoutubevideo': ('Videos', '📺'),
            'youtubecategory': ('Videos', '📂'),

            # Tests
            'interactivetest': ('Tests', '🧪'),
            'interactivetestaxis': ('Tests', '📈'),
            'interactivetestquestion': ('Tests', '📊'),

            # Content (Other)
            'usefulresource': ('Content', '🔗'),

            # Media
            'backgroundimage': ('Media', '🖼️'),
            'quoteimage': ('Media', '💬'),

            # Taxonomies
            'articlecategory': ('Taxonomy', '🗂️'),
            'videocategory': ('Taxonomy', '📁'),
            'youtubecategory': ('Taxonomy', '📂'),
            'stateglossaryentry': ('Taxonomy', '📖'),

            # Translations
            'sitetext': ('Translations', '🌐'),
            'sitetexttranslation': ('Translations', '🌐'),
            'contenttranslation': ('Translations', '🌐'),
            'translationcache': ('Translations', '💾'),

            # Interaction
            'tiredfeedback': ('Interaction', '🗨️'),
            'telegramreport': ('Interaction', '📬'),

            # Newsletter
            'newslettersubscriber': ('Newsletter', '📧'),
            'visitorsession': ('Analytics', '👤'),
            'pageview': ('Analytics', '📈'),
            'dailystats': ('Analytics', '📊'),
            
            # Auth
            'user': ('Auth', '👥'),
            'group': ('Auth', '🛡️'),
        }
        
        for app in app_list:
            # Handle all apps, not just 'main'
            for model in app['models']:
                model_key = model['object_name'].lower()

                if model_key in hidden_model_keys:
                    continue

                # Rename the public glossary model to match expected menu naming
                if model_key == 'stateglossaryentry':
                    model['name'] = 'Glossary'

                if model_key in section_by_model:
                    section, icon = section_by_model[model_key]
                    if not model['name'].startswith(icon):
                        model['name'] = f"{icon} {model['name']}"
                    model['section_name'] = section
                else:
                    model['section_name'] = 'Other'

            # Remove hidden models from the menu (DeepL technical glossary)
            app['models'] = [m for m in app['models'] if m['object_name'].lower() not in hidden_model_keys]

            # Group models by section
            grouped_models = {}
            for model in app['models']:
                section = model.get('section_name', 'Other')
                if section not in grouped_models:
                    grouped_models[section] = []
                grouped_models[section].append(model)

            # Reconstruct models list with virtual section headers
            new_models = []
            sorted_sections = sorted(grouped_models.keys(), key=lambda s: section_order.get(s, 999))
            
            for section in sorted_sections:
                # Header row (simulated as a non-clickable model for standard admin templates)
                # Note: This is a hack for standard Django admin templates without custom HTML
                # It will show up in the list, but won't have a link.
                models_in_section = grouped_models[section]
                # Sort models within section by name
                models_in_section.sort(key=lambda x: x['name'])
                new_models.extend(models_in_section)
            
            app['models'] = new_models

        # Sort apps: MAIN first, then AUTH, then others
        def _app_sort_key(app):
            label = (app.get('app_label') or '').lower()
            if label == 'main':
                return (0, app.get('name', ''))
            if label == 'auth':
                return (1, app.get('name', ''))
            return (2, app.get('name', ''))

        app_list.sort(key=_app_sort_key)

        return app_list

# Replace default admin site
admin_site = MindWavesAdminSite(name='mindwaves_admin')


def _safe_register(site: AdminSite, model, admin_class=None):
    try:
        if admin_class is None:
            site.register(model)
        else:
            site.register(model, admin_class)
    except AlreadyRegistered:
        return

class BackgroundImageAdmin(admin.ModelAdmin):
    list_display = ['title', 'blur_intensity', 'is_active', 'updated_at']
    list_filter = ['is_active', 'created_at']
    search_fields = ['title']
    list_editable = ['blur_intensity', 'is_active']


class QuoteImageAdmin(admin.ModelAdmin):
    list_display = ['title', 'quote_preview', 'quote_author', 'font_family', 'font_size', 'text_color', 'is_active']
    list_filter = ['font_family', 'is_active', 'created_at']
    search_fields = ['title', 'quote_text', 'quote_author']
    list_editable = ['font_family', 'font_size', 'text_color', 'is_active']
    change_list_template = "admin/main/quoteimage_changelist.html"

    fieldsets = (
        ('Image', {
            'fields': ('title', 'image')
        }),
        ('Quote Content', {
            'fields': ('quote_text', 'quote_author')
        }),
        ('Style Settings', {
            'fields': ('font_family', 'font_size', 'text_color')
        }),
        ('Status', {
            'fields': ('is_active',)
        }),
    )

    def quote_preview(self, obj):
        return f"{obj.quote_text[:50]}..."

    quote_preview.short_description = 'Quote Preview'
    
    def _attach_image_to_quote(self, quote, image_filename, image_map, item_identifier, errors):
        """Helper method to attach image to quote object"""
        if image_filename and image_filename in image_map:
            quote.image.save(image_filename, image_map[image_filename], save=False)
            return True
        elif image_filename:
            # Try to find file with case-insensitive matching
            found_file = None
            for uploaded_name, uploaded_file in image_map.items():
                if uploaded_name.lower() == image_filename.lower():
                    found_file = uploaded_file
                    break
            
            if found_file:
                quote.image.save(image_filename, found_file, save=False)
                return True
            else:
                print(f"DEBUG: Looking for '{image_filename}' in available files: {list(image_map.keys())}")
                available_files = ", ".join(list(image_map.keys())[:5])  # Show first 5 files
                if len(image_map) > 5:
                    available_files += f" and {len(image_map) - 5} more"
                errors.append(f"{item_identifier}: Image file '{image_filename}' not found. Available files: {available_files}")
                return False
        return True
    
    def _validate_quote_data(self, title, quote_text, item_identifier, errors):
        """Validate required quote fields"""
        if not title or not title.strip():
            errors.append(f"{item_identifier}: Title is required")
            return False
        if not quote_text or not quote_text.strip():
            errors.append(f"{item_identifier}: Quote text is required")
            return False
        return True
    
    def _parse_csv_line(self, line, line_num, default_values):
        """Safely parse CSV line with proper error handling"""
        try:
            # Split by | and clean up
            parts = [part.strip().strip('"') for part in line.split('|')]
            
            if len(parts) < 2:
                return None, f"Line {line_num}: Insufficient data (need at least title and quote text)"
            
            # Safe parsing with defaults
            data = {
                'title': parts[0].strip(),
                'quote_text': parts[1].strip(),
                'author': parts[2].strip() if len(parts) > 2 else '',
                'font_family': parts[3].strip() if len(parts) > 3 and parts[3].strip() else default_values['font_family'],
                'text_color': parts[5].strip() if len(parts) > 5 and parts[5].strip() else default_values['text_color'],
                'image_filename': parts[6].strip() if len(parts) > 6 else None
            }
            
            # Safe font_size parsing
            try:
                data['font_size'] = int(parts[4]) if len(parts) > 4 and parts[4].strip() else default_values['font_size']
            except (ValueError, IndexError):
                data['font_size'] = default_values['font_size']
                
            return data, None
            
        except Exception as e:
            return None, f"Line {line_num}: Parsing error - {str(e)}"

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path('bulk_upload/', self.admin_site.admin_view(self.bulk_upload_view), name='main_quote_bulk_upload'),
            path('fix_images/', self.admin_site.admin_view(self.fix_images_view), name='main_quote_fix_images'),
        ]
        return custom_urls + urls

    def bulk_upload_view(self, request):
        if request.method == 'POST':
            form = BulkQuoteUploadForm(request.POST)
            if form.is_valid():
                # Check if file was uploaded
                quote_file = request.FILES.get('quote_file')
                if quote_file:
                    # Read file content with improved encoding handling
                    try:
                        file_content = quote_file.read().decode('utf-8', errors='replace')
                        quote_data = file_content
                        # Determine format from file extension
                        file_name = quote_file.name.lower()
                        if file_name.endswith('.json'):
                            data_format = 'json'
                        elif file_name.endswith('.csv'):
                            data_format = 'csv'
                        else:
                            messages.error(request, "File must be .json or .csv format")
                            return redirect('admin:main_quoteimage_changelist')
                    except UnicodeDecodeError:
                        messages.error(request, "File encoding error. Please use UTF-8 encoding.")
                        return redirect('admin:main_quoteimage_changelist')
                else:
                    quote_data = form.cleaned_data['quote_data']
                    data_format = form.cleaned_data['data_format']
                    
                    # Check if either file or data is provided
                    if not quote_data.strip():
                        messages.error(request, "Please either upload a file or enter quote data manually.")
                        return redirect('admin:main_quoteimage_changelist')
                
                image_files = request.FILES.getlist('image_files') if 'image_files' in request.FILES else []
                default_font_family = form.cleaned_data['default_font_family']
                default_font_size = form.cleaned_data['default_font_size']
                default_text_color = form.cleaned_data['default_text_color']
                set_all_active = form.cleaned_data['set_all_active']
                
                # Create a mapping of image filenames to file objects
                image_map = {}
                for image_file in image_files:
                    image_map[image_file.name] = image_file
                
                # Debug: Log uploaded image filenames
                print(f"DEBUG: Uploaded image files: {list(image_map.keys())}")
                
                added, errors = 0, []
                
                try:
                    if data_format == 'json':
                        import json
                        quotes_list = json.loads(quote_data)
                        
                        # Validate JSON structure
                        if not isinstance(quotes_list, list):
                            messages.error(request, "JSON data must be an array of objects")
                            return redirect('admin:main_quoteimage_changelist')
                        
                        for item_num, item in enumerate(quotes_list, 1):
                            try:
                                title = item.get('title', '')
                                quote_text = item.get('quote_text', '')
                                
                                # Validate required fields
                                if not self._validate_quote_data(title, quote_text, f"Item {item_num}", errors):
                                    continue
                                
                                author = item.get('author', '')
                                font_family = item.get('font_family', default_font_family)
                                font_size = item.get('font_size', default_font_size)
                                text_color = item.get('text_color', default_text_color)
                                image_filename = item.get('image_filename')
                                
                                # Create quote object
                                quote = QuoteImage(
                                    title=title,
                                    quote_text=quote_text,
                                    quote_author=author,
                                    font_family=font_family,
                                    font_size=font_size,
                                    text_color=text_color,
                                    is_active=set_all_active
                                )
                                
                                # Attach image if provided
                                if not self._attach_image_to_quote(quote, image_filename, image_map, f"Item {item_num}", errors):
                                    # If image not found, set quote as inactive
                                    quote.is_active = False
                                    quote.save()
                                    added += 1
                                    continue
                                
                                quote.save()
                                added += 1
                                
                            except Exception as e:
                                errors.append(f"Item {item_num}: {str(e)}")
                    
                    elif data_format == 'csv':
                        lines = quote_data.strip().split('\n')
                        default_values = {
                            'font_family': default_font_family,
                            'font_size': default_font_size,
                            'text_color': default_text_color
                        }
                        
                        for line_num, line in enumerate(lines, 1):
                            if not line.strip():
                                continue
                            
                            # Parse CSV line using helper method
                            data, error = self._parse_csv_line(line, line_num, default_values)
                            if error:
                                errors.append(error)
                                continue
                            
                            try:
                                # Validate required fields
                                if not self._validate_quote_data(data['title'], data['quote_text'], f"Line {line_num}", errors):
                                    continue
                                
                                # Create quote object
                                quote = QuoteImage(
                                    title=data['title'],
                                    quote_text=data['quote_text'],
                                    quote_author=data['author'],
                                    font_family=data['font_family'],
                                    font_size=data['font_size'],
                                    text_color=data['text_color'],
                                    is_active=set_all_active
                                )
                                
                                # Attach image if provided
                                if not self._attach_image_to_quote(quote, data['image_filename'], image_map, f"Line {line_num}", errors):
                                    # If image not found, set quote as inactive
                                    quote.is_active = False
                                    quote.save()
                                    added += 1
                                    continue
                                
                                quote.save()
                                added += 1
                                
                            except Exception as e:
                                errors.append(f"Line {line_num}: {str(e)}")
                
                except json.JSONDecodeError as e:
                    messages.error(request, f"JSON parsing error: {str(e)}")
                    return redirect('admin:main_quoteimage_changelist')
                except Exception as e:
                    errors.append(f"General error: {str(e)}")
                
                if added > 0:
                    # Count active and inactive quotes
                    active_count = QuoteImage.objects.filter(is_active=True).count()
                    inactive_count = QuoteImage.objects.filter(is_active=False).count()
                    messages.success(request, f"Successfully added {added} quotes! Active: {active_count}, Inactive: {inactive_count}")
                if errors:
                    for error in errors[:10]:
                        messages.error(request, error)
                    if len(errors) > 10:
                        messages.error(request, f"... and {len(errors) - 10} more errors")
                
                return redirect('admin:main_quoteimage_changelist')
        else:
            form = BulkQuoteUploadForm()
        
        context = {
            'form': form,
            'title': 'Bulk Upload Quotes',
            'opts': self.model._meta,
        }
        return render(request, 'admin/main/bulk_quote_upload.html', context)
    
    def fix_images_view(self, request):
        """View to fix quotes without images by uploading missing images"""
        if request.method == 'POST':
            image_files = request.FILES.getlist('image_files') if 'image_files' in request.FILES else []
            
            if not image_files:
                messages.error(request, "Please select image files to upload.")
                return redirect('admin:main_quoteimage_changelist')
            
            # Create a mapping of image filenames to file objects
            image_map = {}
            for image_file in image_files:
                image_map[image_file.name] = image_file
            
            # Find quotes without images
            quotes_without_images = QuoteImage.objects.filter(image='')
            fixed_count = 0
            
            for quote in quotes_without_images:
                # Try to find matching image by title or quote text
                quote_title_lower = quote.title.lower()
                quote_text_lower = quote.quote_text.lower()
                
                for image_name, image_file in image_map.items():
                    image_name_lower = image_name.lower()
                    
                    # Check if image name contains quote title or part of quote text
                    if (quote_title_lower in image_name_lower or 
                        any(word in image_name_lower for word in quote_text_lower.split()[:3])):
                        
                        quote.image.save(image_name, image_file, save=False)
                        quote.is_active = True
                        quote.save()
                        fixed_count += 1
                        break
            
            if fixed_count > 0:
                messages.success(request, f"Fixed {fixed_count} quotes with images!")
            else:
                messages.warning(request, "No matching images found for quotes without images.")
            
            return redirect('admin:main_quoteimage_changelist')
        
        # Get quotes without images for display
        quotes_without_images = QuoteImage.objects.filter(image='')
        
        context = {
            'quotes_without_images': quotes_without_images,
            'title': 'Fix Quotes Without Images',
            'opts': self.model._meta,
        }
        return render(request, 'admin/main/fix_images.html', context)


# ===== GLOSSARIES ADMIN =====

class GlossaryEntryInline(admin.TabularInline):
    model = GlossaryEntry
    extra = 0
    fields = ("source_term", "target_term")
    show_change_link = False

@admin.register(StateGlossaryEntry, site=admin_site)
class StateGlossaryEntryAdmin(admin.ModelAdmin):
    list_display = ("term", "is_published", "updated_at")
    list_filter = ("is_published",)
    search_fields = ("term", "definition")
    prepopulated_fields = {"slug": ("term",)}
    change_form_template = "admin/main/stateglossaryentry/change_form.html"
    fieldsets = (
        (None, {"fields": ("term", "slug", "definition", "detailed_content", "is_published")}),
        ("SEO", {"fields": ("seo_title", "seo_description", "seo_keywords")}),
    )

    actions = ["translate_selected", "translate_selected_light"]

    def _get_lang(self, request) -> str:
        return (request.GET.get('lang') or 'en').strip().lower() or 'en'

    def _translation_langs(self):
        return ['en'] + list(TRANSLATION_LANGS)

    def _translatable_fields(self):
        return ["term", "definition", "detailed_content", "seo_title", "seo_description", "seo_keywords"]

    def get_prepopulated_fields(self, request, obj=None):
        if self._get_lang(request) != 'en':
            return {}
        return super().get_prepopulated_fields(request, obj=obj)

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj=obj) or [])
        lang = self._get_lang(request)
        if lang == 'en':
            return tuple(ro)

        translatable = set(self._translatable_fields())
        for f in self.model._meta.fields:
            if f.name not in translatable and f.name not in ro:
                ro.append(f.name)
        if 'slug' not in ro:
            ro.append('slug')
        return tuple(ro)

    def get_form(self, request, obj=None, change=False, **kwargs):
        base_form = super().get_form(request, obj=obj, change=change, **kwargs)
        lang = self._get_lang(request)
        if lang == 'en' or not obj or not getattr(obj, 'pk', None):
            return base_form

        translatable = self._translatable_fields()
        existing = {
            ct.field: ct.text
            for ct in ContentTranslation.objects.filter(
                model='stateglossaryentry',
                object_id=obj.pk,
                field__in=translatable,
                lang=lang,
            )
        }

        class TranslatedForm(base_form):
            def __init__(self2, *args, **kwargs2):
                super().__init__(*args, **kwargs2)
                if self2.is_bound:
                    return
                for field in translatable:
                    if field not in self2.fields:
                        continue
                    val = existing.get(field, getattr(obj, field, ''))
                    self2.initial[field] = val

        return TranslatedForm

    def save_model(self, request, obj, form, change):
        lang = self._get_lang(request)
        translatable = self._translatable_fields()

        if lang == 'en' or not obj.pk:
            super().save_model(request, obj, form, change)
            return

        original = self.model.objects.get(pk=obj.pk)
        for field in translatable:
            if hasattr(obj, field):
                setattr(obj, field, getattr(original, field))
        super().save_model(request, obj, form, change)

        for field in translatable:
            if field not in form.cleaned_data:
                continue
            text = (form.cleaned_data.get(field) or '').strip()
            if not text:
                continue
            ContentTranslation.objects.update_or_create(
                model='stateglossaryentry',
                object_id=obj.pk,
                field=field,
                lang=lang,
                defaults={
                    'text': text,
                    'is_ai': False,
                    'verified': True,
                    'locked': True,
                },
            )

    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        extra_context = extra_context or {}
        extra_context['mw_langs'] = self._translation_langs()
        extra_context['mw_current_lang'] = self._get_lang(request)
        extra_context['mw_object_id'] = object_id
        return super().changeform_view(request, object_id, form_url, extra_context=extra_context)

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context['mw_langs'] = self._translation_langs()
        extra_context['mw_current_lang'] = self._get_lang(request)
        extra_context['mw_object_id'] = None
        return super().changelist_view(request, extra_context=extra_context)

    @admin.action(description="🔄 Translate all fields (DeepL) - SLOW, use for 1-3 items")
    def translate_selected(self, request, queryset):
        """Full translation including detailed_content. WARNING: Slow for many items."""
        count = 0
        fields = ["term", "definition", "detailed_content", "seo_title", "seo_description"]
        
        for obj in queryset:
            for lang in TRANSLATION_LANGS:
                for field in fields:
                    val = getattr(obj, field, "")
                    if val:
                        translated = translate_text_en(val, lang)
                        if translated:
                            ContentTranslation.objects.update_or_create(
                                model="stateglossaryentry",
                                object_id=obj.pk,
                                field=field,
                                lang=lang,
                                defaults={"text": translated, "verified": False}
                            )
            count += 1
        
        self.message_user(request, f"✅ Processed {count} entries. Full translation including detailed content.")

    @admin.action(description="⚡ Translate short fields only (DeepL) - FAST")
    def translate_selected_light(self, request, queryset):
        """Lightweight translation - skips heavy detailed_content field. Safe for 10+ items."""
        count = 0
        fields = ["term", "definition", "seo_title", "seo_description"]  # No detailed_content!
        
        for obj in queryset:
            for lang in TRANSLATION_LANGS:
                for field in fields:
                    val = getattr(obj, field, "")
                    if val:
                        translated = translate_text_en(val, lang)
                        if translated:
                            ContentTranslation.objects.update_or_create(
                                model="stateglossaryentry",
                                object_id=obj.pk,
                                field=field,
                                lang=lang,
                                defaults={"text": translated, "verified": False}
                            )
            count += 1
        
        self.message_user(request, f"✅ Fast translation done for {count} entries. Skipped detailed content (translate manually or use full action).")

@admin.register(Glossary, site=admin_site)
class GlossaryAdmin(admin.ModelAdmin):
    list_display = ("name", "source_lang", "target_lang", "is_active", "deepl_glossary_id", "updated_at")
    list_filter = ("is_active", "source_lang", "target_lang")
    search_fields = ("name", "deepl_glossary_id")
    inlines = [GlossaryEntryInline]
    fieldsets = (
        (None, {"fields": ("name", "source_lang", "target_lang", "is_active")}),
        ("DeepL", {"fields": ("deepl_glossary_id",)}),
    )

    def has_add_permission(self, request):
        # Allow only a single glossary in the system
        if Glossary.objects.exists():
            return False
        return super().has_add_permission(request)


# GalleryImage removed from admin menu per user request
# (admin class definition removed)


# Category removed from admin menu per user request
# (admin class definition removed)


class VideoAdminForm(forms.ModelForm):
    class Meta:
        model = Video
        fields = '__all__'
    categories = forms.ModelMultipleChoiceField(
        queryset=VideoCategory.objects.all(),
        widget=admin.widgets.FilteredSelectMultiple('Categories', is_stacked=False),
        required=False
    )


class ArticleCategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "slug"]
    search_fields = ["name", "slug"]
    prepopulated_fields = {"slug": ("name",)}


class ArticlePostAdminForm(forms.ModelForm):
    content = forms.CharField(widget=CKEditor5Widget(config_name='article'))
    faq = forms.JSONField(required=False)

    class Meta:
        model = ArticlePost
        fields = '__all__'

    def clean_faq(self):
        faq = self.cleaned_data.get('faq')
        if faq in (None, ''):
            return []
        if not isinstance(faq, list):
            raise forms.ValidationError('FAQ must be a JSON list.')

        cleaned = []
        for idx, item in enumerate(faq, start=1):
            if not isinstance(item, dict):
                raise forms.ValidationError(f'FAQ item #{idx} must be a JSON object.')
            q = (item.get('q') or '').strip()
            a = (item.get('a') or '').strip()
            if not q or not a:
                raise forms.ValidationError(f'FAQ item #{idx} must have non-empty "q" and "a".')
            cleaned.append({'q': q, 'a': a})
        return cleaned


class ArticlePostAdmin(admin.ModelAdmin):
    form = ArticlePostAdminForm
    list_display = ["id", "title", "is_published", "published_at", "rating", "views"]
    list_filter = ["is_published", "published_at", "categories"]
    search_fields = ["title", "excerpt", "content", "seo_title", "seo_description", "seo_keywords"]
    prepopulated_fields = {"slug": ("title",)}
    change_form_template = "admin/main/articlepost/change_form.html"
    fieldsets = (
        (None, {
            'fields': (
                "title",
                "slug",
                "cover_image",
                "cover_alt",
                "cover_caption",
                "cover_credit",
                "cover_source_url",
                "excerpt",
                "content",
                "faq",
                "categories",
                "related_test",
                "is_published",
                "published_at",
            )
        }),
        ("SEO", {
            'fields': ("seo_title", "seo_description", "seo_keywords"),
            'classes': ("collapse",)
        }),
        ("Timestamps", {
            'fields': ("created_at", "updated_at"),
            'classes': ("collapse",)
        }),
    )
    readonly_fields = ("created_at", "updated_at")
    actions = ["generate_translation_stubs", "auto_translate_selected", "send_to_indexnow"]
    list_display_links = ("title",)

    class Media:
        js = ("admin/js/articlepost_faq_editor.js",)
        css = {"all": ("admin/css/mindwaves_admin.css",)}

    def get_urls(self):
        from django.http import JsonResponse
        urls = super().get_urls()

        def translation_task_status_view(request):
            key = (request.GET.get('key') or '').strip()
            if not key:
                return JsonResponse({'status': 'error', 'error': 'missing_key'}, status=400)
            data = cache.get(key)
            if not isinstance(data, dict):
                return JsonResponse({'status': 'unknown'})
            return JsonResponse(data)

        custom_urls = [
            path(
                'translation_task_status/',
                self.admin_site.admin_view(translation_task_status_view),
                name='main_articlepost_translation_task_status',
            ),
        ]
        return custom_urls + urls

    def _get_lang(self, request) -> str:
        return (request.GET.get('lang') or 'en').strip().lower() or 'en'

    def _translation_langs(self):
        return ['en'] + list(TRANSLATION_LANGS)

    def _translatable_fields(self):
        return [
            "title",
            "excerpt",
            "content",
            "faq",
            "seo_title",
            "seo_description",
            "seo_keywords",
            "cover_alt",
            "cover_caption",
            "cover_credit",
        ]

    def get_prepopulated_fields(self, request, obj=None):
        if self._get_lang(request) != 'en':
            return {}
        return super().get_prepopulated_fields(request, obj=obj)

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj=obj) or [])
        lang = self._get_lang(request)
        if lang == 'en':
            return tuple(ro)

        translatable = set(self._translatable_fields())
        for f in self.model._meta.fields:
            if f.name not in translatable and f.name not in ro:
                ro.append(f.name)
        if 'slug' not in ro:
            ro.append('slug')
        return tuple(ro)

    def get_form(self, request, obj=None, change=False, **kwargs):
        base_form = super().get_form(request, obj=obj, change=change, **kwargs)
        lang = self._get_lang(request)
        if lang == 'en' or not obj or not getattr(obj, 'pk', None):
            return base_form

        translatable = self._translatable_fields()
        existing = {
            ct.field: ct.text
            for ct in ContentTranslation.objects.filter(
                model='articlepost',
                object_id=obj.pk,
                field__in=translatable,
                lang=lang,
            )
        }

        class TranslatedForm(base_form):
            def __init__(self2, *args, **kwargs2):
                super().__init__(*args, **kwargs2)
                if self2.is_bound:
                    return
                for field in translatable:
                    if field not in self2.fields:
                        continue
                    val = existing.get(field, getattr(obj, field, ''))
                    # Parse JSON for FAQ field
                    if field == 'faq' and isinstance(val, str):
                        import json
                        try:
                            val = json.loads(val)
                        except json.JSONDecodeError:
                            val = []
                    self2.initial[field] = val

        return TranslatedForm

    def save_model(self, request, obj, form, change):
        lang = self._get_lang(request)
        translatable = self._translatable_fields()

        if lang == 'en' or not obj.pk:
            super().save_model(request, obj, form, change)
            return

        original = self.model.objects.get(pk=obj.pk)
        for field in translatable:
            if hasattr(obj, field):
                setattr(obj, field, getattr(original, field))
        super().save_model(request, obj, form, change)

        for field in translatable:
            if field not in form.cleaned_data:
                continue
            raw_value = form.cleaned_data.get(field)
            # Handle JSON fields (like FAQ) vs text fields
            if field == 'faq':
                import json
                if isinstance(raw_value, list):
                    text = json.dumps(raw_value, ensure_ascii=False)
                else:
                    text = (raw_value or '').strip() if raw_value else ''
            else:
                text = (raw_value or '').strip() if raw_value else ''
            if not text:
                continue
            ContentTranslation.objects.update_or_create(
                model='articlepost',
                object_id=obj.pk,
                field=field,
                lang=lang,
                defaults={
                    'text': text,
                    'is_ai': False,
                    'verified': True,
                    'locked': True,
                },
            )

    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        extra_context = extra_context or {}
        extra_context['mw_langs'] = self._translation_langs()
        extra_context['mw_current_lang'] = self._get_lang(request)
        extra_context['mw_object_id'] = object_id
        return super().changeform_view(request, object_id, form_url, extra_context=extra_context)

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context['mw_langs'] = self._translation_langs()
        extra_context['mw_current_lang'] = self._get_lang(request)
        extra_context['mw_object_id'] = None
        return super().changelist_view(request, extra_context=extra_context)

    def auto_translate_selected(self, request, queryset):
        from django.contrib import messages

        test_fields = ["title", "excerpt", "intro", "seo_title", "seo_description", "seo_keywords", "cover_alt"]
        axis_fields = ["title", "description"]
        question_fields = ["text"]

        created = updated = failed = 0

        for test in queryset:
            axes = list(InteractiveTestAxis.objects.filter(test=test))
            questions = list(InteractiveTestQuestion.objects.filter(test=test))

            for lang in TRANSLATION_LANGS:
                for field in test_fields:
                    src_text = getattr(test, field, '')
                    if not src_text:
                        continue
                    try:
                        translated = translate_text_en(src_text, lang)
                        if not translated:
                            failed += 1
                            continue
                        _, was_created = ContentTranslation.objects.update_or_create(
                            model='interactivetest', object_id=test.id, field=field, lang=lang,
                            defaults={'text': translated, 'is_ai': True, 'verified': False}
                        )
                        created += 1 if was_created else 0
                        updated += 0 if was_created else 1
                    except Exception:
                        failed += 1

                for axis in axes:
                    for field in axis_fields:
                        src_text = getattr(axis, field, '')
                        if not src_text:
                            continue
                        try:
                            translated = translate_text_en(src_text, lang)
                            if not translated:
                                failed += 1
                                continue
                            _, was_created = ContentTranslation.objects.update_or_create(
                                model='interactivetestaxis', object_id=axis.id, field=field, lang=lang,
                                defaults={'text': translated, 'is_ai': True, 'verified': False}
                            )
                            created += 1 if was_created else 0
                            updated += 0 if was_created else 1
                        except Exception:
                            failed += 1

                for q in questions:
                    for field in question_fields:
                        src_text = getattr(q, field, '')
                        if not src_text:
                            continue
                        try:
                            translated = translate_text_en(src_text, lang)
                            if not translated:
                                failed += 1
                                continue
                            _, was_created = ContentTranslation.objects.update_or_create(
                                model='interactivetestquestion', object_id=q.id, field=field, lang=lang,
                                defaults={'text': translated, 'is_ai': True, 'verified': False}
                            )
                            created += 1 if was_created else 0
                            updated += 0 if was_created else 1
                        except Exception:
                            failed += 1

        self.message_user(
            request,
            f"Auto-translated tests: +{created} created, {updated} updated, {failed} failed.",
            level=messages.INFO,
        )
    auto_translate_selected.short_description = "Auto-translate selected (Test + Axes + Questions)"

    def rating(self, obj):
        try:
            if not getattr(obj, 'rating_count', 0):
                return "0.00 (0)"
            avg = (getattr(obj, 'rating_sum', 0) / float(getattr(obj, 'rating_count', 0)))
            return f"{avg:.2f} ({obj.rating_count})"
        except Exception:
            return "0.00 (0)"
    rating.short_description = "Rating"

    def generate_translation_stubs(self, request, queryset):
        created, skipped = 0, 0
        for article in queryset:
            for lang in TRANSLATION_LANGS:
                for field in ARTICLE_FIELDS:
                    original = getattr(article, field, None)
                    if not original:
                        continue
                    obj, was_created = ContentTranslation.objects.get_or_create(
                        model='articlepost', object_id=article.id, field=field, lang=lang,
                        defaults={'text': original, 'is_ai': True, 'verified': False}
                    )
                    if was_created:
                        created += 1
                    else:
                        skipped += 1
        self.message_user(request, f"Created {created} stubs, skipped {skipped}.")
    generate_translation_stubs.short_description = "Generate translation stubs (copy EN)"

    def auto_translate_selected(self, request, queryset):
        import subprocess
        import sys
        from django.contrib import messages
        from django.utils.safestring import mark_safe

        ids = [str(obj.id) for obj in queryset]
        
        # Start the background process
        try:
            # Using nohup and redirecting output to allow the process to persist after the request ends
            log_path = f"/tmp/translate_{'_'.join(ids)}.log"
            status_key = f"tr:bg_status:{'_'.join(ids)}"
            manage_py = os.path.join(getattr(settings, 'BASE_DIR', ''), 'manage.py')
            if not os.path.exists(manage_py):
                manage_py = 'manage.py'
            with open(log_path, 'a', encoding='utf-8') as logf:
                subprocess.Popen(
                    [sys.executable, manage_py, 'background_translate', *ids],
                    cwd=getattr(settings, 'BASE_DIR', None) or None,
                    stdout=logf,
                    stderr=logf,
                    start_new_session=True,
                )
            
            self.message_user(
                request,
                mark_safe(
                    f"🚀 <b>Started background translation</b> for {len(ids)} article(s).<br/>"
                    f"It will take a few minutes. You can continue working; translations will appear automatically when finished."
                ),
                level=messages.SUCCESS
            )
            redirect_url = request.get_full_path()
            sep = '&' if ('?' in redirect_url) else '?'
            return redirect(f"{redirect_url}{sep}mw_tr_status={status_key}&mw_tr_log={os.path.basename(log_path)}")
        except Exception as e:
            self.message_user(request, f"Failed to start background task: {e}", level=messages.ERROR)

    auto_translate_selected.short_description = "Auto-translate selected (Background)"

    def send_to_indexnow(self, request, queryset):
        from django.core.management import call_command
        from django.contrib import messages
        from django.conf import settings

        if not getattr(settings, 'INDEXNOW_ENABLED', False):
            self.message_user(request, "IndexNow is disabled in settings.", level=messages.ERROR)
            return

        urls = []
        host = getattr(settings, 'INDEXNOW_HOST', 'mindwaves.live')
        
        for article in queryset:
            if not article.is_published:
                continue
            # Add all language versions
            for lang_code, _ in settings.LANGUAGES:
                url = f"https://{host}/{lang_code}/articles/{article.slug}/"
                urls.append(url)
        
        if not urls:
            self.message_user(request, "No published articles selected.", level=messages.WARNING)
            return

        try:
            call_command('ping_indexnow', *[f"--url={u}" for u in urls])
            self.message_user(request, f"Successfully submitted {len(urls)} URLs to IndexNow.")
        except Exception as e:
            self.message_user(request, f"IndexNow error: {e}", level=messages.ERROR)

    send_to_indexnow.short_description = "🚀 Send selected to IndexNow (Bing)"

    def view_translations(self, request, queryset):
        """View translations for selected articles"""
        ids = [obj.id for obj in queryset]
        url = f"{request.path}/translations/?ids={','.join(map(str, ids))}"
        return redirect(url)

    view_translations.short_description = "View translations"

    def views(self, obj):
        try:
            suffix = f"/articles/{obj.slug}/"
            return PageView.objects.filter(url__endswith=suffix).count()
        except Exception:
            return 0
    views.short_description = "Views"


class FeaturedYouTubeVideoAdminForm(forms.ModelForm):
    class Meta:
        model = FeaturedYouTubeVideo
        fields = '__all__'
    categories = forms.ModelMultipleChoiceField(
        queryset=YouTubeCategory.objects.all(),
        widget=admin.widgets.FilteredSelectMultiple('Categories', is_stacked=False),
        required=False
    )

class VideoAdmin(admin.ModelAdmin):
    form = VideoAdminForm
    list_display = ['title', 'order', 'is_active', 'created_at', 'thumbnail_tag', 'categories_list']
    list_filter = ['is_active', 'created_at', 'categories']
    search_fields = ['title', 'description']
    list_editable = ['order', 'is_active']
    fields = ('title', 'video_file', 'description', 'categories', 'is_active', 'order', 'thumbnail_tag')
    readonly_fields = ['thumbnail_tag']
    change_list_template = "admin/main/video_changelist.html"

    def thumbnail_tag(self, obj):
        if obj.thumbnail:
            return format_html('<img src="{}" style="max-height:60px;"/>', obj.thumbnail.url)
        return "(no preview)"
    thumbnail_tag.short_description = "Thumbnail"
    thumbnail_tag.allow_tags = True

    actions = ['restore_thumbnails']
    def restore_thumbnails(self, request, queryset):
        for video in queryset:
            video.restore_thumbnail()
        self.message_user(request, "Thumbnails restored for selected videos.")
    restore_thumbnails.short_description = "Restore thumbnails by filename"

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path('bulk_upload/', self.admin_site.admin_view(self.bulk_upload_view), name='main_video_bulk_upload'),
        ]
        return custom_urls + urls

    def bulk_upload_view(self, request):
        # Custom admin view for bulk uploading videos with preview images and default SEO text
        if request.method == 'POST':
            form = BulkVideoUploadForm(request.POST, request.FILES)
            files = request.FILES.getlist('video_files')
            if form.is_valid():
                default_seo = form.cleaned_data['default_seo']
                selected_categories = form.cleaned_data['categories']
                set_active = form.cleaned_data['set_active']
                added, errors = 0, []
                
                # --- Parse optional per-file categories JSON ---
                per_file_categories = {}
                per_file_preview = {}
                has_json = False
                try:
                    import json
                    json_file = request.FILES.get('categories_json_file')
                    json_text = form.cleaned_data.get('categories_json_text') or ''
                    raw_json = None
                    if json_file:
                        try:
                            raw_json = json_file.read().decode('utf-8', errors='replace')
                        except Exception as e:
                            errors.append(f"Categories JSON file decode error: {str(e)}")
                    elif json_text.strip():
                        raw_json = json_text
                    if raw_json:
                        data = json.loads(raw_json)
                        if isinstance(data, list):
                            for item in data:
                                try:
                                    # Accept flexible keys
                                    fname = (item.get('file') or item.get('filename') or item.get('video') or '').strip()
                                    cats = item.get('categories') if 'categories' in item else (item.get('category') or [])
                                    preview_name = (item.get('preview') or item.get('thumbnail') or '').strip()
                                    if not fname:
                                        continue
                                    base = os.path.splitext(fname)[0].lower()
                                    # Normalize category names: accept list or comma-separated string
                                    cat_names = []
                                    if isinstance(cats, str):
                                        cat_names = [s.strip() for s in cats.replace(';', ',').split(',') if s.strip()]
                                    elif isinstance(cats, (list, tuple)):
                                        tmp = []
                                        for c in cats:
                                            if isinstance(c, dict):
                                                name = str(c.get('name') or c.get('title') or '').strip()
                                                slug = str(c.get('slug') or '').strip()
                                                # Prefer explicit name; fallback to slug text if no name
                                                if name:
                                                    tmp.append(name)
                                                elif slug:
                                                    tmp.append(slug)
                                            else:
                                                s = str(c).strip()
                                                if s:
                                                    tmp.append(s)
                                        cat_names = tmp
                                    if cat_names:
                                        per_file_categories[base] = cat_names
                                        has_json = True
                                    if preview_name:
                                        per_file_preview[base] = preview_name
                                        has_json = True
                                except Exception:
                                    continue
                        else:
                            errors.append('Categories JSON must be an array of objects')
                except Exception as e:
                    errors.append(f"Categories JSON parse error: {str(e)}")

                # Если нет ни файлов, ни валидного JSON — сообщаем об ошибке
                if not files and not has_json:
                    messages.error(request, "Please upload video/preview files or provide Categories JSON.")
                    return redirect('..')

                # Diagnostics about parsed JSON
                if has_json:
                    try:
                        messages.info(
                            request,
                            f"Parsed JSON: {len(per_file_categories)} category mappings, {len(per_file_preview)} preview mappings."
                        )
                        # Early warning if JSON has entries but none match file basenames seen in request
                        if per_file_categories and files:
                            req_bases_l = {os.path.splitext(f.name)[0].lower() for f in files}
                            json_bases_l = set(per_file_categories.keys())
                            unmatched = sorted(list(json_bases_l - req_bases_l))
                            if unmatched:
                                messages.warning(
                                    request,
                                    f"Some JSON entries don't match uploaded filenames (by basename): {', '.join(unmatched[:10])}{' ...' if len(unmatched)>10 else ''}"
                                )
                    except Exception:
                        pass
                
                # Helper to normalize list of categories to list of ids
                def _cat_ids(seq):
                    ids = []
                    if not seq:
                        return ids
                    try:
                        for c in seq:
                            ids.append(int(getattr(c, 'id', c)))
                    except Exception:
                        # best-effort
                        pass
                    return ids

                # Helper to normalize basenames to increase match rate
                import re
                def _norm_base(s: str) -> str:
                    b = (s or '').lower()
                    # collapse non-alnum to '_'
                    b = re.sub(r'[^a-z0-9]+', '_', b)
                    b = re.sub(r'_+', '_', b).strip('_')
                    # strip trailing short hash like _fa1de4 or -fa1de4
                    b = re.sub(r'_[a-f0-9]{6,8}$', '', b)
                    return b

                # Helper to resolve or create VideoCategory safely by name/slug
                def _resolve_category_id(cat_name: str):
                    try:
                        from .models import VideoCategory as VC
                        nm = (cat_name or '').strip()
                        if not nm:
                            return None
                        # Enforce DB max length for name (64)
                        if len(nm) > 64:
                            nm = nm[:64]
                        sl = slugify(nm)[:64]
                        obj = VC.objects.filter(slug=sl).first()
                        if not obj:
                            obj = VC.objects.filter(name__iexact=nm).first()
                        if not obj:
                            try:
                                obj = VC.objects.create(name=nm, slug=sl)
                            except IntegrityError:
                                # Race or uniqueness on name/slug: fetch existing
                                obj = VC.objects.filter(slug=sl).first() or VC.objects.filter(name__iexact=nm).first()
                        return obj.id if obj else None
                    except Exception:
                        return None

                # Separate files by extension
                video_files = {}
                preview_files = {}
                preview_by_fullname = {}
                for f in files:
                    base, ext = os.path.splitext(f.name)
                    ext = ext.lower()
                    if ext in ['.mp4', '.mov', '.avi', '.mkv', '.webm']:
                        video_files[base] = f
                    elif ext in ['.webp', '.jpg', '.jpeg', '.png']:
                        preview_files[base] = f
                        preview_by_fullname[f.name.lower()] = f
                
                processed_bases = set()
                # Debug counts
                if not video_files:
                    messages.warning(request, "No video files detected in the upload (expected extensions: .mp4, .mov, .avi, .mkv, .webm).")
                else:
                    messages.info(request, f"Detected {len(video_files)} video files and {len(preview_files)} preview images in the request.")

                assigned_new = 0
                unmatched_json_for_new = []
                # For reconciliation reporting
                expected_new = {}
                applied_mismatch_new = []
                for base, video_file in video_files.items():
                    video = Video(
                        title=base.replace('_', ' ').replace('-', ' ').title(),
                        video_file=video_file,
                        description=default_seo,
                        is_active=set_active
                    )
                    
                    # SEO fields
                    video.seo_description = default_seo
                    video.seo_title = video.title
                    video.seo_keywords = ''
                    
                    # Attach preview by priority: JSON-provided preview filename -> base match
                    attached_preview = False
                    base_l = base.lower()
                    if per_file_preview.get(base_l):
                        # try exact filename from JSON
                        pv_name = per_file_preview[base_l].lower()
                        pf = preview_by_fullname.get(pv_name)
                        if not pf:
                            # try by base part of provided preview name
                            pv_base, pv_ext = os.path.splitext(per_file_preview[base_l])
                            pf = preview_files.get(pv_base)
                        if pf:
                            preview_ext = os.path.splitext(pf.name)[1]
                            pf.name = f"{base}{preview_ext}"
                            video.thumbnail = pf
                            attached_preview = True
                    if not attached_preview and base in preview_files:
                        preview_file = preview_files[base]
                        preview_ext = os.path.splitext(preview_file.name)[1]
                        preview_file.name = f"{base}{preview_ext}"
                        video.thumbnail = preview_file
                    
                    try:
                        video.save()
                        
                        # Add categories: union of selected (global) and per-file JSON
                        to_set_ids = _cat_ids(selected_categories)
                        # Per-file categories
                        base_l = base.lower()
                        if per_file_categories.get(base_l):
                            # Ensure VideoCategory exists for each name
                            extra_ids = []
                            for name in per_file_categories[base_l]:
                                cid = _resolve_category_id(name)
                                if cid:
                                    extra_ids.append(cid)
                            expected_new[base_l] = set(extra_ids)
                            if extra_ids:
                                to_set_ids = list(set(to_set_ids + extra_ids))
                        # Apply categories if any
                        if to_set_ids:
                            # Union categories instead of replacing
                            video.categories.add(*to_set_ids)
                            assigned_new += 1
                            # Reconcile: ensure expected JSON ids present now
                            try:
                                exp = expected_new.get(base_l)
                                if exp:
                                    current_ids = set(video.categories.values_list('id', flat=True))
                                    if not exp.issubset(current_ids):
                                        missing = list(exp - current_ids)
                                        if missing:
                                            applied_mismatch_new.append((base, len(exp), len(exp & current_ids)))
                            except Exception:
                                pass
                        else:
                            # Remember videos that had JSON provided but resulted in no categories
                            if base_l in per_file_categories:
                                unmatched_json_for_new.append(base)
                        
                        added += 1
                        processed_bases.add(base_l)
                        processed_bases.add(_norm_base(base_l))
                    except Exception as e:
                        errors.append(f"{video_file.name}: {str(e)}")
                
                # Report orphaned preview files
                orphaned_previews = set(preview_files.keys()) - set(video_files.keys())
                if orphaned_previews:
                    messages.warning(request, f"Preview files without matching videos: {', '.join(orphaned_previews)}")
                
                # --- Apply JSON categories (and previews if provided in storage) to existing videos not uploaded now ---
                updated_existing = 0
                attached_previews_existing = 0
                missing_previews_existing = 0
                # For reconciliation reporting
                expected_existing = {}
                applied_mismatch_existing = []
                try:
                    if per_file_categories:
                        from .models import Video as VideoModel, VideoCategory as VC
                        # Build maps: exact basename and normalized basename -> Video(s) (case-insensitive)
                        all_videos = list(VideoModel.objects.all())
                        video_by_base = {}
                        video_by_norm = {}
                        video_by_title_norm = {}
                        for v in all_videos:
                            vf = getattr(v, 'video_file', None)
                            if not vf:
                                continue
                            b = os.path.splitext(os.path.basename(vf.name))[0].lower()
                            video_by_base[b] = v
                            nb = _norm_base(b)
                            video_by_norm.setdefault(nb, []).append(v)
                            # Title-based matching map
                            try:
                                t = (getattr(v, 'title', '') or '').lower()
                                nt = _norm_base(t)
                                if nt:
                                    video_by_title_norm.setdefault(nt, []).append(v)
                            except Exception:
                                pass
                        unmatched_existing = []
                        heuristic_matched = 0
                        heuristic_ambiguous = 0
                        for base_l, cat_names in per_file_categories.items():
                            if base_l in processed_bases:
                                continue
                            target = video_by_base.get(base_l)
                            if not target:
                                cand_list = video_by_norm.get(_norm_base(base_l)) or []
                                if len(cand_list) == 1:
                                    target = cand_list[0]
                                    heuristic_matched += 1
                                elif len(cand_list) > 1:
                                    # try substring containment heuristic
                                    nb_json = _norm_base(base_l)
                                    subs = [v for k, vs in video_by_norm.items() for v in vs if (k in nb_json or nb_json in k)]
                                    subs = list({id(v): v for v in subs}.values())
                                    if len(subs) == 1:
                                        target = subs[0]
                                        heuristic_matched += 1
                                    elif len(subs) > 1:
                                        heuristic_ambiguous += 1
                            # 2b) Try via preview name base from JSON when provided
                            if not target:
                                try:
                                    pv_name = (per_file_preview.get(base_l) or '').strip()
                                    if pv_name:
                                        pv_base = os.path.splitext(os.path.basename(pv_name))[0].lower()
                                        # exact by preview base
                                        target = video_by_base.get(pv_base)
                                        if not target:
                                            cand_list = video_by_norm.get(_norm_base(pv_base)) or []
                                            if len(cand_list) == 1:
                                                target = cand_list[0]
                                                heuristic_matched += 1
                                            elif len(cand_list) > 1:
                                                # choose by longest normalized match overlap
                                                nb = _norm_base(pv_base)
                                                best = None; best_score = -1
                                                for k, vs in video_by_norm.items():
                                                    inter = len(set(nb.split('_')) & set(k.split('_')))
                                                    if inter > best_score and len(vs) == 1:
                                                        best = vs[0]; best_score = inter
                                                if best is not None and best_score > 0:
                                                    target = best
                                                    heuristic_matched += 1
                                except Exception:
                                    pass
                            # 3) Fuzzy match by similarity on normalized keys if still not found
                            if not target:
                                try:
                                    nb_json = _norm_base(base_l)
                                    keys = list(video_by_norm.keys())
                                    # find best match with ratio >= 0.92
                                    best_key = None; best_score = 0.0
                                    for k in keys:
                                        score = difflib.SequenceMatcher(None, nb_json, k).ratio()
                                        if score > best_score:
                                            best_key, best_score = k, score
                                    if best_key and best_score >= 0.80:
                                        vs = video_by_norm.get(best_key) or []
                                        if len(vs) == 1:
                                            target = vs[0]
                                            heuristic_matched += 1
                                        else:
                                            heuristic_ambiguous += 1
                                except Exception:
                                    pass
                            # 4) Token set Jaccard similarity on normalized names
                            if not target:
                                try:
                                    import itertools
                                    nb_json = _norm_base(base_l)
                                    toks_json = {t for t in nb_json.split('_') if len(t) >= 2}
                                    best = (None, 0.0)
                                    for k, vs in video_by_norm.items():
                                        toks_k = {t for t in k.split('_') if len(t) >= 2}
                                        if not toks_k:
                                            continue
                                        inter = len(toks_json & toks_k)
                                        union = len(toks_json | toks_k)
                                        if union == 0:
                                            continue
                                        score = inter / union
                                        if score > best[1]:
                                            best = (k, score)
                                    if best[0] is not None and best[1] >= 0.55:
                                        vs = video_by_norm.get(best[0]) or []
                                        if len(vs) == 1:
                                            target = vs[0]
                                            heuristic_matched += 1
                                        else:
                                            heuristic_ambiguous += 1
                                except Exception:
                                    pass
                            # 5) Title-based matching (normalized titles)
                            if not target:
                                try:
                                    nb_json = _norm_base(base_l)
                                    # direct title norm match
                                    vs = video_by_title_norm.get(nb_json) or []
                                    if len(vs) == 1:
                                        target = vs[0]
                                        heuristic_matched += 1
                                    elif len(vs) > 1:
                                        heuristic_ambiguous += 1
                                    if not target:
                                        # fuzzy to title norms
                                        keys = list(video_by_title_norm.keys())
                                        best_key = None; best_score = 0.0
                                        for k in keys:
                                            score = difflib.SequenceMatcher(None, nb_json, k).ratio()
                                            if score > best_score:
                                                best_key, best_score = k, score
                                        if best_key and best_score >= 0.80:
                                            vs = video_by_title_norm.get(best_key) or []
                                            if len(vs) == 1:
                                                target = vs[0]
                                                heuristic_matched += 1
                                            else:
                                                heuristic_ambiguous += 1
                                except Exception:
                                    pass
                            if not target:
                                unmatched_existing.append(base_l)
                                continue
                            # Build category ids
                            extra_ids = []
                            for name in cat_names:
                                cid = _resolve_category_id(name)
                                if cid:
                                    extra_ids.append(cid)
                            # Save expected ids for reconciliation
                            expected_existing[base_l] = set(extra_ids)
                            to_set_ids = _cat_ids(selected_categories)
                            if extra_ids:
                                to_set_ids = list(set(to_set_ids + extra_ids))
                            if to_set_ids:
                                # Union categories instead of replacing
                                target.categories.add(*to_set_ids)
                                updated_existing += 1
                                # Reconcile: ensure expected JSON ids present now
                                try:
                                    exp = expected_existing.get(base_l)
                                    if exp:
                                        current_ids = set(target.categories.values_list('id', flat=True))
                                        if not exp.issubset(current_ids):
                                            missing = list(exp - current_ids)
                                            if missing:
                                                applied_mismatch_existing.append((base_l, len(exp), len(exp & current_ids)))
                                except Exception:
                                    pass

                            # Try to attach preview to existing video using JSON-provided preview name or by base
                            try:
                                pv_name = (per_file_preview.get(base_l) or '').strip()
                                pf = None
                                if pv_name:
                                    # First try exact uploaded filename this POST
                                    pf = preview_by_fullname.get(pv_name.lower())
                                    if not pf:
                                        # Try by base part of provided preview name
                                        pv_base, pv_ext = os.path.splitext(pv_name)
                                        pf = preview_files.get(pv_base)
                                    if pf:
                                        preview_ext = os.path.splitext(pf.name)[1]
                                        pf.name = f"{os.path.basename(target.video_file.name).rsplit('.',1)[0]}{preview_ext}"
                                        target.thumbnail = pf
                                        target.save()
                                        attached_previews_existing += 1
                                        continue
                                # If not found among uploaded, look on disk in MEDIA_ROOT/video_thumbnails
                                from django.conf import settings as dj_settings
                                media_root = getattr(dj_settings, 'MEDIA_ROOT', '') or ''
                                base_noext = os.path.splitext(os.path.basename(target.video_file.name))[0]
                                candidates = []
                                # Prefer extension from JSON name if present
                                if pv_name:
                                    _, jext = os.path.splitext(pv_name)
                                    if jext:
                                        candidates.append(jext.lower())
                                # Common image extensions
                                for e in ['.webp', '.jpg', '.jpeg', '.png']:
                                    if e not in candidates:
                                        candidates.append(e)
                                found = False
                                for ext in candidates:
                                    thumb_path = os.path.join(media_root, 'video_thumbnails', base_noext + ext)
                                    if os.path.exists(thumb_path):
                                        # Assign by relative path to storage
                                        target.thumbnail = f"video_thumbnails/{base_noext}{ext}"
                                        target.save()
                                        attached_previews_existing += 1
                                        found = True
                                        break
                                # If still not found and pv_name given, also check by pv_base on disk
                                if not found and pv_name:
                                    pv_base, pv_ext = os.path.splitext(os.path.basename(pv_name))
                                    pv_candidates = []
                                    if pv_ext:
                                        pv_candidates.append(pv_ext.lower())
                                    for e in ['.webp', '.jpg', '.jpeg', '.png']:
                                        if e not in pv_candidates:
                                            pv_candidates.append(e)
                                    for ext in pv_candidates:
                                        alt_thumb_path = os.path.join(media_root, 'video_thumbnails', pv_base + ext)
                                        if os.path.exists(alt_thumb_path):
                                            # We can set directly to existing file path even if basename differs
                                            target.thumbnail = f"video_thumbnails/{pv_base}{ext}"
                                            target.save()
                                            attached_previews_existing += 1
                                            found = True
                                            break
                                # As a last resort, if pv_name looks like URL — download and save as base_noext
                                if not found and pv_name and pv_name.lower().startswith(('http://', 'https://')):
                                    try:
                                        resp = requests.get(pv_name, timeout=10)
                                        if resp.status_code == 200 and resp.content:
                                            # Determine extension from content-type or fallback to .webp
                                            ctype = resp.headers.get('Content-Type', '').lower()
                                            ext_map = {
                                                'image/webp': '.webp',
                                                'image/jpeg': '.jpg',
                                                'image/jpg': '.jpg',
                                                'image/png': '.png',
                                            }
                                            dl_ext = ext_map.get(ctype, None)
                                            if not dl_ext:
                                                # fallback from URL or default
                                                _, url_ext = os.path.splitext(pv_name)
                                                dl_ext = (url_ext.lower() if url_ext.lower() in ['.webp', '.jpg', '.jpeg', '.png'] else '.webp')
                                            out_rel = f"video_thumbnails/{base_noext}{dl_ext}"
                                            out_abs = os.path.join(media_root, out_rel)
                                            os.makedirs(os.path.dirname(out_abs), exist_ok=True)
                                            with open(out_abs, 'wb') as f:
                                                f.write(resp.content)
                                            target.thumbnail = out_rel
                                            target.save()
                                            attached_previews_existing += 1
                                            found = True
                                    except Exception:
                                        pass
                                if not found:
                                    missing_previews_existing += 1
                            except Exception:
                                missing_previews_existing += 1
                except Exception as e:
                    errors.append(f"Applying categories to existing videos failed: {str(e)}")
                
                if added:
                    messages.success(request, f"Successfully uploaded {added} videos!")
                if updated_existing:
                    messages.success(request, f"Applied categories to {updated_existing} existing videos.")
                if 'heuristic_matched' in locals() and heuristic_matched:
                    messages.info(request, f"Heuristically matched {heuristic_matched} existing videos by normalized name.")
                if 'heuristic_ambiguous' in locals() and heuristic_ambiguous:
                    messages.warning(request, f"Ambiguous normalized matches for {heuristic_ambiguous} JSON entries — skipped.")
                if assigned_new and has_json:
                    messages.success(request, f"Applied JSON categories to {assigned_new} newly uploaded videos.")
                if has_json and unmatched_json_for_new:
                    messages.warning(request, f"JSON categories provided but not matched for newly uploaded: {', '.join(unmatched_json_for_new[:10])}{' ...' if len(unmatched_json_for_new)>10 else ''}")
                if has_json and 'unmatched_existing' in locals() and unmatched_existing:
                    messages.warning(request, f"JSON entries with no matching existing videos: {', '.join(unmatched_existing[:10])}{' ...' if len(unmatched_existing)>10 else ''}")
                if attached_previews_existing:
                    messages.success(request, f"Attached previews to {attached_previews_existing} existing videos.")
                if missing_previews_existing and not attached_previews_existing:
                    messages.warning(request, f"No previews found to attach for {missing_previews_existing} existing videos.")
                if applied_mismatch_existing:
                    # Show first 10 with expected vs actually present counts
                    msg = ", ".join([f"{b} (expected {e}, applied {a})" for b, e, a in applied_mismatch_existing[:10]])
                    messages.warning(request, f"Some videos did not receive all JSON categories: {msg}{' ...' if len(applied_mismatch_existing)>10 else ''}")
                if applied_mismatch_new:
                    msg = ", ".join([f"{b} (expected {e}, applied {a})" for b, e, a in applied_mismatch_new[:10]])
                    messages.warning(request, f"Newly uploaded videos with partial JSON categories: {msg}{' ...' if len(applied_mismatch_new)>10 else ''}")
                if errors:
                    for error in errors[:10]:
                        messages.error(request, error)
                    if len(errors) > 10:
                        messages.error(request, f"... and {len(errors) - 10} more errors")
                
                return redirect('..')
        else:
            form = BulkVideoUploadForm()
        
        context = dict(
            self.admin_site.each_context(request),
            form=form,
            title='Bulk Video Upload',
            opts=self.model._meta,
        )
        return render(request, 'admin/main/bulk_video_upload.html', context)

    def categories_list(self, obj):
        return ", ".join([c.name for c in obj.categories.all()])
    categories_list.short_description = 'Categories'
    categories_list.allow_tags = True


@admin.register(TiredPage)
class TiredPageAdmin(admin.ModelAdmin):
    list_display = ['id', 'updated_at']

    def has_add_permission(self, request):
        return not TiredPage.objects.exists()


@admin.register(AboutPage)
class AboutPageAdmin(admin.ModelAdmin):
    list_display = ['title', 'updated_at']

    def has_add_permission(self, request):
        return not AboutPage.objects.exists()


@admin.register(FeaturedYouTubeVideo)
class FeaturedYouTubeVideoAdmin(admin.ModelAdmin):
    form = FeaturedYouTubeVideoAdminForm
    list_display = ['title', 'youtube_url', 'is_active', 'order', 'created_at', 'preview_tag', 'categories_list']
    list_filter = ['categories', 'is_active', 'created_at']
    search_fields = ['title', 'youtube_url']
    list_editable = ['is_active', 'order']
    readonly_fields = ['preview_tag']
    fieldsets = (
        (None, {
            'fields': ('title', 'youtube_url', 'categories', 'manual_thumbnail', 'is_active', 'order')
        }),
        ('Preview', {
            'fields': ('preview_tag',)
        }),
    )

    def preview_tag(self, obj):
        url = obj.get_preview_url()
        if url:
            return format_html('<img src="{}" style="max-height:60px;"/>', url)
        return "(no preview)"
    preview_tag.short_description = "Preview"
    preview_tag.allow_tags = True

    def categories_list(self, obj):
        return ", ".join([c.name for c in obj.categories.all()])
    categories_list.short_description = 'Categories'
    categories_list.allow_tags = True


@admin.register(UsefulResource)
class UsefulResourceAdmin(admin.ModelAdmin):
    change_form_template = "admin/main/usefulresource/change_form.html"
    list_display = ["id", "title", "url", "is_active", "order", "created_at"]
    list_filter = ("is_active",)
    search_fields = ("title", "description", "tags", "seo_title", "seo_description", "seo_keywords")
    ordering = ("order", "-created_at")
    fieldsets = (
        (None, {
            "fields": ("title", "description", "url", "image", "related_test", "is_active", "order")
        }),
        ("Tags & SEO", {
            "fields": ("tags", "seo_title", "seo_description", "seo_keywords"),
            "classes": ("collapse",)
        }),
        ("Timestamps", {
            "fields": ("created_at", "updated_at"),
            "classes": ("collapse",)
        }),
    )
    readonly_fields = ("created_at", "updated_at")
    actions = ["generate_translation_stubs", "auto_translate_selected"]

    def _get_lang(self, request) -> str:
        return (request.GET.get('lang') or 'en').strip().lower() or 'en'

    def _translation_langs(self):
        return ['en'] + list(TRANSLATION_LANGS)

    def _translatable_fields(self):
        return [
            "title",
            "description",
            "seo_title",
            "seo_description",
            "seo_keywords",
        ]

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj=obj) or [])
        lang = self._get_lang(request)
        if lang == 'en':
            return tuple(ro)

        translatable = set(self._translatable_fields())
        for f in self.model._meta.fields:
            if f.name not in translatable and f.name not in ro:
                ro.append(f.name)
        return tuple(ro)

    def get_form(self, request, obj=None, change=False, **kwargs):
        base_form = super().get_form(request, obj=obj, change=change, **kwargs)
        lang = self._get_lang(request)
        if lang == 'en' or not obj or not getattr(obj, 'pk', None):
            return base_form

        translatable = self._translatable_fields()
        existing = {
            ct.field: ct.text
            for ct in ContentTranslation.objects.filter(
                model='usefulresource',
                object_id=obj.pk,
                field__in=translatable,
                lang=lang,
            )
        }

        class TranslatedForm(base_form):
            def __init__(self2, *args, **kwargs2):
                super().__init__(*args, **kwargs2)
                if self2.is_bound:
                    return
                for field in translatable:
                    if field not in self2.fields:
                        continue
                    self2.initial[field] = existing.get(field, getattr(obj, field, ''))

        return TranslatedForm

    def save_model(self, request, obj, form, change):
        lang = self._get_lang(request)
        translatable = self._translatable_fields()

        if lang == 'en' or not obj.pk:
            super().save_model(request, obj, form, change)
            return

        original = self.model.objects.get(pk=obj.pk)
        for field in translatable:
            if hasattr(obj, field):
                setattr(obj, field, getattr(original, field))
        super().save_model(request, obj, form, change)

        for field in translatable:
            if field not in form.cleaned_data:
                continue
            text = (form.cleaned_data.get(field) or '').strip()
            if not text:
                continue
            ContentTranslation.objects.update_or_create(
                model='usefulresource',
                object_id=obj.pk,
                field=field,
                lang=lang,
                defaults={
                    'text': text,
                    'is_ai': False,
                    'verified': True,
                    'locked': True,
                },
            )

    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        extra_context = extra_context or {}
        extra_context['mw_langs'] = self._translation_langs()
        extra_context['mw_current_lang'] = self._get_lang(request)
        extra_context['mw_object_id'] = object_id
        return super().changeform_view(request, object_id, form_url, extra_context=extra_context)

    def generate_translation_stubs(self, request, queryset):
        created, skipped = 0, 0
        for res in queryset:
            for lang in TRANSLATION_LANGS:
                for field in RESOURCE_FIELDS:
                    original = getattr(res, field, None)
                    if not original:
                        continue
                    obj, was_created = ContentTranslation.objects.get_or_create(
                        model='usefulresource', object_id=res.id, field=field, lang=lang,
                        defaults={'text': original, 'is_ai': True, 'verified': False}
                    )
                    if was_created:
                        created += 1
                    else:
                        skipped += 1
        self.message_user(request, f"Created {created} stubs, skipped {skipped}.")
    generate_translation_stubs.short_description = "Generate translation stubs (copy EN)"

    def auto_translate_selected(self, request, queryset):
        created, updated, failed = 0, 0, 0
        for res in queryset:
            for lang in TRANSLATION_LANGS:
                for field in RESOURCE_FIELDS:
                    src_text = getattr(res, field, '')
                    if not src_text:
                        continue
                    try:
                        translated = translate_text_en(src_text, lang)
                        if not translated:
                            failed += 1
                            continue
                        obj, was_created = ContentTranslation.objects.update_or_create(
                            model='usefulresource', object_id=res.id, field=field, lang=lang,
                            defaults={'text': translated, 'is_ai': True, 'verified': False}
                        )
                        if was_created:
                            created += 1
                        else:
                            updated += 1
                    except Exception:
                        failed += 1
        self.message_user(request, f"Auto-translated: +{created} created, {updated} updated, {failed} failed.")
    auto_translate_selected.short_description = "Auto-translate selected (EN → all)"

    def view_translations(self, request, queryset):
        """View translations for selected resources"""
        ids = [obj.id for obj in queryset]
        url = f"{request.path}/translations/?ids={','.join(map(str, ids))}"
        return redirect(url)

    view_translations.short_description = "View translations"

# ===== ANALYTICS ADMIN CLASSES =====

class VisitorSessionAdmin(admin.ModelAdmin):
    list_display = ['session_id_short', 'ip_address', 'device_type', 'browser', 'is_unique', 'first_visit', 'page_views_count']
    list_filter = ['device_type', 'browser', 'is_unique', 'first_visit']
    search_fields = ['session_id', 'ip_address', 'user_agent']
    readonly_fields = ['session_id', 'first_visit', 'last_visit']
    date_hierarchy = 'first_visit'
    
    def session_id_short(self, obj):
        return obj.session_id[:8] + '...'
    session_id_short.short_description = 'Session ID'
    
    def page_views_count(self, obj):
        return obj.page_views.count()
    page_views_count.short_description = 'Page Views'
    
    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('page_views')


class PageViewAdmin(admin.ModelAdmin):
    list_display = ['url', 'page_title', 'session_ip', 'timestamp', 'time_on_page_formatted']
    list_filter = ['timestamp', 'session__device_type']
    search_fields = ['url', 'page_title', 'session__ip_address']
    readonly_fields = ['timestamp']
    date_hierarchy = 'timestamp'
    
    def session_ip(self, obj):
        return obj.session.ip_address
    session_ip.short_description = 'IP Address'
    
    def time_on_page_formatted(self, obj):
        if obj.time_on_page < 60:
            return f"{obj.time_on_page}с"
        elif obj.time_on_page < 3600:
            minutes = obj.time_on_page // 60
            return f"{minutes}м {obj.time_on_page % 60}с"
        else:
            hours = obj.time_on_page // 3600
            minutes = (obj.time_on_page % 3600) // 60
            return f"{hours}ч {minutes}м"
    time_on_page_formatted.short_description = 'Time on Page'


class DailyStatsAdmin(admin.ModelAdmin):
    list_display = ['date', 'unique_visitors', 'total_visitors', 'page_views', 'bounce_rate', 'avg_session_duration_formatted']
    list_filter = ['date']
    readonly_fields = ['date', 'created_at', 'updated_at']
    date_hierarchy = 'date'
    
    def avg_session_duration_formatted(self, obj):
        seconds = obj.avg_session_duration
        if seconds < 60:
            return f"{seconds}с"
        elif seconds < 3600:
            minutes = seconds // 60
            return f"{minutes}м {seconds % 60}с"
        else:
            hours = seconds // 3600
            minutes = (seconds % 3600) // 60
            return f"{hours}ч {minutes}м"
    avg_session_duration_formatted.short_description = 'Avg Session Duration'
    
    def has_add_permission(self, request):
        return False  # Statistics are created automatically


class TelegramReportAdmin(admin.ModelAdmin):
    list_display = ['report_type', 'report_date', 'sent_at', 'success', 'message_id']
    list_filter = ['report_type', 'success', 'sent_at']
    date_hierarchy = 'sent_at'
    
    def has_add_permission(self, request):
        return False  # Reports are created automatically


# ===== SITE TEXT ADMIN (i18n keys) =====

class PrefixGroupFilter(admin.SimpleListFilter):
    title = "Group"
    parameter_name = "prefix"

    def lookups(self, request, model_admin):
        # Common key groups for quick filtering. Extend here if you add new sections.
        groups = [
            ("home.", "home.*"),
            ("about.", "about.*"),
            ("tired.", "tired.*"),
            ("video.", "video.*"),
            ("video_gallery.", "video_gallery.*"),
            ("youtube.", "youtube.*"),
            ("youtube.favorites.", "youtube.favorites.*"),
            ("background.", "background.*"),
            ("quote.", "quote.*"),
            ("resource.", "resource.*"),
            ("useful_resources.", "useful_resources.*"),
            ("articles.list.", "articles.list.*"),
            ("article.post.", "article.post.*"),
            ("nav.", "nav.*"),
            ("breadcrumbs.", "breadcrumbs.*"),
            ("common.", "common.*"),
            ("category.", "category.*"),
        ]
        return groups

    def queryset(self, request, queryset):
        value = self.value()
        if value:
            return queryset.filter(key__startswith=value)
        return queryset

class MissingLangFilter(admin.SimpleListFilter):
    title = "Missing translation"
    parameter_name = "missing_lang"

    def lookups(self, request, model_admin):
        langs = getattr(settings, "LANGUAGES", [("en", "English")])
        return [(code, name) for code, name in langs if code != "en"]

    def queryset(self, request, queryset):
        val = self.value()
        if val:
            # Show keys that do NOT have a translation for this language
            return queryset.exclude(translations__lang=val)
        return queryset


def _translate_mymemory(text: str, src: str, tgt: str) -> str | None:
    try:
        params = {"q": text, "langpair": f"{src}|{tgt}"}
        email = getattr(settings, "MYMEMORY_EMAIL", None)
        if email:
            params["de"] = email
        resp = requests.get("https://api.mymemory.translated.net/get", params=params, timeout=15)
        if resp.status_code != 200:
            return None
        data = resp.json()
        return (data.get("responseData") or {}).get("translatedText")
    except Exception:
        return None


def _translate_libre(text: str, src: str, tgt: str) -> str | None:
    base = getattr(settings, "LIBRETRANSLATE_URL", None)
    if not base:
        return None
    url = base.rstrip("/") + "/translate"
    payload = {"q": text, "source": src, "target": tgt, "format": "text"}
    api_key = getattr(settings, "LIBRETRANSLATE_API_KEY", None)
    if api_key:
        payload["api_key"] = api_key
    try:
        resp = requests.post(url, json=payload, timeout=20)
        if resp.status_code != 200:
            return None
        return (resp.json() or {}).get("translatedText")
    except Exception:
        return None


@admin.register(SiteText)
class SiteTextAdmin(admin.ModelAdmin):
    list_display = ("key", "default_en_short", "langs_present")
    search_fields = ("key", "default_en", "translations__text")
    list_filter = (MissingLangFilter, PrefixGroupFilter)
    actions = ("mass_translate", "clear_translation_cache", "wipe_translations",)

    def default_en_short(self, obj):
        txt = (obj.default_en or "").strip()
        return (txt[:80] + "…") if len(txt) > 80 else txt
    default_en_short.short_description = "Default (EN)"

    def langs_present(self, obj):
        codes = sorted({tr.lang for tr in obj.translations.all()})
        return ", ".join(codes) or "—"
    langs_present.short_description = "Langs"

    class SiteTextTranslationInline(admin.TabularInline):
        model = SiteTextTranslation
        extra = 0
        fields = ("lang", "text", "ai_generated", "verified", "updated_at")
        readonly_fields = ("updated_at",)
        show_change_link = False

    inlines = [SiteTextTranslationInline]

    def mass_translate(self, request, queryset):
        targets = [code for code, _ in getattr(settings, "LANGUAGES", [("en", "English")]) if code != "en"]
        created = 0
        stopped = False
        for st in queryset:
            if stopped:
                break
            base = (st.default_en or "").strip()
            if not base:
                continue
            for lang in targets:
                if st.translations.filter(lang=lang).exists():
                    continue
                tr = translate_text_en(base, lang)
                if not tr:  # budget exhausted / provider error
                    stopped = True
                    break
                with transaction.atomic():
                    SiteTextTranslation.objects.update_or_create(
                        site_text=st,
                        lang=lang,
                        defaults={"text": tr, "ai_generated": True, "verified": False},
                    )
                    created += 1
        if stopped:
            self.message_user(request, f"Created {created} translations, stopped due to budget/provider limits. Resume later.", level=messages.WARNING)
        elif created:
            self.message_user(request, f"Created/updated {created} translations.")
        else:
            self.message_user(request, "No translations created (all up-to-date).", level=messages.INFO)
    mass_translate.short_description = "Mass translate via HuggingFace (budget-aware)"

    def clear_translation_cache(self, request, queryset):
        langs = [code for code, _ in getattr(settings, "LANGUAGES", [("en", "English")])]
        cleared = 0
        for st in queryset:
            for lang in langs:
                ck = f"site_text:{lang}:{st.key}"
                if cache.get(ck) is not None:
                    cache.delete(ck)
                    cleared += 1
        if cleared:
            self.message_user(request, f"Cleared {cleared} cache entries for selected keys.")
        else:
            self.message_user(request, "No cache entries found for selected keys.", level=messages.INFO)
    clear_translation_cache.short_description = "Clear translation cache for selected keys"

    def wipe_translations(self, request, queryset):
        """Delete all translations for selected keys (does not touch default_en)."""
        total = SiteTextTranslation.objects.filter(site_text__in=queryset).count()
        SiteTextTranslation.objects.filter(site_text__in=queryset).delete()
        self.message_user(request, f"Deleted {total} translations for {queryset.count()} key(s). You may now re-translate or keep default_en.")
    wipe_translations.short_description = "Delete ALL translations for selected keys"


@admin.register(SiteTextTranslation)
class SiteTextTranslationAdmin(admin.ModelAdmin):
    list_display = ("site_text", "lang", "ai_generated", "verified", "updated_at")
    list_filter = ("lang", "ai_generated", "verified")
    search_fields = ("site_text__key", "text")


@admin.register(ContentTranslation)
class ContentTranslationAdmin(admin.ModelAdmin):
    list_display = ("model", "object_id", "object_link", "field", "lang", "text_preview", "is_ai", "verified", "locked", "updated_at")
    list_filter = ("model", "lang", "is_ai", "verified", "locked")
    search_fields = ("model", "object_id", "field", "text")
    list_editable = ("verified", "locked")
    fields = ("model", "object_id", "field", "lang", "text", "is_ai", "verified", "locked")
    ordering = ("-updated_at",)
    list_per_page = 50
    actions = ("mark_verified", "mark_unverified", "mass_translate_content")

    def object_link(self, obj):
        from django.urls import reverse
        from django.utils.html import format_html
        try:
            # e.g., articlepost -> admin:main_articlepost_change
            app_label = 'main'
            model_name = obj.model.lower()
            url = reverse(f"admin:{app_label}_{model_name}_change", args=[obj.object_id])
            return format_html('<a href="{}">Edit {} #{}</a>', url, obj.model, obj.object_id)
        except Exception:
            return f"{obj.model} #{obj.object_id}"
    object_link.short_description = "Original Object"

    def text_preview(self, obj):
        txt = (obj.text or "").strip()
        return (txt[:100] + "…") if len(txt) > 100 else txt
    text_preview.short_description = "Text Preview"

    def mark_verified(self, request, queryset):
        updated = queryset.update(verified=True)
        self.message_user(request, f"Marked {updated} translations as verified.")
    mark_verified.short_description = "Mark selected as verified"

    def mark_unverified(self, request, queryset):
        updated = queryset.update(verified=False)
        self.message_user(request, f"Marked {updated} translations as unverified.")
    mark_unverified.short_description = "Mark selected as unverified"

    def mass_translate_content(self, request, queryset):
        """Re-translate selected ContentTranslation entries using HuggingFace."""
        updated = 0
        stopped = False
        
        for ct in queryset:
            if stopped:
                break
            # Get source object and field value
            try:
                model_class = None
                if ct.model.lower() == "articlepost":
                    model_class = ArticlePost
                elif ct.model.lower() == "usefulresource":
                    model_class = UsefulResource
                
                if not model_class:
                    continue
                    
                source_obj = model_class.objects.get(id=ct.object_id)
                source_text = getattr(source_obj, ct.field, "")
                
                if not source_text:
                    continue
                    
                translated = translate_text_en(source_text, ct.lang)
                if not translated:  # Budget exhausted
                    stopped = True
                    break
                    
                ct.text = translated
                ct.is_ai = True
                ct.verified = False
                ct.save()
                updated += 1
                
            except Exception:
                continue
        
        if stopped:
            self.message_user(request, f"Re-translated {updated} entries, stopped due to budget limits.", level=messages.WARNING)
        elif updated:
            self.message_user(request, f"Re-translated {updated} entries.")
        else:
            self.message_user(request, "No entries were re-translated.", level=messages.INFO)
    mass_translate_content.short_description = "Re-translate via HuggingFace (budget-aware)"


class InteractiveTestAxisInline(admin.TabularInline):
    model = InteractiveTestAxis
    extra = 0
    fields = ("order", "key", "title", "description")
    ordering = ("order", "key")


class InteractiveTestQuestionInline(admin.TabularInline):
    model = InteractiveTestQuestion
    extra = 0
    fields = ("order", "text", "qtype", "reverse", "weights")
    ordering = ("order", "id")


def _mw_admin_lang(request) -> str:
    return (request.GET.get('lang') or 'en').strip().lower() or 'en'


class InteractiveTestAxisInlineForm(forms.ModelForm):
    class Meta:
        model = InteractiveTestAxis
        fields = ['order', 'key', 'title', 'description']

    def __init__(self, *args, **kwargs):
        self._mw_request = kwargs.pop('_mw_request', None)
        super().__init__(*args, **kwargs)
        request = self._mw_request
        lang = _mw_admin_lang(request) if request else 'en'

        if lang != 'en':
            for f in ['order', 'key']:
                if f in self.fields:
                    self.fields[f].disabled = True

            if self.instance and getattr(self.instance, 'pk', None):
                for field in ['title', 'description']:
                    ct = ContentTranslation.objects.filter(
                        model='interactivetestaxis',
                        object_id=self.instance.pk,
                        field=field,
                        lang=lang,
                    ).only('text').first()
                    if ct and ct.text and field in self.fields:
                        self.initial[field] = ct.text

    def save(self, commit=True):
        request = getattr(self, '_mw_request', None)
        lang = _mw_admin_lang(request) if request else 'en'
        if lang == 'en' or not getattr(self.instance, 'pk', None):
            return super().save(commit=commit)

        translated = {
            'title': (self.cleaned_data.get('title') or '').strip(),
            'description': (self.cleaned_data.get('description') or '').strip(),
        }
        original = InteractiveTestAxis.objects.get(pk=self.instance.pk)
        self.instance.order = original.order
        self.instance.key = original.key
        self.instance.title = original.title
        self.instance.description = original.description
        self.instance.test_id = original.test_id

        saved = super().save(commit=commit)
        for field, text in translated.items():
            if not text:
                continue
            ContentTranslation.objects.update_or_create(
                model='interactivetestaxis',
                object_id=saved.pk,
                field=field,
                lang=lang,
                defaults={'text': text, 'is_ai': False, 'verified': True, 'locked': True},
            )
        return saved


class InteractiveTestAxisInline(admin.TabularInline):
    model = InteractiveTestAxis
    extra = 1
    form = InteractiveTestAxisInlineForm
    fields = ['order', 'key', 'title', 'description']
    prepopulated_fields = {"key": ("title",)}

    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj=obj, **kwargs)

        class RequestFormSet(formset):
            def get_form_kwargs(self, index):
                kwargs = super().get_form_kwargs(index)
                kwargs['_mw_request'] = request
                return kwargs

        return RequestFormSet

    def has_add_permission(self, request, obj=None):
        if _mw_admin_lang(request) != 'en':
            return False
        return super().has_add_permission(request, obj=obj)

    def has_delete_permission(self, request, obj=None):
        if _mw_admin_lang(request) != 'en':
            return False
        return super().has_delete_permission(request, obj=obj)

class InteractiveTestQuestionInlineForm(forms.ModelForm):
    weights_edit = forms.CharField(
        label="Weights (Simple)",
        required=False,
        help_text="Format: axis:weight, axis:weight (e.g., words:1.0, gifts:0.5). Negative for reverse.",
        widget=forms.TextInput(attrs={'placeholder': 'e.g. words:1.0, gifts:-0.2'})
    )

    class Meta:
        model = InteractiveTestQuestion
        fields = ['order', 'text', 'weights', 'reverse']

    def __init__(self, *args, **kwargs):
        self._mw_request = kwargs.pop('_mw_request', None)
        super().__init__(*args, **kwargs)
        request = self._mw_request
        lang = _mw_admin_lang(request) if request else 'en'
        if self.instance and self.instance.weights:
            # Convert dict {"words": 1.0, "gifts": -0.2} to string "words:1.0, gifts:-0.2"
            w_str = ", ".join([f"{k}:{v}" for k, v in self.instance.weights.items()])
            self.initial['weights_edit'] = w_str
        
        # Hide the raw JSON field from non-tech users
        if 'weights' in self.fields:
            self.fields['weights'].widget = forms.HiddenInput()

        if lang != 'en':
            for f in ['order', 'weights_edit', 'weights', 'reverse']:
                if f in self.fields:
                    self.fields[f].disabled = True

            if self.instance and getattr(self.instance, 'pk', None) and 'text' in self.fields:
                ct = ContentTranslation.objects.filter(
                    model='interactivetestquestion',
                    object_id=self.instance.pk,
                    field='text',
                    lang=lang,
                ).only('text').first()
                if ct and ct.text:
                    self.initial['text'] = ct.text

    def clean(self):
        cleaned_data = super().clean()
        request = getattr(self, '_mw_request', None)
        lang = _mw_admin_lang(request) if request else 'en'
        if lang != 'en':
            return cleaned_data
        w_edit = cleaned_data.get('weights_edit')
        if w_edit:
            new_weights = {}
            try:
                # Basic parsing of "key:val, key:val"
                parts = [p.strip() for p in w_edit.split(',') if p.strip()]
                for part in parts:
                    if ':' in part:
                        k, v = part.split(':', 1)
                        new_weights[k.strip()] = float(v.strip())
                cleaned_data['weights'] = new_weights
            except ValueError:
                raise forms.ValidationError("Invalid weights format. Use axis:1.0, axis:0.5")
        return cleaned_data

    def save(self, commit=True):
        request = getattr(self, '_mw_request', None)
        lang = _mw_admin_lang(request) if request else 'en'

        if lang == 'en' or not getattr(self.instance, 'pk', None):
            return super().save(commit=commit)

        translated_text = (self.cleaned_data.get('text') or '').strip()

        original = InteractiveTestQuestion.objects.get(pk=self.instance.pk)
        self.instance.order = original.order
        self.instance.qtype = original.qtype
        self.instance.reverse = original.reverse
        self.instance.weights = original.weights
        self.instance.text = original.text
        self.instance.test_id = original.test_id

        saved = super().save(commit=commit)

        if translated_text:
            ContentTranslation.objects.update_or_create(
                model='interactivetestquestion',
                object_id=saved.pk,
                field='text',
                lang=lang,
                defaults={'text': translated_text, 'is_ai': False, 'verified': True, 'locked': True},
            )
        return saved

class InteractiveTestQuestionInline(admin.TabularInline):
    model = InteractiveTestQuestion
    form = InteractiveTestQuestionInlineForm
    extra = 3
    fields = ['order', 'text', 'weights_edit', 'weights', 'reverse']

    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj=obj, **kwargs)

        class RequestFormSet(formset):
            def get_form_kwargs(self, index):
                kwargs = super().get_form_kwargs(index)
                kwargs['_mw_request'] = request
                return kwargs

        return RequestFormSet

    def has_add_permission(self, request, obj=None):
        if _mw_admin_lang(request) != 'en':
            return False
        return super().has_add_permission(request, obj=obj)

    def has_delete_permission(self, request, obj=None):
        if _mw_admin_lang(request) != 'en':
            return False
        return super().has_delete_permission(request, obj=obj)

class InteractiveTestAdmin(admin.ModelAdmin):
    change_form_template = "admin/main/interactivetest/change_form.html"
    change_list_template = None
    list_display = ["title_link", "slug", "is_published", "order", "updated_at"]
    list_display_links = None
    list_filter = ("is_published",)
    search_fields = ("title", "slug", "excerpt", "intro")
    prepopulated_fields = {"slug": ("title",)}
    list_editable = ("is_published", "order")
    inlines = [InteractiveTestAxisInline, InteractiveTestQuestionInline]
    actions = ["auto_translate_selected"]
    def title_link(self, obj):
        url = reverse('mindwaves_admin:main_interactivetest_change', args=[obj.pk])
        lang = self._get_lang(self.request_obj) if hasattr(self, 'request_obj') else 'en'
        if lang != 'en':
            url += f'?lang={lang}'
        return format_html('<a href="{}">{}</a>', url, obj.title)
    title_link.short_description = 'Title'
    title_link.admin_order_field = 'title'

    def auto_translate_selected(self, request, queryset):
        from django.contrib import messages

        test_fields = ["title", "excerpt", "intro", "seo_title", "seo_description", "seo_keywords", "cover_alt"]
        axis_fields = ["title", "description"]
        question_fields = ["text"]

        created = updated = failed = 0

        for test in queryset:
            axes = list(InteractiveTestAxis.objects.filter(test=test))
            questions = list(InteractiveTestQuestion.objects.filter(test=test))

            for lang in TRANSLATION_LANGS:
                for field in test_fields:
                    src = getattr(test, field, "")
                    if not src:
                        continue
                    try:
                        tr = translate_text_en(src, lang)
                        if not tr:
                            failed += 1
                            continue
                        _, was_created = ContentTranslation.objects.update_or_create(
                            model="interactivetest",
                            object_id=test.pk,
                            field=field,
                            lang=lang,
                            defaults={"text": tr, "is_ai": True, "verified": False},
                        )
                        created += 1 if was_created else 0
                        updated += 0 if was_created else 1
                    except Exception:
                        failed += 1

                for axis in axes:
                    for field in axis_fields:
                        src = getattr(axis, field, "")
                        if not src:
                            continue
                        try:
                            tr = translate_text_en(src, lang)
                            if not tr:
                                failed += 1
                                continue
                            _, was_created = ContentTranslation.objects.update_or_create(
                                model="interactivetestaxis",
                                object_id=axis.pk,
                                field=field,
                                lang=lang,
                                defaults={"text": tr, "is_ai": True, "verified": False},
                            )
                            created += 1 if was_created else 0
                            updated += 0 if was_created else 1
                        except Exception:
                            failed += 1

                for q in questions:
                    for field in question_fields:
                        src = getattr(q, field, "")
                        if not src:
                            continue
                        try:
                            tr = translate_text_en(src, lang)
                            if not tr:
                                failed += 1
                                continue
                            _, was_created = ContentTranslation.objects.update_or_create(
                                model="interactivetestquestion",
                                object_id=q.pk,
                                field=field,
                                lang=lang,
                                defaults={"text": tr, "is_ai": True, "verified": False},
                            )
                            created += 1 if was_created else 0
                            updated += 0 if was_created else 1
                        except Exception:
                            failed += 1

        self.message_user(
            request,
            f"Auto-translated tests: +{created} created, {updated} updated, {failed} failed.",
            level=messages.INFO,
        )
    auto_translate_selected.short_description = "Auto-translate selected (Test + Axes + Questions)"

    def _get_lang(self, request) -> str:
        return (request.GET.get('lang') or 'en').strip().lower() or 'en'

    def _translation_langs(self):
        return ['en'] + list(TRANSLATION_LANGS)

    def _translatable_fields(self):
        return [
            "title",
            "excerpt",
            "intro",
            "seo_title",
            "seo_description",
            "seo_keywords",
            "cover_alt",
        ]

    def get_prepopulated_fields(self, request, obj=None):
        if self._get_lang(request) != 'en':
            return {}
        return super().get_prepopulated_fields(request, obj=obj)

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj=obj) or [])
        lang = self._get_lang(request)
        if lang == 'en':
            return tuple(ro)

        translatable = set(self._translatable_fields())
        for f in self.model._meta.fields:
            if f.name not in translatable and f.name not in ro:
                ro.append(f.name)
        if 'slug' not in ro:
            ro.append('slug')
        return tuple(ro)

    def get_form(self, request, obj=None, change=False, **kwargs):
        base_form = super().get_form(request, obj=obj, change=change, **kwargs)
        lang = self._get_lang(request)
        if lang == 'en' or not obj or not getattr(obj, 'pk', None):
            return base_form

        translatable = self._translatable_fields()
        existing = {
            ct.field: ct.text
            for ct in ContentTranslation.objects.filter(
                model='interactivetest',
                object_id=obj.pk,
                field__in=translatable,
                lang=lang,
            )
        }

        class TranslatedForm(base_form):
            def __init__(self2, *args, **kwargs2):
                super().__init__(*args, **kwargs2)
                if self2.is_bound:
                    return
                for field in translatable:
                    if field not in self2.fields:
                        continue
                    self2.initial[field] = existing.get(field, getattr(obj, field, ''))

        return TranslatedForm

    def save_model(self, request, obj, form, change):
        lang = self._get_lang(request)
        translatable = self._translatable_fields()

        if lang == 'en' or not obj.pk:
            super().save_model(request, obj, form, change)
            return

        original = self.model.objects.get(pk=obj.pk)
        for field in translatable:
            if hasattr(obj, field):
                setattr(obj, field, getattr(original, field))
        super().save_model(request, obj, form, change)

        for field in translatable:
            if field not in form.cleaned_data:
                continue
            text = (form.cleaned_data.get(field) or '').strip()
            if not text:
                continue
            ContentTranslation.objects.update_or_create(
                model='interactivetest',
                object_id=obj.pk,
                field=field,
                lang=lang,
                defaults={
                    'text': text,
                    'is_ai': False,
                    'verified': True,
                    'locked': True,
                },
            )

    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        extra_context = extra_context or {}
        extra_context['mw_langs'] = self._translation_langs()
        extra_context['mw_current_lang'] = self._get_lang(request)
        extra_context['mw_object_id'] = object_id
        return super().changeform_view(request, object_id, form_url, extra_context=extra_context)


# ===== NEWSLETTER ADMIN =====

@admin.register(NewsletterSubscriber, site=admin_site)
class NewsletterSubscriberAdmin(admin.ModelAdmin):
    list_display = ('email', 'lang', 'is_confirmed', 'is_active', 'subscribed_at', 'confirmed_at', 'brevo_synced')
    list_filter = ('is_confirmed', 'is_active', 'lang', 'subscribed_at')
    search_fields = ('email', 'brevo_id')
    readonly_fields = ('confirm_token', 'unsub_token', 'subscribed_at', 'confirmed_at', 'unsubscribed_at', 'brevo_synced')
    actions = ['confirm_selected', 'unsubscribe_selected', 'sync_to_brevo']
    
    def confirm_selected(self, request, queryset):
        for subscriber in queryset:
            subscriber.confirm()
    confirm_selected.short_description = "Confirm selected subscribers"
    
    def unsubscribe_selected(self, request, queryset):
        for subscriber in queryset:
            subscriber.unsubscribe()
    unsubscribe_selected.short_description = "Unsubscribe selected subscribers"
    
    def sync_to_brevo(self, request, queryset):
        from .newsletter_views import _sync_to_brevo
        for subscriber in queryset.filter(is_confirmed=True, is_active=True):
            _sync_to_brevo(subscriber)
    sync_to_brevo.short_description = "Sync confirmed to Brevo"


# ===== REGISTER MODELS WITH CUSTOM ADMIN SITE =====

# Content Management (Primary)
_safe_register(admin_site, BackgroundImage, BackgroundImageAdmin)
_safe_register(admin_site, QuoteImage, QuoteImageAdmin)
_safe_register(admin_site, UsefulResource, UsefulResourceAdmin)
_safe_register(admin_site, TiredPage, TiredPageAdmin)
_safe_register(admin_site, AboutPage, AboutPageAdmin)
_safe_register(admin_site, TiredFeedback)

# Articles
_safe_register(admin_site, ArticleCategory, ArticleCategoryAdmin)
# _safe_register(admin_site, ArticleRating, ArticleRatingAdmin)
_safe_register(admin_site, ArticlePost, ArticlePostAdmin)

# Videos
_safe_register(admin_site, Video, VideoAdmin)
_safe_register(admin_site, VideoCategory)
_safe_register(admin_site, FeaturedYouTubeVideo, FeaturedYouTubeVideoAdmin)
_safe_register(admin_site, YouTubeCategory)

# Content Management (Primary)
_safe_register(admin_site, SiteText, SiteTextAdmin)
_safe_register(admin_site, SiteTextTranslation, SiteTextTranslationAdmin)
_safe_register(admin_site, ContentTranslation, ContentTranslationAdmin)
_safe_register(admin_site, TranslationCache)
_safe_register(admin_site, InteractiveTest, InteractiveTestAdmin)
_safe_register(admin_site, InteractiveTestAxis)
_safe_register(admin_site, InteractiveTestQuestion)
_safe_register(admin_site, StateGlossaryEntry, StateGlossaryEntryAdmin)
_safe_register(admin_site, Glossary)
_safe_register(admin_site, GlossaryEntry)

# Analytics (Grouped)
_safe_register(admin_site, VisitorSession, VisitorSessionAdmin)
_safe_register(admin_site, PageView, PageViewAdmin)
_safe_register(admin_site, DailyStats, DailyStatsAdmin)
_safe_register(admin_site, TelegramReport, TelegramReportAdmin)

# Authentication
_safe_register(admin_site, User, UserAdmin)
_safe_register(admin_site, Group)

# Newsletter (already registered with decorator above)
# NewsletterSubscriber is registered via @admin.register decorator


# ===== GUIDE ASSET (PDFs & Modal) =====
class GuideAssetAdminForm(forms.ModelForm):
    modal_show_on_pages_list = forms.MultipleChoiceField(
        required=False,
        choices=(),
        widget=forms.CheckboxSelectMultiple,
        label='Show modal on pages',
    )
    modal_exclude_pages_list = forms.MultipleChoiceField(
        required=False,
        choices=(),
        widget=forms.CheckboxSelectMultiple,
        label='Never show modal on pages',
    )

    class Meta:
        model = GuideAsset
        fields = '__all__'

    def _parse_csv(self, value):
        if not value:
            return []
        return [v.strip() for v in value.split(',') if v.strip()]

    def _dump_csv(self, values):
        values = [v.strip() for v in (values or []) if v.strip()]
        values = sorted(set(values))
        return ','.join(values)

    def _get_url_name_choices(self):
        allowed = [
            'home',
            'video_gallery',
            'youtube_favorites',
            'useful_resources',
            'articles',
            'tired',
            'about',
            'support',
        ]
        return [(n, n) for n in allowed]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        choices = self._get_url_name_choices()
        self.fields['modal_show_on_pages_list'].choices = choices
        self.fields['modal_exclude_pages_list'].choices = choices

        instance = getattr(self, 'instance', None)
        if instance and instance.pk:
            self.initial['modal_show_on_pages_list'] = self._parse_csv(instance.modal_show_on_pages)
            self.initial['modal_exclude_pages_list'] = self._parse_csv(instance.modal_exclude_pages)

    def clean(self):
        cleaned = super().clean()
        cleaned['modal_show_on_pages'] = self._dump_csv(cleaned.get('modal_show_on_pages_list'))
        cleaned['modal_exclude_pages'] = self._dump_csv(cleaned.get('modal_exclude_pages_list'))
        return cleaned


@admin.register(GuideAsset, site=admin_site)
class GuideAssetAdmin(admin.ModelAdmin):
    """Admin for managing PDF guides and modal settings."""
    
    form = GuideAssetAdminForm

    exclude = ('modal_show_on_pages', 'modal_exclude_pages')

    fieldsets = (
        ('Modal Settings', {
            'fields': ('modal_enabled', 'modal_delay_seconds'),
            'description': 'Toggle the promotion modal on/off site-wide'
        }),
        ('Modal Page Control', {
            'fields': ('modal_show_on_pages_list', 'modal_exclude_pages_list'),
            'description': 'Select pages using checkboxes. SHOW: empty=all pages (except excluded).'
        }),
        ('PDF Files - Upload all language versions', {
            'fields': (
                ('pdf_en', 'pdf_de'),
                ('pdf_es', 'pdf_fr'),
                ('pdf_it', 'pdf_nl'),
                ('pdf_pl', 'pdf_pt'),
                ('pdf_uk',),
            ),
            'description': 'Upload PDF files for each language. Files stored in media/guides/pdf/'
        }),
    )
    
    def has_add_permission(self, request):
        # Prevent creating multiple instances - singleton pattern
        return not GuideAsset.objects.exists()
    
    def has_delete_permission(self, request, obj=None):
        # Prevent deleting the singleton instance
        return False

    def save_model(self, request, obj, form, change):
        if 'modal_show_on_pages' in form.cleaned_data:
            obj.modal_show_on_pages = form.cleaned_data['modal_show_on_pages']
        if 'modal_exclude_pages' in form.cleaned_data:
            obj.modal_exclude_pages = form.cleaned_data['modal_exclude_pages']
        super().save_model(request, obj, form, change)
    
    def get_actions(self, request):
        actions = super().get_actions(request)
        if 'delete_selected' in actions:
            del actions['delete_selected']
        return actions

import game.admin  # noqa: E402,F401