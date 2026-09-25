#!/usr/bin/env python3
"""Bulk add FAQ to articles - simplified version"""
from django.core.management.base import BaseCommand
from main.models import ArticlePost

FAQS = {
    "the-adenosine-trap-why-youre-awake-but-not-awake": [
        {"q": "What is adenosine and why does it make me feel tired?", "a": "Adenosine is a neurochemical that builds up while you're awake. The longer you're awake, the more accumulates, creating 'sleep pressure.'"},
        {"q": "Why doesn't caffeine work for me anymore?", "a": "Your brain creates more adenosine receptors over time. You need more caffeine for the same effect."},
        {"q": "How can I clear adenosine without caffeine?", "a": "Movement, natural light, brief naps, and cold exposure help clear it naturally."},
    ],
    "the-false-awake-when-you-feel-fine-but-your-brain-isnt": [
        {"q": "What does 'false awake' mean?", "a": "You're technically awake but your prefrontal cortex is still offline. You feel functional but make poor decisions."},
        {"q": "How can I tell if I'm truly alert?", "a": "Signs: you don't reach for phone immediately, you can prioritize easily, you feel calm and purposeful."},
        {"q": "What's the fastest way to get alert?", "a": "Natural light within 30 minutes of waking, movement, hydration, delay caffeine 60-90 minutes."},
    ],
    "the-sovereign-morning-why-the-first-90-minutes-decide-your-whole-day": [
        {"q": "Why are the first 90 minutes so important?", "a": "Your cortisol peaks within 90 minutes. How you use this sets your neurochemical tone for hours."},
        {"q": "What should I avoid in the first 90 minutes?", "a": "Email, social media, news, notifications. These create reactive dopamine loops."},
        {"q": "What's the ideal morning routine?", "a": "Light exposure, movement, hydration, one priority task before messages, delay caffeine."},
    ],
}

class Command(BaseCommand):
    help = "Bulk add FAQs to articles"

    def handle(self, *args, **options):
        for slug, faqs in FAQS.items():
            art = ArticlePost.objects.filter(slug=slug).first()
            if art and (not art.faq or len(art.faq) == 0):
                art.faq = faqs
                art.save(update_fields=['faq'])
                self.stdout.write(self.style.SUCCESS(f"Added {len(faqs)} FAQs to {slug}"))
        self.stdout.write(self.style.SUCCESS("Done!"))
