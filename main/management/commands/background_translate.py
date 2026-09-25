import logging
import threading
import json
from django.core.management.base import BaseCommand
from django.conf import settings
from django.core.cache import cache
from django.utils.html import strip_tags
from main.models import ArticlePost, ContentTranslation
from main.services.translation_service import translate_text, get_last_context

logger = logging.getLogger(__name__)

class Command(BaseCommand):
    help = 'Translate selected articles in the background to avoid web timeouts'

    def add_arguments(self, parser):
        parser.add_argument('article_ids', nargs='+', type=int)

    def handle(self, *args, **options):
        article_ids = options['article_ids']
        status_key = f"tr:bg_status:{'_'.join(map(str, article_ids))}"
        
        # Mark as starting
        cache.set(status_key, {'status': 'running', 'progress': 0, 'total': len(article_ids)}, timeout=3600)

        TRANSLATION_LANGS = [l[0] for l in settings.LANGUAGES if l[0] != 'en']
        ARTICLE_FIELDS = ['title', 'excerpt', 'content', 'seo_title', 'seo_description', 'seo_keywords']

        try:
            for idx, aid in enumerate(article_ids):
                try:
                    article = ArticlePost.objects.get(id=aid)
                    self.stdout.write(f"Translating article {aid}: {article.title}")
                    for lang in TRANSLATION_LANGS:
                        self.stdout.write(f"  Target language: {lang}")
                        for field in ARTICLE_FIELDS:
                            src_text = getattr(article, field, None) or ''
                            if not src_text:
                                continue
                            
                            # Skip if locked
                            existing = ContentTranslation.objects.filter(
                                model='articlepost', object_id=article.id, field=field, lang=lang
                            ).first()
                            if existing and existing.locked:
                                self.stdout.write(f"    [SKIP] {field} (locked)")
                                continue

                            translated = translate_text(src_text, "en", lang)
                            if translated:
                                self.stdout.write(f"    [OK] {field}")
                                ContentTranslation.objects.update_or_create(
                                    model='articlepost', object_id=article.id, field=field, lang=lang,
                                    defaults={'text': translated, 'is_ai': True, 'verified': False}
                                )
                                # Invalidate cache
                                cache.delete(f"ct:articlepost:{article.id}:{field}:{lang}:u")
                                cache.delete(f"ct:articlepost:{article.id}:{field}:{lang}:v")
                            else:
                                ctx = get_last_context()
                                err = ctx.get('error', 'unknown')
                                self.stdout.write(self.style.WARNING(f"    [FAIL] {field} - {err}"))
                                err_l = (err or '').lower()
                                if (
                                    'quota exceeded' in err_l
                                    or 'all_keys_exhausted' in err_l
                                    or err_l.startswith('deepl_http_456')
                                    or 'status_code=456' in err_l
                                ):
                                    cache.set(
                                        status_key,
                                        {
                                            'status': 'error',
                                            'error': 'deepl_quota_exceeded',
                                            'detail': err,
                                            'article_id': aid,
                                            'lang': lang,
                                            'field': field,
                                        },
                                        timeout=3600,
                                    )
                                    self.stderr.write(self.style.ERROR(f"Stopping translation early: {err}"))
                                    return

                        # Translate FAQ as JSON into ContentTranslation(field='faq')
                        try:
                            faq_src = getattr(article, 'faq', None) or []
                            if isinstance(faq_src, list) and faq_src:
                                out = []
                                for item in faq_src:
                                    if not isinstance(item, dict):
                                        continue
                                    q_src = (item.get('q') or '').strip()
                                    a_src = (item.get('a') or '').strip()
                                    if not q_src and not a_src:
                                        continue
                                    q_in = strip_tags(q_src) if '<' in q_src else q_src
                                    a_in = strip_tags(a_src) if '<' in a_src else a_src

                                    q_tr = translate_text(q_in, 'en', lang) if q_in else ''
                                    a_tr = translate_text(a_in, 'en', lang) if a_in else ''
                                    out.append({'q': (q_tr or q_in or q_src), 'a': (a_tr or a_in or a_src)})

                                ContentTranslation.objects.update_or_create(
                                    model='articlepost', object_id=article.id, field='faq', lang=lang,
                                    defaults={'text': json.dumps(out, ensure_ascii=False), 'is_ai': True, 'verified': False}
                                )
                                cache.delete(f"ct:articlepost:{article.id}:faq:{lang}:u")
                                cache.delete(f"ct:articlepost:{article.id}:faq:{lang}:v")
                                self.stdout.write("    [OK] faq")
                        except Exception as e:
                            logger.error(f"Error translating faq for article {aid}: {e}")

                    # Update progress
                    progress = int(((idx + 1) / len(article_ids)) * 100)
                    cache.set(status_key, {'status': 'running', 'progress': progress, 'total': len(article_ids)}, timeout=3600)
                    
                except ArticlePost.DoesNotExist:
                    continue
                except Exception as e:
                    logger.error(f"Error translating article {aid}: {e}")

            cache.set(status_key, {'status': 'completed', 'progress': 100}, timeout=3600)
            self.stdout.write(self.style.SUCCESS(f"Successfully translated articles {article_ids}"))

        except Exception as e:
            cache.set(status_key, {'status': 'error', 'error': str(e)}, timeout=3600)
            self.stderr.write(self.style.ERROR(f"Background translation failed: {e}"))
