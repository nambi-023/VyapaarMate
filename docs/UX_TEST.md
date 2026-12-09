# VyapaarMate — UX walkthrough record (M4)

Date: 9 December 2026.
Build: `prototype/` only. No production screen was changed in M4.
Specification: `docs/UX_SPEC.md`.
Frontend decision: `docs/DECISIONS.md` D25.

## 1. Method, stated plainly

No distributor or shop owner was available for this pass. This is an **expert
walkthrough by the agent**, not usability testing with users. It is recorded
because the plan allows an expert review when no participants are available, and
because a prototype that nobody opened cannot support the M5 decision.

What was done:

* Served `prototype/` on `http://127.0.0.1:8610/` (`python -m http.server`).
* Opened it in the local Chromium browser at 390 × 844, 320 × 700 and 1280 × 800.
* Ran the six core tasks from the specification end to end.
* Read the accessibility tree, the console, the network list, computed contrast
  and computed touch-target sizes.
* Checked keyboard entry (skip link, tab order start), dialog Escape and focus
  return, and the 320 px layout.

What this method cannot show: whether a real shop owner understands the words,
whether the tasks are fast with a customer waiting, or how the screen behaves on
a low-cost Android phone with a soft keyboard. Those remain open.

## 2. The six tasks

| # | Task | What was done | Result | Evidence |
| --- | --- | --- | --- | --- |
| T1 | Ask what is short | Ran the Tamil prompt `Inniku stock la enna kammiya irukku?` from the example chip | **Pass.** The reply names Bru (10 left, reorder at 12) and Surf Excel (8 left, reorder at 10), and says the answer comes from the stock ledger. **Create reorder draft** is present but disabled with the reason "No supplier is recorded". | `docs/ux/19-ask-low-stock-390.png` |
| T2 | Prepare an order from a message | Ran `20 packet Parle-G for Ravi Stores` | **Pass.** Draft shows product, 250 g pack, 20, ₹25.00, line ₹500.00, 60 in stock, ₹4,500 left on the ₹5,000 limit, customer selector and total. The stepper changed the line to 21 / ₹525.00 / ₹4,475 left in the same view. | `docs/ux/02-draft-390.png` |
| T2a | Credit hold | Changed the customer on the same draft to Kumar Provision (limit ₹3,000, due ₹2,800) | **Pass.** The card says "Over limit by ₹300.00", shows the hold reason, and the primary action becomes **Save draft**, not **Approve**. Saving produced draft #1045 with the reason and "Stock did not move"; the order appeared under **Needs me**. | `docs/ux/03-credit-hold-390.png` |
| T3 | Approve, with a verified result | Approved the 20 × Parle-G draft for Ravi Stores | **Pass.** Result states order #1043, ₹500.00, stock 60 → 40, that the value was re-read after the write (simulated), and that this is a prototype result. Orders then listed #1043 at the top. | `docs/ux/12-approved-390.png` |
| T4 | Receive stock | Bru 10 → **Receive** → quantity 10, reason "Goods received", note "Bill 221" | **Pass.** Stock became 20, the low-stock list dropped Bru, and the ledger row reads `+10 × Bru Instant Coffee 100g · restock · Bill 221 · 20 now`. | `docs/ux/07-inventory-390.png`, `docs/ux/08-receive-stock-sheet-390.png` |
| T5 | Record a payment | Kumar Provision → **Record** → tried ₹3,000, then ₹500 | **Pass.** ₹3,000 was refused: "That is more than the ₹2,800.00 outstanding. Record at most ₹2,800.00." ₹500 was saved, the balance became ₹2,300.00 and available credit ₹700.00. | `docs/ux/10-customers-390.png`, `docs/ux/11-payment-overpay-error-390.png` |
| T6 | Chase an overdue customer | Ran `Show overdue customers`, opened **Draft reminder**, switched TA → EN → HI, copied | **Pass.** Kumar Provision is listed at 34 days. The draft names the amount and days from the record in all three languages. The sheet says "Draft · nothing is sent". The copy action confirmed with a toast. | `docs/ux/05-reminder-tamil-390.png`, `docs/ux/06-reminder-english-390.png` |

Other screens were opened and read: Home, the menu drawer, Orders filters, the
statement sheet, Settings, and the Tamil interface. See `docs/ux/09-drawer-390.png`,
`docs/ux/13-orders-390.png`, `docs/ux/14-settings-390.png`,
`docs/ux/15-settings-tamil-390.png`.

## 3. Problems found and fixed during this pass

The walkthrough changed the prototype. Each item below was seen, fixed, and seen
again.

| Problem | Fix |
| --- | --- |
| On a phone, the composer covered the end of the last reply | The composer now sits after the chat below 900 px, and the page scrolls to the end after a reply |
| The example chips and the order filters ran off the screen | Both rows wrap |
| The Orders list did not show a new order after approval | Approval and cancellation re-render the list; the active filter is kept |
| The customer rows squeezed the name into two lines and stacked three buttons | On phones the actions sit under the text; **Record** is hidden when the balance is zero |
| The menu opened as a bottom sheet | It is a full-height left drawer on phones |
| The language control was 36 px tall | 44 px |
| The screen title stayed in English when the language changed | Titles use the same label table as the navigation |
| An over-limit draft had no primary action | It now offers **Save draft**, as the specification requires |
| The prototype result said "verified against the database" | It says the value was re-read after a simulated write, and that no database was written |
| Orders opened on "All" | It opens on **Needs me** (awaiting + on hold), as the specification says |
| A missing favicon produced two console 404s | A data icon removes the request; the console is clean |
| Example and filter chips were 40 px tall | 44 px, measured again on the Ask and Orders screens |

## 4. Measurements

Taken on the final build.

| Measure | Result |
| --- | --- |
| HTML, gzip | 4.2 KB |
| CSS, gzip | 3.9 KB |
| JavaScript, gzip | 9.7 KB |
| Total initial payload, gzip | **17.8 KB** (budget: JS under 50 KB, HTML+CSS under 100 KB) |
| Third-party requests on first load | **0** |
| Console errors | **0** |
| Horizontal scroll at 320 px | **None** (`scrollWidth` 305 = `clientWidth` 305) |
| Interactive controls under 44 px | **0** after the language-chip and filter-chip fixes |
| Text contrast, sampled | 5.32:1 to 6.50:1 on muted text, tags, tabs, hint, primary button and prototype chip |
| Focus | Skip link appears at 12 px with a visible ring; Escape closes a sheet and returns focus to the **Receive** button that opened it |
| Current area | `aria-current="page"` on the side nav and bottom tab |
| Language | `html[lang]` follows the interface language; the reminder draft carries its own `lang` |

The contrast sample is not a full audit. A Lighthouse or axe run on the M5 shell
is still required.

## 5. What the prototype does not prove

* **No backend.** All data is sample data in `app.js`. The "re-read" and "verified"
  wording is simulated. Approvals, payments, stock and drafts vanish on reload.
* **No real users.** No distributor tried the tasks; no Tamil or Hindi speaker
  reviewed the wording.
* **No real device.** Only Chromium at three viewport sizes. The soft keyboard,
  thumb reach, glare and slow network were not tested.
* **No screen reader.** The accessibility tree and attributes were read, but
  VoiceOver, TalkBack or NVDA were not run.
* **Partial keyboard pass.** The skip link and dialog focus were checked; a full
  keyboard-only run of T2 and T3 was not.
* **Some controls were not exercised.** Cancel order, the bill preview and the
  statement were not opened. The empty-order state was not reached because every
  filter had rows. Report period chips are static.
* **Suppliers and Delivery** are honest placeholders. No supplier, purchase order
  or delivery record exists in the product yet.

## 6. Findings that belong to M5

1. Full translation catalogue for ta/en/hi and a review by a speaker. The
   prototype translates navigation and titles only; body copy stays English.
2. Decide the composer position with the Android keyboard open. The phone layout
   has no fixed composer, which is safe but slower for a second message.
3. One primary action per screen is mostly true, except Home, where three cards
   each offer a primary and a secondary button.
4. The bottom bar has five areas. Test whether Customers should replace Reports.
5. The empty, error and offline states in the specification are not built yet.
6. Wire the existing API (`/api/v1`) and keep the same screens. The views call
   functions, so the change is a data layer, not a rewrite.
