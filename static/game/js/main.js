(() => {
    const el = {
        scenePoster: document.getElementById('scene-poster'),
        sceneVideoA: document.getElementById('scene-video-a'),
        sceneVideoB: document.getElementById('scene-video-b'),
        sceneLoader: document.getElementById('scene-loader'),
        ring: document.getElementById('ring'),
        orb: document.getElementById('orb'),
        phase: document.getElementById('phase'),
        seconds: document.getElementById('seconds'),
        inhaleLast: document.getElementById('inhale-last'),
        exhaleLast: document.getElementById('exhale-last'),
        cycles: document.getElementById('cycles'),
        session: document.getElementById('session'),
        hint: document.getElementById('hint'),
        hold: document.getElementById('hold'),
        reset: document.getElementById('reset'),
        pace: document.getElementById('pace'),
        mode: document.getElementById('mode'),
        practice: document.getElementById('practice'),
        scene: document.getElementById('scene'),
        mute: document.getElementById('mute'),
    };

    const STORAGE_KEY = 'breathloop.settings.v1';

    const loadGameSettings = () => {
        try {
            const raw = localStorage.getItem(STORAGE_KEY);
            if (!raw) return {};
            const obj = JSON.parse(raw);
            if (!obj || typeof obj !== 'object' || Array.isArray(obj)) return {};
            // Prevent prototype pollution: only accept plain objects with safe keys
            const safe = {};
            for (const key of Object.keys(obj)) {
                // Reject keys that could affect prototype chain
                if (key === '__proto__' || key === 'constructor' || key === 'prototype') continue;
                safe[key] = obj[key];
            }
            return safe;
        } catch (_) { return {}; }
    };

    const saveGameSettings = (patch) => {
        try {
            const cur = loadGameSettings();
            const next = { ...cur, ...patch };
            localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
        } catch (_) {}
    };

    const isMobileLike = () => {
        let coarse = false;
        try { coarse = !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches); } catch (_) {}
        return coarse;
    };

    const isPortraitViewport = () => {
        const w = window.innerWidth || 0;
        const h = window.innerHeight || 0;
        return h >= w;
    };

    // Portrait assets are locked to real mobile-like devices only.
    // Do not switch to portrait assets just because a desktop window is narrow.
    const usePortraitAssets = () => isMobileLike();

    const PRACTICES = {
        free: { id: 'free', guided: false, inhale: null, hold: null, exhale: null },
        '4-4': { id: '4-4', guided: true, inhale: 4, hold: 0, exhale: 4 },
        '4-6': { id: '4-6', guided: true, inhale: 4, hold: 0, exhale: 6 },
        '6-2-8': { id: '6-2-8', guided: true, inhale: 6, hold: 2, exhale: 8 },
        '4-7-8': { id: '4-7-8', guided: true, inhale: 4, hold: 7, exhale: 8 },
        '5-5': { id: '5-5', guided: true, inhale: 5, hold: 0, exhale: 5 },
    };

    const state = {
        running: false,
        stage: 'idle',
        down: false,
        stageStartMs: 0,
        cycles: 0,
        progress: 0,
        practiceId: '4-6',
        sessionStartMs: 0,
        inhaleHistory: [],
        exhaleHistory: [],
        sceneId: 'ocean',
        mode: 'manual',
        muted: true,
    };

    let settingsState = {
        videoEnabled: true,
        audioEnabled: false,
        gradientEnabled: true,
        language: document.documentElement.lang || 'en',
        metronomeEnabled: false
    };

    // Audio context for tones
    let audioCtx = null;
    let currentOsc = null;

    let metronomeTimer = null;
    let metronomeLastStage = null;

    const initAudio = () => {
        if (!audioCtx) {
            audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        }
        if (audioCtx.state === 'suspended') {
            audioCtx.resume();
        }
    };

    const playTone = (freq, duration) => {
        if (state.muted || !audioCtx) return;
        stopTone();
        const osc = audioCtx.createOscillator();
        const gain = audioCtx.createGain();
        osc.frequency.value = freq;
        osc.connect(gain);
        gain.connect(audioCtx.destination);
        gain.gain.setValueAtTime(0.1, audioCtx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.01, audioCtx.currentTime + duration);
        osc.start();
        osc.stop(audioCtx.currentTime + duration);
        currentOsc = osc;
    };

    const stopTone = () => {
        if (currentOsc) {
            try { currentOsc.stop(); } catch (_) {}
            currentOsc = null;
        }
    };

    const canMetronome = () => settingsState.metronomeEnabled && settingsState.audioEnabled && !state.muted && state.running && state.mode === 'paced' && !!audioCtx;

    const metronomeBeep = (freq, ms) => {
        if (!canMetronome()) return;
        const o = audioCtx.createOscillator();
        const g = audioCtx.createGain();
        o.type = 'sine';
        o.frequency.value = freq;
        g.gain.setValueAtTime(0.0001, audioCtx.currentTime);
        g.gain.exponentialRampToValueAtTime(0.05, audioCtx.currentTime + 0.005);
        g.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + ms / 1000);
        o.connect(g);
        g.connect(audioCtx.destination);
        o.start();
        o.stop(audioCtx.currentTime + ms / 1000);
    };

    const playMetronomeTick = () => metronomeBeep(880, 70);
    const playMetronomeCue = () => metronomeBeep(660, 120);

    const stopMetronome = () => {
        if (metronomeTimer) {
            clearInterval(metronomeTimer);
            metronomeTimer = null;
        }
    };

    const startMetronome = () => {
        stopMetronome();
        if (!canMetronome()) return;
        // Align to next full second based on stage start
        metronomeTimer = setInterval(() => {
            if (!canMetronome()) return;
            if (state.stage !== 'inhale' && state.stage !== 'exhale' && state.stage !== 'hold') return;
            playMetronomeTick();
        }, 1000);
    };

    const playVideo = () => {
        if (el.sceneVideoA) {
            el.sceneVideoA.play().catch(() => {});
        }
    };

    const pauseVideo = () => {
        if (el.sceneVideoA) {
            el.sceneVideoA.pause();
        }
    };

    const setOrbBreathing = (scale, glow) => {
        if (el.orb) {
            el.orb.style.transform = `scale(${scale.toFixed(4)})`;
            el.orb.style.setProperty('--glow', glow.toFixed(4));
        }
    };

    const resetOrb = () => {
        setOrbBreathing(0.75, 0.22);
    };

    const assetState = { videoOk: {}, audioOk: {} };
    const ASSET_BASE = (typeof window !== 'undefined' && window.BREATHLOOP_ASSET_BASE)
        ? String(window.BREATHLOOP_ASSET_BASE).replace(/\/$/, '')
        : '/static/game/assets';

    const SCENES = {
        ocean: { id: 'ocean', tone: 200 },
        forest: { id: 'forest', tone: 180 },
        meadow: { id: 'meadow', tone: 220 },
        rain: { id: 'rain', tone: 170 },
        fire: { id: 'fire', tone: 140 },
        river: { id: 'river', tone: 210 },
    };

    const sceneAsset = (sceneId) => {
        // Validate sceneId to prevent path traversal / XSS
        const validId = /^[a-z0-9_-]+$/.test(sceneId) ? sceneId : 'ocean';
        const s = SCENES[validId] || SCENES.ocean;
        const base = s.id || validId;
        // Sanitize base for CSS URL context (prevent quotes/newlines)
        const safeBase = base.replace(/['"\n\r\\]/g, '');
        return {
            base: safeBase,
            tone: s.tone,
            videoLandscape: `${ASSET_BASE}/video/${safeBase}.mp4`,
            videoPortrait: `${ASSET_BASE}/video_portrait/${safeBase}.mp4`,
            poster: `${ASSET_BASE}/posters/${safeBase}.webp`,
            audio: `${ASSET_BASE}/audio/${safeBase}.mp3`,
        };
    };

    const audioState = { started: false, enabled: false, volume: 1, a: null, active: 'a', fadeMs: 650 };
    const videoState = { active: 'a' };

    const setLoaderVisible = (v) => el.sceneLoader?.classList[v ? 'add' : 'remove']('visible');

    // Audio element for MP3 fallback (when video is OFF)
    const fallbackAudio = new Audio();
    fallbackAudio.loop = true;
    fallbackAudio.preload = 'metadata';
    fallbackAudio.volume = 0.35;

    const setVideoVisible = (visible) => {
        if (el.sceneVideoA) el.sceneVideoA.style.display = visible ? 'block' : 'none';
        if (el.sceneVideoB) el.sceneVideoB.style.display = visible ? 'block' : 'none';
        if (el.scenePoster) el.scenePoster.style.display = visible ? 'none' : 'block';
    };

    const updateVideoActiveClass = () => {
        if (!el.sceneVideoA) return;
        if (state.running && settingsState.videoEnabled && assetState.videoOk[state.sceneId] !== false) {
            el.sceneVideoA.classList.add('active');
            el.sceneVideoA.classList.remove('inactive');
        } else {
            el.sceneVideoA.classList.remove('active');
            el.sceneVideoA.classList.add('inactive');
        }
    };

    const stopSceneAudio = () => {
        // Stop both video audio and fallback MP3
        try { 
            if (el.sceneVideoA) {
                el.sceneVideoA.muted = true;
            }
        } catch (_) {}
        try { fallbackAudio.pause(); } catch (_) {}
        try { fallbackAudio.currentTime = 0; } catch (_) {}
    };

    const tryPlaySceneAudio = () => {
        if (!settingsState.audioEnabled || state.muted) return;
        
        // If video is enabled and available → use video audio
        if (settingsState.videoEnabled && assetState.videoOk[state.sceneId] !== false && el.sceneVideoA) {
            el.sceneVideoA.muted = false;
            el.sceneVideoA.volume = 0.35;
            return;
        }
        
        // Otherwise → use MP3 fallback
        if (assetState.audioOk[state.sceneId] === false) return;
        fallbackAudio.play().catch(() => {
            assetState.audioOk[state.sceneId] = false;
        });
    };

    const switchScene = async (sceneId) => {
        state.sceneId = sceneId;
        const a = sceneAsset(sceneId);

        if (el.scenePoster) el.scenePoster.style.backgroundImage = `url('${a.poster}')`;

        // Update fallback MP3 audio (only used when video is OFF)
        if (fallbackAudio.src !== a.audio) {
            assetState.audioOk[sceneId] = undefined;
            fallbackAudio.src = a.audio;
        }
        fallbackAudio.onerror = () => { assetState.audioOk[sceneId] = false; };

        // Update video (landscape for desktop, portrait for mobile portrait)
        if (el.sceneVideoA) {
            const wantPortrait = usePortraitAssets();
            const portraitSrc = a.videoPortrait;
            const landscapeSrc = a.videoLandscape;
            const nextSrc = wantPortrait ? portraitSrc : landscapeSrc;

            let portraitFailedOnce = false;

            if (el.sceneVideoA.src !== nextSrc) {
                assetState.videoOk[sceneId] = undefined;
                el.sceneVideoA.src = nextSrc;
                el.sceneVideoA.load();
            }

            el.sceneVideoA.onerror = () => {
                // If portrait video missing on mobile, fallback to landscape video (auto-crop via object-fit: cover)
                if (wantPortrait && !portraitFailedOnce && el.sceneVideoA && el.sceneVideoA.src === portraitSrc) {
                    portraitFailedOnce = true;
                    assetState.videoOk[sceneId] = undefined;
                    el.sceneVideoA.src = landscapeSrc;
                    el.sceneVideoA.load();
                    if (settingsState.videoEnabled && state.running) {
                        el.sceneVideoA.play().catch(() => {
                            assetState.videoOk[sceneId] = false;
                            setVideoVisible(false);
                            updateVideoActiveClass();
                        });
                    }
                    return;
                }

                assetState.videoOk[sceneId] = false;
                setVideoVisible(false);
                updateVideoActiveClass();
            };

            if (settingsState.videoEnabled && assetState.videoOk[sceneId] !== false) {
                if (state.running) {
                    el.sceneVideoA.play().then(() => {
                        // Unmute video audio if audio enabled
                        if (settingsState.audioEnabled && !state.muted) {
                            el.sceneVideoA.muted = false;
                            el.sceneVideoA.volume = 0.35;
                        }
                    }).catch(() => {
                        assetState.videoOk[sceneId] = false;
                        setVideoVisible(false);
                    });
                } else {
                    el.sceneVideoA.pause();
                }
            } else {
                el.sceneVideoA.pause();
            }
        }

        // Ensure correct visibility: if video disabled OR missing -> show only gradient background
        const canShowVideo = !!settingsState.videoEnabled && assetState.videoOk[sceneId] !== false;
        setVideoVisible(canShowVideo);
        updateVideoActiveClass();
    };

    const mean = (arr) => arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : null;
    const stddev = (arr) => {
        if (arr.length < 2) return null;
        const m = mean(arr);
        return Math.sqrt(arr.reduce((a, b) => a + (b - m) ** 2, 0) / (arr.length - 1));
    };

    const currentPractice = () => PRACTICES[state.practiceId] || PRACTICES.free;

    const getStageName = (stage) => {
        const keys = { idle: 'phase_idle', inhale: 'phase_inhale', exhale: 'phase_exhale', hold: 'phase_hold' };
        return window.t ? window.t(keys[stage]) || stage : stage;
    };

    const setStage = (newStage) => {
        if (metronomeLastStage && metronomeLastStage !== newStage) playMetronomeCue();
        metronomeLastStage = newStage;
        state.stage = newStage;
        state.stageStartMs = performance.now();
        state.progress = 0;
        if (el.phase) el.phase.textContent = getStageName(newStage);
        if (el.ring) el.ring.dataset.stage = newStage;
    };

    const startSession = () => {
        state.running = true;
        state.sessionStartMs = performance.now();
        initAudio();

        // Re-apply scene assets/visibility on every start (fixes: stop -> start shows poster only)
        if (settingsState.videoEnabled) {
            assetState.videoOk[state.sceneId] = undefined;
        }
        switchScene(state.sceneId);
        
        if (settingsState.videoEnabled) {
            playVideo();
            // If audio enabled → unmute video
            if (settingsState.audioEnabled && !state.muted && el.sceneVideoA) {
                el.sceneVideoA.muted = false;
                el.sceneVideoA.volume = 0.35;
            }
        } else {
            pauseVideo();
            // Use MP3 fallback
            tryPlaySceneAudio();
        }
        
        const s = SCENES[state.sceneId];
        if ((!settingsState.audioEnabled || assetState.audioOk[state.sceneId] === false) && s && !state.muted) {
            playTone(s.tone, 2);
        }
        
        if (state.mode === 'paced') {
            const p = currentPractice();
            if (p.guided) {
                startPacedBreathing();
                startMetronome();
            }
        } else {
            setStage('idle');
            if (el.hint) el.hint.style.opacity = '1';
        }
        
        if (el.pace) {
            el.pace.textContent = window.t ? window.t('stop') : 'Stop';
        }
    };

    const stopSession = () => {
        state.running = false;
        state.down = false;
        stopTone();
        stopMetronome();
        stopSceneAudio();
        pauseVideo();
        updateVideoActiveClass();
        
        if (state.mode === 'paced') {
            stopPacedBreathing();
        }
        
        setStage('idle');
        resetOrb();
        state.sessionStartMs = 0;
        if (el.session) el.session.textContent = '0:00';
        if (el.seconds) el.seconds.textContent = '0.0';
        
        if (el.pace) {
            el.pace.textContent = window.t ? window.t('start') : 'Start';
        }
        if (el.hint) el.hint.style.opacity = '0.65';
    };

    const reset = () => {
        stopSession();
        stopMetronome();
        state.down = false;
        state.cycles = 0;
        state.inhaleHistory = [];
        state.exhaleHistory = [];
        state.sessionStartMs = 0;
        if (el.inhaleLast) el.inhaleLast.textContent = '-';
        if (el.exhaleLast) el.exhaleLast.textContent = '-';
        if (el.cycles) el.cycles.textContent = '0';
        if (el.session) el.session.textContent = '0:00';
        if (el.seconds) el.seconds.textContent = '0.0';
        resetOrb();
        setStage('idle');
    };

    let pacedTimer = null;

    const startPacedBreathing = () => {
        const p = currentPractice();
        if (!p.guided) return;
        
        let step = 0;
        
        const runStep = () => {
            if (!state.running) return;
            
            const times = [p.inhale, p.hold, p.exhale];
            const stages = ['inhale', 'hold', 'exhale'];
            const duration = times[step] * 1000;
            
            setStage(stages[step]);
            
            const startTime = performance.now();
            const animate = () => {
                if (!state.running) return;
                const elapsed = performance.now() - startTime;
                const progress = Math.min(1, elapsed / duration);
                
                let scale = 0.82;
                let glow = 0.22;
                
                if (state.stage === 'inhale') {
                    scale = 0.82 + progress * 0.55;
                    glow = 0.22 + progress * 0.55;
                } else if (state.stage === 'hold') {
                    scale = 1.37;
                    glow = 0.77;
                } else if (state.stage === 'exhale') {
                    scale = 1.37 - progress * 0.55;
                    glow = 0.77 - progress * 0.55;
                }
                
                setOrbBreathing(scale, glow);
                
                if (el.seconds) {
                    el.seconds.textContent = (elapsed / 1000).toFixed(1);
                }
                
                if (progress < 1) {
                    requestAnimationFrame(animate);
                } else {
                    if (state.stage === 'exhale') {
                        state.cycles++;
                        if (el.cycles) el.cycles.textContent = state.cycles;
                    }
                    step = (step + 1) % 3;
                    runStep();
                }
            };
            
            animate();
        };
        
        runStep();
    };

    const stopPacedBreathing = () => {
        if (pacedTimer) {
            clearTimeout(pacedTimer);
            pacedTimer = null;
        }
    };

    const toggleStartStop = () => {
        if (state.running) {
            stopSession();
        } else {
            startSession();
        }
    };

    // NOTE: visuals for paced/manual are handled inside the paced animator and manual inhale/exhale animators.

    const onDown = () => {
        if (!state.running || state.mode !== 'manual' || state.down) return;
        state.down = true;
        state.stageStartMs = performance.now();
        setStage('inhale');
        
        const s = SCENES[state.sceneId];
        if (s && !state.muted) {
            playTone(s.tone * 1.2, 0.5);
        }
        
        const animateInhale = () => {
            if (!state.down || !state.running) return;
            const elapsed = performance.now() - state.stageStartMs;
            const progress = Math.min(1, elapsed / 4000);
            
            const scale = 0.75 + progress * 0.20;
            const glow = 0.22 + progress * 0.55;
            setOrbBreathing(scale, glow);
            
            if (el.seconds) el.seconds.textContent = (elapsed / 1000).toFixed(1);
            
            if (state.down) {
                requestAnimationFrame(animateInhale);
            }
        };
        animateInhale();
    };

    const onUp = () => {
        if (!state.down || state.mode !== 'manual') return;
        state.down = false;
        
        const inhaleDuration = performance.now() - state.stageStartMs;
        state.inhaleHistory.push(inhaleDuration);
        if (el.inhaleLast) el.inhaleLast.textContent = (inhaleDuration / 1000).toFixed(1) + 's';
        
        setStage('exhale');
        const exhaleStart = performance.now();
        
        const s = SCENES[state.sceneId];
        if (s && !state.muted) {
            playTone(s.tone * 0.8, 0.5);
        }
        
        const animateExhale = () => {
            if (!state.running) return;
            const elapsed = performance.now() - exhaleStart;
            const progress = Math.min(1, elapsed / 6000);
            
            const scale = 0.95 - progress * 0.20;
            const glow = 0.77 - progress * 0.55;
            setOrbBreathing(scale, glow);
            
            if (el.seconds) el.seconds.textContent = (elapsed / 1000).toFixed(1);
            
            if (progress < 1 && state.running) {
                requestAnimationFrame(animateExhale);
            } else {
                state.cycles++;
                if (el.cycles) el.cycles.textContent = state.cycles;
                state.exhaleHistory.push(elapsed);
                if (el.exhaleLast) el.exhaleLast.textContent = (elapsed / 1000).toFixed(1) + 's';
                setStage('idle');
                resetOrb();
            }
        };
        animateExhale();
    };

    // Core controls
    if (el.reset) el.reset.addEventListener('click', reset);
    if (el.pace) el.pace.addEventListener('click', toggleStartStop);

    if (el.mute) {
        el.mute.addEventListener('click', () => {
            state.muted = !state.muted;
            settingsState.audioEnabled = !state.muted;
            try { localStorage.setItem('breathloop.settings.ui', JSON.stringify(settingsState)); } catch (_) {}
            if (settingsAudio) settingsAudio.checked = settingsState.audioEnabled;
            el.mute.setAttribute('aria-pressed', state.muted ? 'true' : 'false');
            el.mute.textContent = window.t ? window.t(state.muted ? 'muted' : 'unmuted') : (state.muted ? 'Muted' : 'Sound On');
            if (state.muted) {
                stopTone();
                stopMetronome();
                stopSceneAudio();
            } else {
                // Browsers require a user gesture to start/resume audio
                initAudio();
                if (state.running) {
                    tryPlaySceneAudio();
                    if (settingsState.metronomeEnabled && state.mode === 'paced') startMetronome();
                }
            }
        });
    }

    // Selects with validation
    const validModes = ['manual', 'paced'];
    const validPractices = Object.keys(PRACTICES);
    const validSceneIds = Object.keys(SCENES);

    if (el.mode) {
        el.mode.addEventListener('change', (e) => {
            const val = e.target.value;
            state.mode = validModes.includes(val) ? val : 'manual';
            reset();
        });
    }

    if (el.practice) {
        el.practice.addEventListener('change', (e) => {
            const val = e.target.value;
            state.practiceId = validPractices.includes(val) ? val : '4-6';
            reset();
        });
    }

    if (el.scene) {
        el.scene.addEventListener('change', (e) => {
            const val = e.target.value;
            const sceneId = validSceneIds.includes(val) ? val : 'ocean';
            switchScene(sceneId);
        });
    }

    // Keyboard
    window.addEventListener('keydown', (e) => {
        if (e.code !== 'Space') return;
        e.preventDefault();
        onDown();
    });
    window.addEventListener('keyup', (e) => {
        if (e.code !== 'Space') return;
        e.preventDefault();
        onUp();
    });

    // Mobile hold button
    if (el.hold) {
        el.hold.addEventListener('pointerdown', (e) => {
            e.preventDefault();
            onDown();
        });
        el.hold.addEventListener('pointerup', (e) => {
            e.preventDefault();
            onUp();
        });
        el.hold.addEventListener('pointerleave', (e) => {
            if (state.down) onUp();
        });
    }

    // Session time updater
    const updateSessionTime = () => {
        if (state.running && state.sessionStartMs && el.session) {
            const s = Math.floor((performance.now() - state.sessionStartMs) / 1000);
            el.session.textContent = `${Math.floor(s/60)}:${String(s%60).padStart(2,'0')}`;
        }
        requestAnimationFrame(updateSessionTime);
    };
    requestAnimationFrame(updateSessionTime);

    // Modal functionality
    const manualModal = document.getElementById('manual-modal');
    const settingsModal = document.getElementById('settings-modal');
    const manualBtn = document.getElementById('manual');
    const settingsBtn = document.getElementById('settings');

    const openModal = (modal) => {
        if (modal) {
            modal.setAttribute('aria-hidden', 'false');
            if (window.updatePageTranslations) window.updatePageTranslations();
        }
    };

    const closeModal = (modal) => {
        if (modal) modal.setAttribute('aria-hidden', 'true');
    };

    if (manualBtn) {
        manualBtn.addEventListener('click', () => openModal(manualModal));
    }

    if (settingsBtn) {
        settingsBtn.addEventListener('click', () => openModal(settingsModal));
    }

    // Close modal on backdrop click or close button
    [manualModal, settingsModal].forEach(modal => {
        if (modal) {
            modal.querySelector('.modal-backdrop')?.addEventListener('click', () => closeModal(modal));
            modal.querySelector('.modal-close')?.addEventListener('click', () => closeModal(modal));
        }
    });

    const settingsVideo = document.getElementById('settings-video');
    const settingsAudio = document.getElementById('settings-audio');
    const settingsMetronome = document.getElementById('settings-metronome');
    const settingsGradient = document.getElementById('settings-gradient');
    const settingsLanguage = document.getElementById('settings-language');

    // Load saved settings - with validation to prevent prototype pollution
    try {
        const saved = localStorage.getItem('breathloop.settings.ui');
        if (saved) {
            const parsed = JSON.parse(saved);
            // Only allow known safe keys to prevent prototype pollution
            const allowedKeys = ['videoEnabled', 'audioEnabled', 'gradientEnabled', 'language', 'metronomeEnabled'];
            const sanitized = {};
            for (const key of allowedKeys) {
                if (parsed.hasOwnProperty(key)) {
                    sanitized[key] = parsed[key];
                }
            }
            Object.assign(settingsState, sanitized);
        }
    } catch (_) {}

    // Apply loaded settings to UI
    if (settingsVideo) settingsVideo.checked = settingsState.videoEnabled;
    if (settingsAudio) settingsAudio.checked = settingsState.audioEnabled;
    if (settingsMetronome) settingsMetronome.checked = settingsState.metronomeEnabled;
    if (settingsGradient) settingsGradient.checked = settingsState.gradientEnabled;
    if (settingsLanguage) settingsLanguage.value = settingsState.language;

    // Sync mute state with audio setting
    state.muted = !settingsState.audioEnabled;
    if (el.mute) {
        el.mute.setAttribute('aria-pressed', state.muted ? 'true' : 'false');
        el.mute.textContent = window.t ? window.t(state.muted ? 'muted' : 'unmuted') : (state.muted ? 'Muted' : 'Sound On');
    }

    // Save settings function
    const saveUiSettings = () => {
        try {
            localStorage.setItem('breathloop.settings.ui', JSON.stringify(settingsState));
        } catch (_) {}
    };

    // Video toggle - switches between video audio and MP3 fallback
    if (settingsVideo) {
        settingsVideo.addEventListener('change', (e) => {
            settingsState.videoEnabled = e.target.checked;
            saveUiSettings();
            
            // Stop current audio
            stopSceneAudio();
            if (el.sceneVideoA) el.sceneVideoA.muted = true;
            
            if (!settingsState.videoEnabled) {
                pauseVideo();
            }
            switchScene(state.sceneId);
            
            // Restart appropriate audio if running
            if (state.running && settingsState.audioEnabled && !state.muted) {
                if (settingsState.videoEnabled && el.sceneVideoA) {
                    el.sceneVideoA.muted = false;
                    el.sceneVideoA.volume = 0.35;
                } else {
                    tryPlaySceneAudio();
                }
            }
        });
    }

    // Audio toggle - controls both video audio and MP3 fallback
    if (settingsAudio) {
        settingsAudio.addEventListener('change', (e) => {
            settingsState.audioEnabled = e.target.checked;
            state.muted = !settingsState.audioEnabled;
            if (el.mute) {
                el.mute.setAttribute('aria-pressed', state.muted ? 'true' : 'false');
                el.mute.textContent = window.t ? window.t(state.muted ? 'muted' : 'unmuted') : (state.muted ? 'Muted' : 'Sound On');
            }
            saveUiSettings();

            if (!settingsState.audioEnabled) {
                // Mute everything
                stopSceneAudio();
                if (el.sceneVideoA) el.sceneVideoA.muted = true;
            } else if (state.running) {
                // Enable appropriate audio source
                if (settingsState.videoEnabled && el.sceneVideoA) {
                    el.sceneVideoA.muted = false;
                    el.sceneVideoA.volume = 0.35;
                } else {
                    tryPlaySceneAudio();
                }
            }
        });
    }

    // Gradient toggle
    if (settingsGradient) {
        settingsGradient.addEventListener('change', (e) => {
            settingsState.gradientEnabled = e.target.checked;
            saveUiSettings();
            // Gradient is the base background on <body> and stays as fallback.
        });
    }

    // Language change with validation
    const validLanguages = ['en', 'uk', 'es', 'fr', 'de', 'it', 'pt', 'nl', 'pl'];
    if (settingsLanguage) {
        settingsLanguage.addEventListener('change', (e) => {
            const newLang = e.target.value;
            settingsState.language = validLanguages.includes(newLang) ? newLang : 'en';
            document.documentElement.lang = settingsState.language;
            saveUiSettings();
            if (window.updatePageTranslations) window.updatePageTranslations();
        });
    }

    // Metronome toggle - with immediate start/stop if paced session active
    if (settingsMetronome) {
        settingsMetronome.addEventListener('change', (e) => {
            settingsState.metronomeEnabled = e.target.checked;
            saveUiSettings();
            if (state.running && state.mode === 'paced') {
                if (settingsState.metronomeEnabled) startMetronome(); else stopMetronome();
            }
        });
    }

    // Intro modal - show once per user
    const introModal = document.getElementById('intro-modal');
    if (introModal) {
        const introSeenKey = 'breathloop.intro.v1';
        if (!localStorage.getItem(introSeenKey)) {
            openModal(introModal);
            try { localStorage.setItem(introSeenKey, '1'); } catch (_) {}
        }
        if (manualBtn) manualBtn.addEventListener('click', () => openModal(manualModal));
        introModal.querySelector('.modal-backdrop')?.addEventListener('click', () => closeModal(introModal));
        introModal.querySelector('.modal-close')?.addEventListener('click', () => closeModal(introModal));
    }

    // Initialize with validation for removed scenes
    const validScenes = Object.keys(SCENES);
    let initialScene = validScenes.includes(state.sceneId) ? state.sceneId : 'ocean';
    // Extra validation: alphanumeric only
    if (!/^[a-z0-9_-]+$/.test(initialScene)) initialScene = 'ocean';
    switchScene(initialScene);
    // Ensure nothing autoplays (videos have autoplay attribute in HTML)
    try { el.sceneVideoA?.pause(); } catch (_) {}
    try { el.sceneVideoB?.pause(); } catch (_) {}
    reset();
    if (window.updatePageTranslations) window.updatePageTranslations();
})();
