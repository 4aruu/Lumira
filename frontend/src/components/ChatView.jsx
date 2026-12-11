import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Orb from './Orb';
import { apiFetch } from '../api';
import { takeSentences } from '../hooks/useAudio';
import './ChatView.css';

const STEPS = [
    ['listening', 'Listening'],
    ['hearing', 'Understanding'],
    ['thinking', 'Thinking'],
    ['speaking', 'Speaking'],
];
const HOLD_MS = 450; // a shorter press is a tap, which keeps listening until the next one

const isTyping = (target) => target.closest?.('button, input, textarea, select, a');

/** The messages as exchanges: a question, and the answer to it once there is one. */
function exchanges(messages) {
    const turns = [];
    for (const message of messages) {
        if (message.type === 'user') turns.push({ id: message.id, asked: message.text });
        else if (message.text) {
            const last = turns[turns.length - 1];
            if (last && !last.answer) last.answer = message;
            else turns.push({ id: message.id, answer: message });
        }
    }
    return turns;
}

export default function ChatView({
    messages, status, notice, spoken, projectName, activeFile, isAdmin, isMuted,
    onAsk, onStartTalking, onSendTalking, onCancelTalking, onStop, onHearAgain,
    onMute, onUnlockAudio, onBack, onLeave, getLevel,
}) {
    const [isWriting, setIsWriting] = useState(false);
    const [text, setText] = useState('');
    const [questions, setQuestions] = useState([]);
    const [tapped, setTapped] = useState(false); // listening was started by a tap, not a hold
    const press = useRef({ at: 0, from: 'idle', endedAt: 0 });
    const wordsRef = useRef(null);

    const turns = useMemo(() => exchanges(messages), [messages]);
    const lastTurn = turns[turns.length - 1];

    // --- Questions to tap ---
    useEffect(() => {
        if (!activeFile) return undefined;
        const controller = new AbortController();
        apiFetch(`/api/suggestions?project=${encodeURIComponent(activeFile)}`, { auth: isAdmin, signal: controller.signal })
            .then((res) => (res.ok ? res.json() : { questions: [] }))
            .then((data) => setQuestions(data.questions))
            .catch(() => { }); // talking works without them
        return () => controller.abort();
    }, [activeFile, isAdmin]);

    const asked = useMemo(() => new Set(turns.map((turn) => turn.asked)), [turns]);
    const toTap = questions.filter((question) => !asked.has(question)).slice(0, 3);

    const ask = (question) => {
        if (!question.trim()) return;
        onUnlockAudio();
        setIsWriting(false);
        setText('');
        onAsk(question);
    };

    // --- Pressing the orb: hold and let go, or tap to start and tap again to send ---
    const pressDown = useCallback(() => {
        press.current = { at: Date.now(), from: status, endedAt: Infinity };
        onUnlockAudio();
        if (status === 'idle') {
            setTapped(false);
            onStartTalking();
        } else if (status !== 'listening') {
            onStop();
        }
    }, [status, onStartTalking, onStop, onUnlockAudio]);

    const pressUp = useCallback((stillOnIt = true) => {
        const { at, from } = press.current;
        press.current.endedAt = Date.now();
        onUnlockAudio(); // iPhones only count the end of a touch as permission to play sound
        if (from === 'listening') stillOnIt ? onSendTalking() : onCancelTalking();
        else if (from === 'idle' && Date.now() - at >= HOLD_MS) stillOnIt ? onSendTalking() : onCancelTalking();
        else if (from === 'idle') setTapped(true);
    }, [onSendTalking, onCancelTalking, onUnlockAudio]);

    const orbEvents = {
        onPointerDown: (e) => {
            if (e.button > 0) return;
            e.currentTarget.setPointerCapture(e.pointerId);
            pressDown();
        },
        onPointerUp: (e) => {
            if (e.button > 0) return;
            const box = e.currentTarget.getBoundingClientRect();
            pressUp(e.clientX >= box.left && e.clientX <= box.right && e.clientY >= box.top && e.clientY <= box.bottom);
        },
        onPointerCancel: () => { if (Date.now() - press.current.at >= HOLD_MS) pressUp(false); },
        // Screen readers click without pressing. A real press has just been dealt with above.
        onClick: () => {
            if (Date.now() - press.current.endedAt < 500) return;
            pressDown();
            pressUp();
        },
        onContextMenu: (e) => e.preventDefault(),
    };

    // --- Keyboard: hold or tap the space bar (Enter on the orb too), Escape to stop ---
    useEffect(() => {
        const isPress = (e) => (e.code === 'Space' && !isTyping(e.target)) || (['Space', 'Enter'].includes(e.code) && e.target.closest?.('.lum-press'));
        const down = (e) => {
            if (e.code === 'Escape') {
                if (status === 'listening') onCancelTalking();
                else if (status !== 'idle') onStop();
            } else if (isPress(e)) {
                e.preventDefault();
                if (!e.repeat) pressDown();
            }
        };
        const up = (e) => { if (isPress(e)) { e.preventDefault(); pressUp(); } };
        window.addEventListener('keydown', down);
        window.addEventListener('keyup', up);
        return () => {
            window.removeEventListener('keydown', down);
            window.removeEventListener('keyup', up);
        };
    }, [status, pressDown, pressUp, onCancelTalking, onStop]);

    // --- Keep what matters in view: the newest question, then the sentence being spoken ---
    useEffect(() => {
        wordsRef.current?.lastElementChild?.scrollIntoView({ block: 'start' });
    }, [lastTurn?.id]);
    useEffect(() => {
        wordsRef.current?.querySelector('.now')?.scrollIntoView({ block: 'nearest' });
    }, [spoken]);

    const label = {
        idle: <>Hold or tap<br />to talk</>,
        listening: tapped ? <>Tap<br />to send</> : <>Let go<br />to send</>,
        speaking: <>Tap<br />to stop</>,
    }[status];

    return (
        <main className="lum" data-status={status}>
            <header className="lum-top">
                <p className="lum-name">{projectName}</p>
                <button className="lum-link" onClick={() => onMute(!isMuted)}>{isMuted ? 'Sound is off' : 'Sound is on'}</button>
                <button className="lum-link" onClick={isAdmin ? onBack : onLeave}>{isAdmin ? 'Back' : 'Leave'}</button>
            </header>

            <section className="lum-orb">
                <button className="lum-press" aria-label={status === 'idle' ? 'Talk to Lumira' : status === 'listening' ? 'Send' : 'Stop'} {...orbEvents}>
                    <Orb status={status} getLevel={getLevel} />
                    <span>{label}</span>
                </button>
                {status === 'idle'
                    ? <p className="lum-notice" role="status">{notice}</p>
                    : (
                        <ol className="lum-steps">
                            {STEPS.map(([name, word]) => <li key={name} aria-current={name === status ? 'step' : undefined}>{word}</li>)}
                        </ol>
                    )}
            </section>

            <section className="lum-words" ref={wordsRef} aria-live="polite">
                {turns.length === 0 && <h1>Ask me about {projectName}</h1>}
                {turns.map((turn) => (
                    <div className="lum-turn" key={turn.id}>
                        {turn.asked && <p className="lum-asked">{turn.asked}</p>}
                        {turn.answer && <Answer message={turn.answer} spoken={status === 'speaking' ? spoken : null} />}
                    </div>
                ))}
            </section>

            {status === 'idle' && !isWriting && toTap.length > 0 && (
                <ul className="lum-next">
                    {toTap.map((question) => <li key={question}><button onClick={() => ask(question)}>{question}</button></li>)}
                </ul>
            )}

            <footer className="lum-foot">
                {isWriting ? (
                    <form onSubmit={(e) => { e.preventDefault(); ask(text); }}>
                        <label htmlFor="question">Your question</label>
                        <input id="question" value={text} maxLength={1000} autoComplete="off" autoFocus onChange={(e) => setText(e.target.value)} />
                        <button className="lum-send">Ask</button>
                        <button type="button" className="lum-link" onClick={() => setIsWriting(false)}>Talk instead</button>
                    </form>
                ) : status === 'listening' ? (
                    <button className="lum-link" onClick={onCancelTalking}>Cancel</button>
                ) : (
                    <>
                        <button className="lum-link" onClick={() => { onStop(); setIsWriting(true); }}>Type instead</button>
                        {status === 'idle' && lastTurn?.answer && !isMuted && <button className="lum-link" onClick={() => { onUnlockAudio(); onHearAgain(); }}>Hear it again</button>}
                    </>
                )}
            </footer>
        </main>
    );
}

/** While it's being read out, the sentences still to come are lighter. */
function Answer({ message, spoken }) {
    if (spoken?.id !== message.id) return <p className="lum-said">{message.text}</p>;
    const { sentences, rest } = takeSentences(message.text);
    return (
        <p className="lum-said">
            {sentences.map((sentence, i) => (
                <React.Fragment key={i}>
                    {i > 0 && ' '}
                    <span className={i === spoken.index ? 'now' : i > spoken.index ? 'later' : undefined}>{sentence}</span>
                </React.Fragment>
            ))}
            {rest.trim() && <span className="later">{rest}</span>}
        </p>
    );
}
