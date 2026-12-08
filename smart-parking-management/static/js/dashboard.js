/* Live Dashboard Controller */

(function () {
  const pageEl = document.getElementById("dashboard-page-root");
  if (!pageEl) return;

  const { apiFetch, animateValue, statusBadge, formatINR, showToast } = window.SmartPark;
  let refreshTimer = null;

  async function loadDashboard(manual = false) {
    try {
      const [dash, statsData] = await Promise.all([
        apiFetch("/api/dashboard"),
        apiFetch("/api/parking-statistics"),
      ]);

      const st = dash.statistics;
      const summary = dash.summary;

      animateValue(document.getElementById("kpi-total-slots"), st.total_slots);
      animateValue(document.getElementById("kpi-available-slots"), st.available_slots);
      animateValue(document.getElementById("kpi-occupied-slots"), st.occupied_slots);
      animateValue(document.getElementById("kpi-reserved-slots"), st.reserved_slots);
      animateValue(document.getElementById("kpi-vehicles-parked"), st.occupied_slots);
      animateValue(document.getElementById("kpi-occupancy-pct"), st.occupancy_percentage, "", "%", 1);
      animateValue(document.getElementById("kpi-transactions-count"), summary.total_exits);
      animateValue(document.getElementById("kpi-total-revenue"), summary.total_revenue, "₹", "", 2);

      // Update Vehicle breakdown
      document.getElementById("count-cars").textContent = st.total_cars;
      document.getElementById("count-bikes").textContent = st.total_bikes;
      document.getElementById("count-evs").textContent = st.total_evs;
      document.getElementById("count-maint").textContent = st.maintenance_slots;

      // Zone breakdown bars
      const zoneContainer = document.getElementById("zone-breakdown-list");
      if (zoneContainer && statsData.zones) {
        zoneContainer.innerHTML = statsData.zones
          .map((z) => {
            const pct = z.total > 0 ? Math.round((z.occupied / z.total) * 100) : 0;
            return `
              <div style="margin-bottom: 0.9rem;">
                <div style="display:flex;justify-content:space-between;font-size:0.86rem;">
                  <strong>${z.zone}</strong>
                  <span style="color:var(--text-secondary)">${z.occupied}/${z.total} occupied • ${z.available} free</span>
                </div>
                <div class="progress-track">
                  <div class="progress-fill" style="width:${pct}%"></div>
                </div>
              </div>
            `;
          })
          .join("");
      }

      // Active vehicles table
      const activeBody = document.getElementById("dash-active-vehicles");
      if (activeBody) {
        if (!dash.active_vehicles.length) {
          activeBody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--text-secondary);">No vehicles currently parked.</td></tr>`;
        } else {
          activeBody.innerHTML = dash.active_vehicles
            .map(
              (v) => `
              <tr>
                <td><strong>${v.registration_number}</strong></td>
                <td>${v.vehicle_type}</td>
                <td><span class="badge badge-cyan">Slot #${v.slot_number}</span></td>
                <td>${v.entry_time_formatted}</td>
                <td>${v.duration_hours} hrs</td>
              </tr>`
            )
            .join("");
        }
      }

      // Recent transactions table
      const txBody = document.getElementById("dash-recent-transactions");
      if (txBody) {
        if (!dash.recent_transactions.length) {
          txBody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--text-secondary);">No completed exits yet.</td></tr>`;
        } else {
          txBody.innerHTML = dash.recent_transactions
            .map(
              (t) => `
              <tr>
                <td><strong>${t.registration_number}</strong></td>
                <td>${t.vehicle_type}</td>
                <td>#${t.slot_number}</td>
                <td>${t.duration_hours} hrs</td>
                <td><strong>${formatINR(t.parking_fee)}</strong></td>
              </tr>`
            )
            .join("");
        }
      }

      const tsEl = document.getElementById("dash-last-updated");
      if (tsEl) {
        tsEl.textContent = `Updated ${new Date().toLocaleTimeString()}`;
      }

      if (manual) showToast("Dashboard synchronized with C engine.", "success");
    } catch (err) {
      if (manual) showToast(err.message, "error");
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    loadDashboard(false);
    const refreshBtn = document.getElementById("dash-refresh-btn");
    if (refreshBtn) {
      refreshBtn.addEventListener("click", () => loadDashboard(true));
    }
    refreshTimer = setInterval(() => loadDashboard(false), 8000);
  });

  window.addEventListener("beforeunload", () => {
    if (refreshTimer) clearInterval(refreshTimer);
  });
})();
