#!/bin/bash

# MindWaves Translation by Single Language
# This script translates one language at a time to avoid API conflicts

# Resolve project root as folder of this script
PROJECT_ROOT="$(cd "$(dirname "$0")" && pwd)"

echo "🌊 MindWaves Translation System - Single Language Mode"
echo "======================================================"

# List of languages to translate
LANGUAGES=("de" "fr" "es" "it" "pt" "nl" "pl" "uk")

echo "📋 Languages to translate: ${LANGUAGES[*]}"
echo "💰 Checking initial budget..."

# Check budget
docker-compose exec web python manage.py shell -c "
from main.services.translation_service import remaining_budget, get_spent_chars
print(f'Budget remaining (month): {remaining_budget():,} chars')
print(f'Budget used (month): {get_spent_chars():,} chars')
"

echo ""
echo "🚀 Starting translation process..."
echo ""

# Translate each language separately
for lang in "${LANGUAGES[@]}"; do
    echo "🔄 Processing language: $lang"
    echo "────────────────────────────────"
    
    # Engine/UI/SEO texts
    echo "📝 Translating Engine/UI/SEO texts to $lang..."
    docker-compose exec web python manage.py translate_site_texts --lang="$lang" --overwrite-all --verbose-log
    
    if [ $? -ne 0 ]; then
        echo "❌ Failed to translate site texts to $lang"
        break
    fi
    
    # Resources
    echo "🔗 Translating Resources to $lang..."
    docker-compose exec web python manage.py translate_content_translations --models=resources --langs="$lang" --overwrite-all --verbose-log
    
    if [ $? -ne 0 ]; then
        echo "❌ Failed to translate resources to $lang"
        break
    fi
    
    # Articles (optional, comment out if too much budget)
    echo "📰 Translating Articles to $lang..."
    docker-compose exec web python manage.py translate_content_translations --models=articles --langs="$lang" --overwrite-all --verbose-log
    
    if [ $? -ne 0 ]; then
        echo "❌ Failed to translate articles to $lang"
        break
    fi
    
    echo "✅ Language $lang completed successfully!"
    echo ""
    
    # Check remaining budget
    echo "💰 Checking remaining budget..."
    docker-compose exec web python manage.py shell -c "
from main.services.translation_service import remaining_budget
remaining = remaining_budget()
print(f'Budget remaining: {remaining:,} chars')
if remaining < 1000:
    print('⚠️  Budget low, consider stopping')
    exit(1)
"
    
    if [ $? -ne 0 ]; then
        echo "🛑 Budget exhausted, stopping translation process"
        break
    fi
    
    echo "⏳ Waiting 60 seconds before next language..."
    sleep 60
done

echo ""
echo "🎉 Translation process completed!"
echo "📊 Final budget status:"
docker-compose exec web python manage.py shell -c "
from main.services.translation_service import remaining_budget, get_spent_chars
print(f'Budget used (month): {get_spent_chars():,} chars')
print(f'Budget remaining (month): {remaining_budget():,} chars')
"
