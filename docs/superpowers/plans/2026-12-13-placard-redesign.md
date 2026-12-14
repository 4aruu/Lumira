# Placard Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the glassmorphism home page, exhibitor login, dashboard, scan-error screens,
toasts and printed QR card with the approved Placard style on Night's colours.

**Architecture:** Shared tokens and classes in one plain CSS file, one CSS file per screen
(the `ChatView.css` way), and the decisions that can be tested (names, wording, layout maths)
in small pure modules with Vitest tests. Components keep their props and `App.jsx` keeps its
state and handlers; only markup, styles and message strings change.

**Tech Stack:** React 19, Vite 7, plain CSS, lucide-react, `qrcode` (already installed),
`@fontsource-variable/source-serif-4` (new, bundled font), Vitest (new, dev only).

**Spec:** `docs/superpowers/specs/2026-12-13-placard-redesign-design.md`

## Global Constraints

- Tokens: `--field #120c2b`, `--ink #ece6ff`, `--accent #a68bff`, `--muted` ink 62% on field,
  `--surface` ink 6–7% on field, `--line` ink 16% transparent; status on `#7ee0b0`, paused
  `#f2b36b`, retired `--muted`, danger text `#ffb3b3`. Status always has its word too.
- Headings: Source Serif 4 (bundled). Everything else: `"Avenir Next", "Segoe UI Variable
  Display", "Segoe UI", system-ui, sans-serif`.
- Small-caps labels: 10.5–11 px, letter-spacing 0.14–0.18 em, uppercase.
- No `backdrop-filter`, no blur, no drifting or animated backgrounds, no emoji anywhere in UI
  text, no CDN assets.
- Only the demo phone's orb animates; hover/focus transitions 150–250 ms; under
  `prefers-reduced-motion: reduce` nothing animates.
- Touch targets ≥ 44 px on `(pointer: coarse)`; visible `:focus-visible` outline in accent;
  text contrast ≥ 4.5:1.
- No sideways scroll at 320, 375, 768, 1024, 1280 px.
- No backend change. Components keep their props, except `Dashboard` gains `onToast`.
- Commits: no attribution lines (owner's rule). Stage by explicit path. Never stage
  `.claude/launch.json`, `CLAUDE.md`, `specs/003-spoken-summary/`, `tasks/*.html`,
  `tasks/prd-facts-only-lively-answers.md`, `tasks/prd-spoken-summary.md`, `.superpowers/`.

## Review Focus

1. A long project name (e.g. `Smart_Irrigation_System_for_Semi_Arid_Farms_dataset.pdf`) must
   wrap in the list, the detail and the printed card, never overflow. Tests: Task 1
   `projectTitle`, Task 5 `cardTitleLayout`.
2. The dashboard before analytics load (`analyticsData` null) and a file with no entry in
   `analyticsData.projects` must show "—" totals and "0 visits · 0 questions". Test: Task 1
   `visitsLine`, `formatVisit`.
3. `PUBLIC_URL` unset: the card's bottom line shows the host the QR really points to
   (`localhost:8000`) and the "Phones can't open this code" warning stays. Test: Task 5
   `cardHost`.
4. A pasted code with spaces or dashes (`"123 456"`, `"123-456"`) or autofill must become six
   digits. Test: Task 3 `cleanCode`.
5. Deleting or retiring the selected project must move the selection to a project that still
   exists (or none). Test: Task 4 `pickSelected`.

---

### Task 1: Foundations: tokens, font, test runner, pure helpers, quiet app shell

**Files:**
- Modify: `frontend/package.json` (add `"test": "vitest run"`; dev dep `vitest`; dep
  `@fontsource-variable/source-serif-4`)
- Create: `frontend/src/styles/placard.css`
- Create: `frontend/src/placard.js`
- Test: `frontend/src/placard.test.js`
- Modify: `frontend/src/main.jsx` (import the font and `placard.css` once)
- Modify: `frontend/src/App.jsx` (use `projectTitle` instead of `cleanProductName`; root div
  becomes `className="pc-app"` on `--field`; remove the two blob divs and `<MouseGlow />`)
- Delete: `frontend/src/components/MouseGlow.jsx`

**Interfaces:**
- Produces, from `frontend/src/placard.js`:
  - `projectTitle(filename: string): string`: today's `cleanProductName` rules (drop `.pdf`,
    `_`/`-` to spaces, trailing "dataset"), `'this project'` when empty.
  - `qrStatus(qrState: 'active'|'inactive'|'destroyed'|undefined): { word: string, tone: 'on'|'paused'|'retired' }`
    → `active` `{word:'QR on',tone:'on'}`, `inactive` `{word:'QR paused',tone:'paused'}`,
    `destroyed` `{word:'QR retired',tone:'retired'}`, anything else treated as `inactive`.
  - `formatVisit(seconds: number|null|undefined): string` → `'—'` for missing or ≤ 0,
    `'45s'`, `'2m 40s'`, `'1h 3m'`.
  - `visitsLine(stats: {visitors?: number, messages?: number}|undefined): string` →
    `'0 visits · 0 questions'`, `'1 visit · 1 question'`, `'3 visits · 7 questions'`.
- Produces, from `placard.css`: classes `pc-app`, `pc-serif`, `pc-cap`, `pc-cap--accent`,
  `pc-btn`, `pc-btn--primary`, `pc-btn--quiet`, `pc-btn--danger`, `pc-btn--small`, `pc-mark`,
  `pc-rule`, `pc-status` with `data-tone="on|paused|retired"`, `pc-vh` (visually hidden).

- [ ] **Step 1: Install** `npm i @fontsource-variable/source-serif-4` and `npm i -D vitest`
  in `frontend/`; add the `test` script.
- [ ] **Step 2: Write the failing tests** in `placard.test.js`:

```js
import { describe, it, expect } from 'vitest'
import { projectTitle, qrStatus, formatVisit, visitsLine } from './placard'

describe('projectTitle', () => {
  it('cleans a file name', () => expect(projectTitle('Smart_Irrigation-dataset.pdf')).toBe('Smart Irrigation'))
  it('keeps GUARD', () => expect(projectTitle('GUARD.pdf')).toBe('GUARD'))
  it('falls back', () => expect(projectTitle('')).toBe('this project'))
})
describe('qrStatus', () => {
  it('on', () => expect(qrStatus('active')).toEqual({ word: 'QR on', tone: 'on' }))
  it('paused', () => expect(qrStatus('inactive')).toEqual({ word: 'QR paused', tone: 'paused' }))
  it('retired', () => expect(qrStatus('destroyed')).toEqual({ word: 'QR retired', tone: 'retired' }))
  it('unknown is paused', () => expect(qrStatus(undefined).tone).toBe('paused'))
})
describe('formatVisit', () => {
  it.each([[null, '—'], [0, '—'], [45, '45s'], [160, '2m 40s'], [3780, '1h 3m']])('%s', (s, out) => expect(formatVisit(s)).toBe(out))
})
describe('visitsLine', () => {
  it('missing', () => expect(visitsLine(undefined)).toBe('0 visits · 0 questions'))
  it('singular', () => expect(visitsLine({ visitors: 1, messages: 1 })).toBe('1 visit · 1 question'))
  it('plural', () => expect(visitsLine({ visitors: 3, messages: 7 })).toBe('3 visits · 7 questions'))
})
```

- [ ] **Step 3: Run** `npm test` → FAIL (module not found).
- [ ] **Step 4: Implement** `placard.js`, `placard.css` (tokens on `:root`, the classes above,
  `:focus-visible` outline, `@media (pointer: coarse)` 44 px buttons, a global
  `@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } }`),
  the `main.jsx` imports and the `App.jsx` shell changes.
- [ ] **Step 5: Run** `npm test` → PASS; `npm run lint` → only the pre-existing problems
  (6 in `App.jsx`, 2 in `Dashboard.jsx`, 1 `Icon` in `PhoneDemo.jsx`) or fewer;
  `npm run build` → succeeds.
- [ ] **Step 6: Commit** `feat(ui): Placard tokens, bundled serif and a quiet app shell`.

### Task 2: Home page

**Files:**
- Modify: `frontend/src/components/LandingPage.jsx` (whole render), `PhoneDemo.jsx` (becomes
  the phone only: frame + scaled `DemoScreen` iframe, no section, no cards, no float under
  reduced motion), `DemoScreen.jsx` (uses `demoScript.js`; under reduced motion renders
  `stillFrame()` and does not start the timer)
- Create: `frontend/src/components/LandingPage.css`, `frontend/src/demoScript.js`
- Test: `frontend/src/demoScript.test.js`
- Delete: `frontend/src/components/IntroSection.jsx`, `CornerLights.jsx`

**Interfaces:**
- Consumes: Task 1 classes.
- Produces, from `demoScript.js` (moved out of `DemoScreen.jsx` unchanged in content):
  `PROJECT`, `SUGGESTED`, `VISIT`, `frames(): Frame[]`, `stillFrame(): Frame` where
  `Frame = { status, messages, spoken, ms }` exactly as `DemoScreen` uses today.
  `stillFrame()` is the last speaking frame of the first answer (all its sentences spoken,
  pages `[1]`).

- [ ] **Step 1: Write the failing tests**: `stillFrame().status === 'speaking'`; its last
  message's text equals `VISIT[0].answer.text`; `frames().length > 0` and every frame has
  `ms > 0`.
- [ ] **Step 2: Run** `npm test` → FAIL.
- [ ] **Step 3: Implement** `demoScript.js` and the `DemoScreen` change (read
  `matchMedia('(prefers-reduced-motion: reduce)').matches` once on mount).
- [ ] **Step 4: Run** `npm test` → PASS.
- [ ] **Step 5: Build the page** per spec "Home page" sections 1–6, exact copy from the spec.
  Stage layout: grid `placard | phone | placard` from 960 px; below 960 phone then two
  placards side by side; below 640 stacked. "How it works" link scrolls to `#how`. Delete the
  two components.
- [ ] **Step 6: Check in the browser** (dev server from `frontend/`): 320/375/768/1024/1280,
  `document.documentElement.scrollWidth === clientWidth`, no console errors, demo plays;
  with reduced motion emulated the phone shows the still GUARD answer with "p. 1".
- [ ] **Step 7: Lint, build, commit** `feat(home): Placard home page`.

### Task 3: Exhibitor login

**Files:**
- Modify: `frontend/src/components/ExhibitorLogin.jsx` (same state, API calls and messages)
- Create: `frontend/src/components/ExhibitorLogin.css`, `frontend/src/components/CodeInput.jsx`
- Modify: `frontend/src/placard.js` (add `cleanCode`), `frontend/src/placard.test.js`
- Delete: `frontend/src/components/WaterFlow.jsx`; `Button.jsx` if nothing imports it

**Interfaces:**
- Produces: `cleanCode(value: string): string` (digits only, first 6).
  `<CodeInput value onChange id />`: one `<input inputmode="numeric" autocomplete="one-time-code" maxlength="6">`
  over six visual slots, `onChange(cleanCode(e.target.value))`.

- [ ] **Step 1: Failing tests**: `cleanCode('123 456') === '123456'`,
  `cleanCode('123-456') === '123456'`, `cleanCode('12345678') === '123456'`,
  `cleanCode('ab') === ''`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** `cleanCode`. **Step 4: Run** → PASS.
- [ ] **Step 5: Build the screen** per spec "Exhibitor login": left half / right form,
  "Send me a code", "Sign in", "Use a different email" (today's back-to-email), "Back to
  home"; messages above the form with `role="status"` (info) and `role="alert"` (error).
  Below 760 px the left half becomes a heading block.
- [ ] **Step 6: Browser check** both steps at the five widths; paste `123 456` fills six
  slots; Tab order email → button → back link.
- [ ] **Step 7: Lint, build, commit** `feat(login): Placard exhibitor login`.

### Task 4: Dashboard and dev preview

**Files:**
- Modify: `frontend/src/components/Dashboard.jsx` (whole render; add prop `onToast`)
- Create: `frontend/src/components/Dashboard.css`, `frontend/src/dev/DashboardPreview.jsx`
- Modify: `frontend/src/main.jsx` (`?preview=dashboard` renders `DashboardPreview` only when
  `import.meta.env.DEV`), `frontend/src/App.jsx` (pass `onToast={showToast}`),
  `frontend/src/placard.js`, `frontend/src/placard.test.js`

**Interfaces:**
- Consumes: `projectTitle`, `qrStatus`, `formatVisit`, `visitsLine` (Task 1);
  `visitorLink`, `phonesCannotOpen` (`visitorLink.js`).
- Produces: `pickSelected(files: {name}[], selected: string|null): string|null` (keeps
  `selected` if present, else first file's name, else `null`);
  `hasPeak(peakHours: number[]|undefined): boolean`. `Dashboard` props = today's props +
  `onToast(message: string, type?: 'success'|'error')`. The selected project opens the QR
  modal through today's `onShowQr(name)` (Task 5 restyles that modal).

- [ ] **Step 1: Failing tests**: `pickSelected([], null) === null`;
  `pickSelected([{name:'a'},{name:'b'}], null) === 'a'`;
  `pickSelected([{name:'a'},{name:'b'}], 'b') === 'b'`;
  `pickSelected([{name:'a'}], 'gone') === 'a'`; `hasPeak(undefined) === false`;
  `hasPeak(Array(24).fill(0)) === false`; `hasPeak([0, 2]) === true`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement**. **Step 4: Run** → PASS.
- [ ] **Step 5: Build the dashboard** per spec "Exhibitor dashboard": bar, head with upload
  button, totals strip, busiest hours (24 bars, `title` "{h}:00 — {n} questions", hidden when
  `!hasPeak`), Refresh / Clear stats, list rows (title, file name, `visitsLine`, processing
  notes from `f.index`/`f.index_error`, status), drop zone (drop calls
  `onFileSelect({ target: { files: e.dataTransfer.files } })`), convert link (today's
  `/api/convert` code; result via `onToast`), empty state copy from the spec, selected panel
  (static QR of `visitorLink(name, visitorUrl)` via `qrcode` `toDataURL`, status line,
  actions with spec labels, "Try it as a visitor" hidden when retired, `phonesCannotOpen`
  warning). Below 960 px stack; tapping a row scrolls the panel into view.
- [ ] **Step 6: Dev preview** with four sample files (one per QR state plus one with
  `index:'building'`, one long name), sample analytics including `projects`, and handlers
  that `console.info` their call. Check at the five widths, keyboard through every action.
- [ ] **Step 7: Lint, build, commit** `feat(dashboard): Placard exhibitor dashboard`.

### Task 5: QR modal and printed card

**Files:**
- Create: `frontend/src/components/QrModal.jsx`, `frontend/src/components/QrModal.css`,
  `frontend/src/qrCard.js`
- Test: `frontend/src/qrCard.test.js`
- Modify: `frontend/src/components/Dashboard.jsx` (use `QrModal` where `AnimatedQR` was)
- Delete: `frontend/src/components/AnimatedQR.jsx`

**Interfaces:**
- Produces, from `qrCard.js`:
  - `cardHost(link: string): string` → URL host, e.g. `'lumira.aaronjacobsunil.me'`,
    `'localhost:8000'`.
  - `cardTitleLayout(title: string, measure: (text: string, px: number) => number, maxWidth = 920): { lines: string[], px: number }`
    → one line at 96 px if it fits; else wrap into two lines at 96 px; else shrink in 8 px
    steps to a 56 px floor, two lines, the second ellipsised if still too long.
  - `drawQrCard(canvas: HTMLCanvasElement, { link: string, title: string }): Promise<void>`
    → 1080×1440, background `#faf8ff`, ink `#120c2b`, accent `#5b3fd6`, mark + small-caps
    "EXHIBIT COMPANION", title in Source Serif 4 (`await document.fonts.load('600 96px "Source Serif 4 Variable"')`),
    QR from `qrcode` with `errorCorrectionLevel: 'M'`, `margin: 4`, dark `#120c2b` on
    `#ffffff`, "Scan, then ask out loud", "Lumira answers from this project's own document.",
    rule, `cardHost(link)`.
  - `downloadQrCard({ link, title, filename }): Promise<void>` → saves
    `Lumira-QR-<safe filename>.png` as today.
- `<QrModal name link onClose />`: still QR, project title, host, "Download QR card",
  close button; `role="dialog"`, `aria-modal`, Escape closes, focus trapped and returned.

- [ ] **Step 1: Failing tests**: `cardHost('https://lumira.aaronjacobsunil.me/?project=GUARD.pdf') === 'lumira.aaronjacobsunil.me'`;
  `cardHost('http://localhost:8000/?project=a.pdf') === 'localhost:8000'`; with
  `measure = (t, px) => t.length * px * 0.5`: `cardTitleLayout('GUARD', m)` →
  `{ lines: ['GUARD'], px: 96 }`; a 60-character title gives `lines.length === 2` and every
  line `m(line, px) <= 920`; a 200-character title gives `px === 56` and two lines.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** `cardHost`, `cardTitleLayout`.
  **Step 4: Run** → PASS.
- [ ] **Step 5: Implement** `drawQrCard`, `downloadQrCard`, `QrModal`; wire into
  `Dashboard`; delete `AnimatedQR.jsx`.
- [ ] **Step 6: Browser check** in the dev preview: modal keyboard behaviour; download the
  card for GUARD and for the long name, open the PNG, scan its QR from the screen with a
  phone camera (ask the owner if no phone is at hand), text inside the card.
- [ ] **Step 7: Lint, build, commit** `feat(qr): still QR modal and a printable Placard card`.

### Task 6: Messages and toasts

**Files:**
- Create: `frontend/src/messages.js`, `frontend/src/components/Toasts.jsx`,
  `frontend/src/components/Toasts.css`
- Test: `frontend/src/messages.test.js`
- Modify: `frontend/src/App.jsx` (use `messages.js` for every toast, confirm and former
  alert; render `<Toasts toasts onDismiss />`; upload placeholder status `"Uploading…"`
  instead of `INIT_HANDSHAKE...`/`ENCRYPTING...`), `frontend/src/components/Dashboard.jsx`
  (retire and clear-stats confirms from `messages.js`)

**Interfaces:**
- Produces, from `messages.js` (exact copy; `t` = `projectTitle(filename)`):
  `qrOn(f)` `QR for ${t} is on.`; `qrPaused(f)` `QR for ${t} is paused.`;
  `qrRetired(f)` `QR for ${t} retired. Printed copies no longer open Lumira.`;
  `qrRemade(f)` `New QR made for ${t}. It is paused until you turn it on.`;
  `statsCleared()` `Stats cleared.`; `uploaded(f)` `Uploaded ${t}. Getting ready to answer.`;
  `converted(f)` `Made ${t} from your file. Getting ready to answer.`;
  `onlyPdf()` `Only PDF files can be uploaded.`;
  `tooLarge(f, mb)` `${t} is ${mb} MB. The limit is 50 MB.`;
  `confirmDelete(f)` `Delete ${t}? Its QR codes stop working. This cannot be undone.`;
  `confirmReplace(f)` `${t} is already uploaded. Replace it with this file?`;
  `confirmRetire(f)` `Retire the QR for ${t}? Every printed copy stops opening Lumira. You can make a new QR afterwards; the project and its stats stay.`;
  `confirmClearStats()` `Clear the visitor stats for every project? This cannot be undone.`;
  `failed(action, detail?)` `Could not ${action}.` + (detail ? ` ${detail}` : ' Try again.').
- `<Toasts toasts={[{id, message, type}]} onDismiss={(id) => void} />`: same 5 s timing and
  stacking as today (timing stays in `App.jsx`), `role="status"`, lucide `Check` /
  `CircleAlert` icons, words "Done" / "Error", dismiss button `aria-label="Dismiss"`.

- [ ] **Step 1: Failing tests**: each builder's exact string for `'GUARD.pdf'`;
  `failed('delete GUARD')` === `Could not delete GUARD. Try again.`; and one test that no
  builder's output matches `/\p{Extended_Pictographic}/u`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement**. **Step 4: Run** → PASS.
- [ ] **Step 5: Wire** `App.jsx` and `Dashboard.jsx`; `grep -n "alert(" frontend/src` finds
  nothing; `grep -rnP "[\x{1F300}-\x{1FAFF}\x{2600}-\x{27BF}]" frontend/src` finds nothing.
- [ ] **Step 6: Browser check** in the dev preview: a success and an error toast at 320 and
  1280 px; keyboard dismiss.
- [ ] **Step 7: Lint, build, commit** `feat(ui): plain-spoken messages and Placard toasts`.

### Task 7: Scan-error screens and clean-up

**Files:**
- Modify: `frontend/src/components/DatasetNotFound.jsx`, `QrUnavailable.jsx` (same props,
  same wording, Placard layout: small-caps label, serif heading, one line, one button where
  there is one today)
- Create: `frontend/src/components/StatusScreen.css`
- Modify: `frontend/src/main.jsx` (dev preview also accepts `?preview=not-found` and
  `?preview=unavailable&reason=destroyed|inactive`)
- Delete: any of `Button.jsx`, `CornerLights.jsx`, `WaterFlow.jsx`, `MouseGlow.jsx`,
  `IntroSection.jsx`, `AnimatedQR.jsx` still present; `frontend/public` assets nothing uses
  (check with `git grep` first)

- [ ] **Step 1: Restyle** both screens; `ThankYou` stays as it is (already Night).
- [ ] **Step 2: Check** `git grep -n "backdrop\|blur(" frontend/src` → only `ChatView.css` if
  anything; each screen at 320 and 1280 px in the dev preview.
- [ ] **Step 3: Lint, build, commit** `feat(ui): Placard scan-error screens; remove old effects`.

### Task 8: Whole-app verification

- [ ] **Step 1:** `npm test`, `npm run lint`, `npm run build` in `frontend/`; backend
  `../.venv/Scripts/python.exe -m pytest -q` from `backend/` (unchanged, must stay green).
- [ ] **Step 2:** Built app through the backend on :8000 (`backend/start.py` path the owner
  uses): home, login, visitor `/?project=` flow, `?demo`, at 320/375/768/1024/1280; no
  sideways scroll, no console errors; reduced motion emulated; keyboard pass.
- [ ] **Step 3:** Push `feat/placard-redesign`.
