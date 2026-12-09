/* VyapaarMate PWA. No framework, no build. All money and stock come from the API. */

const INR = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
});
const inr = (paise) => INR.format((Number(paise) || 0) / 100);
const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));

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
    "action.send": "Send",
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
    "action.open": "திற", "action.change": "மாற்று", "action.record": "பதிவு",
    "action.details": "விவரம்", "action.remind": "நினைவூட்டு", "action.view": "பார்",
    "action.review": "ஆர்டரைப் பார்", "action.open_customer": "வாடிக்கையாளரைத் திற",
    "action.open_inventory": "இருப்பைத் திற", "action.signout": "வெளியேறு",
    "action.install": "செயலியை நிறுவு", "action.sales_csv": "விற்பனை CSV",
    "action.orders_csv": "ஆர்டர் CSV",
    "filter.mine": "எனக்கு வேண்டியவை", "filter.all": "அனைத்தும்",
    "filter.awaiting": "அனுமதி தேவை", "filter.hold": "நிறுத்தத்தில்",
    "filter.completed": "முடிந்தவை",
    "status.AWAITING_APPROVAL": "அனுமதி தேவை", "status.NEEDS_CLARIFICATION": "பதில் தேவை",
    "status.ON_HOLD": "நிறுத்தத்தில்", "status.COMPLETED": "முடிந்தது",
    "status.REJECTED": "நிராகரிக்கப்பட்டது", "status.CANCELLED": "ரத்து",
    "home.greeting_morning": "காலை வணக்கம்", "home.greeting_afternoon": "மதிய வணக்கம்",
    "home.greeting_evening": "மாலை வணக்கம்",
    "home.lede_decisions": "இன்று முடிவு தேவைப்படும் விஷயங்கள்.",
    "home.lede_clear": "இப்போது முடிவு எதுவும் தேவை இல்லை.",
    "home.empty": "திறந்த விஷயங்கள் இல்லை",
    "home.empty_hint": "கேளுங்கள் திரையில் ஆர்டர் தயாரிக்கவும் அல்லது இருப்பைத் திறக்கவும்.",
    "home.credit": "கடன்", "home.stock": "இருப்பு", "home.decision": "முடிவு",
    "home.credit_owes": "{name} {amount} நிலுவை வைத்துள்ளார்",
    "home.credit_limit": "வரம்பு {limit}. {available} கிடைக்கும்.",
    "home.stock_line": "{n} பொருட்கள் மறுஆர்டர் அளவில் அல்லது கீழே",
    "home.waiting_line": "{n} ஆர்டர்கள் அனுமதிக்காக காத்திருக்கின்றன",
    "stat.revenue": "வருவாய்", "stat.unpaid": "நிலுவை", "stat.low": "குறைந்த இருப்பு",
    "stat.completed": "முடிந்தவை", "stat.customer_one": "வாடிக்கையாளர்",
    "stat.customers": "வாடிக்கையாளர்", "stat.skus": "பொருட்கள்",
    "stat.units": "அளவு", "stat.sold": "விற்பனை", "stat.stock_value": "இருப்பு மதிப்பு",
    "stat.credit_out": "வெளியில் கடன்", "stat.at_cost": "விலையில்", "stat.waiting": "காத்திருப்பு",
    "stat.on_hold": "நிறுத்தம்", "stat.approval": "அனுமதி", "stat.orders": "ஆர்டர்கள்",
    "orders.lede": "தயாராகும் ஆர்டர் ஒரு வரைவு. அனுமதித்தால் இருப்பு நகர்கிறது; பேரேட்டில் பதிவாகும்.",
    "orders.empty": "இங்கு ஆர்டர்கள் இல்லை",
    "orders.empty_hint": "வடிகட்டியை மாற்றுங்கள் அல்லது கேளுங்கள் திரையில் ஆர்டர் தயாரிக்கவும்.",
    "ask.lede": "தமிழ், ஆங்கிலம் அல்லது இந்தியில் எழுதுங்கள். முதலில் வரைவு தயாராகும். நீங்கள் அனுமதிக்கும் வரை இருப்பு நகராது.",
    "inventory.lede": "குறைந்த இருப்பு முதலில். ஒவ்வொரு மாற்றமும் இருப்பு நிலையுடன் பேரேட்டில் பதிவாகும்.",
    "inventory.ledger": "இருப்பு பேரேடு",
    "customers.lede": "நிலுவை, வரம்பு, கிடைக்கும் கடன். நிலுவையை விட அதிகமாக பணம் பதிவு செய்ய முடியாது.",
    "reports.lede": "முடிந்த ஆர்டர்களின் மொத்தங்கள். பணம் தரவுத்தளத்திலிருந்து படிக்கப்படுகிறது.",
    "reports.by_product": "பொருள் வாரியான விற்பனை",
    "col.product": "பொருள்", "col.units": "அளவு", "col.revenue": "வருவாய்",
    "settings.language": "மொழி", "settings.who": "நீங்கள் யார்",
    "settings.permissions": "உங்கள் அனுமதிகள்", "settings.build": "இந்த பதிப்பு",
    "settings.signout": "வெளியேறு",
    "label.customer": "வாடிக்கையாளர்", "label.message": "உங்கள் செய்தி",
    "hint.voice": "இந்த பதிப்பில் குரல் மற்றும் புகைப்படம் இல்லை. எழுதிய செய்தியை ஒட்டுங்கள்.",
    "hint.offline": "இணைப்பு இல்லை. வரைவுகள் இந்த சாதனத்தில் சேமிக்கப்பட்டு, இணைப்பு வந்ததும் அனுப்பப்படும்.",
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
    "action.send": "भेजें", "action.approve": "ऑर्डर मंज़ूर करें",
    "action.open": "खोलें", "action.change": "बदलें", "action.record": "दर्ज करें",
    "action.details": "विवरण", "action.remind": "याद दिलाएँ", "action.view": "देखें",
    "action.review": "ऑर्डर देखें", "action.open_customer": "ग्राहक खोलें",
    "action.open_inventory": "स्टॉक खोलें", "action.signout": "साइन आउट",
    "action.install": "ऐप इंस्टॉल करें", "action.sales_csv": "बिक्री CSV",
    "action.orders_csv": "ऑर्डर CSV",
    "filter.mine": "मेरे लिए", "filter.all": "सभी",
    "filter.awaiting": "मंज़ूरी चाहिए", "filter.hold": "रोका गया",
    "filter.completed": "पूरे हुए",
    "status.AWAITING_APPROVAL": "मंज़ूरी चाहिए", "status.NEEDS_CLARIFICATION": "जवाब चाहिए",
    "status.ON_HOLD": "रोका गया", "status.COMPLETED": "पूरा हुआ",
    "status.REJECTED": "नामंज़ूर", "status.CANCELLED": "रद्द",
    "home.greeting_morning": "सुप्रभात", "home.greeting_afternoon": "नमस्कार",
    "home.greeting_evening": "शुभ संध्या",
    "home.lede_decisions": "आज इन पर फ़ैसला चाहिए।",
    "home.lede_clear": "अभी कोई फ़ैसला बाकी नहीं है।",
    "home.empty": "कोई खुला काम नहीं",
    "home.empty_hint": "पूछें स्क्रीन पर ऑर्डर बनाएँ या स्टॉक खोलें।",
    "home.credit": "उधार", "home.stock": "स्टॉक", "home.decision": "फ़ैसला",
    "home.credit_owes": "{name} पर {amount} बकाया है",
    "home.credit_limit": "सीमा {limit}। {available} उपलब्ध।",
    "home.stock_line": "{n} आइटम रीऑर्डर स्तर पर या नीचे",
    "home.waiting_line": "{n} ऑर्डर मंज़ूरी के इंतज़ार में",
    "stat.revenue": "आमदनी", "stat.unpaid": "बकाया", "stat.low": "कम स्टॉक",
    "stat.completed": "पूरे", "stat.customer_one": "ग्राहक",
    "stat.customers": "ग्राहक", "stat.skus": "आइटम",
    "stat.units": "इकाई", "stat.sold": "बिके", "stat.stock_value": "स्टॉक मूल्य",
    "stat.credit_out": "बाहर उधार", "stat.at_cost": "लागत पर", "stat.waiting": "इंतज़ार",
    "stat.on_hold": "रोके", "stat.approval": "मंज़ूरी", "stat.orders": "ऑर्डर",
    "orders.lede": "तैयार ऑर्डर ड्राफ़्ट है। मंज़ूरी से स्टॉक हिलता है और लेजर में लिखा जाता है।",
    "orders.empty": "यहाँ कोई ऑर्डर नहीं",
    "orders.empty_hint": "फ़िल्टर बदलें या पूछें स्क्रीन पर ऑर्डर बनाएँ।",
    "ask.lede": "तमिल, अंग्रेज़ी या हिंदी में लिखें। पहले ड्राफ़्ट बनता है। मंज़ूरी तक स्टॉक नहीं हिलता।",
    "inventory.lede": "कम स्टॉक पहले। हर बदलाव बैलेंस के साथ लेजर में लिखा जाता है।",
    "inventory.ledger": "स्टॉक लेजर",
    "customers.lede": "बकाया, सीमा और उपलब्ध उधार। बकाया से ज़्यादा भुगतान दर्ज नहीं होगा।",
    "reports.lede": "पूरे ऑर्डर के कुल। पैसा डेटाबेस से पढ़ा जाता है।",
    "reports.by_product": "उत्पाद के अनुसार बिक्री",
    "col.product": "उत्पाद", "col.units": "इकाई", "col.revenue": "आमदनी",
    "settings.language": "भाषा", "settings.who": "आप कौन हैं",
    "settings.permissions": "आपकी अनुमतियाँ", "settings.build": "यह बिल्ड",
    "settings.signout": "साइन आउट",
    "label.customer": "ग्राहक", "label.message": "आपका संदेश",
    "hint.voice": "इस बिल्ड में आवाज़ और फ़ोटो बंद हैं। लिखा संदेश पेस्ट करें।",
    "hint.offline": "ऑफ़लाइन। ड्राफ़्ट इस डिवाइस पर रुकते हैं और कनेक्शन आने पर भेजे जाते हैं।",
  },
};

function t(key, fallback) {
  return I18N[state.lang]?.[key] ?? I18N.en?.[key] ?? fallback ?? key;
}

// Fill {name} placeholders in a translated sentence. Falls back to English.
function tf(key, vars, fallback) {
  const raw = t(key, fallback);
  return Object.entries(vars).reduce((text, [name, value]) => text.replaceAll(`{${name}}`, value), raw);
}

const STATUS = {
  AWAITING_APPROVAL: ["Needs approval", "amber"],
  NEEDS_CLARIFICATION: ["Needs answer", "needs-answer"],
  ON_HOLD: ["On hold", "red"],
  COMPLETED: ["Completed", "green"],
  REJECTED: ["Rejected", ""],
  CANCELLED: ["Cancelled", ""],
  RECEIVED: ["Received", ""],
  VALIDATING: ["Validating", ""],
  APPROVED: ["Approved", ""],
};

const state = {
  view: "home",
  lang: localStorage.getItem("vm_lang") || "en",
  filter: "mine",
  me: null,
  products: [],
  customers: [],
  orders: [],
  movements: [],
  deliveries: [],
  returns: [],
  summary: null,
  sales: [],
  capabilities: null,
  authMode: "login",
  queue: readQueue(),
  homeAnimated: false,
  motionReady: false,
};

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const appEl = $("#app");
const authEl = $("#auth");
const sheet = $("#sheet");
const drawer = $("#drawer");
const toastEl = $("#toast");
let toastTimer;
let installPrompt = null;

/* ------------------------------------------------------------------ helpers */
function toast(message) {
  toastEl.textContent = message;
  toastEl.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toastEl.hidden = true; }, 3800);
}

function uuid() {
  if (globalThis.crypto?.randomUUID) return `ui-${crypto.randomUUID()}`;
  return `ui-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function isoDate(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat(state.lang === "ta" ? "ta-IN" : state.lang === "hi" ? "hi-IN" : "en-IN", {
    day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
  }).format(date);
}

function statusOf(order) {
  const [fallback, tone] = STATUS[order.status] || [order.status.replaceAll("_", " ").toLowerCase(), ""];
  return [t(`status.${order.status}`, fallback), tone];
}

function productFor(sku) {
  return state.products.find((row) => row.sku === sku);
}

function customerFor(key) {
  return state.customers.find((row) => row.key === key);
}

function lowStock() {
  return state.products.filter(
    (row) => row.reorder_level !== null && row.reorder_level !== undefined && row.stock_qty <= row.reorder_level
  );
}

/* --------------------------------------------------------------------- api */
class ApiError extends Error {
  constructor(message, code, status, details, trace) {
    super(message);
    this.code = code;
    this.status = status;
    this.details = details || {};
    this.trace = trace || "";
  }
}

async function api(path, { method = "GET", body, key, csrf = true } = {}) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET" && csrf && state.me?.csrf_token) {
    headers["X-CSRF-Token"] = state.me.csrf_token;
  }
  if (key) headers["Idempotency-Key"] = key;

  let res;
  try {
    res = await fetch(`/api/v1${path}`, {
      method,
      headers,
      credentials: "same-origin",
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (err) {
    throw new ApiError("No connection to the server.", "offline", 0);
  }

  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const error = data.error || {};
    if (res.status === 401 && csrf) showAuth("login");
    throw new ApiError(
      error.message || `The server refused the request (${res.status}).`,
      error.code || "http_error",
      res.status,
      error.details,
      error.trace_id
    );
  }
  return data;
}

/* -------------------------------------------------------------------- queue */
function readQueue() {
  try {
    const rows = JSON.parse(localStorage.getItem("vm_queue_v1") || "[]");
    return Array.isArray(rows) ? rows : [];
  } catch {
    return [];
  }
}

function saveQueue() {
  localStorage.setItem("vm_queue_v1", JSON.stringify(state.queue));
  renderQueue();
}

function enqueue(text, customerKey) {
  state.queue.push({
    id: uuid(),
    key: uuid(),
    text,
    customer_key: customerKey || null,
    created_at: new Date().toISOString(),
  });
  saveQueue();
}

async function flushQueue({ quiet = false } = {}) {
  if (!state.queue.length || !state.me) return;
  let sent = 0;
  for (const item of [...state.queue]) {
    try {
      await api("/orders", {
        method: "POST",
        key: item.key,
        body: { text: item.text, customer_key: item.customer_key || null, assumed_quantity: 1 },
      });
      state.queue = state.queue.filter((row) => row.id !== item.id);
      saveQueue();
      sent += 1;
    } catch (err) {
      if (err.code === "offline" || err.status === 0 || err.status >= 500) break;
      if (err.code === "idempotency_in_progress") continue;
      // A refused draft will never succeed; keep it visible with the reason.
      item.error = err.message;
      saveQueue();
    }
  }
  if (sent) {
    toast(`${sent} queued draft${sent === 1 ? "" : "s"} sent.`);
    await loadData();
    renderAll();
  } else if (!quiet && state.queue.length) {
    toast("Still offline. The drafts stay on this device.");
  }
}

function renderQueue() {
  const targets = [$("#queue-home"), $("#queue-ask")];
  const html = state.queue.length
    ? `<div class="card"><h2>Queued on this device</h2>
        <p class="muted">These drafts are saved in this browser. They are not in the shop's database until they are sent.</p>
        ${state.queue.map((item) => `
          <div class="queue-item">
            <div>
              <p><strong>${esc(item.text)}</strong></p>
              <p class="muted">Not sent${item.error ? ` · ${esc(item.error)}` : ""}</p>
            </div>
            <div class="row" style="margin:0">
              <button class="btn" data-send-queued="${item.id}">Send now</button>
              <button class="btn ghost" data-drop-queued="${item.id}">Discard</button>
            </div>
          </div>`).join("")}
      </div>`
    : "";
  targets.forEach((el) => { if (el) el.innerHTML = html; });
}

/* --------------------------------------------------------------------- auth */
function syncAuthMode(status) {
  const setup = Boolean(status?.setup_required);
  state.authMode = setup ? "setup" : "login";
  $("#auth-title").textContent = setup ? "Create the owner account" : "Sign in";
  $("#auth-lede").textContent = setup
    ? "This shop has no password yet. Create the owner account now."
    : "Use the owner account for this shop.";
  $("#name-field").hidden = !setup;
  $("#auth-submit").textContent = setup ? "Create owner account" : "Sign in";
  $("#auth-hint").textContent = setup
    ? "Use at least 8 characters. There is no default password."
    : "The password is checked on this server. This device keeps only the session cookie.";
  $("#auth-form").reset();
  $("#auth-error").hidden = true;
}

function showAuth(mode = "login") {
  state.me = null;
  appEl.hidden = true;
  authEl.hidden = false;
  $(".auth-card")?.classList.remove("auth-leaving");
  const splash = $("#splash-overlay");
  if (splash) {
    splash.hidden = true;
    splash.classList.remove("on", "out");
    $(".splash-stage", splash)?.classList.remove("zap");
  }
  syncAuthMode({ setup_required: mode === "setup" });
  document.title = mode === "setup" ? "VyapaarMate — setup" : "VyapaarMate — sign in";
  $("#auth-form input[name=email]").focus();
  initLangPills();
  requestAnimationFrame(positionLangPills);
}

function showApp() {
  authEl.hidden = true;
  appEl.hidden = false;
  const greeted = state.me?.user?.name || "Owner";
  const business = state.me?.business?.name || "this shop";
  $("#side-sub").textContent = business;
  $("#side-foot").textContent = `${greeted} · ${state.me?.business?.role || ""}`;
  initMotion();
}

async function submitAuth(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const data = new FormData(form);
  const errorEl = $("#auth-error");
  errorEl.hidden = true;
  const button = $("#auth-submit");
  button.disabled = true;
  try {
    const payload = {
      email: String(data.get("email") || "").trim(),
      password: String(data.get("password") || ""),
    };
    let session;
    if (state.authMode === "setup") {
      payload.name = String(data.get("name") || "Owner").trim() || "Owner";
      session = await api("/auth/setup", { method: "POST", body: payload, csrf: false });
    } else {
      session = await api("/auth/login", { method: "POST", body: payload, csrf: false });
    }
    state.me = session;
    if (reducedMotion()) {
      showApp();
      await loadData();
      renderAll();
      go("home", { focus: false });
    } else {
      await enterAppWithSplash();
    }
    window.dispatchEvent(new Event("online"));
  } catch (err) {
    // A late failure must not leave a blank screen behind the splash.
    if (authEl.hidden && state.me) showAuth("login");
    errorEl.textContent = err.status === 0 ? "No connection to the server." : err.message;
    errorEl.hidden = false;
  } finally {
    button.disabled = false;
  }
}

async function logout() {
  try {
    await api("/auth/logout", { method: "POST" });
  } catch (err) {
    if (err.status !== 401) toast(err.message);
  }
  state.me = null;
  state.orders = [];
  state.products = [];
  state.customers = [];
  state.summary = null;
  showAuth("login");
}

/* ---------------------------------------------------------------- language */
function setLang(lang) {
  state.lang = I18N[lang] ? lang : "en";
  localStorage.setItem("vm_lang", state.lang);
  document.documentElement.lang = state.lang;
  $$("[data-i18n]").forEach((el) => {
    // Remember the English text once, so switching back to English restores it.
    if (el.dataset.i18nEn === undefined) el.dataset.i18nEn = el.textContent;
    const value = I18N[state.lang][el.dataset.i18n];
    el.textContent = value || el.dataset.i18nEn;
  });
  $$(".view").forEach((section) => {
    const label = I18N[state.lang][`view.${section.dataset.view}`];
    if (label) {
      const heading = section.querySelector("h1");
      if (heading) heading.textContent = label;
    }
  });
  $$("[data-lang]").forEach((button) => {
    const on = button.dataset.lang === state.lang;
    button.setAttribute("aria-checked", on ? "true" : "false");
    button.setAttribute("aria-pressed", on ? "true" : "false");
  });
  $("#lang-chip").textContent = state.lang.toUpperCase();
  positionLangPills();
  setTitle();
  renderAll();
}

function setTitle() {
  const key = `view.${state.view}`;
  $("#topbar-title").textContent = I18N[state.lang][key] || key;
  document.title = `VyapaarMate — ${I18N.en[key] || state.view}`;
}

/* ------------------------------------------------------------------- layout */
function syncNav() {
  $$(".nav-btn, .tab").forEach((el) => {
    if (el.dataset.go === state.view) el.setAttribute("aria-current", "page");
    else el.removeAttribute("aria-current");
  });
  moveNavIndicator();
}

/* ------------------------------------------------------------------- motion */
function reducedMotion() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

// One green pill that slides between sidebar tabs instead of snapping.
function initNavIndicator() {
  const nav = $(".side-nav");
  if (!nav || nav.querySelector(".nav-indicator")) return;
  const pill = document.createElement("span");
  pill.className = "nav-indicator";
  pill.setAttribute("aria-hidden", "true");
  nav.append(pill);
  moveNavIndicator();
}

function moveNavIndicator() {
  const nav = $(".side-nav");
  const pill = nav?.querySelector(".nav-indicator");
  const active = nav?.querySelector('.nav-btn[aria-current="page"]');
  if (!pill) return;
  if (!active || !nav.offsetWidth) { pill.style.opacity = "0"; return; }
  pill.style.opacity = "1";
  pill.style.transform = `translateY(${active.offsetTop + (active.offsetHeight - 28) / 2}px)`;
}

// The language switch also uses one pill, measured from the pressed chip.
function initLangPills() {
  $$(".lang-row").forEach((row) => {
    if (!row.querySelector("[data-lang]")) return;
    row.classList.add("lang-switch");
    if (row.querySelector(".lang-pill")) return;
    const pill = document.createElement("span");
    pill.className = "lang-pill";
    pill.setAttribute("aria-hidden", "true");
    row.prepend(pill);
  });
  positionLangPills();
}

function positionLangPills() {
  $$(".lang-row.lang-switch").forEach((row) => {
    const pill = row.querySelector(".lang-pill");
    const active = row.querySelector('[data-lang][aria-checked="true"], [data-lang][aria-pressed="true"]');
    if (!pill || !active || !active.offsetWidth) return;
    pill.style.width = `${active.offsetWidth}px`;
    pill.style.height = `${active.offsetHeight}px`;
    pill.style.transform = `translate(${active.offsetLeft}px, ${active.offsetTop}px)`;
    pill.style.opacity = "1";
  });
}

function initMotion() {
  initNavIndicator();
  initLangPills();
  moveNavIndicator();
  if (state.motionReady) return;
  state.motionReady = true;
  window.addEventListener("resize", () => { moveNavIndicator(); positionLangPills(); }, { passive: true });
}

// Count from zero once, on the first dashboard paint. The final value is exact.
function countUp(el, target, money) {
  if (reducedMotion()) {
    el.textContent = money ? inr(target) : String(target);
    return;
  }
  const started = performance.now();
  const duration = 900;
  const frame = (now) => {
    const progress = Math.min(1, (now - started) / duration);
    const eased = 1 - Math.pow(1 - progress, 3);
    const value = Math.round(target * eased);
    el.textContent = money ? inr(value) : String(value);
    if (progress < 1) requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}

function revealHome() {
  if (state.homeAnimated) return;
  state.homeAnimated = true;
  // A hidden tab pauses CSS animations at their first frame, which would leave
  // the cards invisible. Paint them without motion instead.
  if (reducedMotion() || document.visibilityState === "hidden") return;
  const cards = $$("#home-brief .card, #home-stats .stat");
  cards.forEach((el, index) => {
    el.classList.add("reveal");
    el.style.animationDelay = `${Math.min(index * 70, 420)}ms`;
    el.addEventListener("animationend", (event) => {
      if (event.target !== el) return;
      el.classList.remove("reveal");
      el.style.animationDelay = "";
    });
  });
  // Safety net: a paused or interrupted animation must not block hover lifts.
  setTimeout(() => {
    cards.forEach((el) => {
      el.classList.remove("reveal");
      el.style.animationDelay = "";
    });
  }, 1400);
  $$("#home-stats strong[data-count]").forEach((el) => {
    countUp(el, Number(el.dataset.count) || 0, el.dataset.money === "1");
  });
}

/* ------------------------------------------------------- sign-in handoff */
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// Phase 1: the login card leaves. Phases 2-4: typewriter, bar, zap.
// Phase 5: the dashboard fades in while its parts stagger into place.
async function enterAppWithSplash() {
  const card = $(".auth-card");
  card?.classList.add("auth-leaving");
  await wait(200);
  authEl.hidden = true;
  card?.classList.remove("auth-leaving");

  const overlay = $("#splash-overlay");
  const stage = $(".splash-stage", overlay);
  const word = $("#splash-type");
  const fill = $(".loading-bar .fill", overlay);
  word.textContent = "";
  fill.style.transform = "scaleX(0)";
  stage.classList.remove("zap");
  overlay.classList.remove("out");
  overlay.hidden = false;
  void overlay.offsetWidth; // paint the empty state before fading in
  overlay.classList.add("on");

  // Fetch and paint behind the splash, not after it.
  const loading = (async () => {
    try {
      await loadData();
      state.homeAnimated = true; // the dashboard entrance replaces the reveal
      showApp();
      renderAll();
      go("home", { focus: false });
    } catch (err) {
      toast(err.message);
      showApp();
      go("home", { focus: false });
    }
  })();

  for (const letter of "VyapaarMate") {
    word.textContent += letter;
    await wait(65);
  }
  await wait(80);

  fill.style.transform = "scaleX(1)";
  await wait(330);

  stage.classList.add("zap");
  await Promise.all([loading, wait(160)]);

  overlay.classList.add("out");
  runDashboardEntrance();
  await wait(260);

  overlay.hidden = true;
  overlay.classList.remove("on", "out");
  stage.classList.remove("zap");
  word.textContent = "";
  fill.style.transform = "scaleX(0)";
  $("#main").focus({ preventScroll: true });
}

function runDashboardEntrance() {
  if (reducedMotion()) return;
  const app = $("#app");
  app.classList.add("dash-enter");
  const items = $$(".view:not([hidden]) .card, .view:not([hidden]) .stat");
  items.forEach((el, index) => {
    el.style.animationDelay = `${90 + index * 70}ms`;
  });
  setTimeout(() => {
    app.classList.remove("dash-enter");
    items.forEach((el) => { el.style.animationDelay = ""; });
  }, 900 + items.length * 70);
}

function go(view, { focus = true } = {}) {
  state.view = view;
  $$(".view").forEach((section) => { section.hidden = section.dataset.view !== view; });
  syncNav();
  setTitle();
  if (drawer.open) drawer.close();
  if (view === "home") renderHome();
  if (view === "orders") renderOrders();
  if (view === "inventory") renderInventory();
  if (view === "customers") renderCustomers();
  if (view === "delivery") renderDelivery();
  if (view === "reports") renderReports();
  if (view === "settings") renderSettings();
  if (view === "ask") { renderQueue(); $("#message").focus({ preventScroll: true }); }
  // The new view is visible now, so the language pill can be measured.
  // Measure now and again after paint; a hidden tab pauses rAF.
  moveNavIndicator();
  positionLangPills();
  requestAnimationFrame(() => { moveNavIndicator(); positionLangPills(); });
  if (focus) {
    $("#main").focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
}

function openSheet(title, html) {
  $("#sheet-title").textContent = title;
  $("#sheet-body").innerHTML = html;
  if (!sheet.open) sheet.showModal();
}

/* --------------------------------------------------------------------- data */
async function loadData() {
  const [products, customers, orders, movements, summary, sales, deliveries, returns] = await Promise.all([
    api("/products"),
    api("/customers"),
    api("/orders?limit=200"),
    api("/stock/movements?limit=25"),
    api("/reports/summary"),
    api("/reports/sales"),
    api("/deliveries?limit=50"),
    api("/returns?limit=50"),
  ]);
  state.products = products;
  state.customers = customers;
  state.orders = orders;
  state.movements = movements;
  state.summary = summary;
  state.sales = sales;
  state.deliveries = deliveries;
  state.returns = returns;
  if (!state.capabilities) {
    state.capabilities = await api("/capabilities").catch(() => null);
  }
}

function renderAll() {
  if (!state.me) return;
  const ask = $("#ask-customer");
  const keep = ask.value;
  ask.innerHTML =
    `<option value="">Walk-in (no credit)</option>` +
    state.customers.map((row) => `<option value="${esc(row.key)}">${esc(row.name)}</option>`).join("");
  ask.value = keep && [...ask.options].some((opt) => opt.value === keep) ? keep : "";
  renderHome();
  renderOrders();
  renderInventory();
  renderCustomers();
  renderDelivery();
  renderReports();
  renderSettings();
  renderQueue();
  if (state.view === "ask") $("#message").focus({ preventScroll: true });
}

/* --------------------------------------------------------------------- home */
function renderHome() {
  const s = state.summary;
  const low = lowStock();
  const waiting = state.orders.filter((order) => order.status === "AWAITING_APPROVAL");
  const credit = [...state.customers].filter((row) => row.unpaid_paise > 0).sort((a, b) => b.unpaid_paise - a.unpaid_paise);
  const name = state.me?.business?.name || "";
  $("#home-date").textContent =
    new Intl.DateTimeFormat(state.lang === "ta" ? "ta-IN" : state.lang === "hi" ? "hi-IN" : "en-IN", {
      weekday: "long", day: "numeric", month: "long",
    }).format(new Date()) + (name ? ` · ${name}` : "");
  const hour = new Date().getHours();
  const greeting = hour < 12 ? t("home.greeting_morning", "Good morning")
    : hour < 17 ? t("home.greeting_afternoon", "Good afternoon")
    : t("home.greeting_evening", "Good evening");
  $("#home-h").textContent = `${greeting}, ${state.me?.user?.name || "Owner"}`;
  $("#home-lede").textContent = waiting.length + low.length + credit.length
    ? t("home.lede_decisions", "The items below need a decision today.")
    : t("home.lede_clear", "Nothing needs a decision right now.");

  const cards = [];
  if (credit.length) {
    const top = credit[0];
    cards.push(`
      <article class="card brief-card">
        <p class="tag amber">${t("home.credit", "Credit")}</p>
        <h2>${esc(tf("home.credit_owes", { name: top.name, amount: inr(top.unpaid_paise) }, `${top.name} owes ${inr(top.unpaid_paise)}`))}</h2>
        <p class="muted">${esc(tf("home.credit_limit", { limit: inr(top.credit_limit_paise), available: inr(top.available_credit_paise) }, `The limit is ${inr(top.credit_limit_paise)}. ${inr(top.available_credit_paise)} is available.`))}</p>
        <div class="row">
          <button class="btn" data-go="customers">${t("action.open_customer", "Open customer")}</button>
          <button class="btn ghost" data-reminder="${esc(top.key)}">${t("action.remind", "Reminder")}</button>
        </div>
      </article>`);
  }
  if (low.length) {
    cards.push(`
      <article class="card brief-card">
        <p class="tag">${t("home.stock", "Stock")}</p>
        <h2>${esc(tf("home.stock_line", { n: low.length }, `${low.length} item${low.length === 1 ? " is" : "s are"} at or below reorder level`))}</h2>
        <p class="muted">${low.map((row) => `${esc(row.name)}: ${row.stock_qty} left, reorder at ${row.reorder_level}`).join(". ")}</p>
        <div class="row"><button class="btn" data-go="inventory">${t("action.open_inventory", "Open inventory")}</button></div>
      </article>`);
  }
  if (waiting.length) {
    const order = waiting[0];
    cards.push(`
      <article class="card brief-card">
        <p class="tag green">${t("home.decision", "Decision")}</p>
        <h2>${esc(tf("home.waiting_line", { n: waiting.length }, `${waiting.length} order${waiting.length === 1 ? " is" : "s are"} waiting for approval`))}</h2>
        <p class="muted">#${order.id} · ${esc(order.customer?.name || "Walk-in")} · ${inr(order.total_paise)}</p>
        <div class="row"><button class="btn" data-order="${order.id}">${t("action.review", "Review order")}</button></div>
      </article>`);
  }
  $("#home-brief").innerHTML = cards.join("") ||
    `<div class="card empty"><h2>${t("home.empty", "No open items")}</h2><p class="muted">${t("home.empty_hint", "Prepare an order from the Ask screen, or open Inventory.")}</p><button class="btn" data-go="ask">${t("action.ask", "Ask VyapaarMate")}</button></div>`;

  $("#home-stats").innerHTML = `
    <div class="stat"><span>${t("stat.revenue", "Revenue")}</span><strong data-count="${s?.revenue_paise || 0}" data-money="1">${inr(s?.revenue_paise || 0)}</strong><small>${s?.completed_orders || 0} ${t("stat.completed", "completed")}</small></div>
    <div class="stat"><span>${t("stat.unpaid", "Unpaid")}</span><strong data-count="${s?.credit_outstanding_paise || 0}" data-money="1">${inr(s?.credit_outstanding_paise || 0)}</strong><small>${credit.length} ${t(credit.length === 1 ? "stat.customer_one" : "stat.customers", credit.length === 1 ? "customer" : "customers")}</small></div>
    <div class="stat"><span>${t("stat.low", "Low stock")}</span><strong data-count="${low.length}">${low.length}</strong><small>${t("stat.skus", "SKUs")}</small></div>`;
  revealHome();
  renderQueue();
}

/* -------------------------------------------------------------------- orders */
function renderOrders() {
  const list = $("#order-list");
  if (!list) return;
  const rows = state.orders.filter((order) => {
    if (state.filter === "all") return true;
    if (state.filter === "mine") return order.status === "AWAITING_APPROVAL" || order.status === "ON_HOLD" || order.status === "NEEDS_CLARIFICATION";
    if (state.filter === "awaiting") return order.status === "AWAITING_APPROVAL";
    if (state.filter === "hold") return order.status === "ON_HOLD";
    if (state.filter === "completed") return order.status === "COMPLETED";
    return true;
  });
  list.innerHTML = rows.length
    ? rows.map((order) => {
        const [label, tone] = statusOf(order);
        return `
          <div class="row-card">
            <div>
              <strong>#${order.id} · ${esc(order.customer?.name || "Walk-in")}</strong>
              <p class="muted">${esc(isoDate(order.created_at))} · ${order.items.length} line${order.items.length === 1 ? "" : "s"}</p>
            </div>
            <div class="end">
              <p class="tag ${tone}">${esc(label)}</p>
              <p><strong>${inr(order.total_paise)}</strong></p>
              <button class="btn ghost" data-order="${order.id}">${t("action.view", "View")}</button>
            </div>
          </div>`;
      }).join("")
    : `<div class="card empty"><h2>${t("orders.empty", "No orders here")}</h2><p class="muted">${t("orders.empty_hint", "Change the filter, or prepare an order on the Ask screen.")}</p><button class="btn" data-go="ask">${t("action.ask", "Ask VyapaarMate")}</button></div>`;
}

function orderLines(order, { approved = false } = {}) {
  return order.items.map((line) => {
    const qty = approved && line.approved_qty !== null ? line.approved_qty : line.requested_qty;
    return `
      <div class="line-item">
        <div>
          <div class="name">${esc(line.raw_name)}</div>
          <div class="sub">${esc(line.product_id || "No SKU")} · ${qty} × ${line.unit_price_paise === null ? "—" : inr(line.unit_price_paise)}</div>
        </div>
        <div class="money"><strong>${line.line_total_paise === null ? "—" : inr(line.line_total_paise)}</strong></div>
      </div>`;
  }).join("");
}

function openOrder(id) {
  const order = state.orders.find((row) => row.id === Number(id));
  if (!order) return;
  const [label, tone] = statusOf(order);
  const canApprove = order.status === "AWAITING_APPROVAL";
  const canCancel = order.status === "COMPLETED";
  const canDeliver = order.status === "COMPLETED";
  const canReturn = order.status === "COMPLETED";
  const canReject = canApprove || order.status === "ON_HOLD" || order.status === "NEEDS_CLARIFICATION";
  openSheet(
    `Order #${order.id}`,
    `<p class="tag ${tone}">${esc(label)}</p>
     <p class="muted">${esc(order.customer?.name || "Walk-in")} · ${esc(isoDate(order.created_at))}</p>
     <p class="muted">“${esc(order.raw_message)}”</p>
     ${orderLines(order, { approved: order.status === "COMPLETED" })}
     <div class="total"><span>Total</span><strong>${inr(order.total_paise)}</strong></div>
     ${order.hold_reason ? `<p class="note bad">${esc(order.hold_reason)}</p>` : ""}
     ${order.approved_by ? `<p class="hint">Approved by ${esc(order.approved_by)}</p>` : ""}
     <div class="row">
       ${canApprove ? `<button class="btn primary" data-approve="${order.id}">${t("action.approve", "Approve order")}</button>` : ""}
       ${canReject ? `<button class="btn ghost" data-reject="${order.id}">Reject</button>` : ""}
       ${canDeliver ? `<button class="btn" data-dispatch="${order.id}">Dispatch</button>` : ""}
       ${canReturn ? `<button class="btn ghost" data-return="${order.id}">Record return</button>` : ""}
       ${canCancel ? `<button class="btn ghost" data-cancel="${order.id}">Cancel and return stock</button>` : ""}
       <button class="btn ghost" data-close>Close</button>
     </div>
     <p class="hint">Approval moves stock. Dispatch and delivery are recorded separately on the Delivery screen, with proof of delivery and COD.</p>`
  );
}

async function approveOrder(id) {
  sheet.close();
  const button = document.querySelector(`[data-approve="${id}"]`);
  if (button) button.disabled = true;
  try {
    const result = await api(`/orders/${id}/approve`, { method: "POST", body: {}, key: uuid() });
    const stock = Object.entries(result.verification.stock_after || {})
      .map(([sku, qty]) => `${sku} ${qty}`).join(", ");
    toast(`Order #${id} completed. Verified: ${result.verification.verified ? "yes" : "no"}.`);
    addMessage(`
      <article class="ok-card card">
        <span class="check" aria-hidden="true"><svg class="ic"><use href="#i-check"/></svg></span>
        <h3>Order #${id} completed</h3>
        <p>${esc(result.order.customer?.name || "Walk-in")} · ${inr(result.order.total_paise)}</p>
        <p class="muted">Re-read after the write: ${result.verification.verified ? "matches the order" : "does not match"}. Stock: ${esc(stock || "unchanged")}.</p>
        <p class="trace">trace ${esc(result.verification.message || "")}</p>
      </article>`);
    // The default filter is "Needs me"; keep the order the owner just finished
    // visible so it does not look as if it vanished.
    state.filter = "all";
    await loadData();
    renderAll();
  } catch (err) {
    toast(err.message);
    if (err.trace) console.warn("approve trace", err.trace);
  }
}

function rejectSheet(id) {
  openSheet(
    `Reject order #${id}`,
    `<form class="sheet-form" data-form="reject" data-id="${id}">
       <label class="field">Reason (optional)
         <input name="note" maxlength="120" placeholder="For example: customer changed the order">
       </label>
       <button class="btn danger" type="submit">Reject draft</button>
       <p class="hint">The order stays in history. Stock does not move.</p>
     </form>`
  );
}

function cancelSheet(id) {
  openSheet(
    `Cancel order #${id}`,
    `<form class="sheet-form" data-form="cancel" data-id="${id}">
       <p class="note bad">This returns the approved quantities to stock and writes a cancellation ledger row.</p>
       <label class="field">Reason (optional)
         <input name="note" maxlength="120" placeholder="For example: goods returned">
       </label>
       <button class="btn danger" type="submit">Cancel order</button>
     </form>`
  );
}

/* ------------------------------------------------------ delivery and returns */
const DELIVERY_TONE = {
  PENDING: "amber", DELIVERED: "green", FAILED: "red", CANCELLED: "", DISPATCHED: "amber",
};
const DELIVERY_NEXT = {
  PENDING: ["DISPATCHED", "DELIVERED", "FAILED", "CANCELLED"],
  DISPATCHED: ["DELIVERED", "FAILED"],
  FAILED: ["DISPATCHED", "CANCELLED"],
  DELIVERED: [],
  CANCELLED: [],
};

function renderDelivery() {
  const list = $("#delivery-list");
  if (list) {
    list.innerHTML = state.deliveries.length
      ? state.deliveries.map((row) => `
          <div class="row-card">
            <div>
              <strong>Delivery #${row.id} · Order #${row.order_id}</strong>
              <p class="muted">${esc(row.route || "No route")}${row.courier ? ` · ${esc(row.courier)}` : ""}${row.pod_name ? ` · received by ${esc(row.pod_name)}` : ""}</p>
              <p class="muted">${esc(isoDate(row.created_at))}${row.cod_amount_paise ? ` · COD ${inr(row.cod_amount_paise)}` : ""}${row.cod_collected_paise ? ` · collected ${inr(row.cod_collected_paise)}` : ""}</p>
            </div>
            <div class="end">
              <p class="tag ${DELIVERY_TONE[row.status] || ""}">${esc(row.status)}</p>
              <button class="btn ghost" data-delivery="${row.id}">Open</button>
            </div>
          </div>`).join("")
      : `<div class="card empty"><h2>No dispatches yet</h2><p class="muted">Open a completed order and choose Dispatch.</p></div>`;
  }
  const returns = $("#return-list");
  if (returns) {
    returns.innerHTML = state.returns.length
      ? state.returns.map((row) => `
          <div class="row-card">
            <div>
              <strong>Return #${row.id} · Order #${row.order_id}</strong>
              <p class="muted">${esc(row.reason.replaceAll("_", " "))}${row.customer_name ? ` · ${esc(row.customer_name)}` : ""}${row.note ? ` · ${esc(row.note)}` : ""}</p>
              <p class="muted">${esc(isoDate(row.created_at))}</p>
            </div>
            <div class="end">
              <p class="tag ${row.refund_method === "none" ? "" : "amber"}">${row.refund_method === "none" ? "No refund" : `${esc(row.refund_method)} ${inr(row.refund_paise)}`}</p>
            </div>
          </div>`).join("")
      : `<div class="card empty"><h2>No returns yet</h2><p class="muted">Open a completed order and choose Record return.</p></div>`;
  }
}

async function openDispatch(orderId) {
  const order = state.orders.find((row) => row.id === Number(orderId));
  if (!order) return;
  let summary;
  try {
    summary = await api(`/orders/${order.id}/delivery-summary`);
  } catch (err) {
    toast(err.message);
    return;
  }
  const lines = summary.lines.filter((line) => line.remaining_qty > 0);
  if (!lines.length) {
    toast("Every line is already delivered, promised or returned.");
    return;
  }
  openSheet(
    `Dispatch order #${order.id}`,
    `<form class="sheet-form" data-form="dispatch" data-id="${order.id}">
       <p class="hint">Only the remaining quantity can be dispatched. Set a line to zero to keep it as a backorder.</p>
       ${lines.map((line) => `
         <label class="field">${esc(line.product_name)} · ${line.remaining_qty} left
           <input type="number" name="qty-${line.order_item_id}" min="0" max="${line.remaining_qty}" value="${line.remaining_qty}">
         </label>`).join("")}
       <label class="field">Courier (optional)<input name="courier" maxlength="60"></label>
       <label class="field">Route or area (optional)<input name="route" maxlength="60"></label>
       <label class="field">COD to collect in ₹ (optional)<input type="number" name="cod" min="0" step="1" value="0"></label>
       <p class="note" id="delivery-error" role="alert" hidden></p>
       <button class="btn primary" type="submit">Create dispatch</button>
       <p class="hint">Nothing is sent to the customer. Stock already left when the order was approved.</p>
     </form>`
  );
}

async function openReturn(orderId) {
  const order = state.orders.find((row) => row.id === Number(orderId));
  if (!order) return;
  let summary;
  try {
    summary = await api(`/orders/${order.id}/delivery-summary`);
  } catch (err) {
    toast(err.message);
    return;
  }
  const lines = summary.lines
    .map((line) => ({ ...line, returnable: Math.max(0, line.ordered_qty - line.returned_qty) }))
    .filter((line) => line.returnable > 0);
  if (!lines.length) {
    toast("Everything on this order is already returned.");
    return;
  }
  openSheet(
    `Return for order #${order.id}`,
    `<form class="sheet-form" data-form="return" data-id="${order.id}">
       <p class="hint">Resellable units go back to stock. Damaged units are received and written off. A swap moves the replacement out of stock.</p>
       ${lines.map((line) => `
         <div class="line-item">
           <div><div class="name">${esc(line.product_name)}</div><div class="sub">${line.returnable} can still be returned</div></div>
           <div class="qty-pair">
             <input type="number" name="qty-${line.order_item_id}" min="0" max="${line.returnable}" value="0" aria-label="Quantity to return">
             <select name="condition-${line.order_item_id}" aria-label="Condition">
               <option value="resellable">Resellable</option>
               <option value="damaged">Damaged</option>
             </select>
           </div>
         </div>`).join("")}
       <label class="field">Reason
         <select name="reason">
           <option value="customer_changed_mind">Customer changed mind</option>
           <option value="damaged">Damaged</option>
           <option value="expired">Expired</option>
           <option value="wrong_item">Wrong item</option>
           <option value="other">Other</option>
         </select>
       </label>
       <label class="field">Refund
         <select name="refund_method">
           <option value="none">No refund</option>
           <option value="cash">Cash refund</option>
           <option value="credit">Credit the account</option>
         </select>
       </label>
       <label class="field">Refund amount in ₹ (zero for none)<input type="number" name="refund" min="0" step="1" value="0"></label>
       <label class="field">Replacement SKU for a wrong item (optional)
         <select name="replacement_sku">
           <option value="">No replacement</option>
           ${state.products.map((row) => `<option value="${esc(row.sku)}">${esc(row.name)} · ${row.stock_qty} left</option>`).join("")}
         </select>
       </label>
       <label class="field">Replacement quantity<input type="number" name="replacement_qty" min="0" max="99" value="0"></label>
       <label class="field">Note (optional)<input name="note" maxlength="120"></label>
       <p class="note" id="return-error" role="alert" hidden></p>
       <button class="btn primary" type="submit">Record return</button>
     </form>`
  );
}

async function openDelivery(deliveryId) {
  let row;
  try {
    row = await api(`/deliveries/${deliveryId}`);
  } catch (err) {
    toast(err.message);
    return;
  }
  const next = DELIVERY_NEXT[row.status] || [];
  openSheet(
    `Delivery #${row.id} · order #${row.order_id}`,
    `<p class="tag ${DELIVERY_TONE[row.status] || ""}">${esc(row.status)}</p>
     <p class="muted">${esc(row.route || "No route")}${row.courier ? ` · ${esc(row.courier)}` : ""}</p>
     ${row.items.map((line) => `<div class="line-item"><div><div class="name">${esc(line.product_name)}</div><div class="sub">${esc(line.sku || "No SKU")}</div></div><div class="money"><strong>${line.quantity}</strong></div></div>`).join("")}
     ${row.cod_amount_paise ? `<div class="total"><span>COD expected</span><strong>${inr(row.cod_amount_paise)}</strong></div>` : ""}
     ${row.pod_name ? `<p class="note">Received by ${esc(row.pod_name)}${row.pod_note ? ` · ${esc(row.pod_note)}` : ""}</p>` : ""}
     <h2 class="sub">History</h2>
     ${row.events.map((event) => `<div class="line-item"><div><div class="name">${esc(event.status)}</div><div class="sub">${esc(isoDate(event.created_at))}${event.note ? ` · ${esc(event.note)}` : ""}</div></div><div class="money">${esc(event.actor || "")}</div></div>`).join("")}
     ${next.length ? `
     <form class="sheet-form" data-form="delivery-status" data-id="${row.id}">
       <label class="field">New status
         <select name="status">${next.map((status) => `<option value="${status}">${status}</option>`).join("")}</select>
       </label>
       <label class="field">Received by (needed for Delivered)<input name="pod_name" maxlength="60" value="${esc(row.pod_name || "")}"></label>
       <label class="field">COD collected in ₹<input type="number" name="cod" min="0" step="1" value="${Math.round((row.cod_collected_paise || row.cod_amount_paise || 0) / 100)}"></label>
       <label class="field">Note<input name="note" maxlength="120"></label>
       <p class="note" id="delivery-error" role="alert" hidden></p>
       <button class="btn primary" type="submit">Save status</button>
     </form>` : `<p class="hint">This delivery is closed. History stays here.</p>`}
     <button class="btn ghost" data-close>Close</button>`
  );
}

/* ------------------------------------------------------------------ inventory */
function renderInventory() {
  const list = $("#stock-list");
  if (!list) return;
  const rows = [...state.products].sort((a, b) => {
    const al = a.reorder_level !== null && a.stock_qty <= a.reorder_level ? 0 : 1;
    const bl = b.reorder_level !== null && b.stock_qty <= b.reorder_level ? 0 : 1;
    return al - bl || a.name.localeCompare(b.name);
  });
  list.innerHTML = rows.map((row) => {
    const low = row.reorder_level !== null && row.stock_qty <= row.reorder_level;
    return `
      <div class="row-card">
        <div>
          <strong>${esc(row.name)}</strong>
          <p class="muted">${esc(row.sku)} · ${esc(row.pack_size || "")}${row.reorder_level === null ? "" : ` · reorder at ${row.reorder_level}`}</p>
        </div>
        <div class="end">
          <p class="tag ${low ? "amber" : ""}">${row.stock_qty} left</p>
          <button class="btn ghost" data-stock="${esc(row.sku)}">${t("action.change", "Change")}</button>
        </div>
      </div>`;
  }).join("");

  const ledger = $("#ledger-list");
  if (ledger) {
    ledger.innerHTML = state.movements.length
      ? state.movements.map((row) => `
          <div class="row-card">
            <div>
              <strong>${row.delta > 0 ? "+" : ""}${row.delta} × ${esc(row.product_name)}</strong>
              <p class="muted">${esc(isoDate(row.created_at))} · ${esc(row.reason)}${row.note ? ` · ${esc(row.note)}` : ""}${row.order_id && !`${row.note || ""}`.includes("#") ? ` · order #${row.order_id}` : ""}</p>
            </div>
            <span class="muted">${row.balance_after} now</span>
          </div>`).join("")
      : `<div class="card empty"><h2>No stock movements yet</h2><p class="muted">Receive stock to start the ledger.</p></div>`;
  }
}

function stockSheet(sku) {
  const row = productFor(sku);
  if (!row) return;
  openSheet(
    "Change stock",
    `<p class="muted">${esc(row.name)} · ${row.stock_qty} in stock</p>
     <form class="sheet-form" data-form="stock" data-sku="${esc(sku)}">
       <label class="field">Movement
         <select name="reason">
           <option value="restock">Goods received (+)</option>
           <option value="damage">Damaged or expired (−)</option>
           <option value="return">Customer return (−)</option>
           <option value="adjustment">Stock correction (−)</option>
         </select>
       </label>
       <label class="field">Quantity
         <input type="number" name="qty" value="10" min="1" max="999" required>
       </label>
       <label class="field">Note (optional)
         <input name="note" maxlength="80" placeholder="Supplier bill number">
       </label>
       <p class="note" id="stock-error" role="alert" hidden></p>
       <button class="btn primary" type="submit">Save movement</button>
       <p class="hint">Every change writes a ledger row with the balance after it.</p>
     </form>`
  );
}

/* ------------------------------------------------------------------ customers */
function renderCustomers() {
  const list = $("#customer-list");
  if (!list) return;
  list.innerHTML = state.customers.map((row) => `
    <div class="row-card">
      <div>
        <strong>${esc(row.name)}</strong>
        <p class="muted">${row.credit_limit_paise === 0 ? "Cash only" : `Limit ${inr(row.credit_limit_paise)} · ${inr(row.available_credit_paise)} available`}</p>
        <p>${row.unpaid_paise > 0 ? `<span class="tag red">${inr(row.unpaid_paise)} due</span>` : `<span class="tag green">No balance</span>`}</p>
      </div>
      <div class="end">
        ${row.unpaid_paise > 0 ? `<button class="btn ghost" data-pay="${esc(row.key)}">${t("action.record", "Record")}</button>` : ""}
        <button class="btn ghost" data-customer="${esc(row.key)}">${t("action.details", "Details")}</button>
        ${row.unpaid_paise > 0 ? `<button class="btn ghost" data-reminder="${esc(row.key)}">${t("action.remind", "Remind")}</button>` : ""}
      </div>
    </div>`).join("");
}

function paymentSheet(key) {
  const row = customerFor(key);
  if (!row) return;
  openSheet(
    "Record payment",
    `<p class="muted">${esc(row.name)} · ${inr(row.unpaid_paise)} outstanding</p>
     <form class="sheet-form" data-form="payment" data-key="${esc(key)}">
       <label class="field">Amount in ₹
         <input type="number" name="amount" min="1" step="1" value="${Math.min(500, Math.round(row.unpaid_paise / 100))}" required>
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
       <p class="hint">Overpayment is refused by the server. The new balance is read back after saving.</p>
     </form>`
  );
}

function customerSheet(key) {
  const row = customerFor(key);
  if (!row) return;
  const orders = state.orders.filter((order) => order.customer?.key === key).slice(0, 5);
  openSheet(
    row.name,
    `<p class="muted">${row.credit_limit_paise === 0 ? "Cash only" : `Limit ${inr(row.credit_limit_paise)}`}</p>
     <div class="total"><span>Outstanding</span><strong>${inr(row.unpaid_paise)}</strong></div>
     <h2 class="sub">Recent orders</h2>
     ${orders.length ? orders.map((order) => `
       <div class="line-item"><div><div class="name">#${order.id} · ${esc(statusOf(order)[0])}</div><div class="sub">${esc(isoDate(order.created_at))}</div></div><div class="money"><strong>${inr(order.total_paise)}</strong></div></div>`).join("")
       : `<p class="muted">No orders stored for this customer.</p>`}
     <button class="btn" data-close>Close</button>`
  );
}

const REMINDERS = {
  ta: (name, amount) => `வணக்கம் ${name}, உங்கள் கணக்கில் ${amount} நிலுவை உள்ளது. தயவுசெய்து பணம் செலுத்துங்கள்.`,
  en: (name, amount) => `Dear ${name}, ${amount} is outstanding on your account. Please pay at your earliest convenience.`,
  hi: (name, amount) => `नमस्ते ${name}, आपके खाते में ${amount} बकाया है। कृपया भुगतान करें।`,
};

function reminderSheet(key, lang = "ta") {
  const row = customerFor(key);
  if (!row) return;
  const draft = REMINDERS[lang](row.name, inr(row.unpaid_paise));
  openSheet(
    "Reminder draft",
    `<p class="tag amber">Draft · nothing is sent</p>
     <div class="lang-row" role="group" aria-label="Reminder language">
       ${["ta", "en", "hi"].map((code) => `<button class="chip" data-reminder-lang="${code}" data-key="${esc(key)}" aria-pressed="${code === lang}">${code.toUpperCase()}</button>`).join("")}
     </div>
     <p class="reminder-text" lang="${lang}" style="margin-top:14px">${esc(draft)}</p>
     <p class="hint">The amount comes from the customer record. WhatsApp is not connected; copy this text into your own chat.</p>
     <div class="row">
       <button class="btn primary" data-copy="${esc(draft)}">Copy draft</button>
       <button class="btn ghost" data-close>Close</button>
     </div>`
  );
}

/* -------------------------------------------------------------------- reports */
function renderReports() {
  const tiles = $("#report-tiles");
  if (!tiles) return;
  const s = state.summary || {};
  tiles.innerHTML = `
    <div class="stat"><span>${t("stat.revenue", "Revenue")}</span><strong>${inr(s.revenue_paise || 0)}</strong><small>${s.completed_orders || 0} ${t("stat.completed", "completed")}</small></div>
    <div class="stat"><span>${t("stat.units", "Units")}</span><strong>${s.units_sold || 0}</strong><small>${t("stat.sold", "sold")}</small></div>
    <div class="stat"><span>${t("stat.stock_value", "Stock value")}</span><strong>${inr(s.stock_value_paise || 0)}</strong><small>${t("stat.at_cost", "at cost")}</small></div>
    <div class="stat"><span>${t("stat.credit_out", "Credit out")}</span><strong>${inr(s.credit_outstanding_paise || 0)}</strong><small>${t("stat.unpaid", "unpaid")}</small></div>
    <div class="stat"><span>${t("stat.waiting", "Waiting")}</span><strong>${s.orders_pending_approval || 0}</strong><small>${t("stat.approval", "approval")}</small></div>
    <div class="stat"><span>${t("stat.on_hold", "On hold")}</span><strong>${s.orders_on_hold || 0}</strong><small>${t("stat.orders", "orders")}</small></div>`;
  $("#sales-body").innerHTML = state.sales.length
    ? state.sales.map((row) => `<tr><td>${esc(row.product)}</td><td>${row.units}</td><td class="num">${inr(row.revenue_paise)}</td></tr>`).join("")
    : `<tr><td colspan="3" class="muted">No completed sales yet.</td></tr>`;
}

/* ------------------------------------------------------------------- settings */
function renderSettings() {
  if (!state.me) return;
  const me = state.me;
  $("#me-card").innerHTML = `
    <p><strong>${esc(me.user.name)}</strong> · ${esc(me.user.email)}</p>
    <p class="muted">${esc(me.business.name)} · ${esc(me.business.role)} · one branch</p>`;
  $("#permissions").textContent = me.permissions.join(", ");
  const caps = state.capabilities;
  $("#capabilities").innerHTML = caps
    ? `<p class="muted">API ${esc(caps.api_version)} · ${esc(caps.sie_model)}</p>
       <p class="note ${caps.speech.available ? "" : "bad"}">Speech: ${caps.speech.available ? esc(caps.speech.engine) : esc(caps.speech.reason)}</p>
       <p class="note ${caps.ocr.available ? "" : "bad"}">Photos: ${caps.ocr.available ? esc(caps.ocr.engine) : esc(caps.ocr.reason)}</p>`
    : `<p class="muted">Capabilities are not available.</p>`;
}

/* ----------------------------------------------------------------------- chat */
function addMessage(html, who = "bot") {
  const el = document.createElement("article");
  el.className = `msg ${who}`;
  el.innerHTML = html;
  $("#chat").append(el);
  window.scrollTo(0, document.body.scrollHeight);
  return el;
}

function orderCard(order) {
  const [label, tone] = statusOf(order);
  const lines = order.items.map((line) => `
    <div class="line-item">
      <div>
        <div class="name">${esc(line.raw_name)}</div>
        <div class="sub">${esc(line.product_id || "No SKU")} · ${line.requested_qty} × ${line.unit_price_paise === null ? "—" : inr(line.unit_price_paise)}</div>
      </div>
      <div class="money"><strong>${line.line_total_paise === null ? "—" : inr(line.line_total_paise)}</strong></div>
    </div>`).join("");
  const canApprove = order.status === "AWAITING_APPROVAL";
  return `
    <p class="tag ${tone}">${esc(label)}</p>
    <p class="muted">Order #${order.id} · ${esc(order.customer?.name || "Walk-in")}</p>
    ${lines}
    <div class="total"><span>Total</span><strong>${order.total_paise === null ? "Not priced" : inr(order.total_paise)}</strong></div>
    ${order.hold_reason ? `<p class="note bad">${esc(order.hold_reason)}</p>` : ""}
    ${order.status === "NEEDS_CLARIFICATION" ? `<p class="note bad">The message was not clear enough to price. Send a corrected message; this draft stays in history.</p>` : ""}
    <div class="row">
      ${canApprove ? `<button class="btn primary" data-approve="${order.id}">Approve order</button>` : ""}
      <button class="btn ghost" data-order="${order.id}">Open</button>
    </div>
    <p class="meta">Prepared from “${esc(order.raw_message)}”. Stock does not move until approval.</p>`;
}

async function prepare(text, customerKey) {
  const order = await api("/orders", {
    method: "POST",
    key: uuid(),
    body: { text, customer_key: customerKey || null, assumed_quantity: 1 },
  });
  addMessage(orderCard(order));
  await loadData();
  renderAll();
  return order;
}

async function submitComposer(event) {
  event.preventDefault();
  const input = $("#message");
  const text = input.value.trim();
  if (!text) return;
  const customerKey = $("#ask-customer").value;
  addMessage(`<p>${esc(text)}</p><p class="meta">You · just now</p>`, "user");
  input.value = "";
  if (!navigator.onLine) {
    enqueue(text, customerKey);
    addMessage(`<p class="tag amber">Queued, not sent</p><p>The message is saved on this device. It will be prepared when the connection returns.</p>`);
    toast("Offline. The draft is queued on this device.");
    return;
  }
  try {
    await prepare(text, customerKey);
  } catch (err) {
    if (err.code === "offline" || err.status === 0) {
      enqueue(text, customerKey);
      addMessage(`<p class="tag amber">Queued, not sent</p><p>The server could not be reached. The message is saved on this device.</p>`);
      return;
    }
    addMessage(`<p class="tag red">Not prepared</p><h3>${esc(err.message)}</h3>
      ${err.details?.field ? `<p class="muted">Field: ${esc(err.details.field)}</p>` : ""}
      <p class="trace">trace ${esc(err.trace)}</p>
      <p class="meta">Nothing was created.</p>`);
  }
}

/* ------------------------------------------------------------------- actions */
document.addEventListener("click", async (event) => {
  const target = event.target;

  const close = target.closest("[data-close]");
  if (close) {
    const dialog = close.closest("dialog");
    if (dialog) dialog.close();
    return;
  }

  const goButton = target.closest("[data-go]");
  if (goButton) { go(goButton.dataset.go); return; }

  const lang = target.closest("[data-lang]");
  if (lang) { setLang(lang.dataset.lang); return; }

  const prompt = target.closest("[data-prompt]");
  if (prompt) {
    go("ask");
    $("#message").value = prompt.dataset.prompt;
    $("#message").focus();
    return;
  }

  const filter = target.closest("[data-filter]");
  if (filter) {
    state.filter = filter.dataset.filter;
    $$("[data-filter]").forEach((chip) => chip.classList.toggle("on", chip === filter));
    renderOrders();
    return;
  }

  const orderButton = target.closest("[data-order]");
  if (orderButton) { openOrder(orderButton.dataset.order); return; }

  const approve = target.closest("[data-approve]");
  if (approve) { await approveOrder(approve.dataset.approve); return; }

  const reject = target.closest("[data-reject]");
  if (reject) { rejectSheet(reject.dataset.reject); return; }

  const cancel = target.closest("[data-cancel]");
  if (cancel) { cancelSheet(cancel.dataset.cancel); return; }

  const dispatch = target.closest("[data-dispatch]");
  if (dispatch) { await openDispatch(dispatch.dataset.dispatch); return; }

  const returnButton = target.closest("[data-return]");
  if (returnButton) { await openReturn(returnButton.dataset.return); return; }

  const delivery = target.closest("[data-delivery]");
  if (delivery) { await openDelivery(delivery.dataset.delivery); return; }

  const stock = target.closest("[data-stock]");
  if (stock) { stockSheet(stock.dataset.stock); return; }

  const pay = target.closest("[data-pay]");
  if (pay) { paymentSheet(pay.dataset.pay); return; }

  const customer = target.closest("[data-customer]");
  if (customer) { customerSheet(customer.dataset.customer); return; }

  const reminder = target.closest("[data-reminder]");
  if (reminder) { reminderSheet(reminder.dataset.reminder); return; }

  const reminderLang = target.closest("[data-reminder-lang]");
  if (reminderLang) { reminderSheet(reminderLang.dataset.key, reminderLang.dataset.reminderLang); return; }

  const copy = target.closest("[data-copy]");
  if (copy) {
    try {
      await navigator.clipboard.writeText(copy.dataset.copy);
      toast("Draft copied.");
    } catch {
      toast("Select the draft text and copy it.");
    }
    return;
  }

  const sendQueued = target.closest("[data-send-queued]");
  if (sendQueued) { await flushQueue(); return; }

  const dropQueued = target.closest("[data-drop-queued]");
  if (dropQueued) {
    state.queue = state.queue.filter((row) => row.id !== dropQueued.dataset.dropQueued);
    saveQueue();
    toast("Queued draft discarded.");
    return;
  }
});

$("#menu-btn").addEventListener("click", () => drawer.showModal());
$("#lang-chip").addEventListener("click", () => go("settings"));
$("#auth-form").addEventListener("submit", submitAuth);
$("#composer").addEventListener("submit", submitComposer);
$("#logout-btn").addEventListener("click", logout);

[drawer, sheet].forEach((dialog) => {
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
});

sheet.addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const data = new FormData(form);

  if (form.dataset.form === "stock") {
    const reason = String(data.get("reason"));
    const qty = Number(data.get("qty"));
    const error = $("#stock-error");
    if (!qty || qty < 1) {
      error.textContent = "Enter a quantity of at least 1.";
      error.hidden = false;
      return;
    }
    const delta = reason === "restock" ? qty : -qty;
    try {
      await api("/stock/movements", {
        method: "POST",
        key: uuid(),
        body: { sku: form.dataset.sku, delta, reason, note: String(data.get("note") || "").trim() || null },
      });
      sheet.close();
      await loadData();
      renderAll();
      toast("Stock movement saved.");
    } catch (err) {
      error.textContent = err.message;
      error.hidden = false;
    }
    return;
  }

  if (form.dataset.form === "payment") {
    const amount = Math.round(Number(data.get("amount")) * 100);
    const method = String(data.get("method"));
    const error = $("#pay-error");
    try {
      const result = await api(`/customers/${encodeURIComponent(form.dataset.key)}/payments`, {
        method: "POST",
        key: uuid(),
        body: { amount_paise: amount, method },
      });
      sheet.close();
      await loadData();
      renderAll();
      toast(`${inr(result.amount_paise)} received. Balance is now ${inr(result.balance_after_paise)}.`);
    } catch (err) {
      error.textContent = err.message;
      error.hidden = false;
    }
    return;
  }

  if (form.dataset.form === "dispatch") {
    const error = $("#delivery-error");
    const lines = [];
    for (const input of form.querySelectorAll("input[name^='qty-']")) {
      const quantity = Number(input.value || 0);
      if (quantity > 0) {
        lines.push({ order_item_id: Number(input.name.slice(4)), quantity });
      }
    }
    if (!lines.length) {
      error.textContent = "Dispatch at least one unit, or close this sheet.";
      error.hidden = false;
      return;
    }
    try {
      await api(`/orders/${form.dataset.id}/deliveries`, {
        method: "POST",
        key: uuid(),
        body: {
          courier: String(data.get("courier") || "").trim() || null,
          route: String(data.get("route") || "").trim() || null,
          cod_amount_paise: Math.round(Number(data.get("cod") || 0) * 100),
          lines,
        },
      });
      sheet.close();
      await loadData();
      renderAll();
      go("delivery");
      toast("Dispatch created. Mark it delivered when the goods arrive.");
    } catch (err) {
      error.textContent = err.message;
      error.hidden = false;
    }
    return;
  }

  if (form.dataset.form === "delivery-status") {
    const error = $("#delivery-error");
    const status = String(data.get("status"));
    const body = {
      status,
      pod_name: String(data.get("pod_name") || "").trim() || null,
      pod_note: String(data.get("note") || "").trim() || null,
      note: String(data.get("note") || "").trim() || null,
    };
    if (status === "DELIVERED") {
      body.cod_collected_paise = Math.round(Number(data.get("cod") || 0) * 100);
    }
    try {
      await api(`/deliveries/${form.dataset.id}/status`, { method: "POST", key: uuid(), body });
      sheet.close();
      await loadData();
      renderAll();
      toast(`Delivery updated to ${status}.`);
    } catch (err) {
      error.textContent = err.message;
      error.hidden = false;
    }
    return;
  }

  if (form.dataset.form === "return") {
    const error = $("#return-error");
    const lines = [];
    for (const input of form.querySelectorAll("input[name^='qty-']")) {
      const quantity = Number(input.value || 0);
      if (quantity > 0) {
        const orderItemId = Number(input.name.slice(4));
        const condition = form.querySelector(`[name='condition-${orderItemId}']`);
        lines.push({
          order_item_id: orderItemId,
          quantity,
          condition: condition ? condition.value : "resellable",
        });
      }
    }
    if (!lines.length) {
      error.textContent = "Enter a quantity for at least one line.";
      error.hidden = false;
      return;
    }
    const replacement = String(data.get("replacement_sku") || "");
    const body = {
      lines,
      reason: String(data.get("reason")),
      refund_method: String(data.get("refund_method")),
      refund_paise: Math.round(Number(data.get("refund") || 0) * 100),
      note: String(data.get("note") || "").trim() || null,
    };
    if (replacement) {
      body.replacement_sku = replacement;
      body.replacement_qty = Number(data.get("replacement_qty") || 0);
    }
    try {
      await api(`/orders/${form.dataset.id}/returns`, { method: "POST", key: uuid(), body });
      sheet.close();
      await addMessage(`<p class="tag green">Return recorded</p><h3>Stock is back in the ledger</h3><p class="muted">Resellable units are in stock. Damaged units were written off. Refunds are recorded, never sent.</p>`);
      await loadData();
      renderAll();
      go("delivery");
      toast("Return recorded.");
    } catch (err) {
      error.textContent = err.message;
      error.hidden = false;
    }
    return;
  }

  if (form.dataset.form === "reject" || form.dataset.form === "cancel") {
    const id = form.dataset.id;
    const note = String(data.get("note") || "").trim() || null;
    const path = form.dataset.form === "reject" ? "reject" : "cancel";
    try {
      await api(`/orders/${id}/${path}`, { method: "POST", key: uuid(), body: { note } });
      sheet.close();
      addMessage(`<p class="tag">${path === "reject" ? "Rejected" : "Cancelled"}</p><h3>Order #${id} ${path === "reject" ? "was rejected" : "was cancelled"}</h3><p class="muted">${path === "cancel" ? "Stock was returned and a ledger row was written." : "Stock did not move."}</p>`);
      await loadData();
      renderAll();
    } catch (err) {
      toast(err.message);
    }
  }
});

window.addEventListener("online", () => {
  $("#offline-banner").hidden = true;
  flushQueue({ quiet: true });
});
window.addEventListener("offline", () => { $("#offline-banner").hidden = false; });
window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installPrompt = event;
  $("#install-btn").hidden = false;
});
$("#install-btn").addEventListener("click", async () => {
  if (!installPrompt) return;
  installPrompt.prompt();
  await installPrompt.userChoice;
  installPrompt = null;
  $("#install-btn").hidden = true;
});

/* ----------------------------------------------------------------------- boot */
async function boot() {
  setLang(state.lang);
  $("#offline-banner").hidden = navigator.onLine;
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("sw.js").catch(() => {});
  }
  let status = { setup_required: false };
  try {
    status = await api("/auth/status", { csrf: false });
  } catch (err) {
    authEl.hidden = false;
    appEl.hidden = true;
    $("#auth-title").textContent = "Server unavailable";
    $("#auth-lede").textContent = "The app shell loaded, but the API did not answer. Start the API and try again.";
    $("#auth-form").hidden = true;
    // The shell can load from the service worker cache while the API is down.
    // Give the owner one clear way back instead of leaving a dead end.
    $("#auth-retry")?.remove();
    const retry = document.createElement("button");
    retry.id = "auth-retry";
    retry.className = "btn primary";
    retry.type = "button";
    retry.textContent = "Try again";
    retry.addEventListener("click", () => location.reload());
    $("#auth-form").insertAdjacentElement("afterend", retry);
    return;
  }
  if (status.authenticated) {
    try {
      state.me = await api("/me");
      showApp();
      go("home", { focus: false });
      await loadData();
      renderAll();
      flushQueue({ quiet: true });
    } catch (err) {
      showAuth(status.setup_required ? "setup" : "login");
    }
  } else {
    showAuth(status.setup_required ? "setup" : "login");
  }
}

boot();
