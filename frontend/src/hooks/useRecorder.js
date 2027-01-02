import { useRef, useState, useCallback } from 'react';
import { loudness } from './loudness';

/**
 * Detect the best supported audio MIME type for MediaRecorder.
 * iOS Safari: only supports audio/mp4
 * Chrome/Firefox: supports audio/webm;codecs=opus
 * Fallback: let the browser choose its default
 */
function getSupportedMimeType() {
    const types = [
        'audio/webm;codecs=opus',
        'audio/webm',
        'audio/mp4',
        'audio/ogg;codecs=opus',
    ];
    for (const type of types) {
        if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(type)) {
            return type;
        }
    }
    return ''; // empty string = let browser choose default
}

/**
 * Get file extension from MIME type for correct backend handling.
 */
function getExtensionForMime(mimeType) {
    if (mimeType.includes('webm')) return 'webm';
    if (mimeType.includes('mp4')) return 'mp4';
    if (mimeType.includes('ogg')) return 'ogg';
    return 'wav'; // safe fallback
}

export default function useRecorder() {
    const [isListening, setIsListening] = useState(false);
    const mediaRecorderRef = useRef(null);
    const audioChunksRef = useRef([]);
    const isHoldRef = useRef(false);
    const streamRef = useRef(null);
    const onRecordCompleteRef = useRef(null);
    const onRecordErrorRef = useRef(null);
    // The microphone also feeds this, so the orb can move with the visitor's voice.
    const analyserRef = useRef(null);
    const micContextRef = useRef(null);
    const mimeTypeRef = useRef('');
    const recordStartTimeRef = useRef(null);
    // When true, the onstop handler will silently discard the recorded data.
    const cancelledRef = useRef(false);

    // Minimum recording duration (ms) to avoid accidental taps
    const MIN_RECORD_MS = 500;

    // No eager mic warmup — iOS blocks getUserMedia before user gesture.
    // Mic is acquired lazily on first startRecording call.

    /** Only for show: recording works without it. */
    const listenForLoudness = (stream) => {
        try {
            micContextRef.current ??= new (window.AudioContext || window.webkitAudioContext)();
            micContextRef.current.resume().catch(() => { });
            const analyser = micContextRef.current.createAnalyser();
            analyser.fftSize = 512;
            micContextRef.current.createMediaStreamSource(stream).connect(analyser);
            analyserRef.current = analyser;
        } catch (err) {
            console.warn("No microphone level", err);
        }
    };

    const startRecording = useCallback(async (e) => {
        if (e?.cancelable) e.preventDefault();
        if (isListening || isHoldRef.current) return;
        isHoldRef.current = true;
        cancelledRef.current = false;
        try {
            let stream = streamRef.current;
            if (!stream?.active) {
                stream = await navigator.mediaDevices.getUserMedia({ audio: true });
                streamRef.current = stream;
                listenForLoudness(stream);
            }
            if (!isHoldRef.current) return;

            // Detect best MIME type for THIS device
            const mimeType = getSupportedMimeType();
            mimeTypeRef.current = mimeType;

            const recorderOptions = mimeType ? { mimeType } : undefined;
            mediaRecorderRef.current = new MediaRecorder(stream, recorderOptions);
            audioChunksRef.current = [];

            mediaRecorderRef.current.ondataavailable = (event) => {
                if (event.data.size > 0) audioChunksRef.current.push(event.data);
            };

            mediaRecorderRef.current.onstop = async () => {
                // If recording was cancelled via slide-to-cancel, discard everything.
                if (cancelledRef.current) {
                    cancelledRef.current = false;
                    return;
                }

                // Check if recording was too short (accidental tap)
                const elapsed = Date.now() - (recordStartTimeRef.current || 0);
                if (elapsed < MIN_RECORD_MS) {
                    // Signal accidental tap — pass null so caller can show hint
                    if (onRecordCompleteRef.current) {
                        onRecordCompleteRef.current(null, null);
                    }
                    return;
                }

                // Use the actual MIME type that was recorded, not a hardcoded one
                const actualMime = mimeTypeRef.current || 'audio/webm';
                const ext = getExtensionForMime(actualMime);
                const audioBlob = new Blob(audioChunksRef.current, { type: actualMime });

                if (onRecordCompleteRef.current) {
                    // Pass both blob and extension so the caller can set the correct filename
                    onRecordCompleteRef.current(audioBlob, ext);
                }
            };

            mediaRecorderRef.current.start(100);
            recordStartTimeRef.current = Date.now();
            setIsListening(true);
        } catch (err) {
            console.error("Mic Error", err);
            isHoldRef.current = false;
            onRecordErrorRef.current?.(err);
        }
    }, [isListening]);

    const stopRecording = useCallback((e) => {
        if (e?.cancelable) e.preventDefault();
        isHoldRef.current = false;
        if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
            mediaRecorderRef.current.stop();
            setIsListening(false);
        }
    }, []);

    /**
     * Cancel the current recording — stops the MediaRecorder but discards the
     * audio data instead of sending it to the onstop handler.
     * Used by the slide-to-cancel gesture.
     */
    const cancelRecording = useCallback((e) => {
        if (e?.cancelable) e.preventDefault();
        cancelledRef.current = true;
        isHoldRef.current = false;
        if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
            mediaRecorderRef.current.stop();
            setIsListening(false);
        }
    }, []);

    const setOnRecordComplete = useCallback((callback) => {
        onRecordCompleteRef.current = callback;
    }, []);

    const setOnRecordError = useCallback((callback) => {
        onRecordErrorRef.current = callback;
    }, []);

    const getMicLevel = useCallback(() => loudness(analyserRef.current), []);

    return {
        isListening, startRecording, stopRecording, cancelRecording,
        setOnRecordComplete, setOnRecordError, getMicLevel,
    };
}
