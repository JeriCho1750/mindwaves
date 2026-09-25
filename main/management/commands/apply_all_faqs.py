#!/usr/bin/env python3
"""Generate and apply FAQs to all 48 articles"""
from django.core.management.base import BaseCommand
from main.models import ArticlePost

FAQ_DATA = {
    "the-adenosine-trap-why-youre-awake-but-not-awake": [
        {"q": "What is adenosine and why am I tired?", "a": "Adenosine is a neurochemical building up while awake, binding to receptors that signal 'time to rest.' The longer awake, the more accumulates."},
        {"q": "Why doesn't caffeine work for me anymore?", "a": "Your brain creates more adenosine receptors over time to compensate. You need more caffeine for the same effect, and the crash becomes harder."},
        {"q": "How to clear adenosine without caffeine?", "a": "Movement, natural light exposure, brief cold exposure, and strategic 10-20 minute naps help clear it naturally."},
    ],
    "the-false-awake-when-you-feel-fine-but-your-brain-isnt": [
        {"q": "What does 'false awake' mean?", "a": "Technically awake—eyes open—but your prefrontal cortex is still partially offline. You feel functional but make poor decisions."},
        {"q": "How can I tell if I'm truly alert?", "a": "Signs: you don't reach for phone immediately, you can prioritize easily, you feel calm and purposeful—not foggy."},
        {"q": "Fastest way to get truly alert?", "a": "Natural light within 30 minutes, movement, hydration, and delaying caffeine 60-90 minutes to let natural cortisol work."},
    ],
    "the-sovereign-morning-why-the-first-90-minutes-decide-your-whole-day": [
        {"q": "Why are the first 90 minutes so important?", "a": "Your cortisol naturally peaks within 90 minutes of waking. How you use this window sets your neurochemical tone for hours."},
        {"q": "What should I avoid during my first 90 minutes?", "a": "Email, social media, news, and notifications. These trigger reactive dopamine loops that undermine natural alertness."},
        {"q": "Can I have a 'sovereign morning' with kids or early work?", "a": "Yes—even 20 minutes of protected focus before external demands changes your neurochemical baseline for the day."},
    ],
    "the-one-minute-sovereignty-the-neurobiology-of-self-compassion": [
        {"q": "How can one minute change anything neurologically?", "a": "Neuroplasticity responds to intensity and consistency. A focused minute of self-compassion activates your parasympathetic nervous system."},
        {"q": "What's happening in my brain during self-compassion?", "a": "Activates the ventral vagal pathway, releases oxytocin, reduces amygdala activation—shifting from threat-detection to connection mode."},
        {"q": "Why is self-compassion hard for high achievers?", "a": "They often believe self-criticism drives performance. But neuroscience shows self-criticism impairs executive function."},
    ],
    "scrolling-is-not-rest-what-your-brain-actually-needs": [
        {"q": "Why does scrolling feel like rest but leaves me exhausted?", "a": "It triggers constant micro-dopamine hits and attention switching. Your orienting response keeps activating, burning glucose."},
        {"q": "What is 'rest' supposed to do for the brain?", "a": "True rest allows your default mode network to activate—when your brain consolidates memories, processes emotions, restores resources."},
        {"q": "How long should real rest take?", "a": "Even 2-5 minutes of genuine rest begins restoration. 5 minutes of stillness restores more than 30 minutes of scrolling."},
    ],
    "how-not-to-lose-your-mind-in-a-crisis-what-to-do-with-anxiety-fear-and-the-sense-that-the-world-is-ending": [
        {"q": "What's the first thing to do when overwhelmed?", "a": "Ground your nervous system first—feel your feet, notice five things you see, take a slow exhale. Regulate, then evaluate."},
        {"q": "Why does my brain catastrophize during crises?", "a": "Your threat-detection system evolved for immediate dangers, not global uncertainty. It defaults to worst-case scenarios."},
        {"q": "What's the difference between useful and useless anxiety?", "a": "Useful anxiety prompts concrete action. Useless anxiety loops on uncontrollable things with no action step."},
    ],
    "how-to-build-emotional-resilience-a-science-based-guide-to-stress-recovery": [
        {"q": "What is emotional resilience exactly?", "a": "It's not avoiding stress—it's your capacity to activate, complete your stress response, and return to baseline."},
        {"q": "Why do some people recover from stress faster?", "a": "Vagal tone, stress history, support systems, and learned skills. The good news: vagal tone can be trained at any age."},
        {"q": "How long does it take to build resilience?", "a": "Initial changes in 2-4 weeks. Significant rewiring typically takes 3-6 months of regular practice."},
    ],
    "emotional-numbness-why-you-feel-nothing-and-what-it-really-means": [
        {"q": "Is emotional numbness a disorder?", "a": "Not necessarily. It's often a protective state—your nervous system dampens feeling when emotions would be overwhelming."},
        {"q": "Why can't I just 'feel more' when I want to?", "a": "Numbness is a neurobiological state. Coming out requires safety, time, and gradual reconnection practices."},
        {"q": "How do I reconnect with feelings safely?", "a": "Start with body sensation (temperature, tension, breath) rather than big emotions. Small steps matter."},
    ],
    "are-you-a-stone-or-a-tree-a-different-take-on-emotional-resilience": [
        {"q": "What's the difference between stone and tree resilience?", "a": "Stone tries to be unmovable—rigid, suppressing. Tree bends, absorbs, and returns to form, acknowledging being affected."},
        {"q": "Why does 'being strong' sometimes backfire?", "a": "Rigid strength requires constant energy to maintain suppression. It exhausts you and often collapses suddenly."},
        {"q": "Which style is better for leadership?", "a": "Tree. Leaders who model flexible resilience create psychological safety. Stone leaders signal struggle is unacceptable."},
    ],
    "the-heavy-air-phenomenon": [
        {"q": "What is the 'heavy air' phenomenon?", "a": "That sense of emotional density in a room—unspoken tension, grief, or conflict that affects everyone present."},
        {"q": "Why do I feel exhausted after certain meetings?", "a": "You're absorbing emotional energy from your environment. Sensitive nervous systems pick up on what others suppress."},
        {"q": "How do I protect myself?", "a": "Grounding techniques, boundaries on time, physical movement after, recognizing it's not your responsibility to carry."},
    ],
    "why-you-cant-focus-anymore-and-its-not-your-fault": [
        {"q": "Why is focus getting harder for everyone?", "a": "Modern environments are designed to fragment attention—notifications, infinite scroll, algorithmic feeds."},
        {"q": "Is my phone really addictive or am I weak-willed?", "a": "Your phone uses variable-reward mechanisms like slot machines. The dopamine loop is engineered, not personal failure."},
        {"q": "Can focus be trained back?", "a": "Yes, but environment matters more than discipline. Remove temptations and protect your prefrontal cortex."},
    ],
    "the-dopamine-reset-how-to-reclaim-your-focus-and-motivation": [
        {"q": "What is a dopamine reset?", "a": "A period of reduced high-dopamine stimulation to restore your brain's sensitivity to natural rewards."},
        {"q": "How long should a dopamine reset last?", "a": "Minimum 2-4 weeks for noticeable sensitivity. Some benefit from 30-90 days."},
        {"q": "What can I still do during a reset?", "a": "Walking, reading physical books, social connection, creative hobbies, nature exposure, exercise."},
    ],
    "decision-fatigue-why-your-brain-gets-tired-so-fast": [
        {"q": "Why does making decisions feel exhausting?", "a": "Every decision requires prefrontal cortex resources. Your brain has limited executive function capacity."},
        {"q": "What's the 'paradox of choice'?", "a": "More options don't make us happier—they increase decision load and regret, paralyzing decision-making."},
        {"q": "How can I reduce decision fatigue?", "a": "Routinize low-stakes decisions, limit options, make important decisions earlier, use 'if-then' planning."},
    ],
    "the-invisible-script-why-your-brain-repeats-childhood-patterns": [
        {"q": "What is an 'invisible script'?", "a": "Learned patterns from childhood—attachment styles, emotional regulation—that run automatically below awareness."},
        {"q": "Why do I keep dating the same type of person?", "a": "Your brain seeks familiarity. Early attachment creates internal models that feel 'right' even when they hurt."},
        {"q": "How do I change patterns I can't see?", "a": "Start by naming them. Question: 'Is this absolutely true?' Small conscious interruptions rewire automatic responses."},
    ],
    "what-your-earliest-childhood-memory-means-and-how-it-shapes-your-life-script": [
        {"q": "Why does my earliest memory matter?", "a": "It often encodes your core emotional theme: safety, uncertainty, responsibility, or connection."},
        {"q": "What if I can't remember childhood?", "a": "May indicate protective dissociation. Focus on current emotional patterns—they reveal what early experiences taught you."},
        {"q": "Can I change my 'life script'?", "a": "Absolutely. Awareness is first. New experiences, especially secure relationships, gradually overwrite old templates."},
    ],
    "the-connection-between-your-childhood-and-your-current-mess": [
        {"q": "How does childhood affect adult problems?", "a": "Early experiences wire your stress response, attachment style, emotional regulation, and core beliefs."},
        {"q": "Is everything my parents' fault?", "a": "No—understanding isn't blaming. The goal is changing patterns, not assigning fault."},
        {"q": "How do I heal without blaming my past?", "a": "Focus on present patterns: 'When X happens, I react with Y.' Work with the pattern now."},
    ],
    "invisible-scars-how-childhood-trauma-shapes-adult-life": [
        {"q": "What counts as childhood trauma?", "a": "Anything overwhelming your coping capacity. Chronic neglect or unpredictable caregivers can be as impactful as abuse."},
        {"q": "Why can't I just 'get over' childhood trauma?", "a": "Early trauma wires your nervous system during development. Unwiring requires somatic re-regulation and corrective experiences."},
        {"q": "Can you really heal from childhood trauma?", "a": "Yes—through trauma-informed therapy, EMDR, somatic experiencing, and secure relationships."},
    ],
    "the-window-of-tolerance-why-you-feel-overwhelmed-or-numb": [
        {"q": "What is the 'window of tolerance'?", "a": "The zone where your nervous system processes effectively—neither hyperaroused (anxious) nor hypoaroused (numb)."},
        {"q": "Why do I swing between anxiety and numbness?", "a": "Two sides of dysregulation—hyperarousal and hypoarousal. Both are protective responses problematic when stuck."},
        {"q": "How do I expand my window of tolerance?", "a": "Breath work, cold exposure, meditation, safe relationships, gradually facing manageable challenges."},
    ],
    "high-voltage-stress-a-technicians-guide-to-stabilizing-your-nervous-system": [
        {"q": "What makes stress 'high-voltage'?", "a": "Intense activation without resolution—chronic fight-or-flight without completing the stress cycle."},
        {"q": "What's 'bottom-up' vs 'top-down' regulation?", "a": "Top-down: thoughts calm you. Bottom-up: body interventions change brain state. High-voltage stress needs bottom-up first."},
        {"q": "When should I seek professional help?", "a": "When it affects sleep for weeks, causes panic attacks, leads to substance use, or impairs work/relationships."},
    ],
    "vagus-nerve-stimulation-a-practical-guide-to-calming-your-nervous-system": [
        {"q": "What is the vagus nerve?", "a": "Your major parasympathetic nerve connecting brain to heart, lungs, gut. Vagal tone determines stress recovery speed."},
        {"q": "How do I know if my vagus nerve needs stimulation?", "a": "Difficulty calming after stress, chronic anxiety, digestive issues, trouble sleeping, feeling unsafe when safe."},
        {"q": "What's the fastest way to stimulate my vagus nerve?", "a": "Cold exposure, slow extended exhale breathing, humming. The 'physiological sigh' is fastest."},
    ],
    "self-esteem-vs-self-worth-moving-beyond-the-success-trap": [
        {"q": "What's the difference between self-esteem and self-worth?", "a": "Self-esteem is conditional—based on achievement. Self-worth is unconditional—you have value simply because you exist."},
        {"q": "Why does success never feel like enough?", "a": "Conditional self-esteem creates a moving target. You're chasing a feeling external success can't sustainably provide."},
        {"q": "How do I develop self-worth without achievements?", "a": "Notice when you tie value to performance. Practice self-compassion. Remind yourself: 'I am not my output.'"},
    ],
    "hope-molecules-the-neurobiology-of-why-movement-heals-the-mind": [
        {"q": "What are 'hope molecules'?", "a": "Myokines—proteins released by contracting muscles that cross the blood-brain barrier, affecting mood and resilience."},
        {"q": "Why does movement help depression when I don't feel like moving?", "a": "Depression involves dorsal vagal shutdown. Movement breaks this—contracting muscles releases myokines signaling safety."},
        {"q": "How much movement for mental health benefits?", "a": "Even 10-15 minutes changes neurochemistry. 30 minutes most days is the researched dose. Any movement beats none."},
    ],
    "personality-is-not-a-life-sentence-the-14-day-character-intervention": [
        {"q": "Can personality actually change?", "a": "Yes—personality is about 50% genetic and 50% environmental. Traits can shift with sustained intervention."},
        {"q": "What happens during the 14-day intervention?", "a": "Daily micro-practices targeting specific traits: emotional regulation, values clarification, behavioral experiments."},
        {"q": "Will I revert to my old personality?", "a": "Some regression is normal without continued practice. But experienced states become more accessible ongoing."},
    ],
    "discipline-is-freedom-the-neurobiology-of-sovereignty": [
        {"q": "How does discipline create freedom?", "a": "Discipline builds automaticity—habits that don't require willpower. This frees cognitive resources for creative pursuits."},
        {"q": "Neuroscience of habits?", "a": "Habits shift control from prefrontal cortex to basal ganglia. This is neurologically efficient."},
        {"q": "Where to start building discipline?", "a": "Start small and consistent. One tiny daily habit builds identity better than ambitious failures."},
    ],
    "how-to-calm-your-mind-without-meditation": [
        {"q": "What if meditation doesn't work for me?", "a": "You're not broken—try somatic practices, movement, nature exposure, creative flow states."},
        {"q": "Somatic alternatives?", "a": "Grounding, orienting, self-touch, cold exposure, movement. These calm the nervous system directly."},
        {"q": "Build toward meditation gradually?", "a": "Start with 2-5 minutes, guided practices, walking meditation, or body scans."},
    ],
    "signs-of-mental-fatigue-you-shouldnt-ignore": [
        {"q": "Early warning signs?", "a": "Irritability, reduced creativity, difficulty prioritizing, increased distractibility, physical tension."},
        {"q": "Mental fatigue vs tired?", "a": "Tiredness is physical; fatigue is cognitive depletion needing cognitive rest."},
        {"q": "What restores mental energy?", "a": "Nature, daydreaming, social connection without problem-solving, creative play, movement."},
    ],
    "digital-overwhelm-how-too-much-information-drains-your-mental-battery": [
        {"q": "Why information exhausting?", "a": "Each piece requires evaluation and response; exceeds brain's processing capacity."},
        {"q": "What is digital overwhelm?", "a": "Chronic exposure to more information than can meaningfully process."},
        {"q": "How to reduce intake?", "a": "Curate ruthlessly, set boundaries, single-task information, rest without input."},
    ],
    "why-your-mind-feels-tired-even-when-you-rest": [
        {"q": "Rest not restful?", "a": "Modern 'rest' includes stimulation preventing true restoration."},
        {"q": "Default mode network?", "a": "Activates when not task-focused; essential for memory consolidation and insight."},
        {"q": "How to actually rest?", "a": "Reduce input: no screens, no audio, sit with own mind, stare out windows."},
    ],
    "stop-being-strong-how-emotional-suppression-destroys-mental-health": [
        {"q": "Why 'being strong' harmful?", "a": "Suppression stores emotions; they leak as irritability or outbursts."},
        {"q": "Alternative to suppression?", "a": "Regulation—acknowledge feelings without being controlled by them."},
        {"q": "How to stop suppressing?", "a": "Start in safe relationships, name feelings, notice expressing doesn't destroy."},
    ],
    "the-quiet-burnout-nobody-talks-about": [
        {"q": "What is quiet burnout?", "a": "Functioning but depleted, disconnected from purpose, running on autopilot."},
        {"q": "Don't feel anything when burned out?", "a": "Includes depersonalization—brain dampens feeling to conserve resources."},
        {"q": "How to recover?", "a": "More than rest—reconnect with meaning, adjust demands, structural changes."},
    ],
    "what-actually-helps-when-you-feel-overwhelmed": [
        {"q": "What actually works?", "a": "Physiological regulation first—cold water, movement, orient to present."},
        {"q": "Talking doesn't help?", "a": "When hyperactivated, language centers impaired; downregulate first."},
        {"q": "5-4-3-2-1 technique?", "a": "Name 5 see, 4 touch, 3 hear, 2 smell, 1 taste—forces present attention."},
    ],
    "i-tried-everything-to-calm-my-mind-what-actually-works": [
        {"q": "Nothing worked for anxiety?", "a": "Most address symptoms, not underlying nervous system dysregulation."},
        {"q": "What changes anxious brain?", "a": "Consistent practices creating body safety: somatic work, breath, relationships."},
        {"q": "How long until different?", "a": "Initial shifts 2-4 weeks; significant rewiring 3-6 months."},
    ],
    "this-is-not-therapy-just-something-that-helps": [
        {"q": "Difference from therapy?", "a": "This is psychoeducation; therapy includes relationship processing and trauma work."},
        {"q": "When need actual therapy?", "a": "Symptoms interfere with life, trauma history, self-harm thoughts."},
        {"q": "Articles change brain?", "a": "Knowledge doesn't—applying practices consistently does."},
    ],
    "what-helped-me-stay-calm-during-chaos": [
        {"q": "Stay calm when everything falls apart?", "a": "Regulate nervous system daily; calm is access to internal anchor."},
        {"q": "Daily practices?", "a": "Morning: light, movement, breath. Day: physiological sighs, walks."},
        {"q": "Handle unexpected crises?", "a": "Ground immediately—feel feet, look around, slow exhale. Regulate, then respond."},
    ],
    "why-you-feel-lost-in-life-even-if-everything-is-fine-the-science-of-meaning-exhaustion": [
        {"q": "Feel empty when nothing wrong?", "a": "Meaning exhaustion—functions but lacks felt purpose."},
        {"q": "Happiness vs meaning?", "a": "Happiness is emotion; meaning is feeling life matters."},
        {"q": "How to find meaning?", "a": "Values clarification—what matters to you. Align daily actions with values."},
    ],
    "never-let-your-brain-idle-the-antidote-to-rumination-and-impulse": [
        {"q": "Why not let brain idle?", "a": "Untended mind defaults to rumination or distraction."},
        {"q": "Antidote to rumination?", "a": "Directed attention—physical activity, creative flow, social engagement."},
        {"q": "Difference from toxic productivity?", "a": "Rest is active restoration, not passive scrolling; stillness differs from numbing."},
    ],
    "the-lighthouse-in-the-noise-a-parable-about-hope": [
        {"q": "What does lighthouse represent?", "a": "Internal anchor—values, purpose, meaning steady regardless of conditions."},
        {"q": "How to find my lighthouse?", "a": "Notice what persists through change: what calms you, what you'd fight for."},
        {"q": "Can hope be learned?", "a": "Yes—through corrective experiences and seeing others persist."},
    ],
    "6-books-to-rewire-your-brain": [
        {"q": "Books change brain?", "a": "Create neural pathways and frameworks; application matters more than consumption."},
        {"q": "Which book first?", "a": "Start with your bottleneck: trauma, anxiety, habits—address current need."},
        {"q": "Can't finish self-help books?", "a": "Extract one practice and apply it; one implemented beats ten skimmed."},
    ],
    "the-mindwaves-story-why-i-built-a-sanctuary-in-the-attention-economy": [
        {"q": "Why was MindWaves created?", "a": "Science-based resources without wellness industry noise and marketing."},
        {"q": "What makes different?", "a": "Practical application, scientific accuracy, respect for reader intelligence."},
        {"q": "Who is it for?", "a": "Anyone seeking to understand mind better—from challenges to optimal performance."},
    ],
    "virtual-nature-therapy-the-research-proven-way-to-lower-cortisol-at-home": [
        {"q": "What is virtual nature therapy?", "a": "Using nature videos/sounds to access calming effects of real nature."},
        {"q": "Does virtual nature work?", "a": "Research shows it reduces cortisol and blood pressure, though less than real nature."},
        {"q": "How to use effectively?", "a": "Full screen, quality audio, no multitasking, 5-10 minutes, consistent use."},
    ],
    "your-mental-health-toolkit-apps-chatbots-digital-support": [
        {"q": "Which apps actually help?", "a": "Evidence-based: CBT apps, structured meditation, crisis support, mood tracking."},
        {"q": "Apps replace therapy?", "a": "No—complement for mild issues, between sessions, or when therapy inaccessible."},
        {"q": "What to avoid?", "a": "Apps making unscientific claims, collecting excessive data, replacing human connection."},
    ],
    "present-moment-living-scientific-evidence-for-mindfulness-benefits-in-modern-life": [
        {"q": "Scientific evidence for mindfulness?", "a": "Reduces cortisol, increases prefrontal regulation, changes brain structure with practice."},
        {"q": "Difference from meditation?", "a": "Mindfulness is awareness quality; meditation is formal practice to develop it."},
        {"q": "How long to see benefits?", "a": "Stress reduction in 8 weeks; brain structural changes in 8 weeks of consistent practice."},
    ],
    "seven-habits-that-quietly-undermine-intellectual-growth": [
        {"q": "What habits damage cognitive growth?", "a": "Passive consumption, avoiding difficulty, no reflection, multitasking, sleep deprivation, constant input, lack of deep work."},
        {"q": "Why is multitasking bad?", "a": "Creates attention residue; recovery from switches costs more than time saved."},
        {"q": "How to replace bad habits?", "a": "Active learning, embrace difficulty, reflection time, single-tasking, protect sleep."},
    ],
    "digital-overwhelm-how-too-much-information-drains-the-brain": [
        {"q": "Why is information exhausting?", "a": "Each piece requires evaluation and response; exceeds brain's processing capacity."},
        {"q": "What is digital overwhelm?", "a": "Chronic exposure to more information than can meaningfully process."},
        {"q": "How to reduce intake?", "a": "Curate ruthlessly, set boundaries, single-task information, rest without input."},
    ],
    "stop-being-strong-how-emotional-suppression-destroys-your-health-and-relationships": [
        {"q": "Why is 'being strong' harmful?", "a": "Suppression stores emotions; they leak as irritability or outbursts."},
        {"q": "Alternative to suppression?", "a": "Regulation—acknowledge feelings without being controlled by them."},
        {"q": "How to stop suppressing?", "a": "Start in safe relationships, name feelings, notice expressing doesn't destroy."},
    ],
    "the-7-real-criteria-of-compatibility-and-why-zodiac-signs-dont-matter": [
        {"q": "Why not zodiac signs?", "a": "No scientific evidence; compatibility from psychological/behavioral factors."},
        {"q": "What predicts relationship success?", "a": "Emotional regulation, conflict skills, shared values, attachment security."},
        {"q": "Most important factor?", "a": "How you handle conflict together—repair ability determines longevity."},
    ],
    "between-science-and-faith-understanding-quantum-consciousness": [
        {"q": "What is quantum consciousness?", "a": "Theories suggesting quantum processes in brain may relate to subjective experience."},
        {"q": "Is it scientific or spiritual?", "a": "It's speculative—some scientific basis but much remains unknown and debated."},
        {"q": "Why does it matter?", "a": "It challenges purely materialist views of mind, opening dialogue between science and spirituality."},
    ],
    "the-science-of-silence-how-quiet-time-changes-your-brain": [
        {"q": "How does silence affect the brain?", "a": "Reduces cortisol, activates default mode network, improves memory consolidation."},
        {"q": "Why is silence uncomfortable at first?", "a": "We're habituated to stimulation. The discomfort passes as nervous system recalibrates."},
        {"q": "How much silence is beneficial?", "a": "Even 2 minutes of genuine silence begins restoration. Regular practice compounds benefits."},
    ],
    "why-you-feel-mentally-drained-after-doing-nothing": [
        {"q": "Why exhausted after sitting around?", "a": "Passive stimulation consumes resources without restoring them. Brain processes constant input."},
        {"q": "Active vs passive rest?", "a": "Active: activities that restore—walking, connection. Passive: consuming content, which depletes."},
        {"q": "Instead of 'relaxing' with phone?", "a": "Activities with clear end points: cooking, gardening, walking, conversation."},
    ],
    "how-breathing-affects-the-brain-and-psyche-what-scientific-research-says": [
        {"q": "How does breathing affect the brain?", "a": "Directly influences autonomic nervous system—slow exhales activate parasympathetic (calming) response."},
        {"q": "What is the physiological sigh?", "a": "Double inhale through nose, long exhale through mouth. Fastest way to calm down in real time."},
        {"q": "Why is breath work so effective?", "a": "It's the only autonomic function we can consciously control, creating direct pathway to nervous system regulation."},
    ],
}

class Command(BaseCommand):
    help = "Apply generated FAQs to all articles"

    def handle(self, *args, **options):
        updated = 0
        skipped = 0
        not_found = []
        
        for slug, faqs in FAQ_DATA.items():
            art = ArticlePost.objects.filter(slug=slug).first()
            if not art:
                not_found.append(slug)
                continue
            
            if art.faq and len(art.faq) > 0:
                self.stdout.write(f"Already has FAQ: {slug[:50]}")
                skipped += 1
                continue
            
            art.faq = faqs
            art.save(update_fields=['faq'])
            self.stdout.write(self.style.SUCCESS(f"Added {len(faqs)} FAQs to {slug[:50]}"))
            updated += 1
        
        self.stdout.write(self.style.SUCCESS(f"\nDone: {updated} updated, {skipped} skipped"))
        if not_found:
            self.stdout.write(self.style.WARNING(f"Not found: {len(not_found)} slugs"))
            for nf in not_found:
                self.stdout.write(self.style.WARNING(f"  - {nf}"))
