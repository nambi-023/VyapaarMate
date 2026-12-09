# PWA (M5–M6): what was built, what was checked, what is not

The PWA is the product surface for phones. The Streamlit desk (`app.py`) is still
served and still works. Both use the same application layer and database.

## Shape

| Part | File | Notes |
| --- | --- | --- |
| Shell | `web/index.html`, `web/app.css`, `web/app.js` | Plain HTML/CSS/ES module. No framework, no build step (D25). |
| Manifest | `web/manifest.webmanifest` | `standalone`, theme `#0b6b4f`, 192/512 PNG and a maskable 512. |
| Service worker | `web/sw.js` | Caches the shell only. It never caches `/api/` and never serves an API response from cache. |
| Icons | `tools/make_icons.py` | Generated from one drawing; no external assets. |
| Server mount | `api/main.py` | `/app` serves `web/`, `/` redirects to `/app/`. Shell is `no-cache`; API is `no-store`. |

Authentication is the M2/M3 one: `POST /api/v1/auth/setup` on first visit,
`POST /api/v1/auth/login`, HttpOnly session cookie, `X-CSRF-Token` on writes,
`Idempotency-Key` on every write. The browser keeps only the cookie and the
language choice.

Offline behaviour is deliberately narrow:

* The shell opens offline from the service worker cache.
* A draft typed while the API is unreachable is stored in `localStorage`
  (`vm_queue_v1`) and shown as **Queued, not sent**.
* Approvals, payments and stock changes are **never** queued. They need the
  server, and the UI says so.
* A queued draft is sent with the same idempotency key it was given, so a retry
  after a timeout cannot create two orders.

## Walkthrough on 9 December 2026

Run on a throwaway database (`VM_DB_PATH=/tmp/vm_pwa.db`, API on port 8601) so
the live shop data was untouched. Chromium through the desktop preview panel at
390 px wide, plus 1280 px for the shell layout.

| Step | Result |
| --- | --- |
| First visit | Setup screen, no default password; owner created, session cookie set |
| Home | Briefing cards for credit (Kumar ₹2,800), low stock (Bru 10 ≤ 12, Surf 8 ≤ 10), today's totals |
| Prepare #1 | "20 packet Parle-G for Ravi Stores", customer selected → ₹500.00, `AWAITING_APPROVAL` |
| Approve #1 | `verified: true`, stock P007 60 → 40, order `COMPLETED`, ledger row |
| Clarification #2 | "2 packet Maggi Noodles" (not in the catalogue) → **Needs answer**, not priced, no stock moved |
| Prepare #3 | "2 Colgate Toothpaste for Ravi Stores" → ₹190.00 |
| Approve #3 | `verified: true`, P009 18 → 16 |
| Inventory | Goods received +20 Bru with note "Supplier bill 4471": 10 → 30, low-stock card cleared |
| Payment (refused) | ₹5,000 against ₹2,800 outstanding → 422 with a plain reason |
| Payment (accepted) | ₹500 → due 2,800 → 2,300, available credit 200 → 700 |
| Customers | Due, limit and available credit match the payment |
| Reports | Revenue ₹690, 22 units, credit out ₹2,300, sales by product P007 20/₹500 and P009 2/₹190 |
| CSV | `sales.csv` and `orders.csv` 200, `text/csv`, rupee columns with the seeded rows |
| Language | Tamil and Hindi change nav, titles, filters, actions, status tags, home briefing and stat labels; product and customer names stay as stored |
| Offline draft | API stopped, "1 Tata Salt" typed → **Queued, not sent**, saved in `localStorage`; API restarted → draft prepared as order #4 with no duplicate |
| Send now | Second queued draft ("2 Sugar") sent with the queue's **Send now** button → order #5 |
| API down at boot | Shell loads from cache and shows **Server unavailable** with **Try again** |
| Service worker | Active and controlling the page; one cache (`vm-shell-v11`), no API entries |

Defects found in this walkthrough, all fixed before this record:

1. Six parallel reads on one SQLite connection produced a spurious 401. The API
   now serialises database access per request (`api/deps.py`), which is the
   honest limit of one file database.
2. `GET /orders` dropped `customer_id`, so every listed order showed
   "Walk-in". Fixed in `repositories.list_orders`, with a test.
3. The order line title showed the whole customer message. It now stores the
   matched product phrase.
4. A completed order disappeared after approval because the default filter is
   "Needs me". The filter switches to "All" after an approval.
5. The stock ledger printed "order #3 · order #3".
6. Hindi showed "₹₹2,300.00" (currency added twice).
7. Switching back to English left translated text because English had no
   dictionary entries. The original English text is now remembered.
8. The queued-draft panel appeared on Home only; it now appears on Ask too.
9. The "Server unavailable" screen had no way to retry.
10. Status tags wrapped mid-word in the order list.

## M8 W1 addition: Delivery and returns

The Delivery screen is live (it was an honest placeholder before). The shell cache
is now `vm-shell-v18`. On a completed order the sheet offers **Dispatch** and
**Record return**.

Checked on a throwaway database (`VM_DB_PATH=/tmp/vm_w1.db`, API on 8604) at one
Chromium viewport:

* Delivery #1 for order #1 was created by the API, then opened in the PWA, marked
  `DELIVERED` with receiver `Ravi`, and the list showed `received by Ravi` and
  `collected ₹50.00` (COD). The history event was written.
* A return on order #2 with quantity 1, reason `customer changed mind` and
  `credit` ₹25 appeared as `Return #1 · CREDIT ₹25.00`; the customer balance fell
  from ₹2,800.00 to ₹2,775.00 on the Customers screen.
* The new reads (`/deliveries`, `/returns`, `/orders/{id}/delivery-summary`)
  returned 200; the console stayed clean.

Screenshot: `docs/ux/20-delivery-w1-390.png`. Full record:
`docs/WORKFLOWS_W1.md`.

Not tested: a real phone, the install prompt, screen reader, or the new sheets at
320 px. The new screen text is English only.

## Limits

* **Not tested on a real phone, tablet, iOS or a screen reader.** The preview
  panel is Chromium on this computer. Install prompts and "Add to Home screen"
  behaviour differ per browser and were not observed.
* No Lighthouse or Web Vitals run, so no performance or accessibility score is
  claimed.
* Translation coverage is partial and unreviewed by a native speaker: navigation,
  titles, filters, primary actions, status labels, home briefing, statistic
  labels and the Ask hint are translated. Sheet forms, inventory sub-lines,
  toasts, the queued-draft panel and the capability detail text remain in
  English.
* Dates use `Intl` for `ta-IN`/`hi-IN`; money always uses the Indian grouping.
* One API process. The per-request database lock makes a second process unsafe
  for writes; that is stated in `docs/M9_READINESS.md`.
* No push notifications, no background sync, no install analytics.
* Voice and photo inputs are disabled buttons with a written reason. They are
  not wired to anything.

## Motion and depth (9 December 2026)

The shell now has one small motion system. It is plain CSS and about 120 lines of
JavaScript, so the app keeps its no-framework, no-build rule (decision D25).

* **Curves:** `--ease-out: cubic-bezier(0.25, 1, 0.5, 1)` for movement and
  `--ease-spring: cubic-bezier(0.34, 1.56, 0.64, 1)` for buttons. Press scales a
  button to 0.95 and the release springs back.
* **Depth:** hard outlines are replaced by a hairline plus two soft shadows. Cards
  lift 3px on hover and the shadow spreads.
* **Sidebar:** items fade and slide right on hover. One green bar slides between
  tabs; it is positioned from the active button, so no animation library is needed.
* **Dashboard:** cards fade up 20px in a 70ms stagger, and the three stat numbers
  count up once from zero. Both are skipped when the page is hidden or the user
  asks for reduced motion, so nothing stays invisible.
* **Ask:** the composer gets a green focus glow, the send button has a shine
  sweep, bubbles spring in from below, and the "Needs answer" tag has a slow halo.
* **Sign in and Settings:** one pill slides between languages, and input fields
  fade in a soft green focus ring.
* All repeated motion uses `transform` and `opacity` only. The existing
  `prefers-reduced-motion` rule still turns every animation off.

Shell cache: `vm-shell-v18`.

## Sign-in splash (9 December 2026)

A successful sign-in now runs one short handoff sequence. It is decorative only
and never holds the session or the data.

1. The login card fades to `opacity: 0` and `scale(.98)` over 0.2s, then hides.
2. The full-screen overlay fades in. JavaScript types "VyapaarMate" one letter
   at a time (65ms) and a CSS cursor blinks next to it.
3. The 3px loading bar fills with `scaleX(0)` → `scaleX(1)` on
   `transform-origin: left`. The bar is 300ms with `--ease-smooth`.
4. At full width the stage gets a `zap` class: `scale(1.05)` and opacity 0 in
   150ms with `ease-in`.
5. The overlay fades out. The sidebar slides in from the left and the dashboard
   cards rise 20px, staggered by 70ms.

The API calls run while the text types, so the dashboard is painted before the
splash clears. If the user asks for reduced motion, the whole sequence is skipped
and the dashboard appears at once. `enterAppWithSplash()` uses `async/await` over
a small `wait(ms)` promise so the order is easy to read.

Shell cache: `vm-shell-v18`.

## Full-width shell (9 December 2026)

The desktop shell was capped at 1040px and centered. On a 1280px screen that
left a 120px gap between the window edge and the sidebar, which read as a stray
beige strip. The shell now fills the window; only the reading column keeps a
760px cap.

* `.shell` has no max-width and no auto margin.
* The sidebar has no left padding. Its content (brand, icons, footer) aligns at
  24px, and each nav button starts 12px from the edge so its hover and active
  background keeps a soft inset.
* The green active bar sits at `left: 1px`, flush with the window edge.
* Below 900px the sidebar is still hidden, the tab bar spans the window, and the
  reading column keeps 16px side padding. No horizontal scroll at 390px.

Shell cache: `vm-shell-v18`.

## Global polish (9 December 2026)

* **Type:** Inter Variable is self-hosted at `web/fonts/InterVariable.woff2`
  (344 KB, OFL) and precached, so offline use keeps the same face. The display
  serif stays for brand headings. Text smoothing is on and headings keep
  `-0.03em` tracking.
* **Texture:** `body::before` lays a fixed SVG fractal-noise grain at 0.035
  opacity, `pointer-events: none`, `z-index: 9999`. The page background has a
  soft radial light from the top left instead of a flat fill.
* **Scrollbars:** 6px, transparent track, thumb fades in while the page is
  hovered. Thin scrollbars in Firefox too.
* **Selection:** light brand green (`#e0f2e9`) with near-black text.
* **Focus:** no browser outline; one soft green `box-shadow` ring on
  `:focus-visible`.
* **Depth:** `--shadow-sm`, `--shadow-md`, `--shadow-lg` and `--shadow-pop`.
  Cards use md, hover uses lg, dialogs and the toast use pop. Borders moved to
  `rgba(20, 32, 28, .075)`.
* The toast, which had no styles before, is now a floating ink pill.

Shell cache: `vm-shell-v19`. The API sets `font/woff2` explicitly because
Windows can report `text/plain` for that extension.
