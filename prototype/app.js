/* VyapaarMate prototype. No network, no storage, no framework. */
const INR = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
});
const inr = (minor) => INR.format(minor / 100);
const esc = (value) =>
  String(value).replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));

const I18N = {
  en: {
    "nav.home": "Home", "nav.ask": "Ask", "nav.orders": "Orders",
    "nav.inventory": "Inventory", "nav.customers": "Customers",
    "nav.suppliers": "Suppliers", "nav.delivery": "Delivery",
    "nav.reports": "Reports", "nav.settings": "Settings",
    "view.home": "Home", "view.ask": "Ask VyapaarMate", "view.orders": "Orders",
    "view.inventory": "Inventory", "view.customers": "Customers",
    "view.suppliers": "Suppliers", "view.delivery": "Delivery",
    "view.reports": "Reports", "view.settings": "Settings",
    "action.send": "Send", "action.approve": "Approve order",
    "action.discard": "Discard", "action.receive": "Receive stock",
    "action.payment": "Record payment",
  },
  ta: {
    "nav.home": "முகப்பு", "nav.ask": "கேளுங்கள்", "nav.orders": "ஆர்டர்கள்",
    "nav.inventory": "இருப்பு", "nav.customers": "வாடிக்கையாளர்",
    "nav.suppliers": "சப்ளையர்", "nav.delivery": "டெலிவரி",
    "nav.reports": "அறிக்கைகள்", "nav.settings": "அமைப்புகள்",
    "view.home": "முகப்பு", "view.ask": "வியாபார்மேட்டைக் கேளுங்கள்", "view.orders": "ஆர்டர்கள்",
    "view.inventory": "இருப்பு", "view.customers": "வாடிக்கையாளர்",
    "view.suppliers": "சப்ளையர்", "view.delivery": "டெலிவரி",
    "view.reports": "அறிக்கைகள்", "view.settings": "அமைப்புகள்",
    "action.send": "அனுப்பு", "action.approve": "ஆர்டரை அனுமதி",
    "action.discard": "விடு", "action.receive": "இருப்பு சேர்",
    "action.payment": "பணம் பதிவு",
  },
  hi: {
    "nav.home": "होम", "nav.ask": "पूछें", "nav.orders": "ऑर्डर",
    "nav.inventory": "स्टॉक", "nav.customers": "ग्राहक",
    "nav.suppliers": "सप्लायर", "nav.delivery": "डिलीवरी",
    "nav.reports": "रिपोर्ट", "nav.settings": "सेटिंग",
    "view.home": "होम", "view.ask": "व्यापारमेट से पूछें", "view.orders": "ऑर्डर",
    "view.inventory": "स्टॉक", "view.customers": "ग्राहक",
    "view.suppliers": "सप्लायर", "view.delivery": "डिलीवरी",
    "view.reports": "रिपोर्ट", "view.settings": "सेटिंग",
    "action.send": "भेजें", "action.approve": "ऑर्डर मंजूर करें",
    "action.discard": "छोड़ें", "action.receive": "स्टॉक जोड़ें",
    "action.payment": "भुगतान दर्ज करें",
  },
};

const state = {
  view: "home",
  lang: "en",
  filter: "mine",
  stock: [
    { sku: "P007", name: "Parle-G Biscuits 250g", pack: "250 g", price: 2500, qty: 60 },
    { sku: "P001", name: "Aashirvaad Wheat Flour 5kg", pack: "5 kg", price: 26000, qty: 19 },
    { sku: "P008", name: "Bru Instant Coffee 100g", pack: "100 g", price: 12500, qty: 10, reorder: 12 },
    { sku: "P010", name: "Surf Excel Detergent 1kg", pack: "1 kg", price: 21000, qty: 8, reorder: 10 },
    { sku: "P006", name: "Sugar 1kg", pack: "1 kg", price: 4500, qty: 40 },
  ],
  customers: [
    { key: "C001", name: "Ravi Stores", due: 0, limit: 500000, days: 0, lang: "ta-en" },
    { key: "C002", name: "Kumar Provision", due: 280000, limit: 300000, days: 34, lang: "ta" },
    { key: "C003", name: "Anand General Store", due: 0, limit: 0, days: 0, lang: "en" },
  ],
  orders: [
    { id: 1042, customer: "Ravi Stores", status: "awaiting", total: 50000, when: "09:12", lines: [{ name: "Parle-G 250g", qty: 20, price: 2500 }] },
    { id: 1041, customer: "Kumar Provision", status: "completed", total: 78000, when: "Yesterday 18:04", lines: [{ name: "Aashirvaad Atta 5kg", qty: 3, price: 26000 }] },
    { id: 1040, customer: "Kumar Provision", status: "hold", total: 25000, when: "Yesterday 17:40", note: "₹2,800 unpaid", lines: [{ name: "Bru Coffee 100g", qty: 2, price: 12500 }] },
  ],
  ledger: [
    { when: "Today 08:40", sku: "P008", delta: -2, reason: "damage", note: "Torn packs" },
    { when: "Yesterday 18:12", sku: "P007", delta: 24, reason: "restock", note: "Bill 118" },
  ],
};

const STATUS = {
  awaiting: ["Needs approval", "amber"],
  hold: ["On hold", "red"],
  completed: ["Completed", "green"],
  cancelled: ["Cancelled", ""],
};

const drafts = new Map();
let draftSeq = 0;

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

function product(sku) {
  return state.stock.find((row) => row.sku === sku);
}
function customer(key) {
  return state.customers.find((row) => row.key === key);
}
function lowStock() {
  return state.stock.filter((row) => row.reorder && row.qty <= row.reorder);
}

/* ---------------------------------------------------------------- navigation */
const sideNav = $(".side-nav");
const drawer = $("#drawer");
const sheet = $("#sheet");
const chat = $("#chat");
const toastEl = $("#toast");
let toastTimer;

function toast(message) {
  toastEl.textContent = message;
  toastEl.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toastEl.hidden = true; }, 3600);
}

function setTitle() {
  const key = `view.${state.view}`;
  $("#topbar-title").textContent = I18N[state.lang][key] || key;
  document.title = `VyapaarMate — ${I18N.en[key] || state.view}`;
}

function syncNav() {
  // Only real navigation carries aria-current; quick links inside a screen do not.
  $$(".nav-btn, .tab").forEach((el) => {
    if (el.dataset.go === state.view) el.setAttribute("aria-current", "page");
    else el.removeAttribute("aria-current");
  });
}

function go(view, { focus = true } = {}) {
  state.view = view;
  $$(".view").forEach((section) => {
    section.hidden = section.dataset.view !== view;
  });
  syncNav();
  setTitle();
  if (view === "orders") renderOrders();
  if (view === "inventory") renderInventory();
  if (view === "customers") renderCustomers();
  if (drawer.open) drawer.close();
  if (focus) {
    const main = $("#main");
    main.focus({ preventScroll: true });
    window.scrollTo({ top: 0, behavior: "instant" in window ? "instant" : "auto" });
  }
}

/* ------------------------------------------------------------------ language */
function setLang(lang) {
  state.lang = lang;
  document.documentElement.lang = lang;
  $$("[data-i18n]").forEach((el) => {
    const value = I18N[lang][el.dataset.i18n];
    if (value) el.textContent = value;
  });
  // Screen titles are labels too; body copy stays in English on purpose.
  $$(".view").forEach((section) => {
    const label = I18N[lang][`view.${section.dataset.view}`];
    if (!label) return;
    const heading = section.querySelector("h1");
    if (heading) heading.textContent = label;
  });
  $$("[data-lang]").forEach((button) => {
    button.setAttribute("aria-checked", button.dataset.lang === lang ? "true" : "false");
  });
  $("#lang-chip").textContent = lang.toUpperCase();
  setTitle();
}

/* ----------------------------------------------------------------------- chat */
function scrollToEnd() {
  window.scrollTo(0, document.body.scrollHeight);
}

function addMessage(html, who = "bot") {
  const el = document.createElement("article");
  el.className = `msg ${who}`;
  el.innerHTML = html;
  chat.append(el);
  scrollToEnd();
  return el;
}

function lowStockReply() {
  const rows = lowStock()
    .map((row) => `<li><strong>${esc(row.name)}</strong> — ${row.qty} left, reorder at ${row.reorder}</li>`)
    .join("");
  addMessage(`
    <p class="tag amber">Answer</p>
    <h3>Two items are below reorder level</h3>
    <ul class="facts-list">${rows}</ul>
    <div class="row">
      <button class="btn" data-go="inventory">Open inventory</button>
      <button class="btn ghost" disabled title="No supplier is recorded for these items">Create reorder draft</button>
    </div>
    <p class="meta">From the stock ledger. No supplier is recorded, so a purchase draft cannot be prepared yet.</p>
  `);
}

function overdueReply() {
  const overdue = state.customers.filter((row) => row.due > 0).sort((a, b) => b.days - a.days);
  if (!overdue.length) {
    addMessage(`<p class="tag green">Answer</p><h3>No customer is overdue</h3><p class="muted">All balances are clear today.</p>`);
    return;
  }
  const rows = overdue
    .map(
      (row) => `<li><strong>${esc(row.name)}</strong> — ${inr(row.due)}, ${row.days} days
        <button class="link-btn" data-reminder="${row.key}">Draft reminder</button></li>`
    )
    .join("");
  addMessage(`
    <p class="tag red">Credit</p>
    <h3>${overdue.length} customer is overdue</h3>
    <ul class="facts-list">${rows}</ul>
    <p class="meta">Sorted by days late. Amounts come from the customer record.</p>
  `);
}

function clarifyPackReply() {
  addMessage(`
    <p class="tag">Pack check</p>
    <h3>Aashirvaad Wheat Flour comes in a 5 kg pack</h3>
    <p>You asked for 1. Is that 1 × 5 kg pack?</p>
    <div class="row">
      <button class="btn primary" data-pack="5kg">Yes, 5 kg</button>
      <button class="btn ghost" data-pack="other">No, a different pack</button>
    </div>
    <p class="meta">I will not guess a pack size. The order stays a draft until you choose.</p>
  `);
}

function orderDraft(customerKey, sku = "P007", qty = 20) {
  draftSeq += 1;
  const id = `d${draftSeq}`;
  const wrap = addMessage("", "bot draft-wrap");
  wrap.dataset.draftId = id;
  drafts.set(id, { customerKey, sku, qty });
  paintDraft(wrap, drafts.get(id));
  scrollToEnd();
}

function paintDraft(root, draft) {
  const p = product(draft.sku);
  const c = customer(draft.customerKey);
  const line = p.price * draft.qty;
  const available = c.limit > 0 ? Math.max(0, c.limit - c.due) : 0;
  const over = c.limit > 0 && line > available;
  const hold = over || draft.qty > p.qty;
  const holdReason = draft.qty > p.qty
    ? `Only ${p.qty} in stock; ${draft.qty} requested`
    : `Over the credit limit by ${inr(line - available)}`;
  const stockWord = draft.qty > p.qty ? `Only ${p.qty} in stock` : `${p.qty} available`;
  const credit =
    c.limit === 0
      ? "Cash only"
      : over
      ? `Over limit by ${inr(line - available)}`
      : `${inr(available - line)} left after this order`;

  const options = state.customers
    .map(
      (row) =>
        `<option value="${row.key}" ${row.key === draft.customerKey ? "selected" : ""}>${esc(row.name)}</option>`
    )
    .join("");

  root.innerHTML = `
    <p class="tag">Draft</p>
    <div class="line-item">
      <div>
        <div class="name">${esc(p.name)}</div>
        <div class="sub">${esc(p.pack)} pack · ${p.sku}</div>
        <div class="stepper">
          <button type="button" data-step data-dir="-1" aria-label="One less">−</button>
          <output aria-label="Quantity">${draft.qty}</output>
          <button type="button" data-step data-dir="1" aria-label="One more">+</button>
        </div>
      </div>
      <div class="money">${inr(p.price)}<strong>${inr(line)}</strong></div>
    </div>
    <div class="facts">
      <div><dt>Stock</dt><dd class="${draft.qty > p.qty ? "warn" : "ok"}">${stockWord}</dd></div>
      <div><dt>Credit</dt><dd class="${over ? "warn" : "ok"}">${credit}</dd></div>
    </div>
    ${over ? `<p class="note bad">On hold: ${esc(c.name)} has ${inr(c.due)} unpaid and a limit of ${inr(c.limit)}. The order can be saved but not approved.</p>` : ""}
    ${draft.qty > p.qty ? `<p class="note bad">On hold: the customer asked for ${draft.qty}, but only ${p.qty} are in stock.</p>` : ""}
    <label class="field" style="margin-top:12px">Customer
      <select data-draft-customer>${options}</select>
    </label>
    <div class="total"><span>Total</span><strong>${inr(line)}</strong></div>
    <div class="row">
      ${hold
        ? `<button class="btn primary" data-save-draft data-reason="${esc(holdReason)}">Save draft</button>`
        : `<button class="btn primary" data-approve>Approve order</button>`}
      <button class="btn ghost" data-discard>Discard</button>
    </div>
    <p class="meta">${hold ? "The draft can be saved, but not approved until the hold is cleared." : "Approval moves stock. A completed order can be cancelled with a stock return."}</p>
  `;
}

function approveDraft(root, draft) {
  const p = product(draft.sku);
  const c = customer(draft.customerKey);
  const before = p.qty;
  p.qty = Math.max(0, p.qty - draft.qty);
  state.orders.unshift({
    id: 1043,
    customer: c.name,
    status: "completed",
    total: p.price * draft.qty,
    when: "Just now",
    lines: [{ name: p.name, qty: draft.qty, price: p.price }],
  });
  state.ledger.unshift({
    when: "Just now",
    sku: p.sku,
    delta: -draft.qty,
    reason: "sale",
    note: "order #1043",
  });
  root.classList.add("ok-wrap");
  root.innerHTML = `
    <article class="ok-card card">
      <span class="check" aria-hidden="true"><svg class="ic"><use href="#i-check"/></svg></span>
      <h3>Order #1043 completed</h3>
      <p>${esc(c.name)} · ${draft.qty} × ${esc(p.name)} · ${inr(p.price * draft.qty)}</p>
      <p class="muted">Stock ${before} → ${p.qty}. Re-read after the write (simulated).</p>
      <p class="mono">order.approved · owner@local · just now</p>
      <p class="hint">Prototype: sample result. No database was written.</p>
      <button class="btn ghost" data-cancel-order data-sku="${p.sku}" data-qty="${draft.qty}" data-before="${before}">Cancel order and return stock</button>
    </article>
  `;
  renderInventory();
  renderOrders();
  scrollToEnd();
}

function replyTo(text) {
  const t = text.toLowerCase();
  if (/kammiya|கம்மி|stock.*(short|low)|shortage/.test(t)) return lowStockReply();
  if (/overdue|unpaid|பாக்கி|बकाया/.test(t)) return overdueReply();
  if (/aashirvaad/.test(t)) return clarifyPackReply();
  if (/parle/.test(t)) return orderDraft("C001");
  addMessage(`
    <p>I understood a message, but not a task I can prepare from it.</p>
    <p class="muted">I can prepare an order, check low stock, show unpaid customers, or draft a reminder. Try one of the examples above.</p>
    <p class="meta">Nothing was created. An unrecognised message never becomes an order.</p>
  `);
}

/* --------------------------------------------------------------------- orders */
function renderOrders(filter = state.filter || "all") {
  const list = $("#order-list");
  if (!list) return;
  const rows = state.orders.filter((order) => {
    if (filter === "all") return true;
    if (filter === "mine") return order.status === "awaiting" || order.status === "hold";
    return order.status === filter;
  });
  list.innerHTML = rows.length
    ? rows
        .map((order) => {
          const [label, tone] = STATUS[order.status] || [order.status, ""];
          return `
            <div class="row-card">
              <div>
                <strong>#${order.id} · ${esc(order.customer)}</strong>
                <p class="muted">${esc(order.when)} · ${order.lines.length} line${order.lines.length === 1 ? "" : "s"}</p>
              </div>
              <div class="end">
                <p class="tag ${tone}">${label}</p>
                <p><strong>${inr(order.total)}</strong></p>
                <button class="btn ghost" data-order="${order.id}">View</button>
              </div>
            </div>`;
        })
        .join("")
    : `<div class="card empty"><h2>No orders here</h2><p class="muted">Change the filter, or ask for a new order.</p><button class="btn" data-go="ask">Ask VyapaarMate</button></div>`;
}

function openOrder(id) {
  const order = state.orders.find((row) => row.id === Number(id));
  if (!order) return;
  const [label] = STATUS[order.status] || [order.status];
  const lines = order.lines
    .map(
      (line) =>
        `<div class="line-item"><div><div class="name">${esc(line.name)}</div><div class="sub">${line.qty} × ${inr(line.price)}</div></div><div class="money"><strong>${inr(line.qty * line.price)}</strong></div></div>`
    )
    .join("");
  openSheet(
    `Order #${order.id}`,
    `<p class="tag">${label}</p>
     <p class="muted">${esc(order.customer)} · ${esc(order.when)}</p>
     ${lines}
     <div class="total"><span>Total</span><strong>${inr(order.total)}</strong></div>
     ${order.note ? `<p class="note bad">${esc(order.note)}</p>` : ""}
     <div class="row">
       <button class="btn" data-bill="${order.id}">Bill preview</button>
       <button class="btn ghost" data-close>Close</button>
     </div>
     <p class="hint">A completed order is not a delivered order. Delivery arrives in W5.</p>`
  );
}

function billPreview(id) {
  const order = state.orders.find((row) => row.id === Number(id));
  if (!order) return;
  const lines = order.lines
    .map((line) => `<tr><td>${esc(line.name)}</td><td>${line.qty}</td><td>${inr(line.price)}</td><td>${inr(line.qty * line.price)}</td></tr>`)
    .join("");
  openSheet(
    `Bill #${order.id}`,
    `<p class="muted">${esc(order.customer)} · ${esc(order.when)}</p>
     <table class="bill"><thead><tr><th>Item</th><th>Qty</th><th>Rate</th><th>Amount</th></tr></thead><tbody>${lines}</tbody></table>
     <div class="total"><span>Total</span><strong>${inr(order.total)}</strong></div>
     <p class="hint">Local bill preview. This is not a GST invoice and no tax is computed.</p>
     <button class="btn" data-close>Close</button>`
  );
}

/* ------------------------------------------------------------------ inventory */
function renderInventory() {
  const list = $("#stock-list");
  if (!list) return;
  const rows = [...state.stock].sort((a, b) => {
    const al = a.reorder && a.qty <= a.reorder ? 0 : 1;
    const bl = b.reorder && b.qty <= b.reorder ? 0 : 1;
    return al - bl || a.name.localeCompare(b.name);
  });
  list.innerHTML = rows
    .map((row) => {
      const low = row.reorder && row.qty <= row.reorder;
      return `
        <div class="row-card">
          <div>
            <strong>${esc(row.name)}</strong>
            <p class="muted">${esc(row.pack)} · ${row.sku}${row.reorder ? ` · reorder at ${row.reorder}` : ""}</p>
          </div>
          <div class="end">
            <p class="tag ${low ? "amber" : ""}">${row.qty} left</p>
            <button class="btn ghost" data-stock="${row.sku}">Receive</button>
          </div>
        </div>`;
    })
    .join("");

  const ledger = $("#ledger-list");
  if (ledger) {
    ledger.innerHTML = state.ledger
      .slice(0, 5)
      .map((row) => {
        const rowProduct = product(row.sku);
        return `<div class="row-card"><div><strong>${row.delta > 0 ? "+" : ""}${row.delta} × ${esc(rowProduct ? rowProduct.name : row.sku)}</strong><p class="muted">${esc(row.when)} · ${esc(row.reason)}${row.note ? ` · ${esc(row.note)}` : ""}</p></div><span class="muted">${rowProduct ? rowProduct.qty : "—"} now</span></div>`;
      })
      .join("");
  }
}

function stockSheet(sku) {
  const row = product(sku);
  openSheet(
    `Receive stock`,
    `<p class="muted">${esc(row.name)} · ${row.qty} in stock</p>
     <form class="sheet-form" data-form="stock" data-sku="${sku}">
       <label class="field">Quantity
         <input type="number" name="qty" value="10" min="1" max="999" required>
       </label>
       <label class="field">Reason
         <select name="reason">
           <option value="restock">Goods received</option>
           <option value="damage">Damaged</option>
           <option value="return">Customer return</option>
         </select>
       </label>
       <label class="field">Note (optional)
         <input name="note" maxlength="80" placeholder="Supplier bill number">
       </label>
       <button class="btn primary" type="submit">Save movement</button>
       <p class="hint">Every change writes a ledger row with a balance.</p>
     </form>`
  );
}

/* ------------------------------------------------------------------ customers */
function renderCustomers() {
  const list = $("#customer-list");
  if (!list) return;
  list.innerHTML = state.customers
    .map((row) => {
      const available = row.limit > 0 ? Math.max(0, row.limit - row.due) : 0;
      return `
        <div class="row-card">
          <div>
            <strong>${esc(row.name)}</strong>
            <p class="muted">${row.limit === 0 ? "Cash only" : `Limit ${inr(row.limit)} · ${inr(available)} available`}</p>
            <p>${row.due > 0 ? `<span class="tag red">${inr(row.due)} due · ${row.days} days</span>` : `<span class="tag green">No balance</span>`}</p>
          </div>
          <div class="end">
            ${row.due > 0 ? `<button class="btn ghost" data-pay="${row.key}">Record</button>` : ""}
            <button class="btn ghost" data-statement="${row.key}">Statement</button>
            ${row.due > 0 ? `<button class="btn ghost" data-reminder="${row.key}">Remind</button>` : ""}
          </div>
        </div>`;
    })
    .join("");
}

function paymentSheet(key) {
  const row = customer(key);
  openSheet(
    "Record payment",
    `<p class="muted">${esc(row.name)} · ${inr(row.due)} outstanding</p>
     <form class="sheet-form" data-form="payment" data-key="${key}">
       <label class="field">Amount in ₹
         <input type="number" name="amount" min="1" step="1" value="${Math.min(500, Math.round(row.due / 100)) || 500}" required>
       </label>
       <label class="field">Method
         <select name="method">
           <option value="cash">Cash</option>
           <option value="upi">UPI</option>
           <option value="bank">Bank</option>
           <option value="cheque">Cheque</option>
         </select>
       </label>
       <p class="note" id="pay-error" role="alert" hidden></p>
       <button class="btn primary" type="submit">Save payment</button>
       <p class="hint">Overpayment is refused. The new balance is shown after saving.</p>
     </form>`
  );
}

function statementSheet(key) {
  const row = customer(key);
  if (!row.due) {
    openSheet("Statement", `<h3>${esc(row.name)}</h3><p class="muted">No outstanding balance.</p><button class="btn" data-close>Close</button>`);
    return;
  }
  openSheet(
    `Statement · ${row.name}`,
    `<table class="bill"><thead><tr><th>Date</th><th>Entry</th><th>Amount</th></tr></thead>
     <tbody>
       <tr><td>01 Dec</td><td>Invoice #1032</td><td>${inr(120000)}</td></tr>
       <tr><td>05 Dec</td><td>Payment · UPI</td><td>−${inr(50000)}</td></tr>
       <tr><td>09 Dec</td><td>Invoice #1042</td><td>${inr(210000)}</td></tr>
     </tbody></table>
     <div class="total"><span>Balance</span><strong>${inr(row.due)}</strong></div>
     <p class="hint">Sample entries in this prototype. The build reads the real ledger.</p>
     <div class="row"><button class="btn" data-reminder="${row.key}">Draft reminder</button><button class="btn ghost" data-close>Close</button></div>`
  );
}

const REMINDERS = {
  ta: (name, amount, days) => `வணக்கம் ${name}, உங்கள் கணக்கில் ${amount} ${days} நாட்களாக நிலுவை உள்ளது. தயவுசெய்து பணம் செலுத்துங்கள்.`,
  en: (name, amount, days) => `Dear ${name}, ${amount} is overdue by ${days} days. Please pay at your earliest convenience.`,
  hi: (name, amount, days) => `नमस्ते ${name}, आपके खाते में ${amount} ${days} दिनों से बकाया है। कृपया भुगतान करें।`,
};

function reminderSheet(key, lang = "ta") {
  const row = customer(key);
  const draft = REMINDERS[lang](row.name, inr(row.due), row.days);
  openSheet(
    "Reminder draft",
    `<p class="tag amber">Draft · nothing is sent</p>
     <div class="lang-row" role="group" aria-label="Reminder language">
       ${["ta", "en", "hi"].map((code) => `<button class="chip" data-reminder-lang="${code}" data-key="${key}" aria-pressed="${code === lang}">${code.toUpperCase()}</button>`).join("")}
     </div>
     <p class="reminder-text" lang="${lang}" style="margin-top:14px;font-size:1.02rem">${esc(draft)}</p>
     <p class="hint">Amount and days come from the customer record. WhatsApp is not connected; copy this text into your own chat.</p>
     <div class="row">
       <button class="btn primary" data-copy="${esc(draft)}">Copy draft</button>
       <button class="btn ghost" data-close>Close</button>
     </div>`
  );
}

/* --------------------------------------------------------------------- dialogs */
function openSheet(title, html) {
  $("#sheet-title").textContent = title;
  $("#sheet-body").innerHTML = html;
  if (!sheet.open) sheet.showModal();
}

$("#menu-btn").addEventListener("click", () => drawer.showModal());
$("#lang-chip").addEventListener("click", () => { go("settings"); });

$$("[data-close]").forEach((button) => {
  button.addEventListener("click", () => {
    const dialog = button.closest("dialog");
    if (dialog) dialog.close();
  });
});

[drawer, sheet].forEach((dialog) => {
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
});

/* ------------------------------------------------------------- global clicks */
document.addEventListener("click", (event) => {
  const target = event.target;

  const closeButton = target.closest("[data-close]");
  if (closeButton) {
    const dialog = closeButton.closest("dialog");
    if (dialog) dialog.close();
    return;
  }

  const filter = target.closest("[data-filter]");
  if (filter) {
    state.filter = filter.dataset.filter;
    $$("[data-filter]").forEach((chip) => chip.classList.toggle("on", chip === filter));
    renderOrders(state.filter);
    return;
  }

  const goButton = target.closest("[data-go]");
  if (goButton) {
    go(goButton.dataset.go);
    return;
  }

  const prompt = target.closest("[data-prompt]");
  if (prompt) {
    go("ask");
    const input = $("#message");
    input.value = prompt.dataset.prompt;
    $("#composer").requestSubmit();
    return;
  }

  const lang = target.closest("[data-lang]");
  if (lang) {
    setLang(lang.dataset.lang);
    toast(`Language: ${lang.dataset.lang.toUpperCase()}`);
    return;
  }

  const pack = target.closest("[data-pack]");
  if (pack) {
    if (pack.dataset.pack === "5kg") {
      addMessage(`<p>Thanks. The 5 kg pack is in the catalogue. Preparing the draft.</p>`);
      orderDraft("C001", "P001", 1);
    } else {
      addMessage(`<p class="tag amber">Not in catalogue</p><h3>No loose 1 kg Aashirvaad pack is listed</h3><p class="muted">Ask the customer which pack they mean, or add the SKU in Inventory. I will not guess.</p>`);
    }
    return;
  }

  const step = target.closest("[data-step]");
  if (step) {
    const root = step.closest("[data-draft-id]");
    const draft = drafts.get(root.dataset.draftId);
    draft.qty = Math.max(1, Math.min(999, draft.qty + Number(step.dataset.dir)));
    paintDraft(root, draft);
    return;
  }

  const saveDraft = target.closest("[data-save-draft]");
  if (saveDraft) {
    const root = saveDraft.closest("[data-draft-id]");
    const draft = drafts.get(root.dataset.draftId);
    const p = product(draft.sku);
    const c = customer(draft.customerKey);
    const id = 1044 + state.orders.filter((order) => order.status === "hold").length;
    state.orders.unshift({
      id,
      customer: c.name,
      status: "hold",
      total: p.price * draft.qty,
      when: "Just now",
      note: saveDraft.dataset.reason,
      lines: [{ name: p.name, qty: draft.qty, price: p.price }],
    });
    drafts.delete(root.dataset.draftId);
    root.innerHTML = `
      <p class="tag amber">On hold</p>
      <h3>Draft #${id} saved</h3>
      <p>${esc(c.name)} · ${draft.qty} × ${esc(p.name)} · ${inr(p.price * draft.qty)}</p>
      <p class="muted">${esc(saveDraft.dataset.reason)}. Stock did not move.</p>
      <div class="row"><button class="btn" data-go="orders">Open orders</button></div>
      <p class="meta">A saved draft is not an order. Clear the hold, then approve.</p>
    `;
    renderOrders();
    scrollToEnd();
    toast("Draft saved on hold (prototype)");
    return;
  }

  const approve = target.closest("[data-approve]");
  if (approve) {
    const root = approve.closest("[data-draft-id]");
    const draft = drafts.get(root.dataset.draftId);
    approveDraft(root, draft);
    drafts.delete(root.dataset.draftId);
    toast("Order completed and verified (prototype)");
    return;
  }

  const discard = target.closest("[data-discard]");
  if (discard) {
    const root = discard.closest("[data-draft-id]");
    drafts.delete(root.dataset.draftId);
    root.innerHTML = `<p class="muted">Draft discarded. Nothing was created.</p>`;
    return;
  }

  const cancelOrder = target.closest("[data-cancel-order]");
  if (cancelOrder) {
    const row = product(cancelOrder.dataset.sku);
    const qty = Number(cancelOrder.dataset.qty);
    const before = Number(cancelOrder.dataset.before);
    row.qty = before;
    const cancelled = state.orders.find((order) => order.id === 1043);
    if (cancelled) cancelled.status = "cancelled";
    state.ledger.unshift({ when: "Just now", sku: row.sku, delta: qty, reason: "cancellation", note: "order #1043 cancelled" });
    cancelOrder.closest(".msg").innerHTML = `<p class="tag green">Cancelled</p><h3>Order #1043 cancelled</h3><p class="muted">Stock returned: ${before - qty} → ${before}. The order stays in history.</p>`;
    renderInventory();
    renderOrders();
    toast("Stock returned (prototype)");
    return;
  }

  const order = target.closest("[data-order]");
  if (order) { openOrder(order.dataset.order); return; }

  const bill = target.closest("[data-bill]");
  if (bill) { billPreview(bill.dataset.bill); return; }

  const stock = target.closest("[data-stock]");
  if (stock) { stockSheet(stock.dataset.stock); return; }

  const pay = target.closest("[data-pay]");
  if (pay) { paymentSheet(pay.dataset.pay); return; }

  const statement = target.closest("[data-statement]");
  if (statement) { statementSheet(statement.dataset.statement); return; }

  const reminder = target.closest("[data-reminder]");
  if (reminder) { reminderSheet(reminder.dataset.reminder); return; }

  const reminderLang = target.closest("[data-reminder-lang]");
  if (reminderLang) {
    reminderSheet(reminderLang.dataset.key, reminderLang.dataset.reminderLang);
    return;
  }

  const copy = target.closest("[data-copy]");
  if (copy) {
    const text = copy.dataset.copy;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(
        () => toast("Draft copied. Paste it into your own chat."),
        () => toast("Select the draft text and copy it.")
      );
    } else {
      toast("Select the draft text and copy it.");
    }
    return;
  }
});

chat.addEventListener("change", (event) => {
  const select = event.target.closest("[data-draft-customer]");
  if (!select) return;
  const root = select.closest("[data-draft-id]");
  const draft = drafts.get(root.dataset.draftId);
  draft.customerKey = select.value;
  paintDraft(root, draft);
});

/* ----------------------------------------------------------------------- forms */
$("#composer").addEventListener("submit", (event) => {
  event.preventDefault();
  const input = $("#message");
  const text = input.value.trim();
  if (!text) return;
  addMessage(`<p lang="${state.lang}">${esc(text)}</p><p class="meta">You · just now</p>`, "user");
  input.value = "";
  replyTo(text);
});

sheet.addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.target;

  if (form.dataset.form === "stock") {
    const row = product(form.dataset.sku);
    const qty = Number(new FormData(form).get("qty"));
    const reason = new FormData(form).get("reason");
    const note = (new FormData(form).get("note") || "").trim();
    if (!qty || qty < 1) { toast("Enter a quantity of at least 1."); return; }
    const delta = reason === "restock" || reason === "return" ? qty : -qty;
    if (row.qty + delta < 0) { toast(`Only ${row.qty} in stock.`); return; }
    row.qty += delta;
    state.ledger.unshift({ when: "Just now", sku: row.sku, delta, reason, note });
    sheet.close();
    renderInventory();
    toast(`${row.name}: ${delta > 0 ? "+" : ""}${delta}. Stock is now ${row.qty}.`);
    return;
  }

  if (form.dataset.form === "payment") {
    const row = customer(form.dataset.key);
    const amountRupees = Number(new FormData(form).get("amount"));
    const method = new FormData(form).get("method");
    const amount = Math.round(amountRupees * 100);
    const error = $("#pay-error");
    if (!amount || amount <= 0) {
      error.textContent = "Enter a payment greater than zero.";
      error.hidden = false;
      return;
    }
    if (amount > row.due) {
      error.textContent = `That is more than the ${inr(row.due)} outstanding. Record at most ${inr(row.due)}.`;
      error.hidden = false;
      return;
    }
    row.due -= amount;
    if (row.due === 0) row.days = 0;
    sheet.close();
    renderCustomers();
    toast(`${inr(amount)} received by ${method}. Balance is now ${inr(row.due)}.`);
  }
});

/* ------------------------------------------------------------------------ init */
setLang("en");
renderOrders();
renderInventory();
renderCustomers();
go("home", { focus: false });
