const $ = (s, el = document) => el.querySelector(s);

/** Element builder. Strings are always added as text, so nothing a resident types can run as code. */
function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props ?? {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k in el && typeof v !== "string") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...kids.flat(3).filter((k) => k !== null && k !== undefined && k !== false));
  return el;
}

const MANAGERS = ["ADMIN", "COMMITTEE"];
const ROLE = { ADMIN: "Building admin", COMMITTEE: "Committee", RESIDENT: "Resident", GUARD: "Gate", STAFF: "Maintenance" };
const ROOM = { ROOFTOP_HALL: "Rooftop hall", BBQ_DECK: "BBQ deck", GYM: "Gym", CONFERENCE_ROOM: "Meeting room" };
const SLOT = { MORNING: "Morning", AFTERNOON: "Afternoon", EVENING: "Evening" };
const BILL = { SERVICE_CHARGE: "Service charge", UTILITY: "Utilities", PARKING: "Parking", MAINTENANCE: "Repair work" };
const KIND = { PLUMBING: "Plumbing", ELECTRICAL: "Electrical", LIFT: "Lift", SECURITY: "Security", CLEANING: "Cleaning", OTHER: "Other" };
const LEVEL = { LOW: "Low", MEDIUM: "Normal", HIGH: "High", URGENT: "Urgent" };
const STATE = { OPEN: "New", IN_PROGRESS: "In progress", RESOLVED: "Fixed", CLOSED: "Closed" };
const VISIT = { EXPECTED: "Expected", CHECKED_IN: "Inside", CHECKED_OUT: "Left", CANCELLED: "Cancelled" };
const AUDIENCE = { ALL: "Everyone", RESIDENTS: "Residents", STAFF: "Staff", COMMITTEE: "Committee" };
const TABS = [
  ["today", "Today", () => true],
  ["bills", "Bills", (r) => manager(r) || r === "RESIDENT"],
  ["repairs", "Repairs", (r) => r !== "GUARD"],
  ["gate", "Visitors", (r) => r !== "STAFF"],
  ["rooms", "Rooms", (r) => manager(r) || r === "RESIDENT"],
  ["notices", "Notices", () => true],
];
const manager = (r = S.user.role) => MANAGERS.includes(r);
const taka = (n) => `৳${Number(n).toLocaleString("en-US")}`;
const pad = (n) => String(n).padStart(2, "0");
const dayIso = (n = 0) => { const d = new Date(); d.setDate(d.getDate() + n); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; };
const gap = (iso) => Math.round((new Date(`${iso}T00:00`) - new Date(`${dayIso()}T00:00`)) / 864e5);
const nice = (iso) => { const g = gap(iso); return g === 0 ? "today" : g === 1 ? "tomorrow" : g === -1 ? "yesterday" : new Date(`${iso}T00:00`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" }); };
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

const S = { user: null, token: null, demo: false, tab: "today", flat: null, room: "ROOFTOP_HALL", data: {} };
const keep = { get: (k) => { try { return sessionStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { v === null ? sessionStorage.removeItem(k) : sessionStorage.setItem(k, v); } catch { /* private window */ } } };

/* ---------- transport: the real server, or the in-browser copy on the public demo ---------- */
let demo = null;
async function start() {
  if ($('meta[name="fluxora-backend"]')?.content === "browser") {
    const [{ createDemo }, data] = await Promise.all([import("./demo.js"), fetch("demo_data.json").then((r) => r.json())]);
    const KEY = "fluxora_demo_v2";
    demo = createDemo(data, {
      load: () => { try { const s = JSON.parse(localStorage.getItem(KEY)); return s?.day === dayIso() ? s.state : null; } catch { return null; } },
      save: (state) => { try { localStorage.setItem(KEY, JSON.stringify({ day: dayIso(), state })); } catch { /* kept in memory */ } },
    });
  }
  S.demo = (await send("GET", "/api/health")).demo;
  S.token = keep.get("fluxora_token");
  if (S.token) { try { S.user = await send("GET", "/api/me"); } catch { S.token = null; } }
  if (S.user) await load();
  draw();
}
async function send(method, path, body) {
  let status, data;
  if (demo) ({ status, data } = await demo.request(method, path, body, S.token));
  else {
    let res;
    try { res = await fetch(path, { method, headers: { ...(body && { "Content-Type": "application/json" }), ...(S.token && { Authorization: `Bearer ${S.token}` }) }, body: body && JSON.stringify(body) }); } catch { throw new Error("The server cannot be reached. Check that it is running."); }
    status = res.status;
    data = await res.json();
  }
  if (status === 401 && S.user) { signOut(); throw new Error("You were signed out. Sign in again."); }
  if (status >= 400) throw new Error(data.error);
  return data;
}
async function load() {
  const keys = ["units", "invoices", "tickets", "visitors", "bookings", "notices", "summary"];
  const all = await Promise.all(keys.map((k) => send("GET", `/api/${k}`)));
  S.data = Object.fromEntries(keys.map((k, i) => [k, all[i]]));
}
let toastTimer;
function toast(text, bad) {
  const t = $("#toast");
  t.textContent = text;
  t.className = `toast on${bad ? " bad" : ""}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.className = "toast"; }, 4000);
}
/** Run a change, refresh, and say what happened. */
async function act(path, body, done) {
  try { const r = await send("POST", path, body ?? {}); await load(); draw(); toast(typeof done === "function" ? done(r) : done); return r; }
  catch (e) { toast(e.message, true); return null; }
}
function signOut() { S.user = S.token = S.flat = null; S.tab = "today"; keep.set("fluxora_token", null); draw(); }
async function signIn(username, password) {
  const r = await send("POST", "/api/auth/login", { username, password });
  S.token = r.token; S.user = r.user;
  keep.set("fluxora_token", r.token);
  await load();
  draw();
}

/* ---------- the building ---------- */
const svg = (html) => { const t = document.createElement("template"); t.innerHTML = html; return t.content.firstElementChild; }; // fixed drawings only, never user text
const windowArt = (kind, n) => {
  const lit = kind === "OCCUPIED", fix = kind === "MAINTENANCE", glass = lit ? "var(--lit)" : "var(--unlit)";
  const pane = (x, w) => `<rect x="${x}" y="16" width="${w}" height="46" fill="${glass}" stroke="var(--frame)" stroke-width="4"/><path d="M${x + w / 2} 16v46M${x} 34h${w}" stroke="var(--frame)" stroke-width="2.500"/>`;
  const wash = lit ? [`<path d="M118 47h20l-3 21h-14z" fill="#f6f1e6"/><path d="M143 47h17v15h-17z" fill="#c4161c"/><path d="M147 47v15M153 47v15M143 54h17" stroke="#f6efe0" stroke-width="1.500"/>`, `<path d="M122 47h13l2 17h-17z" fill="#2c6e8f"/><path d="M142 47h7v20h-7z" fill="#f2b21c"/>`, `<path d="M120 47h16v11h-16z" fill="#0c6b47"/><path d="M141 47h18l-2 19h-14z" fill="#f6f1e6"/>`, ""][n % 4] : "";
  return svg(`<svg viewBox="0 0 176 92" aria-hidden="true">${pane(12, 40)}${n % 2 ? "" : '<rect x="60" y="42" width="24" height="17" rx="2" fill="var(--frame)"/><circle cx="72" cy="50.500" r="5.500" fill="none" stroke="var(--unlit)" stroke-width="2"/>'}<rect x="104" y="12" width="62" height="68" fill="${glass}" stroke="var(--frame)" stroke-width="4"/><path d="M135 12v68" stroke="var(--frame)" stroke-width="2.500"/>${lit ? `<path d="M106 14h12q-1 32-12 62zM164 14h-12q1 32 12 62z" fill="var(--curtain)" opacity=".8"/><path d="M104 47h62" stroke="var(--ink)" stroke-width="1"/>${wash}` : ""}${fix ? '<path d="M100 20l70 44M170 20l-70 44" stroke="#f2b21c" stroke-width="7"/><path d="M100 20l70 44M170 20l-70 44" stroke="#111" stroke-width="7" stroke-dasharray="7 9"/>' : ""}<path d="M98 82h74M100 62h70M102 62v20M112 62v20M122 62v20M132 62v20M142 62v20M152 62v20M162 62v20M170 62v20" stroke="var(--grille)" stroke-width="2.800" fill="none"/></svg>`);
};
function flags(code) {
  const d = S.data, out = [];
  const owed = (d.invoices ?? []).filter((i) => i.unit_code === code && i.status !== "PAID");
  const fixes = (d.tickets ?? []).filter((t) => t.unit_code === code && ["OPEN", "IN_PROGRESS"].includes(t.status));
  const guests = (d.visitors ?? []).filter((v) => v.unit_code === code && (v.status === "CHECKED_IN" || (v.status === "EXPECTED" && v.expected_date === dayIso())));
  if (owed.length) out.push(h("span", { class: owed.some((i) => i.status === "OVERDUE") ? "flag bad" : "flag" }, owed.some((i) => i.status === "OVERDUE") ? "Overdue" : "Bill"));
  if (fixes.length) out.push(h("span", { class: fixes.some((t) => t.priority === "URGENT") ? "flag bad" : "flag" }, "Repair"));
  if (guests.length) out.push(h("span", { class: "flag" }, "Guest"));
  return out;
}
function tower(live) {
  const go = (tab, set) => () => { Object.assign(S, set, { tab }); draw(); $("#panel")?.focus({ preventScroll: true }); if (innerWidth < 960) $("#panel")?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); };
  const can = (tab) => live && TABS.find((t) => t[0] === tab)[2](S.user.role);
  const place = (cls, label, tab, set) => (can(tab) ? h("button", { type: "button", class: cls, onclick: go(tab, set) }, label) : h("div", { class: cls }, label));
  const units = live ? S.data.units : [4, 3, 2, 1].flatMap((f) => [1, 2].map((n) => ({ unit_code: `A-${f}0${n}`, floor_no: f, occupancy: f === 2 && n === 2 ? "VACANT" : "OCCUPIED", resident_name: "" })));
  const floors = [...new Set(units.map((u) => u.floor_no))].sort((a, b) => b - a);
  const flat = (u, n) => {
    const kids = [windowArt(u.occupancy, n + u.floor_no * 3), h("span", { class: "plate" }, h("b", {}, u.unit_code), live && h("span", {}, u.resident_name || { VACANT: "To let", MAINTENANCE: "Being repaired", OCCUPIED: "" }[u.occupancy])), live && h("span", { class: "flags" }, flags(u.unit_code))];
    if (!live) return h("div", { class: "flat" }, kids);
    const on = S.flat === u.unit_code;
    return h("button", { type: "button", class: `flat${u.unit_code === S.user.unit_code ? " mine" : ""}`, "aria-pressed": String(on), onclick: () => { S.flat = on ? null : u.unit_code; draw(); } }, kids);
  };
  return h("div", { class: "tower" },
    h("div", { class: "roof" }, place("deck", "Rooftop hall", "rooms", { room: "ROOFTOP_HALL" }), h("div", { class: "tank", "aria-hidden": "true" }), place("deck", "BBQ deck", "rooms", { room: "BBQ_DECK" })),
    h("div", { class: "floors" }, floors.map((f) => h("div", { class: "floor" }, units.filter((u) => u.floor_no === f).map(flat)))),
    h("div", { class: "ground" }, place("shop", "Gym", "rooms", { room: "GYM" }), place("door", "Gate", "gate", {}), place("shop", "Meeting room", "rooms", { room: "CONFERENCE_ROOM" })),
    h("div", { class: "street", "aria-hidden": "true" }));
}

/* ---------- forms ---------- */
function ask({ title, fields, button, path, done, extra }) {
  const error = h("p", { class: "error", role: "alert" });
  const inputs = fields.filter(Boolean).map(({ label, name, kind = "input", options, hint, ...rest }) => {
    const id = `f-${name}`;
    if (rest.type === "checkbox") return h("label", { class: "check" }, h("input", { name, ...rest }), label);
    const el = kind === "select" ? h("select", { id, name }, Object.entries(options).map(([v, t]) => h("option", { value: v, selected: v === rest.value }, t))) : h(kind, { id, name, ...rest });
    return h("div", { class: "field" }, h("label", { for: id }, label), el, hint && h("small", {}, hint));
  });
  const dialog = h("dialog", { class: "ask", "aria-label": title, onclose: () => dialog.remove(), onclick: (e) => { if (e.target === dialog) dialog.close(); } },
    h("form", { method: "dialog", onsubmit: async (e) => {
      e.preventDefault();
      const body = Object.fromEntries([...new FormData(e.target)].map(([k, v]) => [k, v === "on" ? true : v]));
      const submit = $("button[type=submit]", e.target);
      submit.disabled = true;
      try { const r = await send("POST", path, { ...extra, ...body }); await load(); dialog.close(); draw(); toast(done(r)); } catch (err) { error.textContent = err.message; submit.disabled = false; }
    } }, h("h2", {}, title), inputs, error, h("div", { class: "row" }, h("button", { type: "submit", class: "btn" }, button), h("button", { type: "button", class: "btn quiet", onclick: () => dialog.close() }, "Cancel"))));
  document.body.append(dialog);
  dialog.showModal();
}
const flatField = () => manager() && { label: "Flat", name: "unit_code", kind: "select", value: S.flat ?? undefined, options: Object.fromEntries(S.data.units.map((u) => [u.unit_code, u.resident_name ? `${u.unit_code}, ${u.resident_name}` : u.unit_code])) };
const newRepair = () => ask({ title: "Report a repair", button: "Send report", path: "/api/tickets", done: (t) => `Repair ${t.ticket_id} was sent to maintenance.`, fields: [flatField(), { label: "What is wrong?", name: "title", required: true, maxlength: 120, placeholder: "Kitchen tap drips" }, { label: "Type", name: "category", kind: "select", options: KIND }, { label: "How urgent?", name: "priority", kind: "select", options: LEVEL, value: "MEDIUM" }, { label: "Details", name: "description", kind: "textarea", rows: 3, maxlength: 1000 }] });
const newVisitor = () => ask({ title: "Invite a visitor", button: "Create pass", path: "/api/visitors", done: (v) => `Pass ${v.pass_code} is ready. Share the code with ${v.visitor_name}.`, fields: [flatField(), { label: "Visitor name", name: "visitor_name", required: true, maxlength: 120 }, { label: "Reason", name: "purpose", required: true, maxlength: 120, placeholder: "Family visit" }, { label: "Day", name: "expected_date", type: "date", required: true, value: dayIso(), min: dayIso(), max: dayIso(90) }] });
const newNotice = () => ask({ title: "Write a notice", button: "Publish notice", path: "/api/notices", done: () => "The notice is published.", fields: [{ label: "Title", name: "title", required: true, maxlength: 120 }, { label: "Message", name: "body", kind: "textarea", rows: 5, required: true, maxlength: 2000 }, { label: "Who should see it?", name: "audience", kind: "select", options: AUDIENCE }, { label: "Keep at the top", name: "pinned", type: "checkbox" }] });

/* ---------- panels ---------- */
const only = (rows) => (S.flat ? rows.filter((r) => r.unit_code === S.flat) : rows);
const badge = (text, tone) => h("span", { class: `badge ${tone ?? ""}` }, text);
const small = (text, onclick, quiet) => h("button", { type: "button", class: `btn small${quiet ? " quiet" : ""}`, onclick }, text);
const head = (title, ...right) => h("div", { class: "panel-head" }, h("h2", {}, title), right);
const none = (text) => h("p", { class: "none" }, text);
const pay = (i) => small(manager() ? "Mark as paid" : "Pay now", () => act(`/api/invoices/${i.invoice_id}/pay`, null, `${BILL[i.category]} for ${i.unit_code} is paid: ${taka(i.amount)}.`));
const late = (i) => (i.status === "OVERDUE" ? `${plural(-gap(i.due_date), "day")} late` : `due ${nice(i.due_date)}`);
const gateBtn = (v) => (v.status === "EXPECTED" && v.expected_date === dayIso() && (manager() || S.user.role === "GUARD") ? small("Let in", () => act(`/api/visitors/${v.pass_id}/checkin`, null, `${v.visitor_name} is inside.`)) : v.status === "CHECKED_IN" && (manager() || S.user.role === "GUARD") ? small("Check out", () => act(`/api/visitors/${v.pass_id}/checkout`, null, `${v.visitor_name} has left.`)) : null);
const fixBtn = (t) => (manager() || S.user.role === "STAFF" ? (t.status === "OPEN" ? small("Start", () => act(`/api/tickets/${t.ticket_id}/status`, { status: "IN_PROGRESS" }, `Repair ${t.ticket_id} is in progress.`)) : t.status === "IN_PROGRESS" ? small("Fixed", () => act(`/api/tickets/${t.ticket_id}/status`, { status: "RESOLVED" }, `Repair ${t.ticket_id} is fixed.`)) : null) : null);

const views = {
  today() {
    const d = S.data, todo = [];
    for (const v of only(d.visitors)) if (v.status === "CHECKED_IN" || (v.status === "EXPECTED" && v.expected_date === dayIso())) todo.push([v.unit_code, v.visitor_name, v.status === "CHECKED_IN" ? `${v.purpose}, inside now` : `${v.purpose}, expected today, pass ${v.pass_code}`, gateBtn(v)]);
    for (const t of only(d.tickets)) if (["OPEN", "IN_PROGRESS"].includes(t.status)) todo.push([t.unit_code, t.title, `${LEVEL[t.priority]}, ${STATE[t.status].toLowerCase()}${t.assigned_to ? `, ${t.assigned_to}` : ""}`, fixBtn(t), t.priority === "URGENT"]);
    for (const i of only(d.invoices)) if (i.status === "OVERDUE" || (i.status === "UNPAID" && !manager())) todo.push([i.unit_code, `${BILL[i.category]}, ${taka(i.amount)}`, late(i), pay(i), i.status === "OVERDUE"]);
    todo.sort((a, b) => Boolean(b[4]) - Boolean(a[4]));
    const s = d.summary;
    const line = manager() ? `${s.occupied_units} of ${s.total_units} flats are lived in. ${taka(s.collected_revenue)} has come in and ${taka(s.pending_dues)} is still owed.` : S.user.role === "RESIDENT" ? (s.pending_dues ? `You owe ${taka(s.pending_dues)}.` : "All your bills are paid.") : S.user.role === "GUARD" ? `${plural(s.inside_visitors, "visitor")} inside, ${s.expected_visitors} on the list.` : `${plural(s.open_tickets, "repair")} waiting.`;
    const pinned = d.notices.filter((n) => n.pinned);
    return [head(S.flat ? `${S.flat} today` : `Good ${new Date().getHours() < 12 ? "morning" : new Date().getHours() < 17 ? "afternoon" : "evening"}, ${S.user.full_name.split(" ")[0]}`), !S.flat && h("p", { class: "big" }, line), !S.flat && pinned.map((n) => h("div", { class: "pin" }, h("h3", {}, n.title), h("p", {}, n.body))),
      h("h3", { class: "sub" }, todo.length ? "Needs attention" : "Nothing needs attention"), h("ul", { class: "todo" }, todo.map(([code, title, note, button, hot]) => h("li", { class: hot ? "hot" : "" }, h("b", { class: "code" }, code), h("div", {}, h("strong", {}, title), h("span", {}, note)), button)))];
  },
  bills() {
    const rows = only(S.data.invoices);
    return [head("Bills"), rows.length ? h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, ["Flat", "For", "Amount", "Due", "Status", ""].map((t) => h("th", { scope: "col" }, t || h("span", { class: "sr" }, "Action"))))), h("tbody", {}, rows.map((i) => h("tr", {}, h("th", { scope: "row" }, i.unit_code), h("td", {}, BILL[i.category]), h("td", { class: "num" }, taka(i.amount)), h("td", {}, nice(i.due_date)), h("td", {}, i.status === "PAID" ? badge("Paid", "good") : i.status === "OVERDUE" ? badge(late(i), "bad") : badge("To pay")), h("td", {}, i.status !== "PAID" && pay(i))))))) : none("No bills here.")];
  },
  repairs() {
    const rows = only(S.data.tickets);
    return [head("Repairs", S.user.role !== "STAFF" && h("button", { type: "button", class: "btn", onclick: newRepair }, "Report a repair")), rows.length ? h("ul", { class: "cards" }, rows.map((t) => h("li", { class: ["RESOLVED", "CLOSED"].includes(t.status) ? "done" : "" }, h("div", { class: "card-top" }, h("b", { class: "code" }, t.unit_code), badge(STATE[t.status], { OPEN: "", IN_PROGRESS: "warm", RESOLVED: "good", CLOSED: "good" }[t.status]), ["HIGH", "URGENT"].includes(t.priority) && badge(LEVEL[t.priority], "bad")), h("h3", {}, t.title), t.description && h("p", {}, t.description), h("p", { class: "meta" }, `${KIND[t.category]}. ${t.assigned_to ? `With ${t.assigned_to}.` : "Nobody assigned yet."}`), h("div", { class: "row" }, fixBtn(t), t.status === "RESOLVED" && manager() && small("Close", () => act(`/api/tickets/${t.ticket_id}/status`, { status: "CLOSED" }, `Repair ${t.ticket_id} is closed.`), true))))) : none("No repairs here.")];
  },
  gate() {
    const rows = only(S.data.visitors), group = (title, list) => list.length ? [h("h3", { class: "sub" }, title), h("ul", { class: "todo" }, list.map((v) => h("li", {}, h("b", { class: "code" }, v.unit_code), h("div", {}, h("strong", {}, v.visitor_name), h("span", {}, `${v.purpose}, ${v.status === "EXPECTED" ? nice(v.expected_date) : VISIT[v.status].toLowerCase()}. Pass ${v.pass_code}`)), h("div", { class: "row" }, gateBtn(v), v.status === "EXPECTED" && S.user.role !== "GUARD" && small("Cancel", () => act(`/api/visitors/${v.pass_id}/cancel`, null, `The visit by ${v.visitor_name} is cancelled.`), true)))))] : null;
    return [head("Visitors", S.user.role !== "GUARD" && h("button", { type: "button", class: "btn", onclick: newVisitor }, "Invite a visitor")), group("Inside now", rows.filter((v) => v.status === "CHECKED_IN")), group("Expected", rows.filter((v) => v.status === "EXPECTED").reverse()), group("Earlier", rows.filter((v) => ["CHECKED_OUT", "CANCELLED"].includes(v.status))), !rows.length && none("No visitors here.")];
  },
  rooms() {
    const taken = S.data.bookings.filter((b) => b.facility_name === S.room), week = Array.from({ length: 10 }, (_, n) => dayIso(n));
    const unit = manager() ? S.flat ?? S.user.unit_code : S.user.unit_code;
    const cell = (date, slot) => {
      const b = taken.find((x) => x.booked_date === date && x.time_slot === slot);
      const say = `${ROOM[S.room]}, ${nice(date)}, ${SLOT[slot].toLowerCase()}`;
      if (!b) return h("button", { type: "button", class: "slot", "aria-label": `Book ${say}`, onclick: () => (unit ? act("/api/bookings", { facility_name: S.room, booked_date: date, time_slot: slot, unit_code: unit }, `${say}: booked for ${unit}.`) : toast("Choose a flat in the building first, then a time.", true)) }, "Book");
      const mine = b.unit_code && (manager() || b.unit_code === S.user.unit_code);
      return h("div", { class: `slot taken${mine ? " ours" : ""}` }, b.unit_code ?? "Taken", mine && h("button", { type: "button", class: "x", "aria-label": `Cancel ${say} for ${b.unit_code}`, onclick: () => act(`/api/bookings/${b.booking_id}/cancel`, null, `${say}: cancelled.`) }, "Cancel"));
    };
    return [head("Shared rooms"), h("div", { class: "seg", role: "group", "aria-label": "Room" }, Object.entries(ROOM).map(([k, t]) => h("button", { type: "button", "aria-pressed": String(S.room === k), onclick: () => { S.room = k; draw(); } }, t))), h("p", { class: "meta" }, manager() ? (unit ? `Booking for ${unit}. Tap another flat in the building to change it.` : "Tap a flat in the building, then choose a time for it.") : "Tap a free time to book it."),
      h("div", { class: "scroll" }, h("table", { class: "week" }, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Day"), Object.values(SLOT).map((t) => h("th", { scope: "col" }, t)))), h("tbody", {}, week.map((d) => h("tr", {}, h("th", { scope: "row" }, nice(d).replace(/^./, (c) => c.toUpperCase())), Object.keys(SLOT).map((s) => h("td", {}, cell(d, s))))))))];
  },
  notices() {
    return [head("Notices", manager() && h("button", { type: "button", class: "btn", onclick: newNotice }, "Write a notice")), h("div", { class: "board" }, S.data.notices.map((n) => h("article", { class: n.pinned ? "pin" : "sheet" }, h("h3", {}, n.title), h("p", {}, n.body), h("p", { class: "meta" }, `${n.author_name}, ${nice(n.created_at.slice(0, 10))}. For ${AUDIENCE[n.audience].toLowerCase()}.`))))];
  },
};

/* ---------- screens ---------- */
const themeBtn = () => h("button", { type: "button", class: "btn quiet small", onclick: (e) => { const n = document.documentElement.dataset.sky === "night" ? "day" : "night"; paint(n); try { localStorage.setItem("fluxora_sky", n); } catch { /* not remembered */ } e.currentTarget.textContent = n === "night" ? "Day" : "Night"; } }, document.documentElement.dataset.sky === "night" ? "Day" : "Night");
function paint(sky) { document.documentElement.dataset.sky = sky; $('meta[name="theme-color"]').content = sky === "night" ? "#0e1a26" : "#cfe2ec"; }

function login() {
  const error = h("p", { class: "error", role: "alert" });
  const go = async (u, p) => { error.textContent = ""; try { await signIn(u, p); } catch (e) { error.textContent = e.message; } };
  const quick = [["admin", "admin123", "Building admin"], ["resident", "res1234", "Resident"], ["guard", "guard123", "Gate"], ["staff", "staff123", "Maintenance"]];
  return h("div", { class: "screen login" }, h("div", { class: "scene" }, tower(false)),
    h("main", { class: "panel" }, h("h1", {}, "Fluxora"), h("p", { class: "big" }, "Bills, repairs, visitors and shared rooms for one building, on one screen."),
      h("form", { onsubmit: (e) => { e.preventDefault(); const f = new FormData(e.target); go(f.get("username"), f.get("password")); } }, h("div", { class: "field" }, h("label", { for: "u" }, "Username"), h("input", { id: "u", name: "username", autocomplete: "username", required: true })), h("div", { class: "field" }, h("label", { for: "p" }, "Password"), h("input", { id: "p", name: "password", type: "password", autocomplete: "current-password", required: true })), error, h("button", { class: "btn", type: "submit" }, "Sign in")),
      S.demo && h("div", { class: "quick" }, h("p", {}, "This is a demo building. Look around as:"), h("div", { class: "row" }, quick.map(([u, p, t]) => h("button", { type: "button", class: "btn quiet", onclick: () => go(u, p) }, t)))), h("div", { class: "row foot" }, themeBtn())));
}
function desk() {
  const tabs = TABS.filter((t) => t[2](S.user.role));
  return h("div", { class: "screen" },
    h("div", { class: "scene" }, h("header", { class: "bar" }, h("div", {}, h("h1", {}, "Shapla Tower"), h("p", {}, "Road 7, Dhanmondi")), h("div", { class: "row" }, themeBtn(), h("button", { type: "button", class: "btn quiet small", onclick: signOut }, "Sign out"))), tower(true)),
    h("div", { class: "work" }, h("nav", { class: "tabs", "aria-label": "Sections" }, tabs.map(([k, t]) => h("button", { type: "button", "aria-current": S.tab === k ? "page" : undefined, onclick: () => { S.tab = k; draw(); } }, k === "gate" && S.user.role === "GUARD" ? "Gate" : t))),
      h("main", { class: "panel", id: "panel", tabindex: "-1" }, h("p", { class: "who" }, `${S.user.full_name}, ${ROLE[S.user.role].toLowerCase()}${S.user.unit_code ? `, ${S.user.unit_code}` : ""}`), S.flat && h("p", { class: "filter" }, `Showing ${S.flat} only.`, h("button", { type: "button", class: "link", onclick: () => { S.flat = null; draw(); } }, "Show the whole building")), views[S.tab]()),
      demo && h("p", { class: "demo" }, "Demo: everything stays in this browser.", h("button", { type: "button", class: "link", onclick: () => { demo.reset(); signOut(); toast("The demo building is back to its first day."); } }, "Start over"))));
}
function draw() {
  const at = document.activeElement?.getAttribute?.("aria-label") ?? document.activeElement?.textContent;
  const tag = document.activeElement?.tagName;
  const scroll = $(".work")?.scrollTop;
  $("#app").replaceChildren(S.user ? desk() : login());
  if (scroll && $(".work")) $(".work").scrollTop = scroll;
  if (tag === "BUTTON") [...document.querySelectorAll("#app button")].find((b) => (b.getAttribute("aria-label") ?? b.textContent) === at)?.focus({ preventScroll: true });
}

let sky = null;
try { sky = localStorage.getItem("fluxora_sky"); } catch { /* use the system setting */ }
paint(sky ?? (matchMedia("(prefers-color-scheme: dark)").matches ? "night" : "day"));
start().catch((e) => { $("#app").replaceChildren(h("p", { class: "plain" }, e.message)); });
