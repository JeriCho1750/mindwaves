from django.core.management.base import BaseCommand
from main.models import InteractiveTest, InteractiveTestAxis, InteractiveTestQuestion

class Command(BaseCommand):
    help = "Populate the full 5 Love Signals test with 20 questions"

    def handle(self, *args, **options):
        # 1. Create/Update the Test object
        test, _ = InteractiveTest.objects.update_or_create(
            slug='love-signals',
            defaults={
                'title': '5 Love Signals',
                'excerpt': 'Discover how your nervous system recognizes care and safety through five distinct channels.',
                'intro': (
                    "Every person has a 'translation key' for affection. This test helps you identify "
                    "which signals make you feel most secure and valued in a relationship. "
                    "Answer based on your immediate gut feeling."
                ),
                'is_published': True,
                'order': 1,
            }
        )

        # 2. Create Axes (The 5 Love Languages)
        axes_data = [
            ("words", "Words of Affirmation", 
             "You feel loved through verbal appreciation, compliments, and frequent communication. Kind words are your primary signal of safety."),
            ("time", "Quality Time", 
             "Undistracted attention and shared presence are your 'gold standard'. Being together without phones or distractions is vital."),
            ("gifts", "Receiving Gifts", 
             "Thoughtful tokens and surprises signal that you were on someone's mind. It's not about price, but about the act of remembering."),
            ("help", "Acts of Service", 
             "Practical support and 'doing things' for you calms your system. Reliability and helpfulness are your strongest love signals."),
            ("touch", "Physical Touch", 
             "Tactile connection—hugs, holding hands, proximity—regulates your stress levels. Physical closeness is your direct line to feeling loved.")
        ]
        
        for key, title, desc in axes_data:
            InteractiveTestAxis.objects.update_or_create(
                test=test, key=key,
                defaults={'title': title, 'description': desc}
            )

        # 3. Create 20 Questions (4 for each axis)
        questions_data = [
            # Words of Affirmation
            ("I feel most secure when my partner explicitly tells me they appreciate me.", {"words": 1.0}, False),
            ("Hearing 'I love you' frequently is more important to me than receiving gifts.", {"words": 1.0, "gifts": -0.2}, False),
            ("I tend to remember a compliment for days, even if it was a small one.", {"words": 1.0}, False),
            ("Insults or harsh words hurt me deeply and are hard for me to forget.", {"words": 1.0}, False),

            # Quality Time
            ("I feel lonely even if my partner is in the room but scrolling on their phone.", {"time": 1.0}, False),
            ("Going for a walk and talking without distractions is the perfect date for me.", {"time": 1.0}, False),
            ("I value shared activities and hobbies more than most other things.", {"time": 1.0}, False),
            ("When my partner cancels plans at the last minute, I feel significantly rejected.", {"time": 1.0}, False),

            # Receiving Gifts
            ("I keep small mementos or cards from my partner as treasures.", {"gifts": 1.0}, False),
            ("A surprise gift, even a small one, makes my whole day better.", {"gifts": 1.0}, False),
            ("I feel most remembered when someone brings me something they saw and thought of me.", {"gifts": 1.0}, False),
            ("Forgetting a birthday or anniversary feels like a major signal of neglect.", {"gifts": 1.0}, False),

            # Acts of Service
            ("When my partner helps with chores without being asked, I feel incredibly loved.", {"help": 1.0}, False),
            ("Actions speak much louder than words for me.", {"help": 1.0, "words": -0.3}, False),
            ("I feel cared for when someone takes a burden off my shoulders.", {"help": 1.0}, False),
            ("Broken promises about doing things make me feel very unimportant.", {"help": 1.0}, False),

            # Physical Touch
            ("A long hug after a stressful day is often all I need to feel better.", {"touch": 1.0}, False),
            ("Physical proximity (sitting close, touching feet) is essential for my comfort.", {"touch": 1.0}, False),
            ("I feel disconnected from my partner if we don't have regular physical contact.", {"touch": 1.0}, False),
            ("Spontaneous kisses or touches on the arm make me feel safe and wanted.", {"touch": 1.0}, False),
        ]

        # Clear old questions to avoid duplicates if re-running
        test.questions.all().delete()

        for i, (text, weights, rev) in enumerate(questions_data, 1):
            InteractiveTestQuestion.objects.create(
                test=test,
                order=i,
                text=text,
                weights=weights,
                reverse=rev
            )

        self.stdout.write(self.style.SUCCESS(f"Successfully populated '{test.title}' with {len(questions_data)} questions."))
