/* Smart Parking Interactive Pages Controller */

document.addEventListener("DOMContentLoaded", () => {
  const page = document.body.dataset.page || "";
  if (page === "slots") initSlotsPage();
  if (page === "entry") initEntryPage();
  if (page === "exit") initExitPage();
  if (page === "vehicles") initVehiclesPage();
  if (page === "history") initHistoryPage();
  if (page === "admin") initAdminPage();
});

/* ==================== 1. PARKING SLOTS VISUALIZATION ==================== */
function initSlotsPage() {
  const { apiFetch, statusBadge, showToast } = window.SmartPark;
  const grid = document.getElementById("slots-grid");
  const statusFilter = document.getElementById("slot-status-filter");
  const zoneFilter = document.getElementById("slot-zone-filter");
  const modal = document.getElementById("slot-detail-modal");
  let allSlots = [];
  let selectedSlot = null;

  async function fetchSlots() {
    try {
      const data = await apiFetch("/api/parking-slots");
      allSlots = data.slots;
      const st = data.statistics;
      document.getElementById("sum-avail").textContent = st.available_slots;
      document.getElementById("sum-occ").textContent = st.occupied_slots;
      document.getElementById("sum-res").textContent = st.reserved_slots;
      document.getElementById("sum-maint").textContent = st.maintenance_slots;
      renderSlots();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function renderSlots() {
    const sf = statusFilter.value.toLowerCase();
    const zf = zoneFilter.value.toLowerCase();
    const filtered = allSlots.filter((s) => {
      const okStatus = sf === "all" || s.status.toLowerCase() === sf;
      const okZone = zf === "all" || s.zone_label.toLowerCase() === zf;
      return okStatus && okZone;
    });

    grid.innerHTML = filtered
      .map((s) => {
        const cls = `status-${s.status.toLowerCase()}`;
        let bodyHtml = `<div class="slot-reg" style="color:#6ee7b7">OPEN BAY</div><div class="slot-sub">${s.zone_type}</div>`;
        if (s.status === "Occupied") {
          bodyHtml = `<div class="slot-reg">${s.vehicle_reg}</div><div class="slot-sub">${s.vehicle_type} • ${s.elapsed_hours}h</div>`;
        } else if (s.status === "Reserved") {
          bodyHtml = `<div class="slot-reg" style="color:#fcd34d">${s.reserved_reg}</div><div class="slot-sub">Reserved Bay</div>`;
        } else if (s.status === "Maintenance") {
          bodyHtml = `<div class="slot-reg" style="color:#94a3b8">OFFLINE</div><div class="slot-sub">Maintenance</div>`;
        }

        return `
          <div class="slot-tile ${cls}" data-slot-no="${s.slot_no}">
            <div class="slot-top">
              <span class="slot-number">#${String(s.slot_no).padStart(2, "0")}</span>
              <span class="slot-zone">${s.zone_label}</span>
            </div>
            <div class="slot-body">${bodyHtml}</div>
          </div>
        `;
      })
      .join("");

    grid.querySelectorAll(".slot-tile").forEach((tile) => {
      tile.addEventListener("click", () => {
        const no = Number(tile.dataset.slotNo);
        const found = allSlots.find((x) => x.slot_no === no);
        if (found) openSlotModal(found);
      });
    });
  }

  function openSlotModal(s) {
    selectedSlot = s;
    document.getElementById("modal-slot-title").textContent = `Parking Slot #${s.slot_no} (${s.zone_label})`;
    const details = document.getElementById("modal-slot-details");
    details.innerHTML = `
      <div class="detail-row"><span>Status</span><span>${statusBadge(s.status)}</span></div>
      <div class="detail-row"><span>Zone / Category</span><strong>${s.zone_label} (${s.zone_type})</strong></div>
      <div class="detail-row"><span>Vehicle Reg No.</span><strong>${s.vehicle_reg || s.reserved_reg || "-"}</strong></div>
      <div class="detail-row"><span>Vehicle Type</span><strong>${s.vehicle_type !== "None" ? s.vehicle_type : "-"}</strong></div>
      <div class="detail-row"><span>Driver / Owner</span><strong>${s.owner_name || "-"}</strong></div>
      <div class="detail-row"><span>Entry Time</span><strong>${s.entry_time_formatted || "-"}</strong></div>
    `;

    const actionsEl = document.getElementById("modal-slot-actions");
    actionsEl.innerHTML = "";

    if (s.status === "Available") {
      const resBtn = document.createElement("button");
      resBtn.className = "btn btn-warning btn-sm";
      resBtn.textContent = "Reserve Slot";
      resBtn.onclick = async () => {
        const reg = prompt(`Enter Vehicle Registration to reserve Slot #${s.slot_no}:`, "MH12RS1001");
        if (!reg) return;
        try {
          const res = await apiFetch("/api/reserve-slot", {
            method: "POST",
            body: JSON.stringify({ slot_no: s.slot_no, registration_number: reg }),
          });
          showToast(res.message, "success");
          modal.classList.remove("open");
          fetchSlots();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
      actionsEl.appendChild(resBtn);

      const maintBtn = document.createElement("button");
      maintBtn.className = "btn btn-secondary btn-sm";
      maintBtn.textContent = "Set Maintenance";
      maintBtn.onclick = async () => {
        try {
          const res = await apiFetch("/api/slot-maintenance", {
            method: "POST",
            body: JSON.stringify({ slot_no: s.slot_no, maintenance: true }),
          });
          showToast(res.message, "success");
          modal.classList.remove("open");
          fetchSlots();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
      actionsEl.appendChild(maintBtn);
    } else if (s.status === "Reserved") {
      const cancelBtn = document.createElement("button");
      cancelBtn.className = "btn btn-danger btn-sm";
      cancelBtn.textContent = "Cancel Reservation";
      cancelBtn.onclick = async () => {
        try {
          const res = await apiFetch("/api/cancel-reservation", {
            method: "POST",
            body: JSON.stringify({ slot_no: s.slot_no }),
          });
          showToast(res.message, "success");
          modal.classList.remove("open");
          fetchSlots();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
      actionsEl.appendChild(cancelBtn);
    } else if (s.status === "Maintenance") {
      const restoreBtn = document.createElement("button");
      restoreBtn.className = "btn btn-primary btn-sm";
      restoreBtn.textContent = "Restore to Available";
      restoreBtn.onclick = async () => {
        try {
          const res = await apiFetch("/api/slot-maintenance", {
            method: "POST",
            body: JSON.stringify({ slot_no: s.slot_no, maintenance: false }),
          });
          showToast(res.message, "success");
          modal.classList.remove("open");
          fetchSlots();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
      actionsEl.appendChild(restoreBtn);
    } else if (s.status === "Occupied") {
      const exitBtn = document.createElement("button");
      exitBtn.className = "btn btn-danger btn-sm";
      exitBtn.textContent = "Quick Exit & Bill";
      exitBtn.onclick = async () => {
        try {
          const res = await apiFetch("/api/vehicle-exit", {
            method: "POST",
            body: JSON.stringify({ registration_number: s.vehicle_reg }),
          });
          showToast(`${res.message} Fee: ₹${res.transaction.total_fee.toFixed(2)}`, "success");
          modal.classList.remove("open");
          fetchSlots();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
      actionsEl.appendChild(exitBtn);
    }

    modal.classList.add("open");
  }

  document.getElementById("modal-close-btn").addEventListener("click", () => modal.classList.remove("open"));
  modal.addEventListener("click", (e) => {
    if (e.target === modal) modal.classList.remove("open");
  });
  statusFilter.addEventListener("change", renderSlots);
  zoneFilter.addEventListener("change", renderSlots);
  document.getElementById("refresh-slots-btn").addEventListener("click", fetchSlots);

  fetchSlots();
}

/* ==================== 2. VEHICLE ENTRY MODULE ==================== */
function initEntryPage() {
  const { apiFetch, showToast } = window.SmartPark;
  const form = document.getElementById("vehicle-entry-form");
  const resultBox = document.getElementById("entry-result-card");
  const simCar = document.getElementById("sim-entry-vehicle");

  async function loadAvailability() {
    try {
      const data = await apiFetch("/api/parking-statistics");
      const st = data.statistics;
      document.getElementById("entry-avail-total").textContent = `${st.available_slots} / ${st.total_slots}`;
      document.getElementById("entry-occ-pct").textContent = `${st.occupancy_percentage}%`;
    } catch (_) {}
  }

  // Sync default category when vehicle type changes
  const vtypeSelect = document.getElementById("entry-vehicle-type");
  const catSelect = document.getElementById("entry-category");
  vtypeSelect.addEventListener("change", () => {
    if (vtypeSelect.value === "Electric Vehicle") catSelect.value = "EV Charging";
    else if (vtypeSelect.value === "Bike") catSelect.value = "Two-Wheeler";
    else catSelect.value = "Standard";
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const submitBtn = form.querySelector("button[type='submit']");
    submitBtn.disabled = true;

    const payload = {
      registration_number: document.getElementById("entry-reg-no").value.trim(),
      vehicle_type: vtypeSelect.value,
      owner_name: document.getElementById("entry-owner").value.trim() || "Guest Driver",
      category: catSelect.value,
      entry_time: document.getElementById("entry-time").value || null,
    };

    try {
      const res = await apiFetch("/api/vehicle-entry", {
        method: "POST",
        body: JSON.stringify(payload),
      });

      if (simCar) {
        simCar.classList.remove("drive-in");
        void simCar.offsetWidth;
        simCar.textContent = `🚗 ${res.slot.vehicle_reg} → Bay #${res.slot.slot_no}`;
        simCar.classList.add("drive-in");
      }

      resultBox.style.display = "block";
      resultBox.innerHTML = `
        <div class="badge badge-green" style="margin-bottom:0.75rem;">Entry Confirmed by C Engine</div>
        <h3 style="margin-bottom:0.65rem;">Allocated Slot #${res.slot.slot_no} (${res.slot.zone_label})</h3>
        <div class="detail-list">
          <div class="detail-row"><span>Registration Number</span><strong>${res.slot.vehicle_reg}</strong></div>
          <div class="detail-row"><span>Vehicle Type</span><strong>${res.slot.vehicle_type}</strong></div>
          <div class="detail-row"><span>Category</span><strong>${res.slot.category}</strong></div>
          <div class="detail-row"><span>Entry Timestamp</span><strong>${res.slot.entry_time_formatted}</strong></div>
        </div>
      `;

      showToast(res.message, "success");
      form.reset();
      loadAvailability();
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      submitBtn.disabled = false;
    }
  });

  loadAvailability();
}

/* ==================== 3. VEHICLE EXIT & FEE CALCULATOR ==================== */
function initExitPage() {
  const { apiFetch, formatINR, showToast } = window.SmartPark;
  const exitForm = document.getElementById("vehicle-exit-form");
  const quickSelect = document.getElementById("exit-parked-select");
  const regInput = document.getElementById("exit-reg-no");
  const exitReceipt = document.getElementById("exit-receipt-box");

  const calcForm = document.getElementById("fee-calc-form");
  const calcResult = document.getElementById("fee-calc-result");
  const rateForm = document.getElementById("rate-config-form");

  async function loadParkedDropdown() {
    try {
      const data = await apiFetch("/api/vehicles?status=Parked");
      quickSelect.innerHTML = `<option value="">-- Select a currently parked vehicle --</option>` +
        data.vehicles
          .map(
            (v) => `<option value="${v.registration_number}">${v.registration_number} (${v.vehicle_type} - Slot #${v.slot_number})</option>`
          )
          .join("");
    } catch (_) {}
  }

  async function loadRates() {
    try {
      const data = await apiFetch("/api/fee-config");
      const f = data.fee_config;
      document.getElementById("rate-bike-1").value = f.bike_first_hour;
      document.getElementById("rate-bike-n").value = f.bike_additional_hour;
      document.getElementById("rate-car-1").value = f.car_first_hour;
      document.getElementById("rate-car-n").value = f.car_additional_hour;
      document.getElementById("rate-ev-1").value = f.ev_first_hour;
      document.getElementById("rate-ev-n").value = f.ev_additional_hour;
    } catch (_) {}
  }

  quickSelect.addEventListener("change", () => {
    if (quickSelect.value) regInput.value = quickSelect.value;
  });

  exitForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const simHrsRaw = document.getElementById("exit-sim-hours").value;
    const payload = {
      registration_number: regInput.value.trim(),
      simulated_hours: simHrsRaw ? Number(simHrsRaw) : null,
      payment_method: document.getElementById("exit-payment-method").value,
    };

    try {
      const res = await apiFetch("/api/vehicle-exit", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const tx = res.transaction;
      exitReceipt.style.display = "block";
      exitReceipt.innerHTML = `
        <div class="badge badge-green" style="margin-bottom:0.75rem;">${tx.transaction_status}</div>
        <h3 style="margin-bottom:0.75rem;">Parking Receipt #TX-${tx.transaction_id}</h3>
        <div class="detail-list">
          <div class="detail-row"><span>Registration No.</span><strong>${tx.registration_number}</strong></div>
          <div class="detail-row"><span>Vehicle Type</span><strong>${tx.vehicle_type}</strong></div>
          <div class="detail-row"><span>Released Slot</span><strong>Slot #${tx.slot_no}</strong></div>
          <div class="detail-row"><span>Entry → Exit</span><strong>${tx.entry_time_formatted} → ${tx.exit_time_formatted}</strong></div>
          <div class="detail-row"><span>Parking Duration</span><strong>${tx.duration_hours} hrs</strong></div>
          <div class="detail-row"><span>First Hour Base Fee</span><strong>${formatINR(tx.base_fee)}</strong></div>
          <div class="detail-row"><span>Additional Hours Fee</span><strong>${formatINR(tx.extra_fee)}</strong></div>
          <div class="detail-row"><span>Payment Mode</span><strong>${tx.payment_method}</strong></div>
        </div>
        <div class="receipt-total">
          <span>Total Paid (C Engine)</span>
          <span>${formatINR(tx.total_fee)}</span>
        </div>
      `;
      showToast(res.message, "success");
      exitForm.reset();
      loadParkedDropdown();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  calcForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/api/calculate-fee", {
        method: "POST",
        body: JSON.stringify({
          vehicle_type: document.getElementById("calc-vehicle-type").value,
          duration_hours: Number(document.getElementById("calc-hours").value),
        }),
      });
      const b = res.breakdown;
      calcResult.style.display = "block";
      calcResult.innerHTML = `
        <div class="detail-list">
          <div class="detail-row"><span>Vehicle Type</span><strong>${b.vehicle_type}</strong></div>
          <div class="detail-row"><span>Input Duration</span><strong>${b.duration_hours} hrs (${b.billable_hours} billable hr block)</strong></div>
          <div class="detail-row"><span>First Hour Charge</span><strong>${formatINR(b.base_fee)}</strong></div>
          <div class="detail-row"><span>Additional Hour Charge</span><strong>${formatINR(b.extra_fee)}</strong></div>
        </div>
        <div class="receipt-total">
          <span>Estimated Total</span>
          <span>${formatINR(b.total_fee)}</span>
        </div>
      `;
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  rateForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/api/fee-config", {
        method: "POST",
        body: JSON.stringify({
          bike_first_hour: Number(document.getElementById("rate-bike-1").value),
          bike_additional_hour: Number(document.getElementById("rate-bike-n").value),
          car_first_hour: Number(document.getElementById("rate-car-1").value),
          car_additional_hour: Number(document.getElementById("rate-car-n").value),
          ev_first_hour: Number(document.getElementById("rate-ev-1").value),
          ev_additional_hour: Number(document.getElementById("rate-ev-n").value),
        }),
      });
      showToast(res.message, "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  loadParkedDropdown();
  loadRates();
}

/* ==================== 4. VEHICLE MANAGEMENT ==================== */
function initVehiclesPage() {
  const { apiFetch, statusBadge, showToast } = window.SmartPark;
  const tbody = document.getElementById("vehicles-table-body");
  const searchEl = document.getElementById("veh-search");
  const typeEl = document.getElementById("veh-type-filter");
  const statusEl = document.getElementById("veh-status-filter");

  async function loadVehicles() {
    const q = new URLSearchParams({
      search: searchEl.value.trim(),
      vehicle_type: typeEl.value,
      status: statusEl.value,
    });
    try {
      const data = await apiFetch(`/api/vehicles?${q.toString()}`);
      document.getElementById("veh-count-badge").textContent = `${data.count} records`;
      if (!data.vehicles.length) {
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:var(--text-secondary);">No vehicles match the selected filters.</td></tr>`;
        return;
      }
      tbody.innerHTML = data.vehicles
        .map(
          (v) => `
          <tr>
            <td><strong>${v.registration_number}</strong><div style="font-size:0.75rem;color:var(--text-secondary);">${v.owner_name}</div></td>
            <td>${v.vehicle_type}</td>
            <td><span class="badge badge-cyan">Slot #${v.slot_number}</span></td>
            <td>${v.entry_time_formatted}</td>
            <td>${v.duration_hours} hrs</td>
            <td>${statusBadge(v.status)}</td>
            <td>
              ${
                v.status === "Parked"
                  ? `<button class="btn btn-danger btn-sm quick-exit-btn" data-reg="${v.registration_number}">Exit</button>`
                  : `<span style="color:var(--text-muted);font-size:0.8rem;">Completed</span>`
              }
            </td>
          </tr>
        `
        )
        .join("");

      tbody.querySelectorAll(".quick-exit-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const reg = btn.dataset.reg;
          try {
            const res = await apiFetch("/api/vehicle-exit", {
              method: "POST",
              body: JSON.stringify({ registration_number: reg }),
            });
            showToast(`${res.message} Fee: ₹${res.transaction.total_fee.toFixed(2)}`, "success");
            loadVehicles();
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  searchEl.addEventListener("input", loadVehicles);
  typeEl.addEventListener("change", loadVehicles);
  statusEl.addEventListener("change", loadVehicles);
  loadVehicles();
}

/* ==================== 5. PARKING HISTORY ==================== */
function initHistoryPage() {
  const { apiFetch, statusBadge, formatINR, showToast } = window.SmartPark;
  const tbody = document.getElementById("history-table-body");
  const searchEl = document.getElementById("hist-search");
  const typeEl = document.getElementById("hist-type-filter");
  const sortEl = document.getElementById("hist-sort");

  async function loadHistory() {
    const q = new URLSearchParams({
      search: searchEl.value.trim(),
      vehicle_type: typeEl.value,
      sort_by: sortEl.value,
    });
    try {
      const data = await apiFetch(`/api/parking-history?${q.toString()}`);
      document.getElementById("hist-total-count").textContent = data.summary.total_exits;
      document.getElementById("hist-total-rev").textContent = formatINR(data.summary.total_revenue);
      document.getElementById("hist-avg-dur").textContent = `${data.summary.avg_duration} hrs`;

      if (!data.transactions.length) {
        tbody.innerHTML = `<tr><td colspan="8" style="text-align:center;color:var(--text-secondary);">No transactions found.</td></tr>`;
        return;
      }

      tbody.innerHTML = data.transactions
        .map(
          (t) => `
          <tr>
            <td><strong>${t.registration_number}</strong></td>
            <td>${t.vehicle_type}</td>
            <td><span class="badge badge-cyan">#${t.slot_number}</span></td>
            <td>${t.entry_time_formatted}</td>
            <td>${t.exit_time_formatted}</td>
            <td>${t.duration_hours} hrs</td>
            <td><strong>${formatINR(t.parking_fee)}</strong></td>
            <td>${statusBadge(t.transaction_status)}</td>
          </tr>
        `
        )
        .join("");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  searchEl.addEventListener("input", loadHistory);
  typeEl.addEventListener("change", loadHistory);
  sortEl.addEventListener("change", loadHistory);
  loadHistory();
}

/* ==================== 6. ADMIN DASHBOARD ==================== */
function initAdminPage() {
  const { apiFetch, formatINR, statusBadge, showToast } = window.SmartPark;
  const loginSection = document.getElementById("admin-login-section");
  const panelSection = document.getElementById("admin-panel-section");
  const loginForm = document.getElementById("admin-login-form");

  if (sessionStorage.getItem("smartpark_admin_demo") === "1") {
    loginSection.style.display = "none";
    panelSection.style.display = "block";
    loadAdminData();
  }

  document.getElementById("fill-demo-creds").addEventListener("click", () => {
    document.getElementById("admin-user").value = "admin";
    document.getElementById("admin-pass").value = "smartpark2026";
  });

  loginForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/api/admin/login", {
        method: "POST",
        body: JSON.stringify({
          username: document.getElementById("admin-user").value.trim(),
          password: document.getElementById("admin-pass").value,
        }),
      });
      sessionStorage.setItem("smartpark_admin_demo", "1");
      loginSection.style.display = "none";
      panelSection.style.display = "block";
      showToast(res.notice, "success");
      loadAdminData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("admin-logout-btn").addEventListener("click", () => {
    sessionStorage.removeItem("smartpark_admin_demo");
    panelSection.style.display = "none";
    loginSection.style.display = "block";
  });

  async function loadAdminData() {
    try {
      const [statsData, resData, dashData] = await Promise.all([
        apiFetch("/api/parking-statistics"),
        apiFetch("/api/admin/reservations"),
        apiFetch("/api/dashboard"),
      ]);
      const st = statsData.statistics;
      const fc = statsData.fee_config;

      document.getElementById("admin-capacity-input").value = st.total_slots;
      document.getElementById("admin-stat-total").textContent = st.total_slots;
      document.getElementById("admin-stat-avail").textContent = st.available_slots;
      document.getElementById("admin-stat-rev").textContent = formatINR(dashData.summary.total_revenue);
      document.getElementById("admin-stat-tx").textContent = dashData.summary.total_exits;

      document.getElementById("adm-bike-1").value = fc.bike_first_hour;
      document.getElementById("adm-bike-n").value = fc.bike_additional_hour;
      document.getElementById("adm-car-1").value = fc.car_first_hour;
      document.getElementById("adm-car-n").value = fc.car_additional_hour;
      document.getElementById("adm-ev-1").value = fc.ev_first_hour;
      document.getElementById("adm-ev-n").value = fc.ev_additional_hour;

      const resBody = document.getElementById("admin-reservations-body");
      resBody.innerHTML = resData.reservations.length
        ? resData.reservations
            .map(
              (r) => `
              <tr>
                <td>#${r.slot_number}</td>
                <td><strong>${r.registration_number}</strong></td>
                <td>${r.vehicle_type}</td>
                <td>${statusBadge(r.reservation_status)}</td>
                <td>
                  ${
                    r.reservation_status === "Active"
                      ? `<button class="btn btn-danger btn-sm cancel-res-btn" data-slot="${r.slot_number}">Cancel</button>`
                      : "-"
                  }
                </td>
              </tr>`
            )
            .join("")
        : `<tr><td colspan="5" style="text-align:center;color:var(--text-secondary);">No reservations recorded.</td></tr>`;

      resBody.querySelectorAll(".cancel-res-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            const out = await apiFetch("/api/cancel-reservation", {
              method: "POST",
              body: JSON.stringify({ slot_no: Number(btn.dataset.slot) }),
            });
            showToast(out.message, "success");
            loadAdminData();
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  document.getElementById("admin-capacity-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/api/admin/capacity", {
        method: "POST",
        body: JSON.stringify({ capacity: Number(document.getElementById("admin-capacity-input").value) }),
      });
      showToast(res.message, "success");
      loadAdminData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("admin-fee-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/api/fee-config", {
        method: "POST",
        body: JSON.stringify({
          bike_first_hour: Number(document.getElementById("adm-bike-1").value),
          bike_additional_hour: Number(document.getElementById("adm-bike-n").value),
          car_first_hour: Number(document.getElementById("adm-car-1").value),
          car_additional_hour: Number(document.getElementById("adm-car-n").value),
          ev_first_hour: Number(document.getElementById("adm-ev-1").value),
          ev_additional_hour: Number(document.getElementById("adm-ev-n").value),
        }),
      });
      showToast(res.message, "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("admin-reserve-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/api/reserve-slot", {
        method: "POST",
        body: JSON.stringify({
          slot_no: Number(document.getElementById("adm-res-slot").value),
          registration_number: document.getElementById("adm-res-reg").value.trim(),
          vehicle_type: document.getElementById("adm-res-type").value,
        }),
      });
      showToast(res.message, "success");
      loadAdminData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("admin-reset-demo-btn").addEventListener("click", async () => {
    if (!confirm("Reset parking slots, vehicles, and transactions back to the initial college demo dataset?")) return;
    try {
      const res = await apiFetch("/api/admin/reset-demo", { method: "POST" });
      showToast(res.message, "success");
      loadAdminData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}
