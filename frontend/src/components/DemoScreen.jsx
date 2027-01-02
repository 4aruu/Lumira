import React, { useEffect, useMemo, useState } from 'react';
import ChatView from './ChatView';
import { PROJECT, SUGGESTED, frames, stillFrame } from '../demoScript';

// The orb breathes as if someone were talking.
const level = () => 0.35 + 0.25 * Math.sin(Date.now() / 140) * Math.sin(Date.now() / 410);
const still = () => 0.35;
const nothing = () => {};
// Read once: people who turn motion off see one still moment of the visit instead of the loop.
const motionOff = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;

export default function DemoScreen() {
    const [calm] = useState(motionOff);
    const visit = useMemo(() => (calm ? [stillFrame()] : frames()), [calm]);
    const [at, setAt] = useState(0);

    useEffect(() => {
        if (calm) return undefined;
        const next = setTimeout(() => setAt((at + 1) % visit.length), visit[at].ms);
        return () => clearTimeout(next);
    }, [at, visit, calm]);

    const { status, messages, spoken = null } = visit[at];
    return (
        // inert: it's a picture of Lumira, not something to press
        <div inert>
            <ChatView
                messages={messages} status={status} spoken={spoken} notice=""
                projectName={PROJECT} activeFile={null} suggested={SUGGESTED}
                isAdmin={false} isMuted={false} getLevel={calm ? still : level}
                onAsk={nothing} onStartTalking={nothing} onSendTalking={nothing}
                onCancelTalking={nothing} onStop={nothing} onHearAgain={nothing}
                onMute={nothing} onUnlockAudio={nothing} onBack={nothing} onLeave={nothing}
            />
        </div>
    );
}
