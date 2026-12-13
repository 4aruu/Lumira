// A checked answer ends with one line the visitor never hears:
// SOURCES_METADATA:{"project":"GUARDdataset.pdf","pages":[4,5]}  (specs/004-rag-agent contracts/http.md)
const MARKER = 'SOURCES_METADATA:';

/**
 * The reply so far as it may be shown and spoken, and the pages once they have arrived.
 * Until the stream is done, a tail that could be the start of the marker is held back,
 * so no piece of it is ever spoken.
 */
export function splitReply(text, done = false) {
  const at = text.indexOf(MARKER);
  if (at !== -1) {
    // Until the line is whole, its JSON doesn't parse and there are no pages yet.
    return { shown: text.slice(0, at).trimEnd(), source: readSource(text.slice(at + MARKER.length)) };
  }
  if (!done) {
    for (let n = Math.min(MARKER.length - 1, text.length); n > 0; n--) {
      if (MARKER.startsWith(text.slice(-n))) return { shown: text.slice(0, -n), source: null };
    }
  }
  return { shown: text, source: null };
}

function readSource(json) {
  try {
    const { project, pages } = JSON.parse(json);
    const valid = Array.isArray(pages) && pages.every(Number.isInteger);
    return valid && pages.length ? { project, pages } : null;
  } catch {
    return null; // a cut-off stream: the answer still shows, without pages
  }
}

/** [4, 5] → "p. 4–5"; [3, 4, 5, 8] → "p. 3–5, 8". */
export function pagesLabel(pages) {
  const runs = [];
  for (const page of pages) {
    const last = runs[runs.length - 1];
    if (last && page === last[1] + 1) last[1] = page;
    else runs.push([page, page]);
  }
  return `p. ${runs.map(([a, b]) => (a === b ? `${a}` : `${a}–${b}`)).join(', ')}`;
}
