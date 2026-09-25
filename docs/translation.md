# MindWaves Translation Guide

This guide explains how translations work with DeepL, how to operate from the Admin UI, and how to use terminal commands.

## Environment and Settings

- Set your DeepL key in `.env`:
  - `DEEPL_ENABLED=True`
  - `DEEPL_API_KEY=YOUR_KEY`
  - `DEEPL_PHASE1_START_UTC=YYYY-MM-DD` (start of phase 1)
  - `DEEPL_PHASE1_MONTHLY_BUDGET=1000000`
  - `DEEPL_PHASE2_MONTHLY_BUDGET=50000`
- Install and migrate:
  - `pip install -r requirements.txt`
  - `python manage.py makemigrations`
  - `python manage.py migrate`

## Translation Pipeline (DeepL only)

- Priorities:
  1. Site UI/texts/SEO (SiteText)
  2. Articles (SEO/headings)
  3. Resources (SEO/headings)
- Exclusions:
  - Do NOT translate Video/YouTube content fields (only UI pages have localized UI texts).
- Caching and Budget:
  - Redis + DB caching of translations.
  - Monthly budget with phases; once exhausted, jobs are paused.

## Background Queue

- Queue model: `TranslationJob`.
- On save of Articles/Resources:
  - Creates language stubs in `ContentTranslation` (copies EN to all langs).
  - Enqueues jobs for DeepL replacement.
- Process jobs:
  - `python manage.py process_translation_jobs --limit 200`
  - Add to cron/systemd timer to run periodically.

## Admin UI

- Glossaries:
  - Menu: Translations → Glossaries.
  - Add a glossary per language (EN → target) and entries (terms).
  - Up to 5 glossaries, up to 100 entries each (recommended by plan).
  - Active glossaries are automatically applied in translations for their target language.
- Articles:
  - Use actions:
    - "Generate translation stubs (copy EN)"
    - "Auto-translate selected (EN → all)"
- Site Texts and Content Translations:
  - Managed via standard admin screens. Locked rows are never overwritten by commands.

## Terminal Commands

### Menu helper

Run helper menu from project root:

- `python translation_menu.py`
- Options:
  - Clear all translations and jobs
  - Translate all (site → SEO → articles → resources)
  - Translate untranslated
  - Translate SEO only
  - Translate site (UI/texts/SEO)
  - Translate site texts
  - Translate articles
  - Translate resources
  - Show budget

### Management commands

- Site texts (DeepL-only):
  - `python manage.py translate_site_texts --langs=de,fr,es,it,pt,nl,pl,uk --skip-existing`
  - SEO only: `python manage.py translate_site_texts --seo-only`
- Articles/Resources (content translations):
  - SEO-only: `python manage.py translate_content_translations --models=articles,resources --langs=de,fr,es,it,pt,nl,pl,uk --seo-only --translate-missing`
  - Missing only: `python manage.py translate_content_translations --models=articles,resources --translate-missing`
- Queue processor:
  - `python manage.py process_translation_jobs --limit 200`

### Glossary management

- List:
  - `python manage.py manage_glossary list`
- Create/Update remote (push local to DeepL):
  - `python manage.py manage_glossary push "Glossary Name"`
- Delete remote for named glossary:
  - `python manage.py manage_glossary delete-remote "Glossary Name"`
- Toggle active:
  - `python manage.py manage_glossary set-active "Glossary Name" on|off`

## Notes

- Supported target languages: de, fr, es, it, pt, nl, pl, uk (RU excluded).
- If a translation is manually edited, set `locked=True` (admin) to prevent automation from overwriting.
- Ensure cron or a scheduler runs `process_translation_jobs` while large batches are being created.
