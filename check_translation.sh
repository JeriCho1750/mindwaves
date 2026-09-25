#!/bin/bash

# Quick translation status check
# Resolve project root as folder of this script
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "🌊 Quick Translation Status"
echo "=========================="

# Check if process is running
if [ -f "translation.pid" ]; then
    PID=$(cat translation.pid)
    if ps -p "$PID" > /dev/null 2>&1; then
        echo "🔄 Status: RUNNING (PID: $PID)"
    else
        echo "⏸️  Status: STOPPED"
        rm -f translation.pid
    fi
else
    echo "⏸️  Status: NOT RUNNING"
fi

# Show current task
if [ -f "translation_status.txt" ]; then
    CURRENT=$(cat translation_status.txt)
    echo "📊 Current: $CURRENT"
fi

echo ""
echo "📈 Progress Summary:"

# Quick progress check
docker-compose exec -T web python manage.py shell -c "
from django.conf import settings
from main.models import SiteText, SiteTextTranslation
from main.services.translation_service import remaining_budget

all_langs = [code for code, _ in getattr(settings, 'LANGUAGES', [('en', 'English')]) if code != 'en']
total_site_texts = SiteText.objects.count()

print(f'💰 Budget: {remaining_budget():,} chars')
print('📝 Site Texts:')
for lang in all_langs:
    translated = SiteTextTranslation.objects.filter(lang=lang).count()
    progress = (translated / total_site_texts * 100) if total_site_texts > 0 else 0
    status = '✅' if progress >= 100 else '🔄' if progress > 0 else '⏸️'
    print(f'  {status} {lang.upper()}: {progress:.1f}%')
" 2>/dev/null

echo ""
echo "Commands:"
echo "  ./run_translation_background.sh start   - Start background translation"
echo "  ./run_translation_background.sh status  - Detailed status"
echo "  ./run_translation_background.sh logs    - Live logs"
