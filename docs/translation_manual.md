# 🌊 MindWaves Translation Manual

## Quick Commands

### Interactive Menu
```bash
./translate_menu.sh          # Main interactive menu
./check_translation.sh       # Quick status check
```

### Single Language Translation
```bash
# Translate German only
docker-compose exec web python manage.py translate_site_texts --lang=de

# With overwrite
docker-compose exec web python manage.py translate_site_texts --lang=de --overwrite-all

# Skip existing
docker-compose exec web python manage.py translate_site_texts --lang=de --skip-existing
```

### Content Translation
```bash
# Resources
docker-compose exec web python manage.py translate_content_translations --models=resources --langs=de

# Articles  
docker-compose exec web python manage.py translate_content_translations --models=articles --langs=de
```

### Background Processing
```bash
./run_translation_background.sh start    # Start background
./run_translation_background.sh status   # Check status
./run_translation_background.sh stop     # Stop process
./run_translation_background.sh logs     # View logs
```

### Status & Budget
```bash
docker-compose exec web python manage.py translation_status
```

## Admin Interface

### Access: `http://server:8000/gramm/`

### Available Sections:
1. **Languages** - Enable/disable languages
2. **Site Texts** - Edit source texts
3. **Site Text Translations** - Edit translations
4. **Content Translations** - Edit resource/article translations
5. **Translation Cache** - Manage cache

### Bulk Actions in Admin:
- Select multiple Site Texts → "Bulk translate selected texts"
- Choose target languages → Click "Go"
- Edit translations directly in admin panels

## Languages Supported
- DE (German), FR (French), ES (Spanish), IT (Italian)
- PT (Portuguese), NL (Dutch), PL (Polish), UK (Ukrainian)

## Troubleshooting
```bash
# Test translation
docker-compose exec web python manage.py shell -c "
from main.services.translation_service import translate_text
print(translate_text('Hello', 'en', 'de'))
"

# Check budget
docker-compose exec web python manage.py shell -c "
from main.services.translation_service import remaining_budget
print(f'Budget: {remaining_budget():,}')
"
```
