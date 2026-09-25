import re
from urllib.parse import urlparse

from django.core.management.base import BaseCommand

from main.models import ArticlePost


_HREF_RE = re.compile(r'href\s*=\s*(["\'])(.*?)\1', re.IGNORECASE)


def _extract_article_slugs(html: str):
    if not html:
        return []
    slugs = []
    for _q, href in _HREF_RE.findall(html):
        if not href:
            continue

        u = href.strip()

        if u.startswith('mailto:') or u.startswith('tel:') or u.startswith('#'):
            continue

        try:
            parsed = urlparse(u)
        except Exception:
            continue

        path = parsed.path or ''
        if not path:
            continue

        if path.startswith('/en/articles/'):
            rest = path[len('/en/articles/'):]
            slug = rest.strip('/').split('/')[0].strip()
            if slug:
                slugs.append(slug)
            continue

        if parsed.netloc and parsed.netloc.endswith('mindwaves.live') and '/en/articles/' in path:
            idx = path.find('/en/articles/')
            rest = path[idx + len('/en/articles/'):]
            slug = rest.strip('/').split('/')[0].strip()
            if slug:
                slugs.append(slug)
            continue

    return slugs


class Command(BaseCommand):
    help = "Check internal /en/articles/ links inside ArticlePost.content and report missing targets."

    def add_arguments(self, parser):
        parser.add_argument('--limit', type=int, default=0)
        parser.add_argument('--only-slug', type=str, default='')

    def handle(self, *args, **options):
        limit = int(options.get('limit') or 0)
        only_slug = (options.get('only_slug') or '').strip()

        qs = ArticlePost.objects.filter(is_published=True)
        if only_slug:
            qs = qs.filter(slug=only_slug)
        if limit > 0:
            qs = qs[:limit]

        existing = set(ArticlePost.objects.filter(is_published=True).values_list('slug', flat=True))

        total_links = 0
        total_missing = 0

        for art in qs:
            slugs = _extract_article_slugs(art.content)
            if not slugs:
                continue

            missing = sorted({s for s in slugs if s not in existing})
            total_links += len(slugs)

            if missing:
                total_missing += len(missing)
                self.stdout.write(self.style.WARNING(f"{art.id} {art.slug}: missing -> {', '.join(missing)}"))

        self.stdout.write(self.style.SUCCESS(f"Checked. Links found: {total_links}. Missing targets: {total_missing}."))
