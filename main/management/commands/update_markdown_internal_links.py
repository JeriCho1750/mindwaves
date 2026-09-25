import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from django.core.management.base import BaseCommand
from django.utils.text import slugify


_ADMIN_FIELD_RE = {
    "title": re.compile(r"^\*\*Title:\*\*\s*(.+?)\s*$", re.M),
    "slug": re.compile(r"^\*\*Slug:\*\*\s*(.+?)\s*$", re.M),
    "seo_keywords": re.compile(r"^\*\*SEO keywords:\*\*\s*(.+?)\s*$", re.M),
    "categories": re.compile(r"^\*\*Categories:\*\*\s*(.+?)\s*$", re.M),
}

_INTERNAL_LINKS_BLOCK_RE = re.compile(
    r"(?P<head><h2[^>]*>\s*Internal links\s*</h2>\s*(?:<p>.*?</p>\s*)?<ul>)"
    r"(?P<items>.*?)"
    r"(?P<tail></ul>)",
    re.IGNORECASE | re.DOTALL,
)

_REFERENCES_H2_RE = re.compile(r"<h2[^>]*>\s*References\s*</h2>", re.IGNORECASE)

_GLOSSARY_LINE_RE = re.compile(r"^<p><em>Glossary links:</em>\s*(?P<body>.*?)</p>\s*$", re.IGNORECASE | re.M)
_PLAIN_GLOSSARY_LINE_RE = re.compile(r"^Glossary links:\s*(?P<body>.*?)\s*$", re.IGNORECASE | re.M)

_REF_LINE_LINK_PLACEHOLDER_RE = re.compile(r"\(link\)\s*$", re.IGNORECASE)
_URL_IN_PARENS_RE = re.compile(r"\((https?://[^\s)]+)\)")
_DOI_RE = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+\b", re.IGNORECASE)

_PRACTICAL_TAKEAWAYS_BLOCK_RE = re.compile(
    r"(?P<block><h2[^>]*>\s*Practical takeaways\s*</h2>\s*(?P<body>.*?))(?=(<h2[^>]*>|<hr\s*/?>))",
    re.IGNORECASE | re.DOTALL,
)
_HTML_LI_RE = re.compile(r"<li\b", re.IGNORECASE)


@dataclass(frozen=True)
class MdArticle:
    file_path: Path
    slug: str
    title: str
    categories: Tuple[str, ...]
    keywords: Tuple[str, ...]


def _extract_admin_fields(md_text: str) -> dict:
    data: dict = {}
    for key, rx in _ADMIN_FIELD_RE.items():
        m = rx.search(md_text)
        if m:
            data[key] = m.group(1).strip()
    return data


def _split_csv(s: str) -> Tuple[str, ...]:
    if not s:
        return tuple()
    parts = [p.strip() for p in s.split(",") if p.strip()]
    return tuple(parts)


def _norm_tokens(items: Sequence[str]) -> Tuple[str, ...]:
    out: List[str] = []
    for it in items:
        t = (it or "").strip().lower()
        if not t:
            continue
        out.append(t)
    return tuple(out)


def _score(a: MdArticle, b: MdArticle) -> int:
    a_cats = set(_norm_tokens(a.categories))
    b_cats = set(_norm_tokens(b.categories))
    a_kw = set(_norm_tokens(a.keywords))
    b_kw = set(_norm_tokens(b.keywords))

    cat_overlap = len(a_cats & b_cats)
    kw_overlap = len(a_kw & b_kw)
    return cat_overlap * 5 + kw_overlap


def _choose_related(src: MdArticle, all_articles: List[MdArticle], k: int = 3) -> List[MdArticle]:
    scored: List[Tuple[int, str, MdArticle]] = []
    for cand in all_articles:
        if cand.slug == src.slug:
            continue
        s = _score(src, cand)
        scored.append((s, cand.slug, cand))

    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    out: List[MdArticle] = []
    for s, _slug, cand in scored:
        if len(out) >= k:
            break
        if s <= 0:
            continue
        out.append(cand)

    if len(out) < k:
        for _s, _slug, cand in scored:
            if len(out) >= k:
                break
            if cand in out:
                continue
            out.append(cand)

    return out[:k]


def _make_li(a: MdArticle) -> str:
    return f'  <li><a href="https://mindwaves.live/en/articles/{a.slug}/">{a.title}</a></li>'


def _build_internal_links_block(related: List[MdArticle]) -> str:
    lis = "\n".join([_make_li(a) for a in related])
    return (
        '<h2 style="margin-left:0;">Internal links</h2>\n\n'
        '<p>Explore these related guides:</p>\n\n'
        '<ul>\n'
        f'{lis}\n'
        '</ul>'
    )


def _build_practical_takeaways_block(src: MdArticle) -> str:
    # Minimal, non-destructive: a short actionable section without rewriting existing text.
    return (
        '<h2 style="margin-left:0;">Practical takeaways</h2>\n\n'
        '<ul>\n'
        '  <li>Identify the trigger: name the state (not the identity).</li>\n'
        '  <li>Reduce baseline load first (sleep, conflict input, chronic overstimulation).</li>\n'
        '  <li>Use small downshifts daily (walks, longer exhales, orientation).</li>\n'
        '  <li>Track patterns over weeks, not hours—states change through repetition.</li>\n'
        '</ul>\n\n'
    )


def _make_glossary_links(body: str) -> str:
    parts = [p.strip() for p in (body or '').split(',') if p.strip()]
    if not parts:
        return body
    links = []
    for term in parts:
        slug = slugify(term)
        if slug:
            links.append(f'<a href="https://mindwaves.live/en/glossary/{slug}/">{term}</a>')
        else:
            links.append(term)
    return ', '.join(links)


def _fix_glossary_lines(text: str) -> Tuple[str, bool]:
    # User preference: remove glossary footer lines entirely.
    new_text = _GLOSSARY_LINE_RE.sub("", text)
    new_text2 = _PLAIN_GLOSSARY_LINE_RE.sub("", new_text)
    changed = new_text2 != text
    return new_text2, changed


def _ensure_practical_takeaways(md_text: str, related: List[MdArticle], insert_pos: int) -> Tuple[str, bool]:
    """Ensure Practical takeaways exists. Replace only if it's clearly too short."""
    m = _PRACTICAL_TAKEAWAYS_BLOCK_RE.search(md_text)
    takeaways = _build_practical_takeaways_block(related[0] if related else MdArticle(Path('.'), '', '', tuple(), tuple()))

    if not m:
        new_text = md_text[:insert_pos].rstrip() + "\n\n" + takeaways + md_text[insert_pos:]
        return new_text, True

    li_count = len(_HTML_LI_RE.findall(m.group('body') or ""))
    if li_count >= 3:
        return md_text, False

    # Too short -> replace whole block.
    new_text = md_text[: m.start('block')].rstrip() + "\n\n" + takeaways + md_text[m.end('block') :].lstrip()
    return new_text, True


def _fix_reference_links(text: str) -> Tuple[str, bool]:
    # If a reference line ends with (link) but contains a DOI or explicit URL, replace with anchor.
    changed = False
    lines = text.splitlines()
    out_lines: List[str] = []
    for ln in lines:
        if '(link)' not in ln.lower():
            out_lines.append(ln)
            continue

        url_m = _URL_IN_PARENS_RE.search(ln)
        doi_m = _DOI_RE.search(ln)
        url = None
        if url_m:
            url = url_m.group(1)
        elif doi_m:
            url = f"https://doi.org/{doi_m.group(0)}"

        if url and _REF_LINE_LINK_PLACEHOLDER_RE.search(ln):
            new_ln = _REF_LINE_LINK_PLACEHOLDER_RE.sub(f'(<a href="{url}" rel="nofollow noopener noreferrer" target="_blank">link</a>)', ln)
            if new_ln != ln:
                changed = True
            out_lines.append(new_ln)
        else:
            out_lines.append(ln)

    return "\n".join(out_lines), changed


def _update_md_text(md_text: str, related: List[MdArticle]) -> Tuple[str, bool]:
    new_block = _build_internal_links_block(related)

    md_text, g_changed = _fix_glossary_lines(md_text)
    md_text, r_changed = _fix_reference_links(md_text)
    changed_any = g_changed or r_changed

    m = _INTERNAL_LINKS_BLOCK_RE.search(md_text)
    if m:
        # Ensure a Practical takeaways block exists right before Internal links.
        md_text, t_changed = _ensure_practical_takeaways(md_text, related, insert_pos=m.start())
        changed_any = changed_any or t_changed
        replacement = m.group("head") + "\n" + "\n".join([_make_li(a) for a in related]) + "\n" + m.group("tail")
        new_text = _INTERNAL_LINKS_BLOCK_RE.sub(replacement, md_text, count=1)
        return new_text, (new_text != md_text) or changed_any

    ref_m = _REFERENCES_H2_RE.search(md_text)
    if ref_m:
        idx = ref_m.start()
        # Keep behavior: if a file still has a References header, inject takeaways + internal links before it.
        takeaways = _build_practical_takeaways_block(related[0] if related else MdArticle(Path('.'), '', '', tuple(), tuple()))
        insert = takeaways + new_block + "\n\n"
        new_text = md_text[:idx].rstrip() + "\n\n" + insert + md_text[idx:]
        return new_text, True

    # No Internal links block found: append takeaways (if missing) + internal links.
    md_text2, t_changed = _ensure_practical_takeaways(md_text.rstrip() + "\n", related, insert_pos=len(md_text.rstrip() + "\n"))
    new_text = md_text2.rstrip() + "\n\n" + new_block + "\n"
    return new_text, True or t_changed


class Command(BaseCommand):
    help = "Update Internal links blocks inside markdown sources under articles/"

    def add_arguments(self, parser):
        parser.add_argument("--articles-dir", type=str, default="/app/articles")
        parser.add_argument("--limit", type=int, default=0)
        parser.add_argument("--only-folder", type=str, default="")
        parser.add_argument("--apply", action="store_true", default=False)

    def handle(self, *args, **options):
        articles_dir = Path(options["articles_dir"])
        if not articles_dir.exists():
            raise SystemExit(f"articles dir not found: {articles_dir}")

        only_folder = (options.get("only_folder") or "").strip()
        limit = int(options.get("limit") or 0)
        apply = bool(options.get("apply"))

        md_paths = sorted(articles_dir.glob("**/*.md"))
        if only_folder:
            md_paths = [p for p in md_paths if str(p.relative_to(articles_dir)).startswith(only_folder.rstrip("/") + "/")]
        if limit > 0:
            md_paths = md_paths[:limit]

        articles: List[MdArticle] = []
        for p in md_paths:
            text = p.read_text(encoding="utf-8")
            fields = _extract_admin_fields(text)
            slug = (fields.get("slug") or "").strip()
            title = (fields.get("title") or "").strip()
            if not slug or not title:
                continue
            kw = _split_csv(fields.get("seo_keywords") or "")
            cats = _split_csv(fields.get("categories") or "")
            articles.append(MdArticle(file_path=p, slug=slug, title=title, categories=cats, keywords=kw))

        by_slug = {a.slug: a for a in articles}

        changed = 0
        scanned = 0
        for a in articles:
            scanned += 1
            related = _choose_related(a, list(by_slug.values()), k=3)
            text = a.file_path.read_text(encoding="utf-8")
            new_text, did_change = _update_md_text(text, related)
            if not did_change:
                continue

            changed += 1
            rel = [r.slug for r in related]
            self.stdout.write(f"{a.file_path.relative_to(articles_dir)} -> {', '.join(rel)}")
            if apply:
                a.file_path.write_text(new_text, encoding="utf-8")

        self.stdout.write(self.style.SUCCESS(f"Done. Scanned: {scanned}. Updated: {changed}. Apply: {apply}"))
