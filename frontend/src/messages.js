// Every message the exhibitor sees in a toast or a confirm, in one place and one voice:
// plain words, the project named the way the dashboard names it, no emoji, and what to do next.
import { projectTitle } from './placard';

const t = projectTitle;

export const qrOn = (f) => `QR for ${t(f)} is on.`;
export const qrPaused = (f) => `QR for ${t(f)} is paused.`;
export const qrRetired = (f) => `QR for ${t(f)} retired. Printed copies no longer open Lumira.`;
export const qrRestored = (f) => `QR for ${t(f)} is back, paused. Printed copies work again once you turn it on.`;
export const statsCleared = () => 'Stats cleared.';
export const uploaded = (f) => `Uploaded ${t(f)}. Getting ready to answer.`;
export const converted = (f) => `Made ${t(f)} from your file. Getting ready to answer.`;
export const onlyPdf = () => 'Only PDF files can be uploaded.';
export const tooLarge = (f, mb) => `${t(f)} is ${mb} MB. The limit is 50 MB.`;

export const confirmDelete = (f) => `Delete ${t(f)}? Its QR codes stop working. This cannot be undone.`;
export const confirmReplace = (f) => `${t(f)} is already uploaded. Replace it with this file?`;
export const confirmRetire = (f) =>
    `Retire the QR for ${t(f)}? Printed copies stop opening Lumira until you bring the QR back. The project and its stats stay.`;
export const confirmClearStats = () => 'Clear the visitor stats for every project? This cannot be undone.';

export const failed = (action, detail) => `Could not ${action}.${detail ? ` ${detail}` : ' Try again.'}`;

/** A server's error detail as a sentence to show, or undefined when it is not plain text. */
export function sentence(detail) {
    if (typeof detail !== 'string' || !detail.trim()) return undefined;
    const text = detail.trim();
    return /[.!?]$/.test(text) ? text : `${text}.`;
}
