const $ = (sel) => document.querySelector(sel);

function toast(msg, isError = false) {
  const el = $("#statusToast");
  el.textContent = msg;
  el.style.background = isError ? "#991b1b" : "#065f46";
  el.hidden = false;
  setTimeout(() => { el.hidden = true; }, 3200);
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Request failed");
  return data;
}

function statusBadge(status) {
  if (["PAID", "OCCUPIED", "RESOLVED", "CHECKED_OUT", "CONFIRMED"].includes(status)) return "ok";
  if (["UNPAID", "OPEN", "IN_PROGRESS", "EXPECTED", "MAINTENANCE", "CHECKED_IN"].includes(status)) return "warn";
  if (["OVERDUE", "URGENT"].includes(status)) return "bad";
  return "info";
}

async function loadAll() {
  const [summary, units, invoices, tickets, visitors, bookings, notices] = await Promise.all([
    api("/api/summary"),
    api("/api/units"),
    api("/api/invoices"),
    api("/api/tickets"),
    api("/api/visitors"),
    api("/api/bookings"),
    api("/api/notices"),
  ]);

  $("#kpiGrid").innerHTML = [
    ["Occupancy", `${summary.occupancy_pct}% (${summary.occupied_units}/${summary.total_units})`],
    ["Collected Revenue", `৳${summary.collected_revenue.toLocaleString()}`],
    ["Pending Dues", `৳${summary.pending_dues.toLocaleString()}`],
    ["Open Tickets", summary.open_tickets],
    ["Expected Visitors", summary.expected_visitors],
    ["Facility Bookings", summary.active_bookings],
  ].map(([k, v]) => `<div class="kpi"><div class="label">${k}</div><div class="value">${v}</div></div>`).join("");

  $("#unitGrid").innerHTML = units.map((u) => `
    <div class="unit-card">
      <h4>${u.unit_code} <span class="badge ${statusBadge(u.occupancy)}">${u.occupancy}</span></h4>
      <p class="muted">Floor ${u.floor_no} • ${u.area_sqft} sqft • Slot ${u.parking_slot || "-"}</p>
      <p style="margin-top:6px;font-size:13px;"><strong>${u.resident_name || "Available"}</strong></p>
      <p class="muted">Fee: ৳${u.monthly_fee.toLocaleString()}/mo</p>
    </div>
  `).join("");

  $("#invoiceRows").innerHTML = invoices.map((i) => `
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

  $("#ticketList").innerHTML = tickets.map((t) => `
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

  $("#visitorList").innerHTML = visitors.map((v) => `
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

  $("#bookingList").innerHTML = bookings.map((b) => `
    <div class="item-card">
      <div>
        <strong>${b.facility_name} — ${b.booked_date} (${b.time_slot})</strong>
        <p>Reserved by Unit ${b.unit_code}</p>
      </div>
      <span class="badge ${statusBadge(b.status)}">${b.status}</span>
    </div>
  `).join("");

  $("#noticeList").innerHTML = notices.map((n) => `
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

window.payInvoice = async (id) => {
  try { await api(`/api/invoices/${id}/pay`, { method: "POST", body: "{}" }); toast("Invoice marked paid."); loadAll(); }
  catch (e) { toast(e.message, true); }
};
window.resolveTicket = async (id) => {
  try { await api(`/api/tickets/${id}/status`, { method: "POST", body: JSON.stringify({ status: "RESOLVED" }) }); toast("Ticket resolved."); loadAll(); }
  catch (e) { toast(e.message, true); }
};
window.visitorAction = async (id, action) => {
  try { await api(`/api/visitors/${id}/${action}`, { method: "POST", body: "{}" }); toast(`Visitor ${action} recorded.`); loadAll(); }
  catch (e) { toast(e.message, true); }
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

function bindForm(id, endpoint, message) {
  $(id).addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = Object.fromEntries(new FormData(e.target).entries());
    if (id === "#noticeForm") payload.pinned = e.target.pinned.checked;
    try {
      await api(endpoint, { method: "POST", body: JSON.stringify(payload) });
      e.target.reset();
      toast(message);
      loadAll();
    } catch (err) {
      toast(err.message, true);
    }
  });
}

bindForm("#ticketForm", "/api/tickets", "Maintenance ticket submitted.");
bindForm("#visitorForm", "/api/visitors", "Visitor pass generated.");
bindForm("#bookingForm", "/api/bookings", "Facility slot reserved.");
bindForm("#noticeForm", "/api/notices", "Notice published.");

loadAll().catch((e) => toast(e.message, true));
