#!/bin/bash

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

# Resolve project root as folder of this script
PROJECT_ROOT="$(cd "$(dirname "$0")" && pwd)"

show_menu() {
    clear
    echo -e "${BLUE}🌊 MindWaves Translation Manager${NC}"
    echo "=================================="
    echo "1. 📊 Show Status"
    echo "2. 🎯 Translate SiteTexts (UI/SEO)"
    echo "3. 📰 Translate Articles for language"
    echo "4. 🔗 Translate Resources for language"
    echo "5. 📦 Translate Articles + Resources (Full)"
    echo "6. 💰 Budget Info"
    echo "7. ⚙️ Background Manager"
    echo "8. 📋 View Logs"
    echo "9. 🌐 Translate ALL languages (batch)"
    echo "10. 🧹 Clear translations (by model/lang)"
    echo "11. 🧹➡️ Translate after clear (one-shot)"
    echo "12. 🧩 Translate missing only"
    echo "13. 🧹🧹 Clear translations for ALL languages (batch)"
    echo "14. 🧹🧹 Clear EVERYTHING (Articles+Resources) for ALL languages"
    echo "15. 🌐 Translate EVERYTHING for ALL languages (incremental)"
    echo "16. 🧹🌐 Clear & Translate EVERYTHING for ALL languages (one step)"
    echo "0. Exit"
    echo
}

clear_and_translate_everything_batch() {
    # Full one-step: clear all, then translate all (sitetexts overwrite + content incremental)
    read -p "Include article content? (y/N): " inc
    read -p "Continue on errors? (Y/n): " cont
    read -p "Limit objects (0 = all): " lim
    read -p "Global backoff seconds on provider failure streak (default 1800): " gbs
    read -p "Max fail streak before backoff (default 30): " mfs
    read -p "Pause between languages in seconds (default 60): " lang_pause
    lang_pause=${lang_pause:-60}
    langs=(de fr es it pt nl pl uk)
    for lg in "${langs[@]}"; do
        echo "== [$lg] Clearing content translations (resources,articles) =="
        docker-compose exec web python manage.py translate_content_translations --models=resources,articles --langs=$lg --clear-all || echo "Clear failed for $lg"
        echo "== [$lg] SiteTexts overwrite-all =="
        docker-compose exec web python manage.py translate_site_texts --lang=$lg --overwrite-all || echo "SiteTexts failed for $lg"
        echo "== [$lg] Content translations (missing-only) =="
        flags="--models=resources,articles --langs=$lg --translate-missing"
        [ "${inc,,}" = "y" ] && flags="$flags --include-content --max-content-chars 3500"
        [ "${cont,,}" != "n" ] && flags="$flags --continue-on-errors"
        [[ "$lim" =~ ^[0-9]+$ ]] && [ "$lim" != "0" ] && flags="$flags --limit $lim"
        [[ "$gbs" =~ ^[0-9]+$ ]] && flags="$flags --global-backoff-seconds $gbs"
        [[ "$mfs" =~ ^[0-9]+$ ]] && flags="$flags --max-fail-streak $mfs"
        docker-compose exec web python manage.py translate_content_translations $flags || echo "Content failed for $lg"
        echo "-- Pause $lang_pause s before next language --"; sleep "$lang_pause"
    done
    echo "Clear & Translate batch complete."
}

clear_everything_batch() {
    # Clear content translations for all languages, both models
    langs=(de fr es it pt nl pl uk)
    echo "Clearing ContentTranslation for ALL languages (resources,articles): ${langs[*]}"
    read -p "Pause between languages in seconds (default 60): " lang_pause
    lang_pause=${lang_pause:-60}
    for lg in "${langs[@]}"; do
        echo "-- Clearing resources,articles ($lg)"
        docker-compose exec web python manage.py translate_content_translations --models=resources,articles --langs=$lg --clear-all || {
            echo "Failed on $lg, continuing...";
        }
        echo "-- Pause $lang_pause s before next language --"; sleep "$lang_pause"
    done
    echo "Done."
}

translate_everything_batch() {
    # Translate SiteTexts (overwrite) + Content (missing-only) for all languages
    read -p "Include article content? (y/N): " inc
    read -p "Continue on errors? (Y/n): " cont
    read -p "Limit objects (0 = all): " lim
    read -p "Pause between languages in seconds (default 60): " lang_pause
    lang_pause=${lang_pause:-60}
    langs=(de fr es it pt nl pl uk)
    for lg in "${langs[@]}"; do
        echo "== [$lg] SiteTexts overwrite-all =="
        docker-compose exec web python manage.py translate_site_texts --lang="$lg" --overwrite-all || echo "SiteTexts failed for $lg"
        echo "== [$lg] Content translations (missing-only) =="
        flags="--models=\"resources,articles\" --langs=\"$lg\" --translate-missing"
        [ "${inc,,}" = "y" ] && flags="$flags --include-content --max-content-chars 3500"
        [ "${cont,,}" != "n" ] && flags="$flags --continue-on-errors"
        [[ "$lim" =~ ^[0-9]+$ ]] && [ "$lim" != "0" ] && flags="$flags --limit $lim"
        docker-compose exec web python manage.py translate_content_translations $flags || echo "Content failed for $lg"
        echo "-- Pause $lang_pause s before next language --"; sleep "$lang_pause"
    done
    echo "Batch translation complete."
}

clear_translations_batch() {
    # Batch clear for all supported languages
    models=$(select_model)
    langs=(de fr es it pt nl pl uk)
    echo "Clearing translations for $models in ALL languages: ${langs[*]}"
    for lg in "${langs[@]}"; do
        echo "-- Clearing $models ($lg)"
        docker-compose exec web python manage.py translate_content_translations --models="$models" --langs="$lg" --clear-all || {
            echo "Failed on $lg, continuing...";
        }
    done
    echo "Done."
}

select_lang() {
    # Print prompts to stderr so they are NOT captured by command substitution
    >&2 echo "Languages:"
    >&2 echo "1. DE  2. FR  3. ES  4. IT"
    >&2 echo "5. PT  6. NL  7. PL  8. UK"
    read -p "Select (1-8): " choice
    case $choice in
        1) lang="de" ;;
        2) lang="fr" ;;
        3) lang="es" ;;
        4) lang="it" ;;
        5) lang="pt" ;;
        6) lang="nl" ;;
        7) lang="pl" ;;
        8) lang="uk" ;;
        *) echo "Invalid"; return 1 ;;
    esac
    echo "$lang"; return 0
}

translate_sitetexts() {
    lang=$(select_lang) || return 1
    echo "Translating SiteTexts for $lang (overwrite-all)…"
    docker-compose exec web python manage.py translate_site_texts --lang=$lang --overwrite-all
}

select_model() {
    # Print prompts to stderr so they are NOT captured by command substitution
    >&2 echo "Models:"; >&2 echo "1. Articles  2. Resources  3. Both"
    read -p "Select (1-3): " m
    case $m in
        1) echo "articles" ;;
        2) echo "resources" ;;
        3) echo "resources,articles" ;;
        *) echo "articles" ;;
    esac
}

translate_articles() {
    lang=$(select_lang) || return 1
    read -p "Include article content? (y/N): " inc
    read -p "Overwrite all existing translations? (y/N): " ow
    read -p "Continue on errors (do not stop whole run)? (Y/n): " cont
    read -p "Limit objects (0 = all): " lim
    flags="--models=articles --langs=$lang"
    [ "${inc,,}" = "y" ] && flags="$flags --include-content --max-content-chars 3500"
    [ "${ow,,}" = "y" ] && flags="$flags --overwrite-all"
    [ "${cont,,}" != "n" ] && flags="$flags --continue-on-errors"
    [[ "$lim" =~ ^[0-9]+$ ]] && [ "$lim" != "0" ] && flags="$flags --limit $lim"
    echo "Running: translate_content_translations $flags"
    docker-compose exec web python manage.py translate_content_translations $flags
}

translate_resources() {
    lang=$(select_lang) || return 1
    read -p "Overwrite all existing translations? (y/N): " ow
    read -p "Continue on errors (do not stop whole run)? (Y/n): " cont
    read -p "Limit objects (0 = all): " lim
    flags="--models=resources --langs=$lang"
    [ "${ow,,}" = "y" ] && flags="$flags --overwrite-all"
    [ "${cont,,}" != "n" ] && flags="$flags --continue-on-errors"
    [[ "$lim" =~ ^[0-9]+$ ]] && [ "$lim" != "0" ] && flags="$flags --limit $lim"
    echo "Running: translate_content_translations $flags"
    docker-compose exec web python manage.py translate_content_translations $flags
}

translate_full() {
    lang=$(select_lang) || return 1
    read -p "Include article content? (y/N): " inc
    read -p "Overwrite all existing translations? (y/N): " ow
    read -p "Continue on errors (do not stop whole run)? (Y/n): " cont
    read -p "Limit objects (0 = all): " lim
    flags_res="--models=resources --langs=$lang"
    flags_art="--models=articles --langs=$lang"
    [ "${ow,,}" = "y" ] && { flags_res="$flags_res --overwrite-all"; flags_art="$flags_art --overwrite-all"; }
    [ "${inc,,}" = "y" ] && flags_art="$flags_art --include-content --max-content-chars 3500"
    [ "${cont,,}" != "n" ] && { flags_res="$flags_res --continue-on-errors"; flags_art="$flags_art --continue-on-errors"; }
    [[ "$lim" =~ ^[0-9]+$ ]] && [ "$lim" != "0" ] && { flags_res="$flags_res --limit $lim"; flags_art="$flags_art --limit $lim"; }
    echo "Translating SiteTexts ($lang)…"
    docker-compose exec web python manage.py translate_site_texts --lang=$lang --overwrite-all || return 1
    echo "Translating Resources ($lang)…"
    docker-compose exec web python manage.py translate_content_translations $flags_res || return 1
    echo "Translating Articles ($lang)…"
    docker-compose exec web python manage.py translate_content_translations $flags_art || return 1
}

# Maintenance actions
clear_translations() {
    lang=$(select_lang) || return 1
    models=$(select_model)
    echo "Clearing translations for $models ($lang)…"
    docker-compose exec web python manage.py translate_content_translations --models=$models --langs=$lang --clear-all
}

clear_and_translate() {
    lang=$(select_lang) || return 1
    models=$(select_model)
    read -p "Include article content when translating? (y/N): " inc
    read -p "Continue on errors? (Y/n): " cont
    read -p "Limit objects (0 = all): " lim
    flags="--models=$models --langs=$lang --clear-all --also-translate --translate-missing"
    [ "${inc,,}" = "y" ] && flags="$flags --include-content --max-content-chars 3500"
    [ "${cont,,}" != "n" ] && flags="$flags --continue-on-errors"
    [[ "$lim" =~ ^[0-9]+$ ]] && [ "$lim" != "0" ] && flags="$flags --limit $lim"
    echo "Running clear+translate: translate_content_translations $flags"
    docker-compose exec web python manage.py translate_content_translations $flags
}

translate_missing_only() {
    lang=$(select_lang) || return 1
    models=$(select_model)
    read -p "Include article content? (y/N): " inc
    read -p "Continue on errors? (Y/n): " cont
    read -p "Limit objects (0 = all): " lim
    read -p "Sleep between calls in ms (e.g. 300, empty=0): " sleepms
    read -p "Global backoff seconds on provider failure streak (empty=default 1800): " gbs
    read -p "Max fail streak before backoff (empty=default 30): " mfs
    flags="--models=$models --langs=$lang --translate-missing"
    [ "${inc,,}" = "y" ] && flags="$flags --include-content --max-content-chars 3500"
    [ "${cont,,}" != "n" ] && flags="$flags --continue-on-errors"
    [[ "$lim" =~ ^[0-9]+$ ]] && [ "$lim" != "0" ] && flags="$flags --limit $lim"
    [[ "$sleepms" =~ ^[0-9]+$ ]] && flags="$flags --sleep-ms $sleepms"
    [[ "$gbs" =~ ^[0-9]+$ ]] && flags="$flags --global-backoff-seconds $gbs"
    [[ "$mfs" =~ ^[0-9]+$ ]] && flags="$flags --max-fail-streak $mfs"
    echo "Running missing-only: translate_content_translations $flags"
    docker-compose exec web python manage.py translate_content_translations $flags
}

background_menu() {
    echo "Background Manager:"
    echo "1. Start  2. Stop  3. Status  4. Logs"
    read -p "Choice: " bg_choice
    
    case $bg_choice in
        1) ./run_translation_background.sh start ;;
        2) ./run_translation_background.sh stop ;;
        3) ./run_translation_background.sh status ;;
        4) ./run_translation_background.sh logs ;;
    esac
}

# Main loop
cd "$PROJECT_ROOT"

while true; do
    show_menu
    read -p "Choice: " choice
    
    case $choice in
        1) docker-compose exec web python manage.py translation_status ;;
        2) translate_sitetexts ;;
        3) translate_articles ;;
        4) translate_resources ;;
        5) translate_full ;;
        6) docker-compose exec web python manage.py shell -c "from main.services.translation_service import *; print(f'Remaining: {remaining_budget():,}'); print(f'Used: {get_spent_chars():,}')" ;;
        7) background_menu ;;
        8) tail -20 translation.log 2>/dev/null || echo "No logs" ;;
        9) bash ./translate_by_language.sh ;;
        10) clear_translations ;;
        11) clear_and_translate ;;
        12) translate_missing_only ;;
        13) clear_translations_batch ;;
        14) clear_everything_batch ;;
        15) translate_everything_batch ;;
        16) clear_and_translate_everything_batch ;;
        0) exit ;;
        *) echo "Invalid choice" ;;
    esac
    
    [ "$choice" != "0" ] && read -p "Press Enter..."
done
