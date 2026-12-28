# Design system

RepoDoctor's dashboard, terminal output, and terminal UI share one visual
language: a calm dark surface, one green accent, and status that is always
spelled out in words. This document records the tokens, components, and
accessibility rules that new views follow. The dashboard targets
[WCAG 2.2](https://www.w3.org/TR/WCAG22/) level AA, and
`apps/dashboard/tests/accessibility.spec.ts` checks it in CI.

## Principles

- **Status is text first.** Color reinforces a status but never carries it
  alone: "Failed", "Warning", "TODO", and "PASS" always appear as words.
- **One accent.** Green marks primary actions, healthy states, and verified
  relationships. Red and amber are reserved for problems.
- **Repository text is data.** Paths, messages, and names render as plain
  text, wrap or truncate safely, and never become markup.
- **Quiet motion.** Transitions are short and decorative, and all of them
  stop when the operating system asks for reduced motion.

## Color tokens

Tokens live in `apps/dashboard/app/globals.css` and map to Tailwind classes
such as `bg-card` and `text-muted-foreground`.

| Token | Value | Use |
| --- | --- | --- |
| `background` | `#0b0c0d` | Page surface |
| `card` | `#111314` | Panels and cards |
| `muted` | `#191c1d` | Hover and selected surfaces |
| `foreground` | `#f2f3f2` | Body text and headings |
| `muted-foreground` | `#a1a6a4` | Secondary text, captions, ghost buttons |
| `primary` | `#72e4b2` | Primary buttons, focus rings, healthy and verified states |
| `primary-foreground` | `#102519` | Text on primary surfaces |
| `danger` | `#ff9da6` | Errors and failed states |
| `caution` | `#ebc77f` | Warnings, inferred relationships, review states |
| `border` | `#272b29` | Decorative dividers and panel edges |
| `input` | `#6b7370` | Outlines of form fields |

Measured contrast ratios against each surface:

| Text token | `background` | `card` | `muted` |
| --- | --- | --- | --- |
| `foreground` | 17.6:1 | 16.7:1 | 15.4:1 |
| `muted-foreground` | 7.9:1 | 7.5:1 | 6.9:1 |
| `primary` | 12.5:1 | 11.9:1 | 11.0:1 |
| `danger` | 9.9:1 | 9.4:1 | 8.7:1 |
| `caution` | 12.1:1 | 11.5:1 | 10.6:1 |

`primary-foreground` on `primary` is 10.3:1. Every text pairing meets the
4.5:1 AA minimum, and most meet 7:1. `border` is 1.4:1, so use it only for
edges that are decorative or sit beside a text label. Form fields whose
outline is the only sign of the field use `input`, which is at least 3.5:1
on every surface (WCAG 1.4.11). When adding a color, measure it against all
three surfaces before use.

## Typography

- Geist Sans for interface text and Geist Mono for paths, codes, commands,
  and JSON, loaded through the `geist` package.
- Page titles are the only `h1` (`text-3xl`, `sm:text-4xl`, tight tracking).
  Sections use `h2` at `text-base` or `text-lg` with `font-semibold`, and
  panels use `h3` and `h4`, so the heading outline follows the layout.
- Body copy is `text-sm` with `leading-6`. Captions are `text-xs` and stay
  at `muted-foreground` or brighter.
- Long paths and messages use `break-words` or `break-all` so they never
  force horizontal scrolling. Pages reflow without sideways scrolling at
  320 CSS pixels; wide tables and the map scroll inside their own region.

## Components

| Component | Where | Rules |
| --- | --- | --- |
| `Button` | `components/ui/button.tsx` | `default` for the main action in a region, `outline` for secondary actions and view switches, `ghost` for low-emphasis navigation. At least 32 px tall, normally 40 px. Disabled buttons fade to 45% and leave the tab order. |
| View switches and filters | Report view, results filters | A `role="group"` with an `aria-label`, buttons with `aria-pressed`, and the active button in the `default` variant. |
| `Card` | `components/ui/card.tsx` | Rounded `card` surface with a `border` edge. Give a section an `aria-labelledby` that points at its heading. |
| `CopyButton`, `CommandBlock` | `components/copy-button.tsx` | Commands in Geist Mono with a labeled copy button and a polite confirmation. |
| `LiveStatus` | `components/live-status.tsx` | A visually hidden polite live region that is mounted with the view. Update its message for loading and completion instead of inserting new status elements, which many screen readers do not announce. Errors use a visible `role="alert"` paragraph. |
| Scrollable tables | Comparison results, history | Wrap in a focusable `role="region"` with an `aria-label` so keyboard users can scroll them. |
| Labs panel | `app/dashboard/labs-panel.tsx` | Dashed `input` outline and a flask icon set experimental results apart, with a sentence saying they do not count. Only shown when a project enables experiments. |
| Dependency map | `app/dashboard/dependency-map.tsx` | React Flow canvas in a labeled group with a keyboard hint. Nodes are focusable and Enter or Space opens their details; the **Inspect component** list is the text alternative for the whole graph. |
| Form fields | Map filters, snapshot pickers | Visible `<label>` text, `border-input` outlines, and the shared focus ring. |

## States

| State | Treatment |
| --- | --- |
| Focus | 2 px `primary` outline with a 2–4 px offset on every interactive element. Never remove it without a replacement of equal contrast. |
| Hover | `muted` surface or a lighter accent; never the only cue for an action. |
| Loading | Button text changes ("Checking…", "Scanning…"), the control is disabled, and `LiveStatus` announces the work. Spinners use `motion-safe:`. |
| Empty | A sentence that says what to do next, with an action when one exists. |
| Error | Visible `role="alert"` text in `danger`, worded as what happened and what to try. The last valid result stays visible. |

## Status vocabulary

| Meaning | Dashboard | Terminal UI | CLI | Color |
| --- | --- | --- | --- | --- |
| Check passed | Passed | PASS | — | `primary` / green |
| Needs attention | Warning | WARN, WARNING | WARNING | `caution` / yellow |
| Blocking | Failed | FAIL, ERROR | ERROR | `danger` / red |
| Onboarding step | Ready, Needs action, Confirm manually | DONE, TODO, CHECK | DONE, TODO, CHECK | green, red, yellow |
| Health card | Healthy, Warnings, Failing | — | Badge: passing, N warnings, N errors | green, amber, red |
| Labs experiment | Passed, Warning, Failed, Skipped | — | PASS, WARN, FAIL, SKIP | green, amber, red, muted |

The dashboard uses fuller wording than the terminal, where short fixed-width
labels keep columns aligned. Keep each surface's existing words when adding
states, and add new ones to this table.

## Motion

`globals.css` shortens every animation and transition to near zero under
`prefers-reduced-motion: reduce`. The landing page terminal demo also checks
`useReducedMotion()`. Keep new transitions under 200 ms, limit them to color,
opacity, and transform, and prefix looping animation with `motion-safe:`.

## Terminal output

- The CLI uses Rich with red for errors and removed lines, yellow for
  warnings, green for completed steps and added lines, and cyan for commands
  to run. Rich honors `NO_COLOR`, and every colored token is also labeled in
  words.
- The terminal UI (`repodoctor/tui.py`) uses Textual's default theme with
  the same vocabulary, renders repository text as plain `Text` rather than
  markup, keeps all actions on single-key bindings shown in the footer, and
  places focus on the checks list at start so arrow keys work immediately.

## Accessibility checklist for new views

1. Use one `h1` per page and a logical heading order inside sections.
2. Label every control with visible text or an `aria-label`, and group
   related toggles with `role="group"` and `aria-pressed`.
3. Reach and operate everything with the keyboard, with a visible focus ring.
4. Announce asynchronous results through `LiveStatus` and errors with
   `role="alert"`.
5. Pair every status color with a word, and measure new colors against the
   three surfaces.
6. Check the view at 320 px wide and with reduced motion.
7. Add the view to `tests/accessibility.spec.ts` so axe-core checks it
   against WCAG 2.2 A and AA.

Automated checks find only part of the problems. Before release, also try
new views with a screen reader such as NVDA, VoiceOver, or Orca.
