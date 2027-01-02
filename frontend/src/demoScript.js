import { takeSentences } from './hooks/useAudio';

// A scripted visit on the real visitor screen, played inside the landing page's phone (/?demo).
// The replies are word for word what Lumira said about the GUARD sample: one answered from the
// PDF with its page, and one it won't guess at.
export const PROJECT = 'GUARD';
export const SUGGESTED = ['What problem does it solve?', 'How does it work?', 'What is it made with?'];
export const VISIT = [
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
export function frames() {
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

/** The one moment shown when motion is turned off: the first answer, fully spoken, with its page. */
export function stillFrame() {
    const firstAnswer = 'a0';
    const spoken = frames().filter((frame) => frame.status === 'speaking' && frame.spoken.id === firstAnswer);
    return spoken.at(-1);
}
