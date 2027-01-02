// Small decisions shared by the Placard screens: how a project is named, what its QR state is
// called, and how visit figures read. Kept pure so they can be tested without a browser.

export function projectTitle(filename) {
  const name = (filename || '')
    .replace(/\.pdf$/i, '')
    .replace(/[_-]+/g, ' ')
    .replace(/\s*data\s?set$/i, '')
    .trim();
  return name || 'this project';
}

const QR_STATUS = {
  active: { word: 'QR on', tone: 'on' },
  inactive: { word: 'QR paused', tone: 'paused' },
  destroyed: { word: 'QR retired', tone: 'retired' },
};

export function qrStatus(qrState) {
  return QR_STATUS[qrState] ?? QR_STATUS.inactive;
}

export function formatVisit(seconds) {
  if (!seconds || seconds <= 0) return '—';
  const total = Math.round(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const rest = total % 60;
  if (hours > 0) return `${hours}h ${minutes}m`;
  if (minutes > 0) return `${minutes}m ${rest}s`;
  return `${rest}s`;
}

const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;

export function visitsLine(stats) {
  const visitors = stats?.visitors ?? 0;
  const questions = stats?.questions ?? 0;
  return `${count(visitors, 'visit', 'visits')} · ${count(questions, 'question', 'questions')}`;
}

/** A sign-in code as typed, pasted or autofilled ("123 456", "123-456") becomes six digits. */
export function cleanCode(value) {
  return (value || '').replace(/\D/g, '').slice(0, 6);
}

/** The project shown beside the list: the one chosen if it still exists, else the first, else none. */
export function pickSelected(files, selected) {
  if (files.some((file) => file.name === selected)) return selected;
  return files[0]?.name ?? null;
}

/** Whether the busiest-hours chart has anything to show. */
export function hasPeak(peakHours) {
  return Array.isArray(peakHours) && peakHours.some((count) => count > 0);
}
