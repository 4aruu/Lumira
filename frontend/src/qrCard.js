// The printed QR card exhibitors put on their stand: a light card with a solid dark QR, the
// project name in the bundled serif, one call to action and the address the code opens.
// Built for paper and for reliable scanning, not for the dark screen.
import QRCode from 'qrcode';
import { projectTitle } from './placard';

const CARD = { width: 1080, height: 1440, margin: 96 };
const TITLE = { maxWidth: 920, start: 96, floor: 56, step: 8 };
const INK = '#120c2b';
const PAPER = '#faf8ff';
const ACCENT = '#5b3fd6';
const MUTED = '#5d5675';
const SERIF = '"Source Serif 4 Variable", Georgia, serif';
const SANS = '"Avenir Next", "Segoe UI", system-ui, sans-serif';

/** The address printed under the QR: the host the code really opens. */
export function cardHost(link) {
  return new URL(link).host;
}

export function cardFileName(filename) {
  return `Lumira-QR-${projectTitle(filename).replace(/\s+/g, '-')}.png`;
}

function fitWords(words, fits) {
  let line = '';
  let used = 0;
  for (const word of words) {
    const next = line ? `${line} ${word}` : word;
    if (!fits(next)) break;
    line = next;
    used += 1;
  }
  return { line, used };
}

function fitChars(text, fits) {
  let n = text.length;
  while (n > 1 && !fits(text.slice(0, n))) n -= 1;
  return text.slice(0, n);
}

function ellipsize(text, fits) {
  if (fits(text)) return text;
  let cut = text;
  while (cut.length > 1 && !fits(`${cut}…`)) cut = cut.slice(0, -1).trimEnd();
  return `${cut}…`;
}

/**
 * Lines and size for the project name: one line at 96px if it fits, else two lines at 96px,
 * else the same at smaller sizes down to 56px. At 56px a name that still doesn't fit keeps
 * its first line and ends the second with "…". Nothing is ever wider than maxWidth.
 */
export function cardTitleLayout(title, measure, maxWidth = TITLE.maxWidth) {
  const words = title.split(/\s+/).filter(Boolean);
  for (let px = TITLE.start; px >= TITLE.floor; px -= TITLE.step) {
    const fits = (text) => measure(text, px) <= maxWidth;
    if (fits(title)) return { lines: [title], px };
    const first = fitWords(words, fits);
    const rest = words.slice(first.used).join(' ');
    if (first.used > 0 && fits(rest)) return { lines: [first.line, rest], px };
  }
  const px = TITLE.floor;
  const fits = (text) => measure(text, px) <= maxWidth;
  const first = fitWords(words, fits);
  if (first.used > 0) {
    return { lines: [first.line, ellipsize(words.slice(first.used).join(' '), fits)], px };
  }
  const head = fitChars(title, fits);
  return { lines: [head, ellipsize(title.slice(head.length), fits)], px };
}

function drawQr(ctx, link, x, y, size) {
  const qr = QRCode.create(link, { errorCorrectionLevel: 'M' });
  const count = qr.modules.size;
  const quiet = 4;
  const cell = size / (count + quiet * 2);
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(x, y, size, size);
  ctx.fillStyle = INK;
  for (let row = 0; row < count; row += 1) {
    for (let col = 0; col < count; col += 1) {
      if (qr.modules.get(row, col)) {
        ctx.fillRect(x + (col + quiet) * cell, y + (row + quiet) * cell, Math.ceil(cell), Math.ceil(cell));
      }
    }
  }
}

function spaced(ctx, spacing) {
  if ('letterSpacing' in ctx) ctx.letterSpacing = spacing;
}

/** Draws the card for `link` onto `canvas` (resized to 1080×1440). */
export async function drawQrCard(canvas, { link, title }) {
  await document.fonts.load(`600 ${TITLE.start}px "Source Serif 4 Variable"`);
  canvas.width = CARD.width;
  canvas.height = CARD.height;
  const ctx = canvas.getContext('2d');
  const { width, margin } = CARD;

  ctx.fillStyle = PAPER;
  ctx.fillRect(0, 0, width, CARD.height);

  // Mark and label.
  ctx.fillStyle = ACCENT;
  ctx.beginPath();
  ctx.arc(margin + 14, 124, 14, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = INK;
  ctx.textBaseline = 'middle';
  ctx.textAlign = 'left';
  ctx.font = `700 34px ${SANS}`;
  ctx.fillText('Lumira', margin + 44, 126);
  ctx.textAlign = 'right';
  ctx.fillStyle = ACCENT;
  ctx.font = `600 24px ${SANS}`;
  spaced(ctx, '4px');
  ctx.fillText('EXHIBIT COMPANION', width - margin, 126);
  spaced(ctx, '0px');
  ctx.fillStyle = INK;
  ctx.fillRect(margin, 182, width - margin * 2, 2);

  // Project name.
  ctx.textAlign = 'center';
  ctx.textBaseline = 'alphabetic';
  const measure = (text, px) => {
    ctx.font = `600 ${px}px ${SERIF}`;
    return ctx.measureText(text).width;
  };
  const { lines, px } = cardTitleLayout(title, measure);
  ctx.font = `600 ${px}px ${SERIF}`;
  ctx.fillStyle = INK;
  const lineHeight = px * 1.12;
  lines.forEach((line, n) => ctx.fillText(line, width / 2, 300 + px * 0.4 + n * lineHeight));

  // The code itself, large, with a full quiet zone.
  const qrSize = 600;
  drawQr(ctx, link, (width - qrSize) / 2, 520, qrSize);

  // What to do, and what Lumira is.
  ctx.fillStyle = INK;
  ctx.font = `700 46px ${SANS}`;
  ctx.fillText('Scan, then ask out loud', width / 2, 1206);
  ctx.fillStyle = MUTED;
  ctx.font = `500 30px ${SANS}`;
  ctx.fillText("Lumira answers from this project's own document.", width / 2, 1258);

  // Where it goes.
  ctx.fillStyle = INK;
  ctx.globalAlpha = 0.2;
  ctx.fillRect(margin, 1310, width - margin * 2, 2);
  ctx.globalAlpha = 1;
  ctx.fillStyle = MUTED;
  ctx.font = `600 30px ${SANS}`;
  ctx.fillText(cardHost(link), width / 2, 1372);
}

/** Saves the card as Lumira-QR-<project>.png. */
export async function downloadQrCard({ link, filename, title = projectTitle(filename) }) {
  const canvas = document.createElement('canvas');
  await drawQrCard(canvas, { link, title });
  const a = document.createElement('a');
  a.download = cardFileName(filename);
  a.href = canvas.toDataURL('image/png');
  a.click();
}
