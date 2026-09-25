#!/usr/bin/env python3
import os
import subprocess


PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))


def run(cmd: str):
    subprocess.call(cmd, shell=True, cwd=PROJECT_ROOT)


def show_menu():
    print("\n🌊 MindWaves Translation Manager")
    print("=" * 40)
    print("1. Очистить ВСЁ (все переводы и очередь)")
    print("2. Очистить SEO (SiteText с префиксом seo_)")
    print("3. Очистить тексты сайта (SiteText без seo_)")
    print("4. Очистить статьи")
    print("5. Очистить ресурсы")
    print("6. Перевести SEO (SiteText только seo_)")
    print("7. Перевести тексты сайта")
    print("8. Перевести статьи")
    print("9. Перевести ресурсы")
    print("10. Перевести непереведённое (всё)")
    print("11. Перевести SEO (фон) + логи")
    print("12. Перевести тексты сайта (фон) + логи")
    print("13. Показать бюджет")
    print("0. Выход")


def clear_all():
    # Clears ContentTranslation, SiteTextTranslation, TranslationCache, TranslationJob
    py = (
        "from main.models import ContentTranslation, SiteTextTranslation, TranslationJob;"
        "from main.models import TranslationCache;"
        "from django.db import connection;"
        "ContentTranslation.objects.all().delete();"
        "SiteTextTranslation.objects.all().delete();"
        "TranslationJob.objects.all().delete();"
        "TranslationCache.objects.all().delete();"
    )
    run(f"python manage.py shell -c \"{py}\"")
    print("✔ Очистка выполнена")


def translate_all():
    # Site UI/texts/SEO first
    run("python manage.py translate_site_texts --skip-existing")
    # Articles (SEO/headers by default); resources after
    run("python manage.py translate_content_translations --models=articles --translate-missing --seo-only")
    run("python manage.py translate_content_translations --models=resources --translate-missing --seo-only")


def translate_untranslated():
    run("python manage.py translate_site_texts --skip-existing --exclude-prefixes=\"video.,youtube.\"")
    run("python manage.py translate_content_translations --models=articles,resources --translate-missing")


def translate_seo_only():
    run("python manage.py translate_site_texts --seo-only --exclude-prefixes=\"video.,youtube.\"")
    run("python manage.py translate_content_translations --models=articles,resources --translate-missing --seo-only")


def translate_site():
    run("python manage.py translate_site_texts --exclude-prefixes=\"video.,youtube.\"")


def translate_site_texts():
    run("python manage.py translate_site_texts --exclude-prefixes=\"video.,youtube.\"")


def translate_articles():
    run("python manage.py translate_content_translations --models=articles --translate-missing")


def translate_resources():
    run("python manage.py translate_content_translations --models=resources --translate-missing")


def show_budget():
    py = (
        "from main.services.translation_service import remaining_budget, get_spent_chars;"
        "print(f'Remaining: {remaining_budget():,}');"
        "print(f'Used: {get_spent_chars():,}')"
    )
    run(f"python manage.py shell -c \"{py}\"")


def main():
    while True:
        show_menu()
        choice = input("\nВыбор: ").strip()
        if choice == "1":
            clear_all()
        elif choice == "2":
            clear_seo_sitetexts()
        elif choice == "3":
            clear_nonseo_sitetexts()
        elif choice == "4":
            clear_articles()
        elif choice == "5":
            clear_resources()
        elif choice == "6":
            translate_seo_only()
        elif choice == "7":
            translate_site_texts()
        elif choice == "8":
            translate_articles()
        elif choice == "9":
            translate_resources()
        elif choice == "10":
            translate_untranslated()
        elif choice == "11":
            translate_seo_bg()
        elif choice == "12":
            translate_sitetexts_bg()
        elif choice == "13":
            show_budget()
        elif choice == "0":
            break
        input("\nНажмите Enter...")


if __name__ == "__main__":
    main()
