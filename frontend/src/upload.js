// The checks and list changes around an exhibitor's PDF upload, kept pure so they can be tested.
import * as msg from './messages';

const LIMIT_MB = 50;

/** Why this file cannot be uploaded, as the message to show, or null when it can. */
export function uploadProblem(file) {
    if (file.type !== 'application/pdf') return msg.onlyPdf();
    const mb = file.size / (1024 * 1024);
    if (mb > LIMIT_MB) return msg.tooLarge(file.name, mb.toFixed(1));
    return null;
}

/** The project list with an "Uploading…" row for `name`, replacing any row of that name. */
export function withPlaceholder(files, name) {
    const placeholder = { name, size: 'Uploading…', status: 'Uploading…' };
    return [placeholder, ...files.filter((f) => f.name !== name)];
}

/** The file a picker or drop chose; clears the picker so the same file can be chosen again. */
export function takeFile(event) {
    const file = event.target.files?.[0] ?? null;
    if ('value' in event.target) event.target.value = '';
    return file;
}
