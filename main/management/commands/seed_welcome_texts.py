"""
Management command to seed welcome page texts and translate them to all languages.
"""
from django.core.management.base import BaseCommand
from main.models import SiteText, SiteTextTranslation
from django.conf import settings


class Command(BaseCommand):
    help = 'Seeds welcome page texts and creates translations'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('Seeding welcome page texts...'))
        
        welcome_texts = {
            'welcome.title': 'Hey there, friend.',
            'welcome.paragraph1': "This site is a small corner of calm. It's not run by a professional psychologist — it's simply a space to unwind and find peace. Perhaps my methods will work for you too.",
            'welcome.paragraph2': 'Life has me living in constant stress. My country is at war, I have a young child, and every single day tests the limits of my mental resilience. So I've had to constantly search for ways to calm my nervous system.',
            'welcome.paragraph3': "I'm not into esoteric practices or mysticism, and I don't believe in religion — but I do believe in the power of the human mind. After all, our brains run on electricity and magnetic fields, and that's pure physics. I also believe in psychology as a science, even though I understand we still know so little about how our bodies actually work.",
            'welcome.paragraph4': 'Everything on this site reflects my own methods. They work for me: short videos you can lose yourself in and imagine being somewhere far away, beautiful music for rest and focus, and my thoughts on psychology backed by links to scientific research.',
            'welcome.paragraph5': "I'm constantly working on the site, but unfortunately I can't dedicate as much time as I'd like. Translation into different languages is still a work in progress, and I'm gradually adding new sections. Right now the site runs on my home server, so there may be occasional interruptions.",
            'welcome.paragraph6': 'If you enjoy the site and have the means, you can support the project. I have many ideas, but they require resources.',
            'welcome.button': 'Enter MindWaves',
            'welcome.skip_text': "You'll see this page only once",
        }

        created_count = 0
        updated_count = 0

        for key, default_text in welcome_texts.items():
            site_text, created = SiteText.objects.get_or_create(
                key=key,
                defaults={'default_en': default_text}
            )
            
            if created:
                created_count += 1
                self.stdout.write(self.style.SUCCESS(f'✓ Created: {key}'))
            else:
                if site_text.default_en != default_text:
                    site_text.default_en = default_text
                    site_text.save()
                    updated_count += 1
                    self.stdout.write(self.style.WARNING(f'✓ Updated: {key}'))
                else:
                    self.stdout.write(f'  Already exists: {key}')

        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(f'Summary:'))
        self.stdout.write(self.style.SUCCESS(f'  Created: {created_count}'))
        self.stdout.write(self.style.SUCCESS(f'  Updated: {updated_count}'))
        self.stdout.write(self.style.SUCCESS(f'  Total: {len(welcome_texts)}'))
        self.stdout.write('')
        self.stdout.write(self.style.WARNING('Next step: Run translation command to translate to all languages:'))
        self.stdout.write(self.style.WARNING('  python manage.py translate_site_texts'))
