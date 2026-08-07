# Farmora Design System
**Version 1.0 — Architecture Document**
**Status:** Formalizes and extends the token system already shipped in `frontend/src/index.css`. No visual identity is being invented from scratch here — this document names, completes, and governs what exists, and defines everything that doesn't exist yet.

---

## 0. How to Read This Document

This is an architecture spec, not a component library. It defines *rules*, not implementations. Every rule below should be checkable by a reviewer without opening a browser: "does this button follow the Button System?" should be answerable by reading §9.

---

## 1. Design Philosophy

Farmora is a **trading floor, not a storefront**. The product asks people to trust it with animal health decisions, verified identities, and real money changing hands in real time. The design philosophy follows from that:

- **Evidence over decoration.** Every visual flourish must earn its place by carrying information (a mono price, a health badge, a timestamp) — not by making the screen feel more "designed." If a shadow, gradient, or animation doesn't communicate state, it doesn't belong.
- **Ledger, not catalog.** Livestock listings are financial instruments with a lifecycle (draft → pending → active → sold), not products in a shopping feed. Layouts favor rows, rules, and tabular alignment over cards-and-shadows e-commerce patterns, except where a photo genuinely needs to lead (browse grids).
- **Numbers are sacred.** Any figure a user could act on financially — a bid, a price, a countdown — is set in monospace and never restyled for decoration. This is both a trust signal (numbers look like numbers, not like marketing) and an accessibility win (tabular figures align in lists).
- **Calm under load.** Livestock auctions are stressful — people are bidding real money against a clock. The UI must stay legible and unhurried even while live data streams in. Motion is used to *confirm* an update happened, never to demand attention.

---

## 2. Brand Identity

- **Name presentation:** "Farmora" set in `font-display` (Source Serif 4), always sentence case, never all-caps, never with a tagline baked into the logotype itself. The tagline ("Verified Trade") is a separate, smaller, mono, uppercase element — it can change per-context (e.g. "Live Auction" on auction pages) without touching the wordmark.
- **Voice in UI copy:** Plain, direct, active voice. Buttons are verbs ("Publish Listing," not "Submit"). Errors state what to do next, not what went wrong in system terms ("Add at least one photo," not "uploaded_images: this field is required").
- **What Farmora is not:** not playful/rounded (no bubble UI, no mascot), not clinical/cold (avoid pure grays and pure black), not a generic SaaS dashboard blue. The palette and serif display type exist specifically to avoid the generic-AI-product look.

---

## 3. Color Palette

All tokens are already defined as CSS custom properties in `index.css` under `@theme`. This section is the canonical reference for what each one *means*, so future additions stay consistent.

| Token | Hex | Role |
|---|---|---|
| `--color-ink` | `#1F3A3D` | Primary text, primary surfaces (buttons, header), highest-emphasis content |
| `--color-paper` | `#F1EDE1` | App background |
| `--color-paper-raised` | `#FAF8F2` | Elevated surfaces (cards, form panels, header bar) — lighter than base paper, never uses shadow alone to read as "raised" |
| `--color-gold` | `#C98A2B` | Primary accent — CTAs that are *inviting* rather than *committing* (e.g. "Become a Seller"), highlight labels |
| `--color-gold-dark` | `#A56F1F` | Text-on-paper variant of gold (better contrast for small labels/links) |
| `--color-forest` | `#2F4A34` | Success / healthy / positive state; primary hover state for ink buttons |
| `--color-forest-light` | `#E4EAE2` | Success background fill (badges, pulse animation) |
| `--color-clay` | `#A63D30` | Error / disease-flag / destructive state |
| `--color-clay-light` | `#F3E2DF` | Error/warning background fill |
| `--color-line` | `#DAD3C0` | All hairline borders and dividers |

**Rules:**
- `clay` is reserved for genuine negative states (errors, disease flags, destructive actions). It must never be used decoratively.
- `gold` is reserved for accents and secondary CTAs. Primary committing actions (Place Bid, Publish Listing, Log In) use `ink`, not `gold` — gold draws the eye but shouldn't be the button that spends money or publishes data.
- No pure black (`#000`) or pure white (`#FFF`) anywhere in the UI. Ink and Paper are the ceiling and floor.
- **Gap to close:** no semantic "info" or "warning" (non-error) tokens exist yet. Recommend adding `--color-info` (a muted slate-blue) and reusing `--color-gold` for warning-level (non-error) alerts before Alerts (§15) and Toasts (§21) are built out — see Migration Plan.

---

## 4. Typography Scale

**Families** (already defined): `--font-display` (Source Serif 4), `--font-body` (IBM Plex Sans), `--font-mono` (IBM Plex Mono).

**Scale to formalize** (currently applied ad hoc per page — needs to become a fixed scale):

| Role | Size | Weight | Family | Usage |
|---|---|---|---|---|
| Display XL | 48px / 1.1 | 600 | display | Hero headline only (one per page, max) |
| Display L | 36px / 1.15 | 600 | display | Page titles ("List an Animal," listing title) |
| Display M | 24px / 1.2 | 600 | display | Section headers ("Active Listings," "Bid Ledger") |
| Body L | 16px / 1.6 | 400 | body | Default paragraph text |
| Body M | 14px / 1.5 | 400 | body | Secondary text, metadata (location, breed, timestamps) |
| Label | 11px / 1.4 | 500 | mono | Uppercase, tracked-out eyebrows and field labels |
| Figure L | 32px / 1 | 400 | mono | Primary price/bid display |
| Figure M | 18px / 1 | 400 | mono | Inline prices in lists/rows |
| Figure S | 12px / 1 | 400 | mono | Timestamps, counts, small stats |

**Rule:** display type is never used for anything a user needs to scan quickly in a list (prices, dates) — that's what the mono Figure scale is for. Body text never carries a price.

---

## 5. Spacing System

Adopt a **4px base unit**, consistent with Tailwind's default scale (already in use implicitly via classes like `px-6`, `py-2`, `gap-4`). Formalize as:

| Token | Value | Typical use |
|---|---|---|
| `space-1` | 4px | Icon-to-label gap |
| `space-2` | 8px | Tight inline gaps (badge padding) |
| `space-3` | 12px | Form field internal padding |
| `space-4` | 16px | Default gap between related elements |
| `space-6` | 24px | Gap between form fields |
| `space-8` | 32px | Section internal padding |
| `space-12` | 48px | Gap between major page sections |
| `space-16` | 64px | Hero section vertical padding |

**Rule:** no arbitrary pixel values in component styling (e.g. no `mt-[13px]`). If the scale doesn't have the right value, that's a signal to reconsider the layout, not to break the scale.

---

## 6. Border Radius Rules

Current shipped UI uses **zero border radius everywhere** (sharp rectangles) — this is deliberate and matches the "ledger, not app" philosophy. Formalizing:

| Context | Radius |
|---|---|
| Buttons, inputs, cards, containers | `0` (sharp) |
| Badges/pills (health status, role tags) | `9999px` (full pill) — the one intentional exception, because pills read as *tags*, which benefits from being visually distinct from structural containers |
| Avatars/profile photos | `9999px` (circular) |
| Modals | `0` (sharp), consistent with the rest of the system |

**Rule:** radius is binary — sharp or fully-rounded pill/circle. No intermediate `rounded-md`/`rounded-lg` values, ever. This is a hard constraint that prevents the interface from drifting toward generic-SaaS softness over time.

---

## 7. Shadows

The current UI uses **borders, not shadows**, for separation (see `border-line` usage throughout). Shadows are reserved exclusively for **true elevation** — content that floats above the page and can be dismissed (modals, dropdowns, toasts) — because that's the one case a hairline border can't convey (a border doesn't tell you something is *on top of* the page, only that it's *next to* something).

| Level | Value (conceptual) | Usage |
|---|---|---|
| `shadow-none` | — | Default for all in-flow content: cards, rows, forms |
| `shadow-float` | Soft, low-opacity, single direction (down), no color tint | Dropdowns, popovers |
| `shadow-modal` | Slightly stronger than `shadow-float`, paired with a scrim | Modals only |
| `shadow-toast` | Same weight as `shadow-float` | Toast notifications |

**Rule:** never use a shadow on something that isn't temporarily floating above other content. A card getting a shadow "to make it pop" is exactly the generic-SaaS drift this system exists to prevent.

---

## 8. Icon Style

No icon set is currently in use anywhere in the shipped frontend. Recommendation:

- **Library:** `lucide-react` — outline-only, consistent 2px stroke, matches the restrained, linear character of the rest of the system (hairline borders, mono figures).
- **Never** use filled/solid icon variants — outline-only, no exceptions, for visual consistency with the hairline aesthetic.
- **Sizing:** icons snap to the spacing scale — 16px inline with body text, 20px in buttons/inputs, 24px as standalone navigational icons. No arbitrary sizes.
- **Color:** icons inherit `currentColor` — never hardcoded to a specific hex. This keeps them correct automatically in hover/disabled/dark states.
- Icons are **never** the only signifier for destructive or financial actions — always paired with a text label (accessibility requirement, see §25).

---

## 9. Button System

Formalizing what's already emerging across pages into an explicit variant set:

| Variant | Visual | Usage |
|---|---|---|
| `primary` | `bg-ink text-paper`, hover `bg-forest` | Committing actions: Place Bid, Publish Listing, Log In, Sign Up |
| `secondary` | Transparent, `border border-ink`, hover `bg-forest-light` | Parallel/alternative actions: Become a Seller (next to Browse Listings) |
| `ghost` | No border, `text-ink`, hover `underline` or `text-forest` | Low-emphasis actions: Log in link, Back navigation |
| `destructive` | `bg-clay text-paper`, hover darken | Delete listing, Reject (admin), Cancel auction |
| `disabled` | Any variant at `opacity-50`, `cursor-not-allowed` | All variants must define this state explicitly |

**Sizing:** two sizes only — `default` (py-2.5, text Body M) and `compact` (py-1.5, text Label) for dense contexts like table row actions. No third size — resist the urge to add "large" hero buttons; hierarchy comes from color/variant, not size.

**Rule:** every button must have a visible `:focus-visible` ring (see §25) and a `disabled` state defined — no button ships without both.

---

## 10. Input System

Current pattern (text inputs, selects) to formalize:

- **Structure:** `border border-line`, `bg-paper` (sits on the raised panel background), `focus:border-ink` (no glow/ring on the border itself — clean, ledger-like focus state), sharp corners (§6).
- **States required for every input type:**
  - Default
  - Focus (`border-ink`)
  - Filled (no special style — content itself is the signal)
  - Error (`border-clay`, see §11)
  - Disabled (`bg-line/30`, `text-ink/40`, `cursor-not-allowed`)
- **Labels:** always visible, always above the field (no placeholder-as-label pattern) — placeholders are used only for format hints (e.g. "03XXXXXXXXX"), never as the only label, for accessibility.
- **Sizing:** consistent `px-3 py-2` padding across all text inputs, selects, and textareas — currently consistent in the shipped code, formalize as a hard rule.

---

## 11. Form Validation Styles

Not yet formalized — every page currently renders one plain-text error string above the submit button. Target system:

- **Field-level errors** (new — not yet implemented anywhere): red (`clay`) 1px bottom accent or full border on the specific field, plus a `text-clay text-xs` message directly under that field, not just a global block at the top of the form.
- **Form-level errors** (already exists, keep): a single `text-clay text-sm` line near the top of the form, reserved for errors that aren't attributable to one field (e.g. "Invalid username or password").
- **Success confirmation:** not yet implemented anywhere — recommend a brief inline confirmation (not a full-page redirect assumption) for actions like profile save.
- **Rule:** never rely on color alone to indicate an error field — always pair with the text message (WCAG requirement, §25).

---

## 12. Cards

Two card patterns already coexist in the shipped UI and should be named explicitly so they aren't conflated:

- **Ledger row** (used on the Home listing grid, Bid Ledger): no border-box, no shadow, separated by `border-b border-line`, content is horizontally arranged with mono figures right-aligned. Use for any list of like items where scanning/comparison matters.
- **Panel** (used for forms — Login, Register, CreateListing): `border border-line bg-paper-raised`, generous internal padding (`p-8`), sharp corners. Use for a single focused task, never for list items.

**Rule:** do not introduce a third "shadow card" pattern (rounded corners + drop shadow) — this is the single most common way a design system silently drifts toward generic SaaS. If a new context doesn't fit "ledger row" or "panel," that's a design decision to escalate, not a reason to invent a new ad hoc card.

---

## 13. Tables

No true `<table>` exists yet — the Bid Ledger and listing grid are div-based ledger rows (§12), which is correct for their current data density. A real tabular component is needed for future admin/dashboard views (all listings, all users, all transactions). Rules for when it's built:

- Header row: `text-label` style (mono, uppercase, `text-ink/50`), bottom border `border-line`, no background fill.
- Body rows: `border-b border-line`, no zebra-striping (conflicts with the flat philosophy — use whitespace and the header row for scanability instead).
- Numeric columns (price, quantity, date): mono, right-aligned.
- Text columns: body font, left-aligned.
- Row hover: `bg-paper-raised` only — no shadow, no scale transform.
- Sticky header for any table taller than one viewport (admin/dashboard contexts).

---

## 14. Badges

Formalizing the existing health-status pill pattern (already shipped on the Home grid) into a general system:

- **Shape:** full pill (§6 exception), `text-xs`, mono, uppercase, tracked.
- **Palette mapping:**
  - Positive/healthy/verified → `bg-forest-light text-forest`
  - Negative/flagged/rejected → `bg-clay-light text-clay`
  - Neutral/pending/informational → `bg-line/40 text-ink/60` (new — not yet defined in shipped code)
- **Usage:** health status, user role tags, listing status (pending/active/sold), verification badges (CNIC verified, PVMC verified).
- **Rule:** badge text is always a short noun phrase or state ("Healthy," "Pending Review"), never a sentence, never truncated with ellipsis — if it doesn't fit, the label is wrong, not the badge.

---

## 15. Alerts

Not yet implemented as a system — currently one-off inline blocks (e.g. the auction-closed notice on Listing Detail). Formalize as:

| Type | Left accent | Background | Usage |
|---|---|---|---|
| Info | `border-l-4 border-gold` | `paper-raised` | Auction closed, informational status changes (already shipped, ad hoc — formalize this exact pattern) |
| Success | `border-l-4 border-forest` | `forest-light` | Listing approved, bid placed successfully |
| Warning | `border-l-4 border-gold-dark` | `paper-raised` | Auction ending soon, unverified account limits |
| Error | `border-l-4 border-clay` | `clay-light` | Failed action, validation summary |

**Rule:** alerts are for *state changes and standing conditions*, not transient confirmations — that's what Toasts (§21) are for. An alert stays on screen until the condition changes; a toast disappears on its own.

---

## 16. Modals

Not yet implemented anywhere in the shipped frontend. Design rules for when they are:

- Scrim: `ink` at low opacity (e.g. 40%), not pure black.
- Modal surface: `bg-paper-raised`, sharp corners, `shadow-modal` (§7).
- Width caps: `max-w-md` for confirmations, `max-w-xl` for forms-in-modals (e.g. a future "quick bid" modal) — never full-bleed on desktop.
- Close affordance: both an explicit close (X, top-right, icon + `aria-label="Close"`) and `Escape` key support — required, not optional (§25).
- Focus trap: focus moves into the modal on open and returns to the triggering element on close — required for accessibility.
- **Rule:** modals are for focused, interruptive decisions only (confirm delete, quick actions). Never use a modal for a task that deserves its own page (e.g. Create Listing stays a page, not a modal).

---

## 17. Dropdowns

Not yet implemented (native `<select>` is used today for animal type/purpose — appropriate for simple enumerations and should **stay native** for accessibility and mobile-native picker benefits). A custom dropdown component is only needed for:
- Rich options (e.g. a user picker showing avatar + name)
- Multi-select (e.g. future filter-by-multiple-animal-types)

Rules for that future component:
- Trigger looks like a `secondary` button (§9) with a chevron icon.
- Panel: `shadow-float` (§7), `bg-paper-raised`, `border border-line`, sharp corners, `max-h` with scroll beyond ~8 items.
- Keyboard navigable (arrow keys + Enter + Escape) — required, not optional.
- **Rule:** do not replace a native `<select>` with a custom dropdown unless one of the two conditions above is actually true — native selects are more accessible and better on mobile by default.

---

## 18. Loading Skeletons

Not yet implemented — every page currently shows a plain text "Loading…" string. Target system:

- Skeleton blocks use `bg-line` at reduced opacity with a slow (1.5s) pulse animation — no shimmer/gradient sweep (shimmer reads as more "product-y"/generic than fits this system; a plain pulse is calmer and matches the "calm under load" philosophy from §1).
- Skeletons mirror the *actual* layout they're replacing (a ledger-row skeleton has a rectangle where the photo goes, lines where title/location go, a right-aligned mono-width block where price goes) — never a generic centered spinner for content that has a known shape.
- A centered spinner (small, mono-colored, no shadow) is reserved for actions, not content loads — e.g. inside a submit button while a form posts, not for a whole page.

---

## 19. Empty States

One pattern already shipped (Home page "No active listings yet") — formalize it as the standard:

- `border border-dashed border-line`, generous padding, centered content.
- One-line primary message (`text-ink/60`), one-line secondary guidance (`text-ink/40`, smaller) explaining *why* it's empty and *what to do* — already the exact pattern used ("No active listings yet" / "Sellers: your listing appears here once an admin approves it.").
- Optional action button when there's a clear next step (e.g. empty "My Listings" dashboard → "List an Animal" button inside the empty state itself, not just in the header).
- **Rule:** never show a bare "No data" with no explanation — every empty state answers "why" and, where applicable, "what can I do about it."

---

## 20. Error States

Distinct from Form Validation (§11) — this covers page/section-level failures (API down, 404, permission denied). Not yet implemented anywhere (no 404 page exists today — confirmed gap in the technical audit).

- Structure mirrors Empty States (§19) visually for consistency — dashed border container, centered text — but uses `clay`-tinted text for the primary message to distinguish "something went wrong" from "there's nothing here yet."
- Always includes a recovery action: retry button for transient failures, a link home for 404s, a "contact support" path for permission errors.
- **Rule:** an error state must never be a blank white screen or an unstyled browser default — every route needs a defined error boundary.

---

## 21. Toast Notifications

Not yet implemented — currently the only feedback mechanism is inline form errors. Needed especially once the already-built (but frontend-unconnected) Notifications WebSocket is wired up. Target system:

- Position: top-right on desktop, top-full-width on mobile.
- Structure: left icon (state-colored, §8 rules apply), message text, optional action link, dismiss X.
- Palette: reuses Alert semantic colors (§15) — a toast is just a transient Alert.
- Timing: auto-dismiss after 5s for informational/success, **do not auto-dismiss** for errors (user must acknowledge) — an outbid notification should auto-dismiss; a failed payment should not.
- Stacking: newest on top, max 3 visible, older ones collapse into a "+N more" — prevents an active auction from flooding the screen with outbid notifications.
- **Rule:** a toast is a notice, not a decision point — it never contains a form or a destructive action button. That belongs in a Modal (§16).

---

## 22. Dashboard Layout Standards

No dashboard exists yet (confirmed gap — flagged in the technical audit as a missing feature vs. the original scope doc, which specifies per-role dashboards). Standard to build against:

- **Structure:** persistent left sidebar (nav: role-specific sections) + main content area, header (`Header.jsx`, already exists) spans full width above both.
- **Sidebar:** `bg-paper-raised`, `border-r border-line`, icons + labels, active item indicated by `border-l-2 border-ink` + `text-ink` (inactive items `text-ink/60`) — no filled-background active state, consistent with the flat/hairline philosophy.
- **Content area:** max-width constrained (`max-w-6xl`, matching existing page containers) even within the dashboard, with consistent `p-8` padding.
- **Stat summary rows:** reuse the mono Figure scale (§4) exactly as done in the Home hero's "Active Listings / Diseases Screened" stat strip — this pattern should become the standard dashboard stat-card treatment, not a new card-with-icon widget pattern.

---

## 23. Responsive Breakpoints

Adopt Tailwind's default breakpoint scale as-is (already implicitly in use via `sm:`/`md:` classes in shipped code) — no custom breakpoints needed:

| Breakpoint | Width | Role |
|---|---|---|
| (base) | 0–639px | Mobile |
| `sm` | ≥640px | Large phone / small tablet |
| `md` | ≥768px | Tablet, primary breakpoint for switching single-column → multi-column (already used this way in `ListingDetail`'s `md:grid-cols-2`) |
| `lg` | ≥1024px | Small desktop — Home grid moves to 3 columns here today |
| `xl` | ≥1280px | Large desktop — currently unused; content is capped at `max-w-6xl` (1152px) so this breakpoint mostly adds margin, not new layout |

**Rule:** design mobile-first (base styles = mobile), add complexity at `md`/`lg` — matches the existing pattern in the codebase, formalize it as the required direction rather than an accident of how Tailwind classes were written.

---

## 24. Mobile Design Rules

Not yet audited for actual mobile usability (no mobile-specific pass has been done). Rules to hold future work to:

- **Touch targets:** minimum 44×44px for any tappable element — the current `Header.jsx` nav links and badge-sized elements need auditing against this before mobile launch.
- **Forms:** all four form pages (Login, Register, CreateListing) already stack to single-column at mobile widths via `max-w-*` centering — correct default, keep it.
- **Bid placement on mobile:** the bid input + button (`ListingDetail.jsx`) currently sit in a `flex` row that will compress badly under ~360px width — needs an explicit mobile treatment (stacked input above full-width button) before this is considered mobile-complete.
- **Sidebar navigation (§22) on mobile:** collapses to a bottom tab bar or slide-out drawer, not a shrunk sidebar — to be decided when the dashboard is actually built, but ruled out now: never a permanently-visible narrow icon-only sidebar on mobile, it doesn't fit the accessibility target-size rule above.
- **No hover-only interactions:** anything currently relying on `:hover` for a state change (e.g. row hover in the ledger) must have a non-hover equivalent or simply not matter on touch (current row-hover background is decorative only — acceptable to silently no-op on touch).

---

## 25. Accessibility Standards (WCAG)

Target: **WCAG 2.1 AA**, formalized here for the first time — no explicit accessibility pass has been done on the shipped frontend yet. Concrete, checkable rules:

- **Color contrast:** `ink` (#1F3A3D) on `paper` (#F1EDE1) and on `paper-raised` (#FAF8F2) both pass AA for body text. `gold-dark` on `paper` passes AA for the small mono labels it's used for. `text-ink/50` and `/40` opacity variants (used extensively for secondary text) must be individually re-checked against AA — reduced-opacity ink is the single biggest contrast risk in the current system and needs a real audit pass, not an assumption.
- **Focus states:** every interactive element (button, link, input, future dropdown/modal) must have a visible `:focus-visible` state — not currently consistently implemented (verified gap: none of the shipped buttons define an explicit focus ring beyond the browser default).
- **Semantic HTML:** forms use real `<label>` elements associated to inputs (currently using placeholder text as the only label in several places — e.g. Login/Register inputs have no `<label>`, only `placeholder` — this is a real, fixable gap, not just a future rule).
- **Keyboard navigation:** the entire bidding flow (a core, time-sensitive interaction) must be fully keyboard-operable — not yet verified.
- **ARIA live regions:** the live bid ledger and outbid notifications update the DOM without any user action — these need `aria-live="polite"` regions so screen reader users are informed of new bids, currently entirely absent.
- **Alt text:** all listing images require meaningful `alt` text (currently using the listing title as `alt`, which is an acceptable baseline, keep it).

---

## 26. Animation Guidelines

One animation exists today: `pulse-once` (a background-color flash on new bid, already shipped). This is the model for all future motion:

- **Duration:** 150–300ms for UI feedback (hover, focus transitions), up to 1.2s only for a "something just changed" confirmation pulse like the existing bid flash — nothing animates longer than that.
- **Easing:** `ease-out` for anything appearing/confirming (matches the existing pulse), `ease-in` for anything dismissing.
- **What earns animation:** state confirmations (bid received, form submitted), presence changes (toast in/out, modal in/out). That's the complete list.
- **What never animates:** page transitions (instant), list re-ordering/re-filtering (instant — animating a re-sorted list of livestock prices could visually imply a false sense of "playfulness" inconsistent with §1), decorative hover lifts/scales on cards (conflicts with §12's flat-card rule).
- **Reduced motion:** all animation must respect `prefers-reduced-motion` — not yet implemented, required before the animation system grows beyond the single existing pulse.

---

## 27. Tailwind CSS Conventions

- **Theme tokens only, no raw hex/arbitrary values in components.** Every color reference in JSX must use a theme-derived class (`text-ink`, `bg-clay-light`) generated from the `@theme` block — never `bg-[#1F3A3D]` inline. This is already the convention in shipped code; formalize it as a lint-enforceable rule (see Migration Plan).
- **No `@apply` proliferation.** Repeated utility strings (the `inputClass` constant pattern already used ad hoc in `CreateListing.jsx`) should graduate into actual React components (§29), not into `@apply`-based custom CSS classes — keeps styling co-located with markup rather than split across two files.
- **Class ordering:** adopt `prettier-plugin-tailwindcss` for automatic, consistent class ordering — currently manual/inconsistent across files.
- **Responsive prefixes:** mobile-first, ascending order (`base sm: md: lg:`) — already the convention, formalize it.
- **Avoid arbitrary values (`w-[137px]`)** except for the rare case of matching an external constraint (e.g. a third-party embed's fixed size) — everything else should trace back to the spacing scale (§5).

---

## 28. shadcn/ui Integration Plan

Recommendation: **adopt shadcn/ui selectively, only for complex interactive primitives that require real accessibility engineering (focus traps, portal rendering, keyboard nav) — not for simple presentational elements that are already correctly hand-built.**

**Adopt shadcn/ui (Radix-based) for:**
- Modal / Dialog (§16) — focus trapping and portal behavior are exactly what Radix solves well, not worth hand-rolling.
- Dropdown Menu (§17, for the rare cases that need one) — same reasoning.
- Toast (§21) — Radix's toast primitive handles stacking/timing/ARIA correctly out of the box.
- Select (only if/when a genuinely rich select is needed — native `<select>` remains default per §17).

**Do NOT adopt shadcn/ui for:**
- Buttons, Inputs, Cards, Badges, Alerts (§9–15) — these are simple enough that the existing hand-built Tailwind components are correct, and shadcn's default visual language (rounded corners, shadow-based cards) actively conflicts with this system's flat/sharp philosophy (§6, §7, §12). Using shadcn here would mean fighting its defaults on every component.

**Integration mechanics:**
- shadcn components are copied into the codebase (not installed as an opaque npm dependency — that's shadcn's actual model), then immediately reskinned: strip default `rounded-md`/shadow classes, replace with this system's tokens (`--color-ink`, sharp corners, `shadow-modal`/`shadow-float` from §7).
- Only Radix primitives that shadcn wraps should be pulled in as real npm dependencies (`@radix-ui/react-dialog`, etc.) — shadcn itself is a code-generation pattern, not a runtime dependency.

---

## 29. Folder Structure for Reusable UI Components

Current state (confirmed in the technical audit): only `components/Header.jsx` exists; every page hand-rolls its own inputs/buttons/errors. Target structure:

```
frontend/src/
├── components/
│   ├── ui/                      # Design-system primitives (this document, implemented)
│   │   ├── Button.jsx
│   │   ├── Input.jsx
│   │   ├── Select.jsx
│   │   ├── FormField.jsx         # label + input + error, composed
│   │   ├── Card.jsx               # "panel" variant from §12
│   │   ├── LedgerRow.jsx          # "ledger row" variant from §12
│   │   ├── Badge.jsx
│   │   ├── Alert.jsx
│   │   ├── Modal.jsx              # shadcn/Radix-backed, see §28
│   │   ├── Dropdown.jsx           # shadcn/Radix-backed, see §28
│   │   ├── Toast.jsx              # shadcn/Radix-backed, see §28
│   │   ├── Skeleton.jsx
│   │   ├── EmptyState.jsx
│   │   └── ErrorState.jsx
│   ├── layout/                   # NEW — structural, not visual-primitive
│   │   ├── Header.jsx             # move existing Header.jsx here
│   │   ├── DashboardShell.jsx     # sidebar + content, §22
│   │   └── PageContainer.jsx      # the max-w-6xl + padding wrapper repeated on every page today
│   └── domain/                   # NEW — composed from ui/, but Farmora-specific
│       ├── ListingCard.jsx        # the ledger-row listing pattern, extracted from Home.jsx
│       ├── HealthBadge.jsx        # Badge.jsx configured for health_status specifically
│       ├── BidLedger.jsx          # extracted from ListingDetail.jsx
│       └── RoleBadge.jsx
├── hooks/                        # NEW — currently mixed into api/
│   ├── useAuctionSocket.js        # moved from api/
│   └── useNotificationSocket.js   # NEW — connects the already-built, currently-unused backend WS
├── utils/                        # NEW
│   ├── parseApiError.js           # kills the 4x-duplicated error-parsing pattern
│   └── formatCurrency.js          # centralizes "Rs {n.toLocaleString()}"
├── api/                          # unchanged — client.js stays here
├── context/                      # unchanged
└── pages/                        # unchanged — pages consume ui/, layout/, domain/, no longer define their own styling
```

---

## 30. Naming Conventions for Reusable Components

- **Component files:** PascalCase, one component per file, filename matches the exported component name exactly (`Button.jsx` exports `Button`) — already the convention, formalize it.
- **`ui/` components:** named for what they *are* (`Button`, `Badge`, `Modal`) — generic, reusable, no Farmora-specific naming.
- **`domain/` components:** named for what they *represent* in the business (`ListingCard`, `HealthBadge`, `BidLedger`) — always composed from `ui/` primitives, never redefine base styling.
- **Variant props:** use a single `variant` prop with string literal values matching this document's section names exactly where possible (`<Button variant="primary">`, `<Alert variant="warning">`) — keeps component APIs traceable back to this spec.
- **Boolean props:** always `is`/`has` prefixed (`isLoading`, `hasError`) — not yet consistent in shipped code (e.g. current pattern is bare `submitting` state, not a component prop, so this mostly applies going forward).
- **Event handler props:** always `onX` (`onDismiss`, `onSubmit`) — standard React convention, formalize as a rule so it doesn't drift.
- **CSS custom properties:** kebab-case, prefixed by category (`--color-*`, `--font-*`), exactly as already established in `index.css` — extend this prefix convention to any new token category (e.g. future `--shadow-*`, `--space-*` if they're promoted from Tailwind defaults into explicit tokens).

---

## Migration Plan

**Principle: additive first, replace second.** At no point does existing business logic (auth flow, bidding validation, API calls) get touched. Every step below only changes *how* markup is styled/composed, never *what* it does. Each phase should ship as its own PR and be independently verifiable against the running app (login still works, bidding still works, etc.) before moving to the next.

### Phase A — Foundation, zero visual risk
1. Formalize the token gaps identified in this doc: add `--color-info`, neutral badge tint, and the shadow scale (§7) to `index.css`. Pure addition — nothing existing references these yet, so nothing can break.
2. Add `prettier-plugin-tailwindcss` and run it once, repo-wide, as its own commit — pure formatting, no visual change, easy to verify via `git diff` showing only class-order changes.
3. Create the `components/ui/`, `components/layout/`, `components/domain/`, `hooks/`, `utils/` folders (§29) — empty scaffolding, no imports change yet.

### Phase B — Extract, don't rewrite
4. Build `Button.jsx`, `Input.jsx`, `FormField.jsx` in `ui/` by **literally copying** the exact classes already used in `Login.jsx`/`Register.jsx`/`CreateListing.jsx` into the new components — zero visual change, because the styling is copied verbatim, not redesigned.
5. Swap each page's raw `<input>`/`<button>` for the new components **one page at a time**, verifying visually after each page. `Login.jsx` first (smallest surface area, easiest to eyeball-verify), then `Register.jsx`, then `CreateListing.jsx`.
6. Extract `parseApiError.js` and `formatCurrency.js` (§29) and swap the duplicated inline logic for the utility call — behavior-identical by construction, since it's the same expression moved to one place.
7. Extract `ListingCard.jsx` from `Home.jsx`'s inline JSX and `BidLedger.jsx` from `ListingDetail.jsx` — same copy-first approach as step 4.

### Phase C — Fill real gaps (net-new UI, not migration)
8. Build `EmptyState.jsx` and `ErrorState.jsx` (§19–20), formalizing the existing Home empty-state pattern and adding the still-missing 404/error-boundary page. This is the first step that adds behavior that doesn't exist today (a 404 page) — flag it clearly as new, not migrated.
9. Build `Skeleton.jsx` and replace the plain "Loading…" strings page by page.
10. Add field-level form validation styling (§11) — this changes user-visible error behavior (errors move from top-of-form to under-field), so this step needs explicit before/after screenshots in its PR for review, unlike the purely mechanical steps above.

### Phase D — New interactive primitives (highest risk, do last)
11. Introduce shadcn/ui + Radix dependencies (§28) for Modal, Dropdown, Toast — these are genuinely new components with no existing equivalent to preserve, so there's no regression risk to existing pages, only integration risk (bundle size, styling overrides) to test in isolation first (a throwaway test route) before using them anywhere real.
12. Wire the notifications WebSocket (`useNotificationSocket.js`, already built server-side, confirmed unused client-side in the technical audit) to the new Toast component — this is the first phase step that adds a *feature* the user will notice, not just restyling, so it should be reviewed and tested as its own change independent of the design-system work.
13. Build `DashboardShell.jsx` and the first real role dashboard (§22) — net-new page, not a migration of anything existing.

### Verification checklist per phase
- Existing auth flow (register/login/logout) still works end to end.
- Existing bid placement + live WebSocket update still works end to end.
- `npm run build` succeeds with zero new warnings.
- No page's Lighthouse accessibility score regresses versus its Phase-A baseline (establish that baseline before Phase B begins).
