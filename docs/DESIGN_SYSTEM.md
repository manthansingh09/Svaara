# Svaara 2.1.1 interface: design system and UX decisions

The web interface (landing page, patient voice check, clinician portal) was redesigned to follow the
Quiet Gesture UI/UX guidelines: calm, human-first, accessible, and honest about what the AI does.

## Who each screen is for

| Screen | Person | Primary task |
|---|---|---|
| `/` landing | Patients, clinicians, partners, developers | Understand Svaara and choose a path |
| `/screen` voice check | Patient | Record two short sounds with consent, see what happens next |
| `/portal` | Clinician / care team | See who needs attention, review with reasons, record a decision |

Needs are not mixed: patients never see clinical scores, and clinicians get dense data only in the portal.

## Design tokens

All tokens are CSS custom properties in `svaara/static/css/app.css`, named semantically
(`--color-brand-primary`, `--color-text-muted`, `--color-danger`, `--radius-card`, `--space-*` …),
so the palette can be changed in one place.

| Token | Value | Status |
|---|---|---|
| `--color-brand-primary` | `#0e6b62` | **Verified**: Svaara's existing product teal (icon, manifest, v2.0 UI) |
| Everything else (warm neutrals, clay accent, status colours, radii, shadows, spacing) | see `app.css` | **Provisional**: new design decision |

Quiet Gesture's own brand hex values and typeface could not be recovered from the live site
(it renders client-side). Update the provisional tokens once the brand sheet is confirmed.
System fonts are used deliberately: they work offline and need no third-party requests under the strict CSP.

Status colours are separate from brand colours and are **never used alone**: every level pill carries text
plus a distinct shape (circle = low, triangle = moderate, diamond = high, dash = retry needed), and every callout has an icon.

## Trust and safety in the UI

- **Observed vs inferred vs confirmed.** Every portal section is labelled *Measured* (from the recording),
  *Svaara estimate* (model inference, not a diagnosis), *Patient reported*, or *Clinician entered*.
- Copy never says Svaara diagnoses. The patient result shows "What happens next" and keeps the clinician in charge.
- High results use calm wording ("Please talk to your clinician soon") with clear next steps and the 112 emergency line.
- The landing illustration is labelled as fictional sample data. No testimonials, metrics or endorsements were invented.
- The Quiet Gesture logo was **not** redrawn; it is credited in text with the Nirmaan, IIT Madras incubation acknowledgement.

## Accessibility (WCAG 2.2 AA target)

- Skip links, landmarks, one `h1` per view, logical heading order.
- Patient steps show "Step X of 5" in text, and focus moves to each new step's heading.
- Microphone buttons have visible text labels as well as accessible names; recording hints use `aria-live` and announce only changes.
- Errors appear next to the field (`aria-invalid`, `role="alert"`), and entered values are preserved.
- Larger-text toggle and English/Hindi switch in the patient app, both remembered on the device.
- Touch targets of at least 44–48 px; form controls meet 3:1 non-text contrast; muted text meets 4.5:1.
- Analytics tabs use `role="tablist"` with arrow-key support; charts have text alternatives.
- Tables become labelled cards on phones; no horizontal page scroll at 390 px.
- Respects `prefers-reduced-motion` and `prefers-color-scheme: dark`.

## How it was checked

- `pytest`: all 50 tests pass.
- End-to-end run in headless Chrome against a seeded demo database, with a fake microphone playing a
  synthetic voice. Code → consent → both recordings → questions → result completed with **0 console errors**.
- axe-core (WCAG 2A/2AA/2.1AA/2.2AA plus best practice) on the landing page, every patient step, the portal login,
  dashboard (light and dark), patient, voice-check, analytics and dialog views: **0 violations**.
- Horizontal overflow checked at 390 px on every portal route.

## Still to confirm with the brand owner

1. Quiet Gesture primary and secondary hex values and typeface (replace the provisional tokens).
2. The official logo file and usage rules for the landing footer.
3. Final contact route for "Request information" (currently links to quietgesture.com/contact).
