import React, { useEffect, useMemo, useState } from 'react';
import ChatView from './ChatView';
import { takeSentences } from '../hooks/useAudio';

// A scripted visit on the real visitor screen, played inside the landing page's phone (/?demo).
// The replies are word for word what Lumira said about the GUARD sample: one answered from the
// PDF with its page, and one it won't guess at.
const PROJECT = 'GUARD';
const SUGGESTED = ['What problem does it solve?', 'How does it work?', 'What is it made with?'];
const VISIT = [
    {
        asked: 'How does it tell a gunshot from other sounds?',
        answer: 'Happy to explain! It uses TinyML on the ESP32 to listen for specific acoustic signatures of gunshots. The system filters out wind and wildlife noise by only running its brain when it detects a sudden burst of energy.',
        pages: [1],
    },
    {
        asked: 'What is the battery life?',
        answer: "Ooh, that one isn't in my data set! I'd love to tell you what's next, though. Shall I?",
        pages: [],
    },
];

/** Every moment of the visit: what the screen shows, and for how long. */
function frames() {
    const shown = [];
    let messages = [];
    shown.push({ ms: 2600, status: 'idle', messages });
    VISIT.forEach((turn, n) => {
        const answer = { id: `a${n}`, type: 'ai', text: turn.answer, pages: turn.pages };
        shown.push({ ms: 2200, status: 'listening', messages });
        messages = [...messages, { id: `q${n}`, type: 'user', text: turn.asked }];
        shown.push({ ms: 1000, status: 'hearing', messages });
        shown.push({ ms: 1300, status: 'thinking', messages });
        messages = [...messages, answer];
        takeSentences(answer.text).sentences.forEach((sentence, index) => {
            shown.push({ ms: 700 + sentence.length * 45, status: 'speaking', messages, spoken: { id: answer.id, index } });
        });
        shown.push({ ms: 3000, status: 'idle', messages });
    });
    return shown;
}

// The orb breathes as if someone were talking.
const level = () => 0.35 + 0.25 * Math.sin(Date.now() / 140) * Math.sin(Date.now() / 410);
const nothing = () => {};

export default function DemoScreen() {
    const visit = useMemo(frames, []);
    const [at, setAt] = useState(0);

    useEffect(() => {
        const next = setTimeout(() => setAt((at + 1) % visit.length), visit[at].ms);
        return () => clearTimeout(next);
    }, [at, visit]);

    const { status, messages, spoken = null } = visit[at];
    return (
        // inert: it's a picture of Lumira, not something to press
        <div inert>
            <ChatView
                messages={messages} status={status} spoken={spoken} notice=""
                projectName={PROJECT} activeFile={null} suggested={SUGGESTED}
                isAdmin={false} isMuted={false} getLevel={level}
                onAsk={nothing} onStartTalking={nothing} onSendTalking={nothing}
                onCancelTalking={nothing} onStop={nothing} onHearAgain={nothing}
                onMute={nothing} onUnlockAudio={nothing} onBack={nothing} onLeave={nothing}
            />
        </div>
    );
}
