import re
from django.core.management.base import BaseCommand
from main.models import ArticlePost

# Map: old_slug -> new_slug
REPLACEMENTS = {
    # Definite matches (article exists under a longer slug)
    "the-false-awake": "the-false-awake-when-you-feel-fine-but-your-brain-isnt",
    "the-sovereign-morning": "the-sovereign-morning-why-the-first-90-minutes-decide-your-whole-day",
    "the-adenosine-trap": "the-adenosine-trap-why-youre-awake-but-not-awake",
    "one-minute-self-worth-intervention-neurobiology": "the-one-minute-sovereignty-the-neurobiology-of-self-compassion",

    # Missing targets: replaced with closest semantic published article
    "sleep-pressure-the-debt-you-cannot-fake": "scrolling-is-not-rest-what-your-brain-actually-needs",
    "cortisol-the-double-edged-messenger": "high-voltage-stress-a-technicians-guide-to-stabilizing-your-nervous-system",
}

# Regex to match internal article links, capturing the slug
_HREF_RE = re.compile(
    r'(href\s*=\s*["\'])(https?://(?:[^/]+)?)?(/en/articles/)([a-z0-9-]+)(/?(?:\?[^"\'#]*)?(?:#[^"\']*)?)(["\'])',
    re.IGNORECASE,
)


def replace_in_html(html: str, replacements: dict):
    changed = False
    diff = []  # list of (old_link, new_link)

    def _replacer(m):
        nonlocal changed
        prefix = m.group(1)          # href=" or href='
        domain = m.group(2) or ''    # https://mindwaves.live or empty
        path_prefix = m.group(3)     # /en/articles/
        slug = m.group(4)            # old slug
        suffix = m.group(5) or ''    # trailing slash / query / hash
        quote = m.group(6)           # closing " or '

        new_slug = replacements.get(slug)
        if not new_slug:
            return m.group(0)

        changed = True
        old_link = m.group(0)
        # Preserve domain if present; if relative, keep relative
        new_link = f'{prefix}{domain}{path_prefix}{new_slug}{suffix}{quote}'
        diff.append((old_link, new_link))
        return new_link

    new_html = _HREF_RE.sub(_replacer, html)
    return new_html, changed, diff


class Command(BaseCommand):
    help = "Bulk-replace internal article slugs inside ArticlePost.content (dry-run by default)."

    def add_arguments(self, parser):
        parser.add_argument(
            '--apply',
            action='store_true',
            dest='apply',
            default=False,
            help='Apply changes to the database (without this flag only previews diffs).',
        )
        parser.add_argument(
            '--article-id',
            type=int,
            default=0,
            help='Process only a single article by ID.',
        )
        parser.add_argument(
            '--article-slug',
            type=str,
            default='',
            help='Process only a single article by slug.',
        )

    def handle(self, *args, **options):
        apply = options['apply']
        article_id = int(options.get('article_id') or 0)
        article_slug = (options.get('article_slug') or '').strip()

        qs = ArticlePost.objects.all()
        if article_id:
            qs = qs.filter(id=article_id)
        if article_slug:
            qs = qs.filter(slug=article_slug)

        total_articles = 0
        total_links = 0
        changed_articles = 0

        for art in qs:
            total_articles += 1
            new_content, changed, diff = replace_in_html(art.content, REPLACEMENTS)
            if not changed:
                continue

            changed_articles += 1
            total_links += len(diff)

            self.stdout.write(self.style.NOTICE(f"\n--- Article {art.id} | {art.slug} ---"))
            for old_link, new_link in diff:
                self.stdout.write(f"  OLD: {old_link}")
                self.stdout.write(f"  NEW: {new_link}")

            if apply:
                art.content = new_content
                art.save(update_fields=['content'])
                self.stdout.write(self.style.SUCCESS(f"  [SAVED] Article {art.id}"))
            else:
                self.stdout.write(self.style.WARNING(f"  [DRY-RUN] No changes saved for article {art.id}"))

        self.stdout.write(self.style.NOTICE(
            f"\nSummary: {total_articles} articles scanned, "
            f"{changed_articles} articles affected, "
            f"{total_links} link(s) would be updated."
        ))

        if not apply and total_links > 0:
            self.stdout.write(self.style.WARNING(
                "\nThis was a dry run. Add --apply to persist changes."
            ))
