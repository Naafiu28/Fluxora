// The Fluxora API, running inside the browser for the public demo.
// Same rules as fluxora/service.py. tests/contract.json is run against both.

const MANAGERS = ["ADMIN", "COMMITTEE"];
const CATEGORIES = ["PLUMBING", "ELECTRICAL", "LIFT", "SECURITY", "CLEANING", "OTHER"];
const PRIORITIES = ["LOW", "MEDIUM", "HIGH", "URGENT"];
const STATES = ["OPEN", "IN_PROGRESS", "RESOLVED", "CLOSED"];
const ROOMS = ["ROOFTOP_HALL", "GYM", "BBQ_DECK", "CONFERENCE_ROOM"];
const SLOTS = ["MORNING", "AFTERNOON", "EVENING"];
const AUDIENCES = ["ALL", "RESIDENTS", "STAFF", "COMMITTEE"];

class Fail extends Error { constructor(message, status = 400) { super(message); this.status = status; } }

const pad = (n) => String(n).padStart(2, "0");
export const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export const ahead = (n, from = new Date()) => iso(new Date(from.getFullYear(), from.getMonth(), from.getDate() + n));
const stamp = (n = 0) => new Date(Date.now() + n * 864e5).toISOString().slice(0, 19).replace("T", " ");

export function seed(data) {
  const paid = (i) => (i.paid_ago === null ? null : stamp(-i.paid_ago));
  return {
    users: data.users.map((u, n) => ({ ...u, user_id: n + 1 })),
    units: data.units.map((u, n) => ({ unit_id: n + 1, ...u })),
    invoices: data.invoices.map((i, n) => ({ invoice_id: n + 1, unit_code: i.unit_code, billing_month: ahead(i.due_in).slice(0, 7), category: i.category, amount: i.amount, status: paid(i) ? "PAID" : "UNPAID", due_date: ahead(i.due_in), paid_at: paid(i) })),
    tickets: data.tickets.map(({ days_ago, ...t }, n) => ({ ticket_id: n + 1, ...t, created_at: stamp(-days_ago), updated_at: stamp(-days_ago) })),
    visitors: data.visitors.map(({ in_days, ...v }, n) => ({ pass_id: n + 1, pass_code: `FX-${1042 + n}`, ...v, expected_date: ahead(in_days) })),
    bookings: data.bookings.map(({ in_days, ...b }, n) => ({ booking_id: n + 1, ...b, booked_date: ahead(in_days), status: "CONFIRMED" })),
    notices: [...data.notices].reverse().map(({ days_ago, ...x }, n) => ({ notice_id: n + 1, ...x, pinned: Number(x.pinned), created_at: stamp(-days_ago) })),
    sessions: {},
  };
}

function text(body, key, label, limit, required = true) {
  let v = body[key] ?? "";
  if (typeof v !== "string") throw new Fail(`${label} must be text.`);
  v = v.trim();
  if (required && !v) throw new Fail(`${label} is required.`);
  if (v.length > limit) throw new Fail(`${label} can be at most ${limit} characters.`);
  return v;
}
function choice(body, key, label, allowed, fallback) {
  const v = body[key] ?? fallback;
  if (typeof v !== "string" || !allowed.includes(v.trim().toUpperCase())) throw new Fail(`${label} must be one of: ${allowed.join(", ")}.`);
  return v.trim().toUpperCase();
}
function day(body, key, label, max) {
  const v = text(body, key, label, 10);
  if (!/^\d{4}-\d\d-\d\d$/.test(v) || iso(new Date(`${v}T00:00`)) !== v) throw new Fail(`${label} must be a date like 2027-01-31.`);
  if (v < ahead(0)) throw new Fail(`${label} cannot be in the past.`);
  if (v > ahead(max)) throw new Fail(`${label} can be at most ${max} days ahead.`);
  return v;
}

export function createDemo(data, store) {
  let s = store?.load() ?? seed(data);
  const save = () => store?.save(s);
  const next = (list, key) => Math.max(0, ...list.map((r) => r[key])) + 1;
  const byId = (list, key, id) => { const r = list.find((x) => x[key] === Number(id)); if (!r) throw new Fail("Not found.", 404); return r; };
  const manager = (u) => MANAGERS.includes(u.role);
  const allow = (u, roles, why) => { if (!roles.includes(u.role)) throw new Fail(why, 403); };
  const own = (u, code) => { if (!manager(u) && u.unit_code !== code) throw new Fail("Not found.", 404); };
  const unitFor = (u, body) => {
    if (!manager(u)) { if (!u.unit_code) throw new Fail("Your account is not linked to a flat.", 403); return u.unit_code; }
    const code = text(body, "unit_code", "Flat", 16).toUpperCase();
    if (!s.units.some((x) => x.unit_code === code)) throw new Fail(`There is no flat ${code}.`);
    return code;
  };
  const pub = ({ user_id, username, full_name, role, unit_code }) => ({ user_id, username, full_name, role, unit_code });
  const mine = (u, rows) => (u.role === "RESIDENT" ? rows.filter((r) => r.unit_code === u.unit_code) : rows);

  const list = {
    units: (u) => s.units.map((r) => (manager(u) || r.unit_code === u.unit_code ? { ...r } : { ...r, monthly_fee: null, resident_name: u.role === "GUARD" ? r.resident_name : "" })),
    invoices: (u) => (![...MANAGERS, "RESIDENT"].includes(u.role) ? [] : mine(u, s.invoices.map((r) => ({ ...r, status: r.status === "PAID" ? "PAID" : r.due_date < ahead(0) ? "OVERDUE" : "UNPAID" })).sort((a, b) => b.due_date.localeCompare(a.due_date) || b.invoice_id - a.invoice_id))),
    tickets: (u) => (u.role === "GUARD" ? [] : mine(u, [...s.tickets].sort((a, b) => ["RESOLVED", "CLOSED"].includes(a.status) - ["RESOLVED", "CLOSED"].includes(b.status) || b.ticket_id - a.ticket_id))),
    visitors: (u) => (u.role === "STAFF" ? [] : mine(u, [...s.visitors].sort((a, b) => b.expected_date.localeCompare(a.expected_date) || b.pass_id - a.pass_id))),
    bookings: (u) => (["GUARD", "STAFF"].includes(u.role) ? [] : s.bookings.filter((b) => b.status === "CONFIRMED" && b.booked_date >= ahead(0)).map((b) => ({ ...b, unit_code: u.role === "RESIDENT" && b.unit_code !== u.unit_code ? null : b.unit_code })).sort((a, b) => a.booked_date.localeCompare(b.booked_date) || a.time_slot.localeCompare(b.time_slot))),
    notices: (u) => {
      const seen = { ADMIN: AUDIENCES, COMMITTEE: AUDIENCES, RESIDENT: ["ALL", "RESIDENTS"], GUARD: ["ALL", "STAFF"], STAFF: ["ALL", "STAFF"] }[u.role];
      return s.notices.filter((n) => seen.includes(n.audience)).sort((a, b) => b.pinned - a.pinned || b.notice_id - a.notice_id);
    },
  };
  const sum = (rows) => Math.round(rows.reduce((n, r) => n + r.amount, 0) * 100) / 100;

  const routes = [
    ["GET", /^\/api\/me$/, 200, (u) => u],
    ["GET", /^\/api\/summary$/, 200, (u) => {
      const units = list.units(u), bills = list.invoices(u), owed = bills.filter((i) => i.status !== "PAID"), visits = list.visitors(u), lived = units.filter((x) => x.occupancy === "OCCUPIED").length;
      return { total_units: units.length, occupied_units: lived, occupancy_pct: Math.round((lived / units.length) * 1000) / 10, collected_revenue: sum(bills.filter((i) => i.status === "PAID")), pending_dues: sum(owed), overdue_invoices: owed.filter((i) => i.status === "OVERDUE").length, open_tickets: list.tickets(u).filter((t) => ["OPEN", "IN_PROGRESS"].includes(t.status)).length, expected_visitors: visits.filter((v) => v.status === "EXPECTED").length, inside_visitors: visits.filter((v) => v.status === "CHECKED_IN").length, active_bookings: list.bookings(u).length };
    }],
    ...Object.keys(list).map((k) => ["GET", new RegExp(`^/api/${k}$`), 200, (u) => list[k](u)]),
    ["POST", /^\/api\/invoices\/(\d+)\/pay$/, 200, (u, b, id) => {
      allow(u, [...MANAGERS, "RESIDENT"], "Your role cannot settle bills.");
      const r = byId(s.invoices, "invoice_id", id); own(u, r.unit_code);
      if (r.status === "PAID") throw new Fail("This bill is already paid.", 409);
      return Object.assign(r, { status: "PAID", paid_at: stamp() });
    }],
    ["POST", /^\/api\/tickets$/, 201, (u, b) => {
      allow(u, [...MANAGERS, "RESIDENT"], "Your role cannot report a repair.");
      const t = { ticket_id: next(s.tickets, "ticket_id"), category: choice(b, "category", "Type", CATEGORIES, "OTHER"), priority: choice(b, "priority", "Priority", PRIORITIES, "MEDIUM"), title: text(b, "title", "What is wrong", 120), description: text(b, "description", "Details", 1000, false), unit_code: unitFor(u, b), status: "OPEN", assigned_to: "", created_by: u.username, created_at: stamp(), updated_at: stamp() };
      s.tickets.push(t); return t;
    }],
    ["POST", /^\/api\/tickets\/(\d+)\/status$/, 200, (u, b, id) => {
      allow(u, [...MANAGERS, "STAFF"], "Only staff and the committee can update repairs.");
      const status = choice(b, "status", "Status", STATES), t = byId(s.tickets, "ticket_id", id);
      if (t.status === "CLOSED") throw new Fail("This repair is closed. Report it again if the problem is back.", 409);
      return Object.assign(t, { status, assigned_to: text(b, "assigned_to", "Assigned to", 120, false) || t.assigned_to || (u.role === "STAFF" ? u.full_name : ""), updated_at: stamp() });
    }],
    ["POST", /^\/api\/visitors$/, 201, (u, b) => {
      allow(u, [...MANAGERS, "RESIDENT"], "Only residents and the committee can invite visitors.");
      const code = Array.from(crypto.getRandomValues(new Uint8Array(3)), (x) => x.toString(16).padStart(2, "0")).join("").toUpperCase();
      const v = { pass_id: next(s.visitors, "pass_id"), pass_code: `FX-${code}`, visitor_name: text(b, "visitor_name", "Visitor name", 120), purpose: text(b, "purpose", "Reason", 120), expected_date: day(b, "expected_date", "Visit date", 90), unit_code: unitFor(u, b), status: "EXPECTED" };
      s.visitors.push(v); return v;
    }],
    ["POST", /^\/api\/visitors\/(\d+)\/(checkin|checkout|cancel)$/, 200, (u, b, id, action) => {
      const [before, after, roles, why] = { checkin: ["EXPECTED", "CHECKED_IN", [...MANAGERS, "GUARD"], "Only an expected visitor can check in."], checkout: ["CHECKED_IN", "CHECKED_OUT", [...MANAGERS, "GUARD"], "Only a visitor who is inside can check out."], cancel: ["EXPECTED", "CANCELLED", [...MANAGERS, "RESIDENT"], "Only an expected visit can be cancelled."] }[action];
      allow(u, roles, "Your role cannot do that at the gate.");
      const v = byId(s.visitors, "pass_id", id);
      if (u.role !== "GUARD") own(u, v.unit_code);
      if (action === "checkin" && v.expected_date !== ahead(0)) throw new Fail(`This pass is for ${v.expected_date}, not today.`, 409);
      if (v.status !== before) throw new Fail(why, 409);
      return Object.assign(v, { status: after });
    }],
    ["POST", /^\/api\/bookings$/, 201, (u, b) => {
      allow(u, [...MANAGERS, "RESIDENT"], "Only residents and the committee can book rooms.");
      const r = { booking_id: next(s.bookings, "booking_id"), facility_name: choice(b, "facility_name", "Room", ROOMS), time_slot: choice(b, "time_slot", "Time", SLOTS), booked_date: day(b, "booked_date", "Date", 90), unit_code: unitFor(u, b), status: "CONFIRMED" };
      if (s.bookings.some((x) => x.status === "CONFIRMED" && x.facility_name === r.facility_name && x.time_slot === r.time_slot && x.booked_date === r.booked_date)) throw new Fail("That room is already booked for this time.", 409);
      s.bookings.push(r); return r;
    }],
    ["POST", /^\/api\/bookings\/(\d+)\/cancel$/, 200, (u, b, id) => {
      allow(u, [...MANAGERS, "RESIDENT"], "Your role cannot cancel bookings.");
      const r = byId(s.bookings.filter((x) => x.status === "CONFIRMED"), "booking_id", id); own(u, r.unit_code);
      return Object.assign(r, { status: "CANCELLED" });
    }],
    ["POST", /^\/api\/notices$/, 201, (u, b) => {
      allow(u, MANAGERS, "Only the committee can publish notices.");
      const n = { notice_id: next(s.notices, "notice_id"), title: text(b, "title", "Title", 120), body: text(b, "body", "Message", 2000), audience: choice(b, "audience", "Audience", AUDIENCES, "ALL"), pinned: Number(b.pinned === true), author_name: u.full_name, created_at: stamp() };
      s.notices.push(n); return n;
    }],
  ];

  return {
    reset() { s = seed(data); save(); },
    async request(method, path, body = {}, token = "") {
      try {
        if (path === "/api/health") return { status: 200, data: { status: "ok", demo: true } };
        if (path === "/api/auth/login") {
          const u = s.users.find((x) => x.username === String(body.username ?? "").trim().toLowerCase() && x.password === body.password);
          if (!u) throw new Fail("Wrong username or password.", 401);
          const t = crypto.randomUUID(); s.sessions[t] = u.user_id; save();
          return { status: 200, data: { token: t, user: pub(u) } };
        }
        const hits = routes.map((r) => [r, path.match(r[1])]).filter(([, m]) => m);
        if (!hits.length) throw new Fail("Not found.", 404);
        const hit = hits.find(([r]) => r[0] === method);
        if (!hit) throw new Fail("Method not allowed.", 405);
        const u = s.users.find((x) => x.user_id === s.sessions[token]);
        if (!u) throw new Fail("Sign in first.", 401);
        const out = hit[0][3](pub(u), body, ...hit[1].slice(1));
        if (method === "POST") save();
        return { status: hit[0][2], data: structuredClone(out) };
      } catch (e) {
        if (!(e instanceof Fail)) throw e;
        return { status: e.status, data: { error: e.message } };
      }
    },
  };
}
