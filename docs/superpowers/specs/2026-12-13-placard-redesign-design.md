# Placard redesign: home page, exhibitor login and dashboard

Approved 2026-12-13. Mockups: `.superpowers/brainstorm/1044-1797184705/content/`
(`home-direction-v2.html`, option B, and `placard-login-dashboard.html`). Those files are not
committed; this document is the source of truth.

## Intent

Lumira is shown at an exhibition in 2027 and must keep working, and keep looking right, for
years. The visitor screen was redesigned as "Night" (deep indigo, lavender ink, one violet
accent, few words, no glass). Everything else still wears the owner's earlier glassmorphism
take: frosted panels, drifting blobs, a mouse glow, star and water effects. So the product
looks like two products, and the glass look will date fast.

This redesign carries Night's colours across the whole app in a "Placard" style: the look of
the label card beside a museum exhibit. Serif headings, small-capital labels, thin rules
instead of boxes, nothing frosted and nothing drifting.

## Goals

- One visual system across home page, login, dashboard, the small status screens and toasts,
  built on the visitor screen's colours.
- Every sentence on the page is true about what Lumira does today.
- Works and looks intended from 320 px phones to 1440 px+ desktops, with no sideways scroll.
- Keyboard usable, visible focus, 4.5:1 text contrast, and still for people who ask for
  reduced motion.
- Works with no internet on the laptop: no fonts or scripts from a CDN.

## Non-goals

- No backend changes, no new data. `/api/analytics` gives totals across all projects plus
  visits and questions per project (`projects[filename]`); both stay, nothing new is added
  (no page counts, no per-day figures). *Amended after the final review:* one backend change
  followed. Each chat logs two rows (the visitor's question and Lumira's answer), so the
  `*messages*` figures were twice the questions asked. `/api/analytics` now also returns
  `total_questions`, `avg_questions_per_session`, `peak_question_hours` and
  `projects[filename].questions`, which count only the questions; the message fields stay
  for older callers.
- No new features and no removed ones: the dashboard does exactly what it does today.
- The visitor screen (`ChatView`, `ChatView.css`) is not redesigned. It already is Night.
- No light theme.

## Anti-goals (a failure even if it works)

- Any frosted glass, backdrop blur, drifting blobs, mouse-following glow or animated
  background.
- Claims that are not true ("instant", "real-time streaming", "learns instantly",
  "sub-second").
- Emoji used as icons.
- A layout that breaks, clips or scrolls sideways on any screen from 320 px up.

## Approaches considered

Look (picked by the owner from mockups):

| | Direction | Trade-off |
|---|---|---|
| A | Quiet: Swiss, type-led, headline left, phone right, hairline steps | Calmest, least likely to date |
| **B** | **Placard: serif headline, small-caps labels, exhibit-label cards, framed facts** | **Most "exhibition"; a little formal. Picked.** |
| C | Bento: rounded tiles in a grid | Lively, but a current trend that will date sooner |

Build (builder's call, recorded here): plain CSS files with design tokens as CSS custom
properties, one file per screen plus one shared file, the same way `ChatView.css` is built.
Rejected: restyling with Tailwind utilities (media queries and tokens are clumsier, and the
newest screen already uses plain CSS); a component library (new dependency, fights the look).
Tailwind stays installed for anything not rewritten.

## The system

Tokens (shared file, on `:root`, same values as `.lum` in `ChatView.css`):

- `--field #120c2b` background, `--ink #ece6ff` text, `--accent #a68bff` the one colour for
  what can be pressed and for emphasis, `--muted` = ink 62% on field, `--surface` = ink 6–7%
  on field, `--line` = ink 16% transparent.
- Status colours, used only for QR state and messages: on `#7ee0b0` (green), paused `#f2b36b`
  (amber), retired = `--muted`, danger `#ffb3b3` text. Never colour alone: each status also
  has its word.
- Type: headings in a serif, bundled with the app (Source Serif 4, OFL, installed from npm
  as `@fontsource-variable/source-serif-4`, so it works offline). Body, labels and buttons in
  the visitor screen's sans stack (`"Avenir Next", "Segoe UI Variable Display", "Segoe UI",
  system-ui, sans-serif`). Labels are small capitals: ~10.5–11 px, letter-spacing 0.14–0.18 em,
  uppercase, muted or accent.
- Rules: 1 px `--line` between things; a 1 px `--ink` rule above a placard. Radius 10–12 px on
  buttons and fields only.
- Buttons: primary = accent fill with dark text; secondary = 1 px line outline. Minimum 44 px
  tall touch target on touch screens.
- Motion: only the demo phone's own orb moves, plus 150–250 ms hover/focus transitions. Under
  `prefers-reduced-motion: reduce` nothing animates: the demo phone shows one still frame
  (the GUARD answer with "p. 1") instead of looping, and the phone does not float.
  *Builder's call.* The demo iframe now sits in the hero, so it loads with the page.

## Screens

### Home page (`LandingPage`, `PhoneDemo`, `IntroSection`)

Top to bottom:

1. **Bar:** Lumira mark at left; "How it works" (scrolls to section 4) and "Exhibitor portal"
   (opens login) at right.
2. **Hero, centred:** small-caps "Exhibit companion"; serif headline "Every exhibit can
   *answer back*." with "answer back" in accent italic; one line: "Scan the code on the stand,
   ask out loud, and hear the answer straight from the project's own document."
3. **Stage:** the live demo phone (the existing `DemoScreen` iframe in `PhoneDemo`, unchanged
   in behaviour) between two placards. Left placard: "On show" / "GUARD" / "Gunshot detection
   on a tiny chip". Right placard: "For exhibitors" / "Upload a PDF, print the QR, and Lumira
   does the talking." / primary button "Open portal". Below 960 px: phone first, then the two
   placards side by side; below 640 px, stacked.
4. **Facts strip,** framed, three cells: Facts only / Nothing outside the PDF; Shows its
   source / Every answer names its page; Runs on this laptop / Speech and answers stay here.
   Stacks to one column below 640 px.
5. **How it works** (replaces `IntroSection`'s four cards): three numbered placards. 01 Upload
   the project PDF. 02 Print its QR code and put it on the stand. 03 Visitors scan it and ask
   out loud; Lumira answers from the PDF and names the page.
6. **Footer:** one quiet line with the mark.

Removed: the "Instant Answers / Secure Access / Voice Enabled" chips, the four
`IntroSection` cards and their claims, "See demo" chevron, `CornerLights`, the star canvas,
the hero glows.

### Exhibitor login (`ExhibitorLogin`)

Two halves on desktop. Left: mark; small-caps "For exhibitors"; serif "Set up your *stand*.";
one line explaining the portal; "Back to home" at the bottom. Right: serif "Sign in", then the
existing two-step flow, same API calls and same messages:

- Step 1: visible label "Email", one field, primary button "Send me a code".
- Step 2: "Enter the 6-digit code from your email". One input (`inputmode="numeric"`,
  `autocomplete="one-time-code"`, max 6 digits) drawn as six slots, so pasting and phone
  autofill keep working. Primary button "Sign in"; secondary "Use a different email".
- The expired-session message, info message and error message keep their current wording and
  show above the form. Errors sit next to the field they concern.

Below 760 px the left half becomes a heading block above the form. `WaterFlow` is removed.

### Exhibitor dashboard (`Dashboard`)

- **Bar:** mark at left; "Log out" (secondary) at right.
- **Head:** small-caps "Exhibitor desk"; serif "Your projects"; primary "Upload a project PDF"
  (the existing file input; PDF only).
- **Totals strip,** framed, four cells with serif numbers: Visitors, Questions asked, Average
  visit, Questions per visit (from `total_visitors`, `total_questions`,
  `avg_session_duration_sec`, `avg_questions_per_session`; "—" when empty). These count
  only the visitor's questions, not Lumira's answers (see Non-goals).
- **Busiest hours (UTC) · all projects** under the strip: 24 thin bars from
  `peak_question_hours` (questions, grouped by UTC hour), hour labels, each bar with a title
  giving hour and number of questions; hidden when all zero, as today. Buttons
  "Refresh" and "Clear stats" (keeps today's confirmation).
- **Projects list** (left on desktop): one row per file, serif project name, under it the file
  name and "N visits · N questions" (from `projects[filename]`), and the QR status word with
  its colour dot: "QR on", "QR paused", "QR retired". The row also shows today's processing
  notes ("Getting ready to answer…", the "can't read this PDF" error) in the same place they
  appear now. The
  selected row has a `--surface` background. Under the list the upload drop zone ("Drop a PDF
  here, or choose a file · PDF only"), and under that a quieter secondary action for today's
  convert feature: "Have a Word or text file? Convert it" (same `/api/convert` call, accepts
  PDF, TXT or DOCX, its result shown as a toast instead of the emoji banner). *Builder's call:
  keeping it, since nothing is removed.* Empty state: "No projects yet. Upload a project PDF to
  get its QR code." with the upload button.
- **Selected project** (right on desktop): small-caps "Selected", serif name, its visits and
  questions, a static QR of the visitor link (`visitorLink`), the status line, and actions:
  - "Show QR to print" opens the QR modal, restyled to the system. The QR in it is still (no
    particle assembly, pulse or glow; *builder's call*, per the anti-goals). Its button
    "Download QR card" saves the PNG, as today. See "Printed QR card" below.
  - "Try it as a visitor" = today's open chat (hidden when retired).
  - "Pause QR" / "Turn QR on" = today's active/inactive toggle.
  - "Retire QR" = today's destroy (keeps its confirmation); when retired, "Bring the QR back" =
    today's regenerate (amended after the final review: regenerate restores the same link, so
    printed copies work again once it is on; nothing may call it "new" or "permanent").
  - "Delete project" in danger colour (keeps its confirmation).
  - The "Phones can't open this code" warning from `phonesCannotOpen` stays, restyled.
- The first project is selected when the dashboard opens; selection is local UI state only.
- Below 960 px the list and the selected project stack, list first; tapping a row scrolls to
  the selected project.

### Printed QR card

*Owner's decision: redraw it in the Placard style.* This is the picture exhibitors print and put
on every stand, so it is built for paper and for reliable scanning, not for the dark screen.

- Same output as today: "Download QR card" saves a 1080×1440 PNG named
  `Lumira-QR-<project>.png`, drawn on a canvas in the browser.
- Light card: paper background `#faf8ff`, ink `#120c2b`, accent a darker violet (`#5b3fd6`)
  so it reads on paper. No gradients, glows or frosted frame.
- Top: the Lumira mark and the small-caps label "Exhibit companion".
- The project name large in the bundled serif (the font is loaded with `document.fonts.load`
  before drawing, so the PNG never falls back to a system font).
- The QR large in the centre: solid dark modules on white with a full quiet zone (at least four
  modules), same content and error-correction level as today (`visitorLink`).
- Under the QR: "Scan, then ask out loud" and one smaller line, "Lumira answers from this
  project's own document."
- Bottom: a thin rule and the host the QR points to (from the visitor link, for example
  `lumira.aaronjacobsunil.me`). The false "lumira.ai • AI-Powered Knowledge Assistant" line,
  "Interactive AI Assistant" and the emoji are gone.
- Check: the PNG's QR scans from a phone camera at arm's length on screen, and the text fits
  for a long project name (wraps to two lines, then shrinks).

### Wording of messages

*Builder's call.* Every toast, confirmation and alert uses the new words and no emoji: "QR is
on", "QR paused", "QR retired. Printed copies no longer open Lumira.", "QR is back, paused.
Printed copies work again once you turn it on.", "Stats cleared.", "Uploaded {name}. Getting ready to answer."
(instead of "Lumira is learning from…"). Confirmations stay the browser's own `confirm()`
dialogs (reliable and accessible) with reworded text that names the project and says what
cannot be undone; the upload `alert()` becomes a toast. This means `App.jsx` changes message
strings as well as removing decoration and moving the toasts; its state and handlers do not
change.

### Small screens and toasts

`DatasetNotFound`, `QrUnavailable`, `ThankYou`: centred placard: small-caps label, serif
heading, one line, one button where they have one today. Same wording and behaviour.

Toasts (inline in `App.jsx`): move to a small `Toasts` component in the system: `--surface`
background, 1 px status-coloured line, word "Done" or "Error", lucide icon instead of the
emoji, dismiss button with an accessible name. Same timing and stacking.

`App.jsx` background blobs and `MouseGlow` are removed. `CornerLights`, `WaterFlow`,
`MouseGlow`, `Button` and the glass parts of `AnimatedQR` are deleted when nothing imports
them any more.

## Constraints

- React 19, Vite 7, Tailwind 3 stays installed. No new runtime dependency except the bundled
  serif font package.
- Behaviour, props and API calls of every screen stay the same; only markup and styles change.
  `App.jsx` state and handlers are untouched apart from removing decoration and the toast move.
- The `?demo` visitor screen and the landing demo iframe keep working.
- The frontend has no test runner; checks are lint, build and the browser (see Verification).

## Verification

- `npm run lint` (no new problems beyond the existing ones) and `npm run build`.
- In the browser at 320, 375, 768, 1024 and 1280 px: home page, login (both steps), dashboard
  (empty, one project, several with each QR state, QR modal), the three small screens, a toast.
  No sideways scroll (`scrollWidth === clientWidth`), no console errors.
- Keyboard: tab through each screen; focus always visible; modal traps and returns focus.
- Reduced motion on: nothing moves except what the visitor screen already allows.
- The dashboard needs a login, so a dev-only preview (`?preview=dashboard`, guarded by
  `import.meta.env.DEV`, absent from production builds) renders it with sample data.

## Left to the builder

File and class names, exact spacing and type sizes within the system above, icon choices from
lucide, how the dev-only preview supplies sample data, and the order of the work (suggested:
shared tokens and font, then home page, login, dashboard, small screens and toasts, then
removal of dead components).
