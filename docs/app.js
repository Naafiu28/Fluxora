// Fluxora — Standalone Browser Demo (mirrors the Python stdlib REST API in localStorage)
const STORE_KEY = "fluxora_demo_state_v1";
const $ = (sel) => document.querySelector(sel);

const SEED = {
  units: [
    { unit_code: "A-101", floor_no: 1, area_sqft: 1450, parking_slot: "P-01", occupancy: "OCCUPIED", resident_name: "Rahim Uddin", monthly_fee: 4500 },
    { unit_code: "A-102", floor_no: 1, area_sqft: 1320, parking_slot: "P-02", occupancy: "OCCUPIED", resident_name: "Nusrat Jahan", monthly_fee: 4200 },
    { unit_code: "B-201", floor_no: 2, area_sqft: 1450, parking_slot: "P-03", occupancy: "OCCUPIED", resident_name: "Karim Ahmed", monthly_fee: 4500 },
    { unit_code: "B-202", floor_no: 2, area_sqft: 1320, parking_slot: "P-04", occupancy: "VACANT", resident_name: null, monthly_fee: 4200 },
    { unit_code: "C-301", floor_no: 3, area_sqft: 1550, parking_slot: "P-05", occupancy: "OCCUPIED", resident_name: "Tasnim Akter", monthly_fee: 4800 },
    { unit_code: "C-302", floor_no: 3, area_sqft: 1450, parking_slot: "P-06", occupancy: "MAINTENANCE", resident_name: null, monthly_fee: 4500 },
    { unit_code: "D-401", floor_no: 4, area_sqft: 1650, parking_slot: "P-07", occupancy: "OCCUPIED", resident_name: "Farhan Islam", monthly_fee: 5200 },
    { unit_code: "D-402", floor_no: 4, area_sqft: 1550, parking_slot: "P-08", occupancy: "OCCUPIED", resident_name: "Sadia Rahman", monthly_fee: 4800 },
  ],
  invoices: [
    { invoice_id: 101, unit_code: "A-101", billing_month: "2026-12", category: "SERVICE_CHARGE", amount: 4500, due_date: "2026-12-10", status: "PAID" },
    { invoice_id: 102, unit_code: "A-102", billing_month: "2026-12", category: "SERVICE_CHARGE", amount: 4200, due_date: "2026-12-10", status: "UNPAID" },
    { invoice_id: 103, unit_code: "B-201", billing_month: "2026-12", category: "SERVICE_CHARGE", amount: 4500, due_date: "2026-12-10", status: "PAID" },
    { invoice_id: 104, unit_code: "C-301", billing_month: "2026-12", category: "WATER_GAS", amount: 1800, due_date: "2026-12-05", status: "OVERDUE" },
    { invoice_id: 105, unit_code: "D-401", billing_month: "2026-12", category: "SERVICE_CHARGE", amount: 5200, due_date: "2026-12-10", status: "PAID" },
    { invoice_id: 106, unit_code: "D-402", billing_month: "2026-12", category: "PARKING", amount: 1000, due_date: "2026-12-15", status: "UNPAID" },
  ],
  tickets: [
    { ticket_id: 1, unit_code: "C-302", category: "PLUMBING", priority: "HIGH", status: "IN_PROGRESS", title: "Bathroom riser leak", assigned_to: "M. Hasan", description: "Pressure valve replacement scheduled." },
    { ticket_id: 2, unit_code: "A-101", category: "LIFT", priority: "URGENT", status: "OPEN", title: "Lift B floor indicator glitch", assigned_to: "Lift Vendor", description: "Skips floor 3 display intermittently." },
    { ticket_id: 3, unit_code: "B-201", category: "ELECTRICAL", priority: "MEDIUM", status: "RESOLVED", title: "Corridor sensor light replacement", assigned_to: "R. Mia", description: "Replaced with LED unit." },
  ],
  visitors: [
    { pass_id: 1, pass_code: "VP-4821", unit_code: "A-101", visitor_name: "Imran Hossain", purpose: "Family Visit", expected_date: "2026-12-30", status: "EXPECTED" },
    { pass_id: 2, pass_code: "VP-4822", unit_code: "C-301", visitor_name: "DHL Courier", purpose: "Parcel Delivery", expected_date: "2026-12-30", status: "CHECKED_IN" },
    { pass_id: 3, pass_code: "VP-4819", unit_code: "D-401", visitor_name: "AC Technician", purpose: "Maintenance", expected_date: "2026-12-29", status: "CHECKED_OUT" },
  ],
  bookings: [
    { booking_id: 1, facility_name: "ROOFTOP_HALL", unit_code: "D-401", booked_date: "2027-01-04", time_slot: "EVENING", status: "CONFIRMED" },
    { booking_id: 2, facility_name: "BBQ_DECK", unit_code: "A-102", booked_date: "2027-01-06", time_slot: "EVENING", status: "CONFIRMED" },
  ],
  notices: [
    { notice_id: 1, pinned: true, title: "Annual Generator Servicing", audience: "ALL", body: "Power backup testing will occur Friday 10:00 AM – 12:00 PM.", author_name: "Building Admin", created_at: "2026-12-28 09:30" },
    { notice_id: 2, pinned: false, title: "December Service Charge Reminder", audience: "RESIDENTS", body: "Please settle pending invoices before the 10th to avoid late fees.", author_name: "Committee", created_at: "2026-12-01 11:00" },
  ],
};

function loadState() {
  try {
    const raw = localStorage.getItem(STORE_KEY);
    if (raw) return JSON.parse(raw);
  } catch {}
  const copy = JSON.parse(JSON.stringify(SEED));
  localStorage.setItem(STORE_KEY, JSON.stringify(copy));
  return copy;
}

function saveState(s) {
  localStorage.setItem(STORE_KEY, JSON.stringify(s));
}

let state = loadState();

function toast(msg, isError = false) {
  const el = $("#statusToast");
  el.textContent = msg;
  el.style.background = isError ? "#991b1b" : "#065f46";
  el.hidden = false;
  setTimeout(() => { el.hidden = true; }, 3200);
}

function statusBadge(status) {
  if (["PAID", "OCCUPIED", "RESOLVED", "CHECKED_OUT", "CONFIRMED"].includes(status)) return "ok";
  if (["UNPAID", "OPEN", "IN_PROGRESS", "EXPECTED", "MAINTENANCE", "CHECKED_IN"].includes(status)) return "warn";
  if (["OVERDUE", "URGENT"].includes(status)) return "bad";
  return "info";
}

function computeSummary() {
  const total = state.units.length;
  const occupied = state.units.filter((u) => u.occupancy === "OCCUPIED").length;
  const collected = state.invoices.filter((i) => i.status === "PAID").reduce((a, b) => a + b.amount, 0);
  const pending = state.invoices.filter((i) => i.status !== "PAID").reduce((a, b) => a + b.amount, 0);
  return {
    occupancy_pct: Math.round((occupied / total) * 100),
    occupied_units: occupied,
    total_units: total,
    collected_revenue: collected,
    pending_dues: pending,
    open_tickets: state.tickets.filter((t) => t.status !== "RESOLVED").length,
    expected_visitors: state.visitors.filter((v) => v.status === "EXPECTED").length,
    active_bookings: state.bookings.length,
  };
}

function renderAll() {
  const summary = computeSummary();
  $("#kpiGrid").innerHTML = [
    ["Occupancy", `${summary.occupancy_pct}% (${summary.occupied_units}/${summary.total_units})`],
    ["Collected Revenue", `৳${summary.collected_revenue.toLocaleString()}`],
    ["Pending Dues", `৳${summary.pending_dues.toLocaleString()}`],
    ["Open Tickets", summary.open_tickets],
    ["Expected Visitors", summary.expected_visitors],
    ["Facility Bookings", summary.active_bookings],
  ].map(([k, v]) => `<div class="kpi"><div class="label">${k}</div><div class="value">${v}</div></div>`).join("");

  $("#unitGrid").innerHTML = state.units.map((u) => `
    <div class="unit-card">
      <h4>${u.unit_code} <span class="badge ${statusBadge(u.occupancy)}">${u.occupancy}</span></h4>
      <p class="muted">Floor ${u.floor_no} • ${u.area_sqft} sqft • Slot ${u.parking_slot || "-"}</p>
      <p style="margin-top:6px;font-size:13px;"><strong>${u.resident_name || "Available"}</strong></p>
      <p class="muted">Fee: ৳${u.monthly_fee.toLocaleString()}/mo</p>
    </div>
  `).join("");

  $("#invoiceRows").innerHTML = state.invoices.map((i) => `
    <tr>
      <td>#${i.invoice_id}</td>
      <td><strong>${i.unit_code}</strong></td>
      <td>${i.billing_month}</td>
      <td>${i.category}</td>
      <td>৳${i.amount.toLocaleString()}</td>
      <td>${i.due_date}</td>
      <td><span class="badge ${statusBadge(i.status)}">${i.status}</span></td>
      <td>${i.status !== "PAID" ? `<button class="btn-sm" onclick="payInvoice(${i.invoice_id})">Mark Paid</button>` : "—"}</td>
    </tr>
  `).join("");

  $("#ticketList").innerHTML = state.tickets.map((t) => `
    <div class="item-card">
      <div>
        <strong>[${t.unit_code}] ${t.title}</strong>
        <span class="badge ${statusBadge(t.priority)}">${t.priority}</span>
        <span class="badge ${statusBadge(t.status)}">${t.status}</span>
        <p>${t.category} • Assigned: ${t.assigned_to} • ${t.description || "No details"}</p>
      </div>
      ${t.status !== "RESOLVED" ? `<button class="btn-sm" onclick="resolveTicket(${t.ticket_id})">Resolve</button>` : ""}
    </div>
  `).join("");

  $("#visitorList").innerHTML = state.visitors.map((v) => `
    <div class="item-card">
      <div>
        <strong>${v.pass_code} — ${v.visitor_name}</strong>
        <span class="badge ${statusBadge(v.status)}">${v.status}</span>
        <p>Unit ${v.unit_code} • ${v.purpose} • Date: ${v.expected_date}</p>
      </div>
      <div>
        ${v.status === "EXPECTED" ? `<button class="btn-sm" onclick="visitorAction(${v.pass_id}, 'checkin')">Check In</button>` : ""}
        ${v.status === "CHECKED_IN" ? `<button class="btn-sm" onclick="visitorAction(${v.pass_id}, 'checkout')">Check Out</button>` : ""}
      </div>
    </div>
  `).join("");

  $("#bookingList").innerHTML = state.bookings.map((b) => `
    <div class="item-card">
      <div>
        <strong>${b.facility_name} — ${b.booked_date} (${b.time_slot})</strong>
        <p>Reserved by Unit ${b.unit_code}</p>
      </div>
      <span class="badge ${statusBadge(b.status)}">${b.status}</span>
    </div>
  `).join("");

  const sortedNotices = [...state.notices].sort((a, b) => Number(b.pinned) - Number(a.pinned));
  $("#noticeList").innerHTML = sortedNotices.map((n) => `
    <div class="item-card">
      <div>
        <strong>${n.pinned ? "📌 " : ""}${n.title}</strong>
        <span class="badge info">${n.audience}</span>
        <p>${n.body}</p>
        <p>By ${n.author_name} • ${n.created_at}</p>
      </div>
    </div>
  `).join("");
}

window.payInvoice = (id) => {
  const inv = state.invoices.find((i) => i.invoice_id === id);
  if (!inv) return;
  inv.status = "PAID";
  saveState(state);
  toast(`Invoice #${id} marked PAID (saved locally).`);
  renderAll();
};

window.resolveTicket = (id) => {
  const t = state.tickets.find((x) => x.ticket_id === id);
  if (!t) return;
  t.status = "RESOLVED";
  saveState(state);
  toast(`Ticket #${id} resolved.`);
  renderAll();
};

window.visitorAction = (id, action) => {
  const v = state.visitors.find((x) => x.pass_id === id);
  if (!v) return;
  v.status = action === "checkin" ? "CHECKED_IN" : "CHECKED_OUT";
  saveState(state);
  toast(`Visitor ${v.pass_code} ${v.status}.`);
  renderAll();
};

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
    btn.classList.add("active");
    $(`#tab-${btn.dataset.tab}`).classList.add("active");
    $("#pageTitle").textContent = btn.textContent;
  });
});

$("#ticketForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const d = Object.fromEntries(new FormData(e.target).entries());
  state.tickets.unshift({
    ticket_id: Math.max(0, ...state.tickets.map((t) => t.ticket_id)) + 1,
    unit_code: d.unit_code,
    category: d.category,
    priority: d.priority,
    status: "OPEN",
    title: d.title,
    description: d.description,
    assigned_to: "Unassigned",
  });
  saveState(state);
  e.target.reset();
  toast("Maintenance ticket submitted.");
  renderAll();
});

$("#visitorForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const d = Object.fromEntries(new FormData(e.target).entries());
  const code = `VP-${Math.floor(1000 + Math.random() * 9000)}`;
  state.visitors.unshift({
    pass_id: Math.max(0, ...state.visitors.map((v) => v.pass_id)) + 1,
    pass_code: code,
    unit_code: d.unit_code,
    visitor_name: d.visitor_name,
    purpose: d.purpose,
    expected_date: d.expected_date,
    status: "EXPECTED",
  });
  saveState(state);
  e.target.reset();
  toast(`Visitor pass ${code} generated.`);
  renderAll();
});

$("#bookingForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const d = Object.fromEntries(new FormData(e.target).entries());
  const clash = state.bookings.some(
    (b) => b.facility_name === d.facility_name && b.booked_date === d.booked_date && b.time_slot === d.time_slot
  );
  if (clash) {
    toast("Double-booking blocked: slot already reserved (UNIQUE constraint).", true);
    return;
  }
  state.bookings.unshift({
    booking_id: Math.max(0, ...state.bookings.map((b) => b.booking_id)) + 1,
    facility_name: d.facility_name,
    unit_code: d.unit_code,
    booked_date: d.booked_date,
    time_slot: d.time_slot,
    status: "CONFIRMED",
  });
  saveState(state);
  toast("Facility slot reserved.");
  renderAll();
});

$("#noticeForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const d = Object.fromEntries(new FormData(e.target).entries());
  state.notices.unshift({
    notice_id: Math.max(0, ...state.notices.map((n) => n.notice_id)) + 1,
    title: d.title,
    audience: d.audience,
    body: d.body,
    pinned: e.target.pinned.checked,
    author_name: $("#roleSelect").options[$("#roleSelect").selectedIndex].text,
    created_at: new Date().toISOString().slice(0, 16).replace("T", " "),
  });
  saveState(state);
  e.target.reset();
  toast("Notice published.");
  renderAll();
});

renderAll();
toast("Live GitHub Pages Demo Mode (localStorage) — changes persist in your browser.");
