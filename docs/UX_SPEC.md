# VyapaarMate — UX specification (M4)

Status: proposed, tested as a prototype. No production screen was changed in M4.
Prototype: `prototype/index.html` (static, sample data, no server).
Related: `docs/UX_TEST.md` (walkthrough record), `docs/DECISIONS.md` D25 (frontend
choice), blueprint §10–§12.

## 1. Who this is for

The primary user is a distributor or wholesaler owner in Tamil Nadu. They may be
standing at a counter, holding a phone in one hand, with a customer in front of
them. They may read Tamil more easily than English. They may have a low-cost
Android phone and a weak connection.

The design target is not "an app someone can learn". It is "a task someone can
finish in under a minute without reading a manual".

Secondary users: manager, order operator, warehouse staff, salesperson, delivery
staff, accountant. They see fewer controls, not a different product.

## 2. Principles for every screen

1. One primary action. Everything else is secondary or hidden.
2. Money is always visible as a number, never buried in a sentence.
3. A status is never shown by colour alone; it has a word and an icon.
4. The screen names what it does not know ("stock not checked", "no supplier
   recorded") instead of filling the gap.
5. A draft is labelled **Draft**. An approved order is labelled **Completed**.
   The words are never mixed.
6. The conversation is always reachable, but it is not the only way to do a task.
7. No technical words: no "payload", "sync", "token", "commit", "SLA".
8. Every write confirms what changed, in the user's words.

## 3. Information architecture

Nine areas. Five are primary on a phone; all nine are in the menu.

| Area | The question it answers | Primary action |
| --- | --- | --- |
| Home | What needs me today? | Open the item that needs a decision |
| Ask VyapaarMate | Can I just say what I need? | Send a message |
| Orders | What is waiting, and what happened? | Review / approve |
| Inventory | What is low, and what came in? | Receive stock |
| Customers | Who owes money, and how much? | Record payment |
| Suppliers | What did I order and what is due? | (W4, not built) |
| Delivery | What goes out today? | (W5, not built) |
| Reports | How did the business do? | Change period / export |
| Settings | Who am I, what language, what can I do? | Language, profile |

Navigation:

* Phone: a fixed bottom bar with Home, Ask, Orders, Inventory, Reports. A menu
  button opens a full-height drawer with all nine. The bar never covers content;
  the page has bottom padding equal to its height plus the safe area.
* Tablet and desktop: a fixed left sidebar with all nine, content capped at
  1,040 px. The layout is the same DOM, not a separate desktop product.
* The current area is marked with `aria-current="page"` and a filled background,
  not only a colour change.

## 4. Six core tasks

Each task has a success condition. A screen is not done because it renders.

### T1 — Ask what is short

Owner says or types: "Inniku stock la enna kammiya irukku?"

1. The message appears as the owner wrote it, in its own script.
2. The answer names the items, the count, and the reorder level.
3. Each item offers **Create reorder draft**, which is disabled with a reason
   when no supplier is recorded.
4. Success: the owner can name the short items without opening Inventory.

### T2 — Prepare an order from a message

Owner sends: "20 packet Parle-G for Ravi Stores".

1. A draft card shows customer, product, pack, quantity, unit price, line total,
   stock, credit status, warnings and the total.
2. Every field can be corrected before approval.
3. If the customer is over the credit limit, the card says **On hold** and the
   primary action is **Save draft**, not **Approve**.
4. Success: the owner can check the money without reading a paragraph.

### T3 — Correct a draft, then approve

1. The quantity stepper changes the line total and the credit check immediately.
2. **Approve order** is the only primary action.
3. After approval, the result states what changed (stock before → after), the
   order number, the time, and that it was verified against the database.
4. A cancel path is offered on the completed order, with the stock return stated.
5. Success: the owner can explain afterwards why stock moved.

### T4 — Receive stock

1. Inventory shows low items first, with a reorder level and a shortfall.
2. **Receive stock** asks for quantity and an optional note, with a fixed reason.
3. The stock figure and the ledger row change together; the row says who and when.
4. Success: "why is stock 14?" has an answer on the same screen.

### T5 — Record a payment

1. The customer row shows due, limit and available credit in rupees.
2. **Record payment** asks for amount and method; overpayment is refused with the
   outstanding amount named.
3. The new balance is shown after saving, and a ledger row appears.
4. Success: the owner never has to subtract in their head.

### T6 — Chase an overdue customer

1. Overdue customers are sorted by days late, not by name.
2. **Draft reminder** produces text in Tamil, English and Hindi, as a draft that
   says clearly that nothing was sent.
3. The amount and days are inserted from the record, never retyped by the model.
4. Success: the owner can send the message from their own WhatsApp.

## 5. Conversation result contract

Every prepared order shows these fields, in this order, and never hides one
behind a generated paragraph:

1. Customer (or **Walk-in**).
2. Product name and pack size.
3. Quantity and unit.
4. Unit price and line total.
5. Stock available at the time of the check.
6. Credit status: available amount, or the exact hold reason.
7. Warnings (assumed quantity, pack mismatch, low confidence).
8. Clarification request, if any, with the choices.
9. **Approve** (or **Save draft** when on hold).

Corrections are field-level. Changing the quantity re-runs the money and stock
checks. Changing the product re-runs the price. The original message stays
visible for audit.

## 6. Language

* Interface languages: Tamil (`ta`), English (`en`), Hindi (`hi`).
* The saved preference is used for labels; an incoming message is mirrored when
  the user has no preference.
* The original message is stored and shown unchanged.
* Product names, brand names, customer names, SKUs and numbers are never
  translated. "Parle-G" stays "Parle-G" in every language.
* Numbers use Indian grouping: ₹1,04,500.
* Every message element carries the right `lang` attribute, so a screen reader
  pronounces Tamil as Tamil and English as English.
* Language can be changed at any time from Settings and from the top bar. A
  change applies to new labels, not to messages already sent.

The prototype demonstrates the label switch with 23 keys. A full translation
catalogue and review is part of M5, not this document.

## 7. States that must exist

| State | What the user sees | Rule |
| --- | --- | --- |
| Loading | A skeleton with the shape of the content, max 3 s, then a retry | No spinner on a blank page |
| Empty | What will appear here and the one action that creates it | No "no data" dead end |
| Error | What failed, what is safe, a retry, a trace id | Never a raw exception |
| Offline | "Queued, not sent" on the item, and a count in the header | Never show a queued write as done |
| Degraded AI | "Product matching is degraded; check each line" | Never present a fallback score as real |
| Voice/OCR absent | The button is disabled with the reason and paste is offered | Never fake a transcript |
| Not allowed | The action is absent or disabled with the role named | Server still enforces it |
| Over limit | The amount, the limit and the shortfall | No silent partial approval |

## 8. Accessibility targets (WCAG 2.2 AA)

* Text contrast at least 4.5:1; large text at least 3:1.
* Touch targets at least 44 × 44 px, with 8 px between destructive actions.
* Full keyboard use: skip link, visible 3 px focus ring, logical order, no traps
  except inside a modal dialog, which returns focus on close.
* Form fields have a visible label, not only a placeholder.
* Errors are linked to the field and announced with `aria-live`.
* Status is word + icon + colour.
* Motion respects `prefers-reduced-motion`; nothing flashes more than 3 times.
* Layout works at 200% zoom and at 320 px width without horizontal scrolling.
* Every icon-only button has an accessible name.
* The page has one `h1` per view and landmarks (`header`, `nav`, `main`).

## 9. Performance budgets

Measured on the prototype, then enforced in M5:

| Budget | Target |
| --- | --- |
| Initial JavaScript, gzip | under 50 KB |
| HTML + CSS, gzip | under 100 KB |
| Third-party requests on first load | 0 |
| First contentful paint, mid-range Android on 3G | under 2.5 s |
| Interaction to next paint | under 200 ms |
| API read p95 (local) | under 300 ms |
| Conversation result (draft prepared) | under 3 s, with progress shown |

## 10. Screen notes

**Home.** A dated greeting, then at most three brief items: money at risk, stock
at risk, a decision waiting. Each item has one link and, where useful, one draft
action. Totals are below, not above, the work.

**Ask.** The composer is at the bottom, above the keyboard. Example prompts are
chips, not placeholder text. The transcript starts with one short line that says
what the assistant can do. Voice and photo buttons are visible but disabled with
a reason, so the user is not left wondering.

**Orders.** Status chips filter the list; the default is "Needs me". Each row
shows customer, total, time and status. Opening a row shows lines, timeline and
the bill/cancel actions. The button label matches the state: Review, Approve,
Cancel, Download bill.

**Inventory.** Low items first, with "10 left · reorder at 12". The receive form
uses a stepper and a fixed reason list. The ledger below is the proof, not a
separate report.

**Customers.** Due, limit and available credit on one line. Overdue days are
shown, not just a balance. Statement and reminder are on the row.

**Reports.** Period first (today / 7 days / 30 days), then revenue, orders,
stock value, credit outstanding. One simple bar chart; no pie charts.

**Settings.** Language, profile, role and what the role allows. Sign out is a
quiet action, not a primary one.

## 11. What the prototype does not cover

* Real data, authentication, persistence or network calls.
* Suppliers and delivery screens beyond an honest "not in this version" state.
* Full Tamil and Hindi translation review.
* Offline queue behaviour beyond a labelled example.
* Real device testing on a low-cost Android phone.
* Five distributor participants. None were available; `UX_TEST.md` records this
  as an expert walkthrough, not user testing.

## 12. Open founder decisions

1. Should the default language follow the phone, the business, or the last use?
2. Does a manager approve credit holds, or only the owner?
3. Is the mobile bottom bar the right five? Reports could yield to Customers.
4. Is partial approval (fewer units than asked) allowed at the review step?
5. Which single task must be fastest: new order, payment, or stock receipt?

## 13. Acceptance checklist for M5

- [ ] The six tasks are reachable in three taps or fewer from Home.
- [ ] Every prepared order shows all nine fields from §5.
- [ ] Every write shows a confirmed before/after value.
- [ ] Keyboard-only completion of T2 and T3.
- [ ] 320 px and 200% zoom with no horizontal scroll.
- [ ] Lighthouse accessibility at least 95 on the PWA shell.
- [ ] Initial JS under 50 KB gzip with zero third-party requests.
- [ ] Empty, error and offline states exist for every area.
- [ ] ta/en/hi labels reviewed by a speaker before release.
