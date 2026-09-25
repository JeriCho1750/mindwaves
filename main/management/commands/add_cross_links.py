#!/usr/bin/env python3
"""
Добавление перекрёстных ссылок между всеми статьями
Каждая статья получает 2-4 релевантные ссылки на другие статьи
"""
import re
from django.core.management.base import BaseCommand
from main.models import ArticlePost


def _kw_set(s: str) -> set[str]:
    if not s:
        return set()
    parts = [p.strip().lower() for p in s.split(',')]
    return {p for p in parts if p}


def _cat_set(article: ArticlePost) -> set[str]:
    return {c.slug for c in article.categories.all()}


def _is_link_target_available(source: ArticlePost, target: ArticlePost) -> bool:
    # Avoid 404 at the time source becomes visible:
    # - allow already published
    # - allow scheduled to be published not later than the source
    # - allow drafts (no published_at) to link with each other
    if target.is_published:
        return True
    if not target.published_at and not source.published_at:
        return True
    return target.published_at and source.published_at and target.published_at <= source.published_at


def _score_similarity(source: ArticlePost, target: ArticlePost) -> int:
    # Weighted overlap:
    # - categories: strong signal
    # - seo keywords: medium signal
    # - small bonus if both are published (more stable)
    s_c = _cat_set(source)
    t_c = _cat_set(target)
    cat_overlap = len(s_c & t_c)

    s_k = _kw_set(source.seo_keywords)
    t_k = _kw_set(target.seo_keywords)
    kw_overlap = len(s_k & t_k)

    score = cat_overlap * 3 + kw_overlap
    if source.is_published and target.is_published:
        score += 1
    return score


def _build_internal_links_html(source: ArticlePost, targets: list[ArticlePost]) -> str:
    # Format similar to existing articles: header + bulleted list with a short explanation.
    html = '<h2>Internal Links</h2>\n<ul>\n'
    for t in targets:
        desc = (t.excerpt or t.seo_description or '').strip()
        if desc:
            desc = re.sub(r"\s+", " ", desc)[:140]
            html += f'<li><a href="/en/articles/{t.slug}/">{t.title}</a> — {desc}</li>\n'
        else:
            html += f'<li><a href="/en/articles/{t.slug}/">{t.title}</a></li>\n'
    html += '</ul>'
    return html


def _insert_before_takeaway(html: str, insert_html: str) -> str:
    # Prefer inserting before "The Takeaway" section if present.
    takeaway_rx = re.compile(r"(<h2[^>]*>\s*The Takeaway\s*</h2>)", re.I)
    m = takeaway_rx.search(html or '')
    if not m:
        return (html or '') + '\n\n' + insert_html
    return (html or '')[:m.start()] + insert_html + '\n\n' + (html or '')[m.start():]


class Command(BaseCommand):
    help = "Add cross-links between all articles"

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Preview without changes')

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        updated = 0

        qs = (
            ArticlePost.objects.all()
            .prefetch_related('categories')
            .order_by('id')
        )
        all_articles = list(qs)

        for article in all_articles:
            # Already has internal links section
            if re.search(r"<h2[^>]*>\s*Internal Links\s*</h2>", article.content or '', re.I):
                continue

            candidates = []
            for other in all_articles:
                if other.id == article.id:
                    continue
                if not _is_link_target_available(article, other):
                    continue
                score = _score_similarity(article, other)
                if score <= 0:
                    continue
                candidates.append((score, other))

            candidates.sort(key=lambda x: (x[0], x[1].published_at, x[1].id), reverse=True)
            top = [c[1] for c in candidates[:3]]
            if not top:
                continue

            links_html = _build_internal_links_html(article, top)
            new_content = _insert_before_takeaway(article.content or '', links_html)

            if dry_run:
                self.stdout.write(f"Would add internal links to: {article.slug}")
                for t in top:
                    self.stdout.write(f"  - {t.slug}")
                continue

            article.content = new_content
            article.save(update_fields=['content'])
            self.stdout.write(self.style.SUCCESS(f"Added internal links to: {article.slug}"))
            updated += 1
        
        action = "Preview" if dry_run else "Done"
        self.stdout.write(self.style.SUCCESS(f"\n{action}: {updated} articles updated"))
