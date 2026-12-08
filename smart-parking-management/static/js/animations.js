/* Smart Parking Management System - Shared Animations, Canvas & API Helpers */

(function () {
  const canvas = document.getElementById("bg-parking-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");

  let width = (canvas.width = window.innerWidth);
  let height = (canvas.height = window.innerHeight);

  window.addEventListener("resize", () => {
    width = canvas.width = window.innerWidth;
    height = canvas.height = window.innerHeight;
  });

  // Simulated smart-city traffic light vehicles gliding along subtle lanes
  const lanes = [0.18, 0.36, 0.68, 0.86];
  const cruisers = Array.from({ length: 14 }, (_, idx) => ({
    x: Math.random() * width,
    yFrac: lanes[idx % lanes.length],
    speed: (0.45 + Math.random() * 0.85) * (idx % 2 === 0 ? 1 : -1),
    length: 28 + Math.random() * 24,
    color: idx % 3 === 0 ? "rgba(34, 211, 238, 0.35)" : "rgba(59, 130, 246, 0.28)",
  }));

  const nodes = Array.from({ length: 26 }, () => ({
    x: Math.random() * width,
    y: Math.random() * height,
    r: 1.5 + Math.random() * 2,
    vy: -0.18 - Math.random() * 0.25,
    alpha: 0.2 + Math.random() * 0.45,
  }));

  function renderFrame() {
    ctx.clearRect(0, 0, width, height);

    // Subtle horizontal parking lane guides
    ctx.lineWidth = 1;
    for (const frac of lanes) {
      const y = height * frac;
      ctx.strokeStyle = "rgba(56, 189, 248, 0.05)";
      ctx.setLineDash([12, 18]);
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(width, y);
      ctx.stroke();
    }
    ctx.setLineDash([]);

    // Moving smart vehicle light trails
    for (const c of cruisers) {
      c.x += c.speed;
      if (c.speed > 0 && c.x > width + 60) c.x = -60;
      if (c.speed < 0 && c.x < -60) c.x = width + 60;
      const y = height * c.yFrac;

      const grad = ctx.createLinearGradient(c.x, y, c.x + (c.speed > 0 ? -c.length : c.length), y);
      grad.addColorStop(0, c.color);
      grad.addColorStop(1, "rgba(34, 211, 238, 0)");

      ctx.strokeStyle = grad;
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(c.x, y);
      ctx.lineTo(c.x + (c.speed > 0 ? -c.length : c.length), y);
      ctx.stroke();

      ctx.fillStyle = "rgba(186, 230, 253, 0.65)";
      ctx.beginPath();
      ctx.arc(c.x, y, 2.2, 0, Math.PI * 2);
      ctx.fill();
    }

    // Floating IoT sensor particles
    for (const n of nodes) {
      n.y += n.vy;
      if (n.y < -10) {
        n.y = height + 10;
        n.x = Math.random() * width;
      }
      ctx.fillStyle = `rgba(34, 211, 238, ${n.alpha})`;
      ctx.beginPath();
      ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
      ctx.fill();
    }

    requestAnimationFrame(renderFrame);
  }

  renderFrame();
})();

window.SmartPark = {
  showToast(message, type = "info") {
    const container = document.getElementById("toast-container");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = `toast ${type === "error" ? "toast-error" : type === "success" ? "toast-success" : ""}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transform = "translateX(20px)";
      toast.style.transition = "all 0.25s ease";
      setTimeout(() => toast.remove(), 280);
    }, 3800);
  },

  async apiFetch(url, options = {}) {
    const resp = await fetch(url, {
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
      ...options,
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.detail || data.message || `Request failed (${resp.status})`);
    }
    return data;
  },

  formatINR(val) {
    const num = Number(val || 0);
    return `₹${num.toFixed(2)}`;
  },

  animateValue(el, target, prefix = "", suffix = "", decimals = 0) {
    if (!el) return;
    const end = Number(target || 0);
    const start = Number(el.dataset.currentValue || 0);
    const duration = 450;
    const startTime = performance.now();

    function step(now) {
      const progress = Math.min(1, (now - startTime) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      const current = start + (end - start) * eased;
      el.textContent = `${prefix}${current.toFixed(decimals)}${suffix}`;
      if (progress < 1) {
        requestAnimationFrame(step);
      } else {
        el.dataset.currentValue = String(end);
        el.textContent = `${prefix}${end.toFixed(decimals)}${suffix}`;
      }
    }

    requestAnimationFrame(step);
  },

  statusBadge(status) {
    const s = (status || "").toLowerCase();
    if (s === "available" || s.includes("paid") || s === "fulfilled") {
      return `<span class="badge badge-green">${status}</span>`;
    }
    if (s === "occupied" || s === "cancelled") {
      return `<span class="badge badge-red">${status}</span>`;
    }
    if (s === "reserved" || s === "active" || s === "parked") {
      return `<span class="badge badge-yellow">${status}</span>`;
    }
    if (s === "exited") {
      return `<span class="badge badge-cyan">${status}</span>`;
    }
    return `<span class="badge badge-grey">${status}</span>`;
  },
};

document.addEventListener("DOMContentLoaded", () => {
  const toggleBtn = document.getElementById("nav-toggle-btn");
  const navLinks = document.getElementById("nav-links");
  if (toggleBtn && navLinks) {
    toggleBtn.addEventListener("click", () => {
      navLinks.classList.toggle("open");
    });
  }

  // Update Home page live summary if present
  const homeTotal = document.getElementById("home-total-slots");
  if (homeTotal) {
    window.SmartPark.apiFetch("/api/parking-statistics")
      .then((data) => {
        const st = data.statistics;
        window.SmartPark.animateValue(homeTotal, st.total_slots);
        window.SmartPark.animateValue(document.getElementById("home-occupied-slots"), st.occupied_slots);
        window.SmartPark.animateValue(document.getElementById("home-available-slots"), st.available_slots);
      })
      .catch(() => {});
  }
});
