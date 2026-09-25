#!/usr/bin/env python3
"""
Импорт неопубликованных статей из /articles/ с FAQ и перекрёстными ссылками
"""
from datetime import datetime
import os
import re
import markdown
from pathlib import Path
from django.core.management.base import BaseCommand
from django.core.management import call_command
from django.utils import timezone
from django.utils.text import slugify
from main.models import ArticlePost, ArticleCategory


ADMIN_FIELD_RE = {
    "title": re.compile(r"^\*\*Title:\*\*\s*(.+?)\s*$", re.M),
    "slug": re.compile(r"^\*\*Slug:\*\*\s*(.+?)\s*$", re.M),
    "excerpt": re.compile(r"^\*\*Excerpt \(<=300\):\*\*\s*(.+?)\s*$", re.M),
    "seo_title": re.compile(r"^\*\*SEO title:\*\*\s*(.+?)\s*$", re.M),
    "seo_description": re.compile(r"^\*\*SEO description \(<=300\):\*\*\s*(.+?)\s*$", re.M),
    "seo_keywords": re.compile(r"^\*\*SEO keywords:\*\*\s*(.+?)\s*$", re.M),
    "categories": re.compile(r"^\*\*Categories:\*\*\s*(.+?)\s*$", re.M),
    "cover_alt": re.compile(r"^\*\*Cover alt:\*\*\s*(.+?)\s*$", re.M),
    "cover_caption": re.compile(r"^\*\*Cover caption:\*\*\s*(.+?)\s*$", re.M),
    "cover_credit": re.compile(r"^\*\*Cover credit:\*\*\s*(.+?)\s*$", re.M),
    "cover_source_url": re.compile(r"^\*\*Cover source URL:\*\*\s*(.+?)\s*$", re.M),
}


def _extract_admin_fields(md_text: str) -> dict:
    data: dict = {}
    for key, rx in ADMIN_FIELD_RE.items():
        m = rx.search(md_text)
        if m:
            data[key] = m.group(1).strip()
    return data


def _extract_html_content(md_text: str) -> str:
    if "---" in md_text:
        parts = md_text.split("---")
        if len(parts) >= 3:
            html_content = parts[2].strip()
        else:
            html_content = md_text
    else:
        html_content = md_text

    # Many source files contain an admin-only heading like:
    # "## Content (HTML for ArticlePost.content)" before the real HTML.
    # Also admin fields include "<=300" which contains a "<" character.
    # So we must not cut on the first "<" blindly.
    marker = "## Content (HTML for ArticlePost.content)"
    if marker in html_content:
        html_content = html_content.split(marker, 1)[1].strip()

    # If HTML is present, cut from the first *real* tag.
    # (Avoid matching "<=300" etc.)
    m = re.search(r"<(p|h[1-6]|ul|ol|blockquote|div|section|article)\b", html_content, flags=re.I)
    if m:
        html_content = html_content[m.start():].lstrip()

    if not html_content.lstrip().startswith("<"):
        html_content = markdown.markdown(html_content)
    return html_content


def _get_or_create_categories(raw: str):
    if not raw:
        return []
    names = [n.strip() for n in raw.split(",") if n.strip()]
    cats = []
    for name in names:
        cat, _ = ArticleCategory.objects.get_or_create(
            name=name,
            defaults={"slug": slugify(name)[:110]},
        )
        cats.append(cat)
    return cats


def _discover_markdown_articles(articles_dir: Path):
    items = []
    for md_file in sorted(articles_dir.rglob('*.md')):
        try:
            rel = str(md_file.relative_to(articles_dir))
        except Exception:
            rel = str(md_file)
        slug_base = slugify(md_file.stem)[:200] or md_file.stem
        items.append((slug_base, {"title": md_file.stem.replace('_', ' ').strip(), "file": rel, "faq": [], "links_to": []}))
    return items

# Статьи для импорта с FAQ
UNPUBLISHED_ARTICLES = {
    # Morning States & Daily Cycles
    "the-adenosine-trap": {
        "title": "The Adenosine Trap: Why You're Awake but Not Awake",
        "file": "01_morning_states_daily_cycles/the_adenosine_trap.md",
        "faq": [
            {"q": "What is the adenosine trap?", "a": "When residual sleep pressure meets modern life's demands—your brain tries to clear yesterday's chemical residue while you demand high output."},
            {"q": "Why doesn't caffeine help immediately?", "a": "Caffeine blocks adenosine receptors but doesn't clear adenosine. It masks symptoms while pressure builds underneath."},
            {"q": "How to escape the trap naturally?", "a": "Light exposure first, delay caffeine 90 minutes, gentle movement, and accepting the fog will lift—working with biology, not against it."},
        ],
        "links_to": ["the-false-awake", "the-sovereign-morning", "sleep-pressure-the-debt-you-cannot-fake"],
    },
    "the-false-awake": {
        "title": "The False Awake: When You Feel Fine but Your Brain Isn't",
        "file": "01_morning_states_daily_cycles/the_false_awake.md",
        "faq": [
            {"q": "What's the difference between awake and alert?", "a": "Awake is biological—eyes open. Alert requires prefrontal cortex online for decision-making and emotional regulation."},
            {"q": "Why do I make poor decisions in the morning?", "a": "Your prefrontal cortex is still 'booting up.' Decision-making while impaired creates errors that compound."},
            {"q": "How long until I'm truly alert?", "a": "Varies by person and sleep quality, but typically 60-90 minutes after waking if you support the process rather than override it."},
        ],
        "links_to": ["the-adenosine-trap", "decision-fatigue", "the-sovereign-morning"],
    },
    "the-sovereign-morning": {
        "title": "The Sovereign Morning: Why the First 90 Minutes Decide Your Day",
        "file": "01_morning_states_daily_cycles/the_sovereign_morning.md",
        "faq": [
            {"q": "Why are the first 90 minutes so crucial?", "a": "Cortisol peaks, neuroplasticity is heightened, and your brain's metabolic resources are fresh. How you use this window cascades through the day."},
            {"q": "What destroys morning sovereignty?", "a": "Immediate phone/email checking, reactive mode, decision fatigue from trivial choices, and overriding natural cortisol with caffeine."},
            {"q": "Can I reclaim sovereignty after losing it?", "a": "Yes—through physiological reset: 5 minutes of breathwork, movement, cold exposure, or genuine stillness (not scrolling)."},
        ],
        "links_to": ["the-adenosine-trap", "the-one-minute-sovereignty", "discipline-is-freedom"],
    },
    # Stress & HPA Axis
    "cortisol-the-double-edged-messenger": {
        "title": "Cortisol: The Double-Edged Messenger",
        "file": "02_stress_hpa_axis/cortisol_the_double_edged_messenger.md",
        "faq": [
            {"q": "Is cortisol bad?", "a": "No—it's essential for survival. Acute cortisol mobilizes energy and sharpens attention. Chronic elevation is the problem."},
            {"q": "What's the difference between acute and chronic cortisol?", "a": "Acute: short bursts that help you respond. Chronic: constant signal that reshapes brain structure toward anxiety and fragility."},
            {"q": "How to reduce cortisol without supplements?", "a": "Sleep, boundaries on stress exposure, social connection, nature, and completing stress cycles through movement or expression."},
        ],
        "links_to": ["high-voltage-stress", "the-amygdala-hijack", "allostasis-the-cost-of-adaptation"],
    },
    "the-amygdala-hijack": {
        "title": "The Amygdala Hijack: When Your Brain Overrides Your Logic",
        "file": "02_stress_hpa_axis/the_amygdala_hijack.md",
        "faq": [
            {"q": "What is an amygdala hijack?", "a": "When threat detection overrides prefrontal cortex—you react before thinking, often disproportionately to the actual threat."},
            {"q": "Why can't I think clearly when triggered?", "a": "Blood flow shifts away from prefrontal cortex to survival circuits. Your thinking brain is literally offline."},
            {"q": "How to stop a hijack in progress?", "a": "You can't immediately—but you can shorten it through grounding, slow breathing, and physical grounding (feet on floor)."},
        ],
        "links_to": ["cortisol-the-double-edged-messenger", "hypervigilance-the-exhausted-watchman", "the-window-of-tolerance"],
    },
    "hypervigilance-the-exhausted-watchman": {
        "title": "Hypervigilance: The Exhausted Watchman",
        "file": "02_stress_hpa_axis/hypervigilance_the_exhausted_watchman.md",
        "faq": [
            {"q": "What is hypervigilance?", "a": "A state of constant threat scanning—your nervous system never fully relaxes because it's always 'on watch.'"},
            {"q": "Why can't I just 'relax'?", "a": "Hypervigilance isn't a choice—it's a protective state that became automatic. Relaxation feels unsafe to the watchman."},
            {"q": "How to retrain hypervigilance?", "a": "Gradual safety experiences, bottom-up regulation, and proving to your nervous system that the watchman can rest sometimes."},
        ],
        "links_to": ["the-amygdala-hijack", "trauma-encoding-and-reconsolidation", "vagus-nerve-stimulation"],
    },
    # Attention & Cognitive Control
    "the-default-mode-network-your-inner-storyteller": {
        "title": "The Default Mode Network: Your Inner Storyteller",
        "file": "03_attention_cognitive_control/the_default_mode_network_your_inner_storyteller.md",
        "faq": [
            {"q": "What is the default mode network?", "a": "Brain regions active when you're not focused externally—involved in self-reflection, memory, and creating your 'story.'"},
            {"q": "Why does my mind wander so much?", "a": "Mind-wandering is the DMN's default state. It's actually productive for creativity and problem-solving—unless excessive."},
            {"q": "How to work with (not against) the DMN?", "a": "Scheduled mind-wandering, capture insights, and practice focused attention to shift between modes intentionally."},
        ],
        "links_to": ["the-flow-paradox", "why-you-cant-focus-anymore", "scrolling-is-not-rest"],
    },
    "the-flow-paradox": {
        "title": "The Flow Paradox: Effortless Mastery Requires Structure",
        "file": "03_attention_cognitive_control/the_flow_paradox.md",
        "faq": [
            {"q": "What is flow state?", "a": "Optimal experience where challenge matches skill—complete absorption, time distortion, and peak performance."},
            {"q": "Why can't I force flow?", "a": "Flow emerges from preparation and right conditions, not willpower. Forcing creates anxiety that prevents flow."},
            {"q": "How to create conditions for flow?", "a": "Clear goals, immediate feedback, challenge-skill balance, and protected uninterrupted time blocks."},
        ],
        "links_to": ["the-default-mode-network", "the-dopamine-reset", "discipline-is-freedom"],
    },
    "dissociation-the-emergency-brake-of-consciousness": {
        "title": "Dissociation: The Emergency Brake of Consciousness",
        "file": "03_attention_cognitive_control/dissociation_the_emergency_brake_of_consciousness.md",
        "faq": [
            {"q": "What is dissociation?", "a": "A protective disconnection from present experience—ranging from mild spacing out to complete detachment from reality."},
            {"q": "Is dissociation always bad?", "a": "No—it's often protective. Mild forms (highway hypnosis) are normal. Problematic when frequent or involuntary."},
            {"q": "How to ground when dissociated?", "a": "Sensory grounding (ice, texture, smell), movement, orienting to environment, and gradual reconnection—not forcing."},
        ],
        "links_to": ["the-freeze-response", "emotional-numbness", "interoception-reading-your-internal-landscape"],
    },
    # Sleep & Recovery
    "sleep-architecture-the-brains-nightly-housekeeping": {
        "title": "Sleep Architecture: The Brain's Nightly Housekeeping",
        "file": "04_sleep_recovery/sleep_architecture_the_brains_nightly_housekeeping.md",
        "faq": [
            {"q": "What happens during sleep stages?", "a": "NREM clears metabolic waste and consolidates facts; REM processes emotions and integrates experiences."},
            {"q": "Why is REM sleep so important?", "a": "It's when emotional regulation happens—trauma processing, threat extinction, and creative problem-solving."},
            {"q": "How to protect sleep architecture?", "a": "Consistent schedule, 7-9 hours, no alcohol before bed, and respecting natural cycles (don't cut short)."},
        ],
        "links_to": ["the-adenosine-trap", "the-second-wind-illusion", "glymphatic-system-cleaning"],
    },
    "sleep-pressure-the-debt-you-cannot-fake": {
        "title": "Sleep Pressure: The Debt You Cannot Fake",
        "file": "04_sleep_recovery/sleep_pressure_the_debt_you_cannot_fake.md",
        "faq": [
            {"q": "What is sleep pressure?", "a": "The biological drive to sleep—primarily from adenosine buildup. It demands resolution, not negotiation."},
            {"q": "Can I 'catch up' on sleep?", "a": "Partially—you can recover function, but some deficits (especially memory consolidation) aren't fully reversible."},
            {"q": "Why does poor sleep affect mood so much?", "a": "Sleep deprivation impairs prefrontal emotion regulation and amplifies amygdala reactivity—emotional volatility."},
        ],
        "links_to": ["the-adenosine-trap", "sleep-architecture", "the-false-awake"],
    },
    "the-second-wind-illusion": {
        "title": "The Second Wind Illusion: When Your Brain Fakes Energy",
        "file": "04_sleep_recovery/the_second_wind_illusion.md",
        "faq": [
            {"q": "What is the second wind?", "a": "A cortisol spike that temporarily masks fatigue—your brain's emergency mode, not genuine energy."},
            {"q": "Why is second wind dangerous?", "a": "It feels like recovery but you're borrowing from tomorrow. The debt compounds with interest."},
            {"q": "How to resist the illusion?", "a": "Recognize the signs (sudden alertness late at night), stick to sleep schedule, don't trust the artificial energy."},
        ],
        "links_to": ["sleep-pressure", "cortisol-the-double-edged-messenger", "the-dopamine-trap"],
    },
    # Reward & Motivation
    "the-dopamine-prediction-error": {
        "title": "The Dopamine Prediction Error: Why Rewards Feel Boring",
        "file": "05_reward_motivation/the_dopamine_prediction_error.md",
        "faq": [
            {"q": "What is prediction error?", "a": "Dopamine responds to surprise—better than expected (pleasure) or worse than expected (disappointment)."},
            {"q": "Why does everything feel boring now?", "a": "Chronic overstimulation has flattened your prediction error—nothing surprises because baseline is too high."},
            {"q": "How to restore reward sensitivity?", "a": "Dopamine reset: reduce stimulation, embrace boredom, and let baseline drop so normal rewards register again."},
        ],
        "links_to": ["the-dopamine-reset", "the-dopamine-trap-of-modernity", "anhedonia-when-nothing-tastes"],
    },
    "the-dopamine-trap-of-modernity": {
        "title": "The Dopamine Trap of Modernity",
        "file": "05_reward_motivation/the_dopamine_trap_of_modernity.md",
        "faq": [
            {"q": "What is the dopamine trap?", "a": "A cycle where easy high-dopamine rewards (screens, food, etc.) displace natural rewards, flattening motivation for real effort."},
            {"q": "Why can't I enjoy normal things anymore?", "a": "Your reward threshold has risen. What used to satisfy now feels insufficient compared to the highs."},
            {"q": "Escape the trap without becoming ascetic?", "a": "Strategic reduction, not elimination. Use friction and intentionality to make natural rewards competitive again."},
        ],
        "links_to": ["the-dopamine-prediction-error", "the-dopamine-reset", "why-you-cant-focus-anymore"],
    },
    "anhedonia-when-nothing-tastes": {
        "title": "Anhedonia: When Nothing Tastes, Feels, or Satisfies",
        "file": "05_reward_motivation/anhedonia_when_nothing_tastes.md",
        "faq": [
            {"q": "What is anhedonia?", "a": "Inability to experience pleasure—not sadness, but a flatness where rewards don't register."},
            {"q": "Is anhedonia depression?", "a": "It's a symptom often in depression, but can appear in burnout, PTSD, and dopamine dysregulation too."},
            {"q": "How to treat anhedonia?", "a": "Address root cause (depression, burnout, etc.) and behavioral activation—small activities that once gave pleasure."},
        ],
        "links_to": ["the-dopamine-prediction-error", "emotional-numbness", "the-quiet-burnout"],
    },
    # Fear & Defense
    "fear-vs-anxiety-hardwired-vs-learned": {
        "title": "Fear vs Anxiety: Hardwired vs Learned",
        "file": "06_fear_defense/fear_vs_anxiety_hardwired_vs_learned.md",
        "faq": [
            {"q": "What's the difference between fear and anxiety?", "a": "Fear is present-moment threat response. Anxiety is anticipated threat—future-oriented and often abstract."},
            {"q": "Can you be born anxious?", "a": "Temperament influences anxiety tendency, but most anxiety is learned through experience and modeling."},
            {"q": "How to unlearn anxiety?", "a": "Exposure to feared outcomes that don't materialize, safety learning, and reconsolidation of threat memories."},
        ],
        "links_to": ["the-amygdala-hijack", "trauma-encoding-and-reconsolidation", "fear-vs-anxiety"],
    },
    "the-freeze-response": {
        "title": "The Freeze Response: When Play Dead Becomes Default",
        "file": "06_fear_defense/the_freeze_response.md",
        "faq": [
            {"q": "What is the freeze response?", "a": "Dorsal vagal shutdown when fight/flight isn't possible—dissociation, immobility, feeling stuck."},
            {"q": "Why do I freeze instead of acting?", "a": "Your nervous system assessed the situation and determined immobility was safest. It's protective, not failure."},
            {"q": "How to break out of freeze?", "a": "Gentle movement, orienting, social engagement, and proving to your body that movement is safe now."},
        ],
        "links_to": ["dissociation", "vagus-nerve-stimulation", "hypervigilance"],
    },
    "trauma-encoding-and-reconsolidation": {
        "title": "Trauma Encoding and Reconsolidation: How Threat Memories Change",
        "file": "06_fear_defense/trauma_encoding_and_reconsolidation.md",
        "faq": [
            {"q": "How is trauma encoded?", "a": "Under high stress, memories encode with strong emotional charge but weak context—they feel timeless and ever-present."},
            {"q": "What is memory reconsolidation?", "a": "The window when memories become changeable after being activated—allowing therapeutic updating."},
            {"q": "Can trauma memories really change?", "a": "Yes—through reconsolidation therapies (EMDR, etc.) that add corrective information during the vulnerable window."},
        ],
        "links_to": ["the-amygdala-hijack", "invisible-scars", "fear-vs-anxiety"],
    },
    # Social Connection
    "social-pain-is-physical-pain": {
        "title": "Social Pain Is Physical Pain: The Neuroscience of Rejection",
        "file": "07_social_connection/social_pain_is_physical_pain.md",
        "faq": [
            {"q": "Why does rejection hurt physically?", "a": "Same neural networks process social and physical pain—evolutionary protection for staying connected to the tribe."},
            {"q": "Is social pain 'real' pain?", "a": "Yes—brain scans show overlap with physical pain regions. Tylenol can actually reduce social pain."},
            {"q": "How to recover from social pain?", "a": "Social connection (any kind), time, self-compassion, and not isolating further which amplifies the pain."},
        ],
        "links_to": ["oxytocin", "emotional-numbness", "self-esteem-vs-self-worth"],
    },
    "oxytocin-the-misunderstood-trust-molecule": {
        "title": "Oxytocin: The Misunderstood Trust Molecule",
        "file": "07_social_connection/oxytocin_the_misunderstood_trust_molecule.md",
        "faq": [
            {"q": "What does oxytocin really do?", "a": "Bonding and in-group trust—but also increases out-group suspicion. It's 'us vs them' chemistry."},
            {"q": "Can I boost oxytocin naturally?", "a": "Physical touch, social connection, eye contact, petting animals, and generosity all increase oxytocin."},
            {"q": "Is oxytocin a 'love hormone'?", "a": "Oversimplified—it's more accurately the 'attachment hormone,' which includes painful as well as pleasurable bonds."},
        ],
        "links_to": ["social-pain", "the-connection-between-childhood", "invisible-scripts"],
    },
    # Advanced Integration
    "allostasis-the-cost-of-adaptation": {
        "title": "Allostasis: The Cost of Adaptation",
        "file": "08_advanced_integration/allostasis_the_cost_of_adaptation.md",
        "faq": [
            {"q": "What is allostasis?", "a": "The process of maintaining stability through change—your body's wear and tear from adapting to demands."},
            {"q": "How is it different from homeostasis?", "a": "Homeostasis is maintaining constant internal state. Allostasis is changing state to meet demands—it's active adaptation."},
            {"q": "What is allostatic load?", "a": "The cumulative wear from repeated adaptation. High allostatic load = burnout, accelerated aging, disease risk."},
        ],
        "links_to": ["cortisol", "the-quiet-burnout", "high-voltage-stress"],
    },
    "interoception-reading-your-internal-landscape": {
        "title": "Interoception: Reading Your Internal Landscape",
        "file": "08_advanced_integration/interoception_reading_your_internal_landscape.md",
        "faq": [
            {"q": "What is interoception?", "a": "Sensing your internal body state—heart rate, hunger, temperature, gut feelings. The basis of emotion."},
            {"q": "Why can't I feel my body?", "a": "Trauma, dissociation, or chronic stress can dampen interoception. It's protective but reduces emotional clarity."},
            {"q": "How to improve interoception?", "a": "Body scan meditation, mindful movement, tracking sensations, and gentle curiosity about internal signals."},
        ],
        "links_to": ["the-freeze-response", "emotional-numbness", "vagus-nerve-stimulation"],
    },
    "neuroplasticity-windows-of-change": {
        "title": "Neuroplasticity: Windows of Change",
        "file": "08_advanced_integration/neuroplasticity_windows_of_change.md",
        "faq": [
            {"q": "When does neuroplasticity happen?", "a": "During learning, sleep, intense emotional experiences, and in childhood. But it never fully stops."},
            {"q": "Can old brains still change?", "a": "Yes—slower and requires more repetition, but neuroplasticity continues throughout life."},
            {"q": "How to open plasticity windows?", "a": "Novelty, attention, sleep, exercise, and certain states (hypnosis, meditation, flow) enhance plasticity."},
        ],
        "links_to": ["personality-is-not-a-life-sentence", "the-dopamine-reset", "sleep-architecture"],
    },
}

class Command(BaseCommand):
    help = "Import unpublished articles with FAQ and cross-links"

    def add_arguments(self, parser):
        parser.add_argument(
            "--per-day",
            type=int,
            default=3,
            help="How many imported articles to schedule per day",
        )
        parser.add_argument(
            "--start",
            type=str,
            default="",
            help="Start datetime for scheduling (ISO). If omitted: now + 1 day at 09:00",
        )
        parser.add_argument(
            "--hour",
            type=int,
            default=9,
            help="Hour for scheduled publications (used when --start omitted)",
        )
        parser.add_argument(
            "--articles-dir",
            type=str,
            default="/app/articles",
            help="Path to articles directory",
        )
        parser.add_argument(
            "--folder",
            type=str,
            default="",
            help="Import only articles whose file path starts with this folder (e.g. 02_stress_hpa_axis/)",
        )
        parser.add_argument(
            "--skip-cross-links",
            action="store_true",
            help="Do not auto-run add_cross_links after import",
        )
        parser.add_argument(
            "--auto-discover",
            action="store_true",
            help="Import all .md files found under --articles-dir (ignores built-in UNPUBLISHED_ARTICLES list)",
        )
        parser.add_argument(
            "--no-schedule",
            action="store_true",
            help="Leave published_at empty (true draft). No auto-publishing via cron.",
        )

    def handle(self, *args, **options):
        articles_dir = Path(options["articles_dir"])
        if not articles_dir.exists():
            candidates = [
                Path("/app/articles"),
                Path("/home/jrdeb/projects/mindwaves/articles"),
                Path(os.getcwd()) / "articles",
            ]
            for cand in candidates:
                if cand.exists():
                    self.stdout.write(
                        self.style.WARNING(
                            f"articles dir not found: {articles_dir}. Using: {cand}"
                        )
                    )
                    articles_dir = cand
                    break

        per_day = max(int(options["per_day"]), 1)
        if options["start"]:
            start_dt = timezone.make_aware(datetime.fromisoformat(options["start"]))
        else:
            base = timezone.now() + timezone.timedelta(days=1)
            start_dt = base.replace(hour=int(options["hour"]), minute=0, second=0, microsecond=0)
        schedule_index = 0
        no_schedule = bool(options.get("no_schedule"))
        if no_schedule:
            self.stdout.write(self.style.NOTICE("--no-schedule enabled: articles will be imported as drafts without a published_at date."))

        imported = 0
        skipped = 0
        
        folder_filter = (options.get("folder") or "").strip()
        if options.get('auto_discover'):
            items = _discover_markdown_articles(articles_dir)
        else:
            items = UNPUBLISHED_ARTICLES.items()
        if folder_filter:
            items = [(k, v) for k, v in items if v.get("file", "").startswith(folder_filter)]
            self.stdout.write(self.style.NOTICE(f"Folder filter active: {folder_filter} ({len(items)} articles matched)"))

        for slug_base, data in items:
            # Check if already exists
            if ArticlePost.objects.filter(slug__startswith=slug_base).exists():
                self.stdout.write(f"Already exists: {slug_base}")
                skipped += 1
                continue
            
            # Read markdown file
            md_file = articles_dir / data["file"]
            if not md_file.exists():
                self.stdout.write(self.style.WARNING(f"File not found: {md_file}"))
                continue
            
            md_text = md_file.read_text(encoding="utf-8")
            admin_fields = _extract_admin_fields(md_text)
            html_content = _extract_html_content(md_text)

            title = admin_fields.get("title") or data["title"]
            slug = admin_fields.get("slug") or slug_base
            if ArticlePost.objects.filter(slug=slug).exists():
                self.stdout.write(f"Already exists: {slug}")
                skipped += 1
                continue
            excerpt = admin_fields.get("excerpt") or ""
            seo_title = admin_fields.get("seo_title") or f"{title} | MindWaves"
            seo_description = admin_fields.get("seo_description") or excerpt[:300]
            seo_keywords = admin_fields.get("seo_keywords") or ""

            if no_schedule:
                scheduled_at = None
            else:
                scheduled_at = start_dt + timezone.timedelta(days=(schedule_index // per_day))
                schedule_index += 1
            
            # Create article
            article = ArticlePost.objects.create(
                title=title,
                slug=slug,
                content=html_content,
                excerpt=excerpt,
                seo_title=seo_title,
                seo_description=seo_description,
                seo_keywords=seo_keywords,
                is_published=False,
                published_at=scheduled_at,
                faq=data["faq"],
                cover_alt=admin_fields.get("cover_alt", ""),
                cover_caption=admin_fields.get("cover_caption", ""),
                cover_credit=admin_fields.get("cover_credit", ""),
                cover_source_url=admin_fields.get("cover_source_url", ""),
            )
            
            for cat in _get_or_create_categories(admin_fields.get("categories", "")):
                article.categories.add(cat)
            
            self.stdout.write(self.style.SUCCESS(f"Imported: {slug} (scheduled: {scheduled_at.isoformat() if scheduled_at else 'draft'})"))
            imported += 1
        
        self.stdout.write(self.style.SUCCESS(f"\nDone: {imported} imported, {skipped} skipped"))

        if options.get("skip_cross_links"):
            self.stdout.write(self.style.NOTICE("\nSkipped cross-links (--skip-cross-links)."))
            return

        self.stdout.write(self.style.NOTICE("\nAdding Internal Links..."))
        call_command("add_cross_links")
