from django.core.management.base import BaseCommand
from django.utils.text import slugify
from django.db import transaction

from main.models import (
    SiteText,
    ArticleCategory,
    VideoCategory,
    YouTubeCategory,
    ArticlePost,
    Video,
    FeaturedYouTubeVideo,
    UsefulResource,
    BackgroundImage,
    QuoteImage,
)


class Command(BaseCommand):
    help = "Register model texts (categories, titles) into SiteText to enable translations. Safe to re-run."

    def add_arguments(self, parser):
        parser.add_argument("--only", type=str, default="", help="Comma-separated groups: categories,articles,videos,youtube,resources,backgrounds,quotes,all (default: all)")

    def handle(self, *args, **opts):
        groups = {x.strip() for x in (opts.get("only") or "").lower().split(",") if x.strip()}
        if not groups or "all" in groups:
            groups = {"categories", "articles", "videos", "youtube", "resources", "backgrounds", "quotes"}

        created = 0

        def ensure_key(key: str, default_en: str):
            nonlocal created
            st, was_created = SiteText.objects.get_or_create(key=key, defaults={"default_en": default_en or ""})
            if not was_created and (default_en or "") and st.default_en != default_en:
                # keep first default_en unless empty; do not overwrite user edits
                if not st.default_en:
                    st.default_en = default_en
                    st.save(update_fields=["default_en"])
            created += 1 if was_created else 0

        # Categories (with both generic and specific namespaces for templates' flexibility)
        if "categories" in groups:
            for c in ArticleCategory.objects.all():
                ensure_key(f"article.category.{c.slug}", c.name)
                ensure_key(f"category.{c.slug}", c.name)
            for c in VideoCategory.objects.all():
                ensure_key(f"video.category.{c.slug}", c.name)
                ensure_key(f"category.{c.slug}", c.name)
            for c in YouTubeCategory.objects.all():
                ensure_key(f"youtube.category.{c.slug}", c.name)
                ensure_key(f"category.{c.slug}", c.name)

        if "articles" in groups:
            for a in ArticlePost.objects.all():
                ensure_key(f"article.post.{a.slug}.title", a.title)

        if "videos" in groups:
            for v in Video.objects.all():
                ensure_key(f"video.{v.pk}.title", v.title)
                # Long description text for translation (if present)
                if getattr(v, "description", None):
                    ensure_key(f"video.{v.pk}.text", v.description)

        if "youtube" in groups:
            for y in FeaturedYouTubeVideo.objects.all():
                # prefer explicit title; if empty, derive from URL id
                title = y.title or y.youtube_url
                ensure_key(f"youtube.video.{y.pk}.title", title)
                if getattr(y, "description", None):
                    ensure_key(f"youtube.video.{y.pk}.text", y.description)

        if "resources" in groups:
            for r in UsefulResource.objects.all():
                ensure_key(f"resource.{r.pk}.title", r.title)
                if getattr(r, "description", None):
                    ensure_key(f"resource.{r.pk}.text", r.description)

        if "backgrounds" in groups:
            for b in BackgroundImage.objects.all():
                ensure_key(f"background.{b.pk}.title", b.title)

        if "quotes" in groups:
            for q in QuoteImage.objects.all():
                ensure_key(f"quote.{q.pk}.title", q.title)
                ensure_key(f"quote.{q.pk}.text", q.quote_text)

        self.stdout.write(self.style.SUCCESS(f"Done. SiteText keys ensured/checked: {created} new keys."))
