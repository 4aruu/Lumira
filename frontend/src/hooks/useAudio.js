import { useRef, useCallback, useState } from 'react';
import { apiFetch } from '../api';
import { loudness } from './loudness';

// Must match VOICES in backend/services/speech.py (unknown voices get 422). The first is the default.
const VOICES = ['bright', 'deep'];

// Must match the GET /api/speak text limit (models.schemas.MAX_TEXT_LENGTH).
const MAX_SPEAK_CHARS = 1000;

/** Split text into pieces of at most MAX_SPEAK_CHARS, preferring to break at whitespace. */
export function splitForSpeech(text) {
    const pieces = [];
    let rest = text.trim();
    while (rest.length > MAX_SPEAK_CHARS) {
        const cut = rest.lastIndexOf(' ', MAX_SPEAK_CHARS);
        const at = cut > 0 ? cut : MAX_SPEAK_CHARS;
        pieces.push(rest.slice(0, at));
        rest = rest.slice(at).trim();
    }
    if (rest) pieces.push(rest);
    return pieces;
}

/** The finished sentences at the start of some streamed text, and whatever is left over. */
export function takeSentences(text) {
    const sentences = [];
    let rest = text;
    // A full stop inside a number (94.5) or after a title (Dr. Roy) doesn't end a sentence.
    const end = /(?<!\b(?:Dr|Mr|Mrs|Ms|e\.g|i\.e))[.!?]+(?=\s|$)/;
    for (let found = end.exec(rest); found; found = end.exec(rest)) {
        const at = found.index + found[0].length;
        sentences.push(rest.slice(0, at).trim());
        rest = rest.slice(at);
    }
    return { sentences, rest };
}

/**
 * useAudio — cross-platform TTS playback hook.
 *
 * Architecture: pipelined fetch + sequential playback.
 *
 *   When speakText(sentence) is called, TWO things happen simultaneously:
 *
 *   1. FETCH starts IMMEDIATELY — the audio is fetched and decoded in parallel
 *      with the previous sentence still playing.
 *
 *   2. PLAYBACK is CHAINED — the playback chain waits for the previous sentence
 *      to finish, then plays this one as soon as its buffer is ready.
 *
 *   This eliminates the network round-trip gap between sentences.
 *   Instead of:   play1 → fetch2 → decode2 → play2 → fetch3 → ...
 *   We get:       play1        → play2        → play3
 *                 fetch2+dec2 ↗  fetch3+dec3 ↗
 *
 * Mobile compatibility:
 *   Uses AudioContext (not HTMLAudioElement). Once resume() is called inside
 *   a user gesture it stays permanently unlocked, so async playback works on
 *   iOS Safari and Android Chrome without restriction.
 *
 * Generation counter:
 *   stopAudio() bumps generationRef. Any in-flight fetch or queued playback
 *   that sees a generation mismatch exits silently — no phantom restarts.
 */
export default function useAudio() {
    const [selectedVoice, setSelectedVoice] = useState(
        () => {
            const saved = localStorage.getItem('lumira_voice');
            return VOICES.includes(saved) ? saved : VOICES[0];
        }
    );

    // 'off', 'waiting' (sound is on its way) or 'speaking'
    const [playback, setPlayback] = useState('off');
    const pendingRef = useRef(0); // sentences not finished yet

    const [isMuted, setIsMuted] = useState(false);
    const mutedRef = useRef(false);

    // Lumira's voice passes through this on its way out, so the orb can move with it.
    const analyserRef = useRef(null);

    // Shared AudioContext — created lazily, resumed once inside a user gesture.
    const ctxRef = useRef(null);

    // Playback chain: each sentence appends to this so they play in order.
    const playTailRef = useRef(Promise.resolve());

    // Currently playing source node — kept so stopAudio() can stop it instantly.
    const currentSourceRef = useRef(null);

    // Generation counter — bumped on stopAudio() to discard stale work.
    const generationRef = useRef(0);

    // Cancels unfinished sound requests on stopAudio(), so the server skips them too and the
    // next answer isn't kept waiting behind the old one.
    const fetchesRef = useRef(new AbortController());

    /** Return the shared AudioContext, creating + resuming it if needed. */
    const _getCtx = useCallback(() => {
        if (!ctxRef.current) {
            ctxRef.current = new (window.AudioContext || window.webkitAudioContext)();
            analyserRef.current = ctxRef.current.createAnalyser();
            analyserRef.current.fftSize = 512;
            analyserRef.current.connect(ctxRef.current.destination);
        }
        if (ctxRef.current.state === 'suspended') {
            ctxRef.current.resume().catch(() => { });
        }
        return ctxRef.current;
    }, []);

    /**
     * unlockAudio — call synchronously inside the first user gesture.
     * Resumes the AudioContext and plays one silent frame so that Safari
     * permits all future async audio output.
     */
    const unlockAudio = useCallback(() => {
        const ctx = _getCtx();
        try {
            const buf = ctx.createBuffer(1, 1, 22050);
            const src = ctx.createBufferSource();
            src.buffer = buf;
            src.connect(ctx.destination);
            src.start(0);
        } catch {
            // Best effort: a browser that refuses the silent frame still plays later audio.
        }
    }, [_getCtx]);

    /**
     * speakText — enqueue a sentence for TTS playback.
     *
     * The fetch + decode starts IMMEDIATELY (parallel with previous playback).
     * The playback waits in the chain for its turn, but by then the buffer is
     * usually already ready — so sentences flow without gaps.
     *
     * onStart is called when the sentence starts to be heard.
     */
    const speakText = useCallback((text, onStart) => {
        if (!text?.trim() || mutedRef.current) return;
        // The server refuses text over MAX_SPEAK_CHARS with 422, which would leave a long
        // unpunctuated stretch silent: queue it in pieces instead, in order.
        if (text.length > MAX_SPEAK_CHARS) {
            splitForSpeech(text).forEach((piece, i) => speakText(piece, i === 0 ? onStart : undefined));
            return;
        }

        const myGeneration = generationRef.current;
        pendingRef.current += 1;
        setPlayback((was) => (was === 'off' ? 'waiting' : was));

        // ── Step 1: Start fetching NOW, in parallel with whatever is playing ──
        const bufferPromise = (async () => {
            try {
                const ctx = _getCtx();
                const res = await apiFetch(
                    `/api/speak?text=${encodeURIComponent(text)}&voice=${selectedVoice}`,
                    { signal: fetchesRef.current.signal }
                );
                // 204: nothing to say out loud
                if (!res.ok || res.status === 204 || generationRef.current !== myGeneration) return null;

                const arrayBuffer = await res.arrayBuffer();
                if (generationRef.current !== myGeneration) return null;

                const audioBuffer = await ctx.decodeAudioData(arrayBuffer);
                if (generationRef.current !== myGeneration) return null;

                return audioBuffer;
            } catch {
                return null;
            }
        })();

        // ── Step 2: Chain the PLAYBACK — wait for previous to finish, then play ──
        playTailRef.current = playTailRef.current.then(async () => {
            if (generationRef.current !== myGeneration) return;

            const audioBuffer = await bufferPromise;
            if (!audioBuffer || generationRef.current !== myGeneration) return;

            await new Promise((resolve) => {
                if (generationRef.current !== myGeneration) { resolve(); return; }

                const ctx = _getCtx();
                const source = ctx.createBufferSource();
                source.buffer = audioBuffer;
                source.connect(analyserRef.current);
                currentSourceRef.current = source;

                source.onended = () => {
                    currentSourceRef.current = null;
                    resolve();
                };

                source.start(0);
                setPlayback('speaking');
                onStart?.();
            });
        }).catch(() => { }).then(() => {
            if (generationRef.current !== myGeneration) return;
            pendingRef.current -= 1;
            if (pendingRef.current === 0) setPlayback('off');
        });
    }, [selectedVoice, _getCtx]);

    /** Stop playback immediately and discard all queued sentences. */
    const stopAudio = useCallback(() => {
        generationRef.current += 1;
        fetchesRef.current.abort();
        fetchesRef.current = new AbortController();

        if (currentSourceRef.current) {
            try {
                currentSourceRef.current.stop();
            } catch {
                // Already ended on its own: nothing left to stop.
            }
            currentSourceRef.current = null;
        }

        // Reset the playback chain — future sentences start fresh.
        playTailRef.current = Promise.resolve();
        pendingRef.current = 0;
        setPlayback('off');
    }, []);

    const setMuted = useCallback((muted) => {
        mutedRef.current = muted;
        setIsMuted(muted);
        if (muted) stopAudio();
    }, [stopAudio]);

    const getVoiceLevel = useCallback(() => loudness(analyserRef.current), []);

    const changeVoice = useCallback((voice) => {
        setSelectedVoice(voice);
        localStorage.setItem('lumira_voice', voice);
    }, []);

    return {
        speakText, changeVoice, stopAudio, selectedVoice, unlockAudio,
        playback, isMuted, setMuted, getVoiceLevel,
    };
}
