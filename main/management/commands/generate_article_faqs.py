#!/usr/bin/env python3
"""
Генерация FAQ для всех статей MindWaves
Создает релевантные вопросы под тему каждой статьи
"""

from django.core.management.base import BaseCommand
from main.models import ArticlePost

# FAQ контент для каждой статьи (slug -> список FAQ)
ARTICLE_FAQS = {
    # Neurobiology & Sleep系列
    "the-adenosine-trap-why-youre-awake-but-not-awake": [
        {"q": "What is adenosine and why does it make me feel tired?", "a": "Adenosine is a neurochemical that builds up in your brain while you're awake. It binds to receptors that signal 'time to rest.' The longer you're awake, the more adenosine accumulates, creating 'sleep pressure' that demands resolution."},
        {"q": "Why doesn't caffeine work for me anymore?", "a": "Over time, your brain creates more adenosine receptors to compensate for caffeine's blocking effect. This means you need more caffeine for the same result, and the crash becomes harder when it wears off."},
        {"q": "What's the difference between being awake and being alert?", "a": "Being awake is a biological state—your eyes are open. Being alert requires clear cognition, emotional regulation, and physical readiness. Adenosine can leave you awake but cognitively foggy, what we call 'the false awake.'"},
        {"q": "How can I clear adenosine without more caffeine?", "a": "Movement, natural light exposure, brief cold exposure, and strategic 10-20 minute naps all help clear adenosine naturally. The key is working with your biology rather than overriding it with stimulants."},
    ],
    "the-false-awake-when-you-feel-fine-but-your-brain-isnt": [
        {"q": "What does 'false awake' mean?", "a": "It's the state where you're technically awake—eyes open, moving around—but your prefrontal cortex (the brain's CEO) is still partially offline. You feel functional but make poor decisions and miss important details."},
        {"q": "How can I tell if I'm 'false awake' or truly alert?", "a": "Signs include: reaching for your phone immediately, needing caffeine to function, feeling irritable without reason, struggling to prioritize tasks, or making simple errors. True alertness feels calm and purposeful."},
        {"q": "Why do I feel worse after sleeping in on weekends?", "a": "Sleeping in disrupts your circadian rhythm and can leave you with excess adenosine. Consistent wake times—even on weekends—maintain clearer brain chemistry."},
        {"q": "What's the fastest way to get truly alert in the morning?", "a": "Natural light within 30 minutes of waking, movement (even 5 minutes), hydration, and delaying caffeine for 60-90 minutes to let natural cortisol do its job."},
    ],
    "the-sovereign-morning-why-the-first-90-minutes-decide-your-whole-day": [
        {"q": "Why are the first 90 minutes so important?", "a": "Your cortisol naturally peaks within 90 minutes of waking. How you use this window—calm focus vs. reactive scrolling—sets your neurochemical tone for hours. It's the difference between proactive and reactive living."},
        {"q": "What should I avoid during my first 90 minutes?", "a": "Email, social media, news, and notifications. These trigger reactive dopamine loops and cortisol spikes that undermine your natural alertness and create dependency on external stimulation."},
        {"q": "What's the ideal morning routine for brain health?", "a": "Light exposure, movement, hydration, one priority task before checking messages, and delaying caffeine. The exact activities matter less than protecting your attention from external demands."},
        {"q": "Can I have a 'sovereign morning' if I have kids or early work?", "a": "Yes—sovereignty is about sequence, not duration. Even 20 minutes of protected focus before engaging with external demands changes your neurochemical baseline for the day."},
    ],
    "the-one-minute-sovereignty-the-neurobiology-of-self-compassion": [
        {"q": "How can one minute change anything neurologically?", "a": "Neuroplasticity responds to intensity and consistency, not just duration. A focused minute of self-compassion activates your parasympathetic nervous system, reduces cortisol, and begins shifting your stress response patterns."},
        {"q": "What's happening in my brain during self-compassion?", "a": "Self-compassion activates the ventral vagal pathway (social engagement system), releases oxytocin, and reduces amygdala activation. It literally changes your brain state from threat-detection to connection-and-growth mode."},
        {"q": "Why is self-compassion so hard for high achievers?", "a": "High achievers often have internalized the belief that self-criticism drives performance. But neuroscience shows self-criticism activates threat responses that impair executive function. Self-compassion actually improves resilience and decision-making."},
        {"q": "What's the one-minute practice exactly?", "a": "Hand on heart, acknowledge difficulty ('This is hard'), remind yourself struggle is human ('Everyone faces this'), and ask what you need ('What would help right now?'). Simple but neurochemically powerful."},
    ],
    "scrolling-is-not-rest-what-your-brain-actually-needs": [
        {"q": "Why does scrolling feel like rest but leave me exhausted?", "a": "Scrolling triggers constant micro-dopamine hits and attention switching. Your brain's orienting response keeps activating, burning glucose without restoring anything. It's stimulation disguised as relaxation."},
        {"q": "What is 'rest' actually supposed to do for the brain?", "a": "True rest allows your default mode network to activate—this is when your brain consolidates memories, processes emotions, and restores metabolic resources. Scrolling prevents this by keeping you in reactive mode."},
        {"q": "What can I do instead of scrolling during breaks?", "a": "Looking out a window, brief walks, sitting with eyes closed, gentle stretching, or doing nothing at all. The key is reduced sensory input and no goal-directed attention."},
        {"q": "How long should real rest take to be effective?", "a": "Even 2-5 minutes of genuine rest begins restoration. The issue isn't duration—it's quality. 5 minutes of stillness restores more than 30 minutes of scrolling."},
    ],
    # Emotional Health系列
    "how-not-to-lose-your-mind-in-a-crisis-what-to-do-with-anxiety-fear-and-the-sense-that-the-world-is-ending": [
        {"q": "What's the first thing to do when I feel overwhelmed?", "a": "Ground your nervous system first—feel your feet, notice five things you see, take a slow exhale. You can't think clearly while your amygdala is hijacked. Regulate, then evaluate."},
        {"q": "Why does my brain catastrophize during crises?", "a": "Your brain's threat-detection system evolved for immediate physical dangers, not global uncertainty. It defaults to worst-case scenarios because missing a real threat was deadly for ancestors. Awareness of this helps you question catastrophic thoughts."},
        {"q": "What's the difference between useful and useless anxiety?", "a": "Useful anxiety prompts concrete action you can take now. Useless anxiety loops on things outside your control with no action step. Learn to notice which type you're experiencing and redirect useless anxiety into something controllable."},
        {"q": "How do I help others without losing myself?", "a": "Set boundaries on your availability, recognize you're not responsible for others' emotions, and maintain your own restoration practices. Empathy without boundaries becomes overwhelm for everyone."},
    ],
    "how-to-build-emotional-resilience-a-science-based-guide-to-stress-recovery": [
        {"q": "What is emotional resilience exactly?", "a": "Resilience isn't avoiding stress—it's your capacity to activate, then complete your stress response and return to baseline. It's about recovery speed and flexibility, not never feeling stressed."},
        {"q": "Why do some people recover from stress faster than others?", "a": "Multiple factors: vagal tone (parasympathetic capacity), stress history, support systems, and learned skills. The good news: vagal tone and recovery skills can be trained at any age."},
        {"q": "What's the single most effective resilience practice?", "a": "There's no single answer, but breath-based vagal regulation (slow exhales, humming, cold exposure) has the strongest research support for rapidly shifting your nervous system state."},
        {"q": "How long does it take to build resilience?", "a": "Initial changes in stress reactivity appear in 2-4 weeks of consistent practice. Significant rewiring of stress patterns typically takes 3-6 months of regular skill-building."},
    ],
    "emotional-numbness-why-you-feel-nothing-and-what-it-really-means": [
        {"q": "Is emotional numbness a disorder?", "a": "Not necessarily. Numbness is often a protective state—your nervous system dampens feeling when emotions would be overwhelming. It becomes problematic when it persists and prevents connection or decision-making."},
        {"q": "Why can't I just 'feel more' when I want to?", "a": "Numbness isn't a choice—it's a neurobiological state involving dampened interoception (body sensing) and protective inhibitory processes. Coming out of it requires safety, time, and often gradual reconnection practices."},
        {"q": "What's the connection between numbness and burnout?", "a": "Burnout often includes emotional exhaustion and depersonalization—forms of numbness. Your brain downregulates emotional investment when demands exceed resources for too long. It's a protective shutdown."},
        {"q": "How do I reconnect with my feelings safely?", "a": "Start with body sensation (interoception) rather than big emotions. Notice temperature, tension, breath. Small steps matter—forcing emotional access can trigger more shutdown."},
    ],
    "are-you-a-stone-or-a-tree-a-different-take-on-emotional-resilience": [
        {"q": "What's the difference between stone and tree resilience?", "a": "Stone resilience tries to be unmovable—rigid, suppressing reaction, denying impact. Tree resilience bends, absorbs, and returns to form. It acknowledges being affected while trusting capacity to recover."},
        {"q": "Why does 'being strong' sometimes backfire?", "a": "Rigid strength requires constant energy to maintain suppression. It exhausts you and often collapses suddenly. Flexible resilience uses less energy and adapts to changing conditions without breaking."},
        {"q": "Can I change from stone to tree style?", "a": "Yes, but it requires unlearning the belief that reaction equals weakness. Start by noticing when you're suppressing, then practice allowing small reactions and seeing they don't destroy you."},
        {"q": "Which style is better for leadership?", "a": "Tree. Leaders who model flexible resilience create psychological safety for their teams. Stone leaders often inadvertently signal that struggle is unacceptable, suppressing team innovation and honesty."},
    ],
    # Focus & Productivity系列
    "why-you-cant-focus-anymore-and-its-not-your-fault": [
        {"q": "Why is focus getting harder for everyone?", "a": "Modern environments are designed to fragment attention—notifications, infinite scroll, algorithmic feeds. Your brain's attention system didn't evolve for this level of interruption and stimulation."},
        {"q": "Is my phone really addictive or am I just weak-willed?", "a": "Your phone uses the same variable-reward mechanisms as slot machines. The dopamine loop is engineered, not personal failure. Understanding this helps you design environments rather than relying on willpower."},
        {"q": "What's happening in my brain when I'm distracted?", "a": "Each distraction triggers an 'orienting response'—your brain scans for threats or opportunities. This burns glucose and breaks depth. Recovery from each interruption takes 5-23 minutes on average."},
        {"q": "Can focus be trained back?", "a": "Yes, but environment matters more than discipline. Create focused periods by removing temptations, using app blockers, and protecting your prefrontal cortex from constant interruption."},
    ],
    "the-dopamine-reset-how-to-reclaim-your-focus-and-motivation": [
        {"q": "What is a dopamine reset?", "a": "It's a period of reduced high-dopamine stimulation (social media, video, sugar, caffeine) to restore your brain's sensitivity to natural rewards. When everything is high-stimulation, normal activities feel flat."},
        {"q": "How long should a dopamine reset last?", "a": "Minimum effective duration is typically 2-4 weeks for noticeable sensitivity restoration. Some people benefit from longer periods (30-90 days) depending on their baseline stimulation level."},
        {"q": "What can I still do during a reset?", "a": "Low-dopamine activities: walking, reading physical books, social connection, creative hobbies, nature exposure, exercise. The goal isn't suffering—it's rediscovering satisfaction in normal experience."},
        {"q": "Will I ever be able to use social media again?", "a": "Yes, but with intention rather than default. Many people post-reset choose to keep certain apps deleted, use time limits, or access through desktop only. The reset helps you choose consciously rather than compulsively."},
    ],
    "decision-fatigue-why-your-brain-gets-tired-so-fast": [
        {"q": "Why does making decisions feel exhausting?", "a": "Every decision requires prefrontal cortex resources—evaluating options, predicting outcomes, managing uncertainty. Your brain has limited executive function capacity, and decisions deplete it like a muscle gets tired."},
        {"q": "What's the 'paradox of choice'?", "a": "More options don't make us happier—they increase decision load and post-decision regret. Too many choices paralyze decision-making and reduce satisfaction with whatever we choose."},
        {"q": "How can I reduce decision fatigue?", "a": "Routinize low-stakes decisions (same breakfast, planned outfits), limit options for non-critical choices, make important decisions earlier in the day, and use 'if-then' planning to pre-decide."},
        {"q": "Do successful people really wear the same thing every day?", "a": "Many do—for reducing decision load, not fashion. Steve Jobs, Obama, and others famously simplified wardrobe to preserve executive function for important decisions. It's a valid strategy."},
    ],
    # Childhood & Trauma系列
    "the-invisible-script-why-your-brain-repeats-childhood-patterns": [
        {"q": "What is an 'invisible script'?", "a": "Learned patterns from childhood—attachment styles, emotional regulation habits, relationship templates—that run automatically below conscious awareness. They're 'invisible' because they feel like 'just who I am.'"},
        {"q": "Why do I keep dating the same type of person?", "a": "Your brain seeks familiarity, even if it's unhealthy. Early attachment experiences create internal working models that feel 'right' when replicated, even when they hurt. It's pattern recognition gone automatic."},
        {"n
