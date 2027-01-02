/**
 * Emotion Analytics Chart Renderer (Dark Navy Glass Theme)
 *
 * Uses Chart.js (`window.Chart`) when available to render all 5 real DB charts:
 *   - Emotion distribution (doughnut)
 *   - Emotion frequency (bar chart across all 7 classes)
 *   - Analysis activity over time (last 30 days line chart)
 *   - Weekly analysis statistics (last 7 days bar chart)
 *   - Monthly analysis statistics (last 12 months bar chart)
 *
 * Automatically falls back to crisp, zero-dependency HTML5 Canvas charts when
 * offline (no CDN access), so analytics always work locally without internet.
 */

(function () {
  "use strict";

  const EMOTION_COLORS = {
    angry: "#f87171",
    disgust: "#a3e635",
    fear: "#a78bfa",
    happy: "#34d399",
    neutral: "#94a3b8",
    sad: "#60a5fa",
    surprise: "#fbbf24",
  };
  const GRID_COLOR = "rgba(148, 163, 184, 0.14)";
  const TEXT_PRIMARY = "#f1f5f9";
  const TEXT_MUTED = "#94a3b8";

  function setupCanvas(canvas) {
    const parent = canvas.parentElement;
    const width = Math.max(260, parent?.clientWidth || 440);
    const height = Math.max(220, parent?.clientHeight || 250);
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    return { ctx, width, height };
  }

  function renderLocalDoughnut(canvas, items) {
    if (!canvas || !Array.isArray(items) || !items.length) return;
    const total = items.reduce((s, d) => s + (Number(d.count) || 0), 0);
    if (total <= 0) return;
    const { ctx, width, height } = setupCanvas(canvas);
    const size = Math.min(width * 0.56, height - 24);
    const cx = width * 0.34;
    const cy = height / 2;
    const outerR = Math.max(48, size / 2);
    const innerR = outerR * 0.58;

    let angle = -Math.PI / 2;
    items.forEach((it) => {
      const sweep = ((Number(it.count) || 0) / total) * Math.PI * 2;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.arc(cx, cy, outerR, angle, angle + sweep);
      ctx.closePath();
      ctx.fillStyle = EMOTION_COLORS[it.name] || "#8b5cf6";
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = "#0b1124";
      ctx.stroke();
      angle += sweep;
    });
    ctx.beginPath();
    ctx.arc(cx, cy, innerR, 0, Math.PI * 2);
    ctx.fillStyle = "#0b1124";
    ctx.fill();

    ctx.fillStyle = TEXT_PRIMARY;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.font = '800 20px "Segoe UI", system-ui, sans-serif';
    ctx.fillText(String(total), cx, cy - 6);
    ctx.fillStyle = TEXT_MUTED;
    ctx.font = '600 10px "Segoe UI", system-ui, sans-serif';
    ctx.fillText("TOTAL", cx, cy + 12);

    // Compact legend on right
    const lx = width * 0.64;
    let ly = Math.max(24, cy - items.length * 11);
    ctx.textAlign = "left";
    ctx.font = '600 12px "Segoe UI", system-ui, sans-serif';
    items.forEach((it) => {
      ctx.fillStyle = EMOTION_COLORS[it.name] || "#8b5cf6";
      ctx.fillRect(lx, ly - 5, 10, 10);
      ctx.fillStyle = TEXT_PRIMARY;
      ctx.fillText(`${it.display_label}: ${it.count}`, lx + 16, ly);
      ly += 22;
    });
  }

  function renderLocalBar(canvas, items, colorFn) {
    if (!canvas || !Array.isArray(items) || !items.length) return;
    const { ctx, width, height } = setupCanvas(canvas);
    const padT = 22, padB = 42, padL = 38, padR = 14;
    const cw = width - padL - padR;
    const ch = height - padT - padB;
    const maxVal = Math.max(1, ...items.map((d) => Number(d.count) || 0));

    ctx.font = '500 11px "Segoe UI", system-ui, sans-serif';
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (let s = 0; s <= Math.min(4, maxVal); s++) {
      const val = Math.round((maxVal * s) / Math.min(4, maxVal));
      const y = padT + ch - (val / maxVal) * ch;
      ctx.strokeStyle = GRID_COLOR;
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(width - padR, y);
      ctx.stroke();
      ctx.fillStyle = TEXT_MUTED;
      ctx.fillText(String(val), padL - 8, y);
    }

    const slotW = cw / items.length;
    const barW = Math.min(34, Math.max(10, slotW * 0.58));
    items.forEach((it, idx) => {
      const cnt = Number(it.count) || 0;
      const bh = (cnt / maxVal) * ch;
      const x = padL + idx * slotW + (slotW - barW) / 2;
      const y = padT + ch - bh;
      if (cnt > 0) {
        ctx.fillStyle = colorFn(it);
        ctx.fillRect(x, y, barW, Math.max(3, bh));
        ctx.fillStyle = TEXT_PRIMARY;
        ctx.textAlign = "center";
        ctx.textBaseline = "bottom";
        ctx.fillText(String(cnt), x + barW / 2, y - 4);
      }
      ctx.fillStyle = TEXT_MUTED;
      ctx.textAlign = "center";
      ctx.textBaseline = "top";
      const lbl = String(it.display_label || it.label || "");
      ctx.fillText(lbl.length > 7 ? lbl.slice(0, 6) + "…" : lbl, padL + idx * slotW + slotW / 2, height - padB + 8);
    });
  }

  function renderLocalLine(canvas, items) {
    if (!canvas || !Array.isArray(items) || !items.length) return;
    const { ctx, width, height } = setupCanvas(canvas);
    const padT = 22, padB = 42, padL = 38, padR = 14;
    const cw = width - padL - padR;
    const ch = height - padT - padB;
    const maxVal = Math.max(1, ...items.map((d) => Number(d.count) || 0));

    ctx.font = '500 11px "Segoe UI", system-ui, sans-serif';
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (let s = 0; s <= Math.min(4, maxVal); s++) {
      const val = Math.round((maxVal * s) / Math.min(4, maxVal));
      const y = padT + ch - (val / maxVal) * ch;
      ctx.strokeStyle = GRID_COLOR;
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(width - padR, y);
      ctx.stroke();
      ctx.fillStyle = TEXT_MUTED;
      ctx.fillText(String(val), padL - 8, y);
    }

    const denom = Math.max(1, items.length - 1);
    const pts = items.map((it, idx) => ({
      x: padL + (idx / denom) * cw,
      y: padT + ch - ((Number(it.count) || 0) / maxVal) * ch,
      it,
    }));

    const grad = ctx.createLinearGradient(0, padT, 0, padT + ch);
    grad.addColorStop(0, "rgba(139, 92, 246, 0.34)");
    grad.addColorStop(1, "rgba(6, 182, 212, 0.02)");
    ctx.beginPath();
    ctx.moveTo(pts[0].x, padT + ch);
    pts.forEach((p) => ctx.lineTo(p.x, p.y));
    ctx.lineTo(pts[pts.length - 1].x, padT + ch);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();

    ctx.beginPath();
    pts.forEach((p, idx) => (idx === 0 ? ctx.moveTo(p.x, p.y) : ctx.lineTo(p.x, p.y)));
    ctx.strokeStyle = "#22d3ee";
    ctx.lineWidth = 2.4;
    ctx.stroke();

    const stride = Math.max(1, Math.floor(items.length / 5));
    ctx.fillStyle = TEXT_MUTED;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    pts.forEach((p, idx) => {
      if (idx % stride === 0 || idx === pts.length - 1) {
        ctx.fillText(p.it.label || "", p.x, height - padB + 8);
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    const root = document.getElementById("analytics-charts-root");
    if (!root) return;

    let data = null;
    try {
      data = JSON.parse(root.getAttribute("data-analytics") || "{}");
    } catch (_e) {
      return;
    }

    const cDist = document.getElementById("cjs-distribution");
    const cFreq = document.getElementById("cjs-frequency");
    const cDaily = document.getElementById("cjs-daily");
    const cWeekly = document.getElementById("cjs-weekly");
    const cMonthly = document.getElementById("cjs-monthly");

    // Offline local Canvas fallback (zero external CDN dependency)
    if (typeof window.Chart === "undefined") {
      const drawFallback = () => {
        renderLocalDoughnut(cDist, data.distribution);
        renderLocalBar(cFreq, data.frequency, (d) => EMOTION_COLORS[d.name] || "#8b5cf6");
        renderLocalLine(cDaily, data.daily);
        renderLocalBar(cWeekly, data.weekly, () => "#06b6d4");
        renderLocalBar(cMonthly, data.monthly, () => "#8b5cf6");
      };
      drawFallback();
      window.addEventListener("resize", drawFallback);
      return;
    }

    const Chart = window.Chart;
    Chart.defaults.font.family = '"Segoe UI", system-ui, -apple-system, sans-serif';
    Chart.defaults.color = "#cbd5e1";

    // 1. Emotion Distribution (Doughnut)
    if (cDist && Array.isArray(data.distribution) && data.distribution.length > 0) {
      new Chart(cDist, {
        type: "doughnut",
        data: {
          labels: data.distribution.map((d) => d.display_label),
          datasets: [
            {
              data: data.distribution.map((d) => d.count),
              backgroundColor: data.distribution.map((d) => EMOTION_COLORS[d.name] || "#8b5cf6"),
              borderWidth: 2,
              borderColor: "#0b1124",
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "58%",
          plugins: {
            legend: { position: "bottom", labels: { boxWidth: 12, padding: 14, color: "#e2e8f0" } },
          },
        },
      });
    }

    // 2. Emotion Frequency (Bar Chart across all 7 classes)
    if (cFreq && Array.isArray(data.frequency) && data.frequency.length > 0) {
      new Chart(cFreq, {
        type: "bar",
        data: {
          labels: data.frequency.map((d) => d.display_label),
          datasets: [
            {
              label: "Analyses",
              data: data.frequency.map((d) => d.count),
              backgroundColor: data.frequency.map((d) => EMOTION_COLORS[d.name] || "#8b5cf6"),
              borderRadius: 6,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { ticks: { color: TEXT_MUTED }, grid: { display: false } },
            y: { beginAtZero: true, ticks: { precision: 0, color: TEXT_MUTED }, grid: { color: GRID_COLOR } },
          },
        },
      });
    }

    // 3. Analysis Activity Over Time (Last 30 Days Line Chart)
    if (cDaily && Array.isArray(data.daily)) {
      new Chart(cDaily, {
        type: "line",
        data: {
          labels: data.daily.map((d) => d.label),
          datasets: [
            {
              label: "Analyses",
              data: data.daily.map((d) => d.count),
              borderColor: "#22d3ee",
              backgroundColor: "rgba(139, 92, 246, 0.22)",
              fill: true,
              tension: 0.3,
              pointRadius: 2.5,
              pointHoverRadius: 5,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { ticks: { maxTicksLimit: 7, color: TEXT_MUTED }, grid: { color: GRID_COLOR } },
            y: { beginAtZero: true, ticks: { precision: 0, color: TEXT_MUTED }, grid: { color: GRID_COLOR } },
          },
        },
      });
    }

    // 4. Weekly Analysis Statistics (Last 7 Days)
    if (cWeekly && Array.isArray(data.weekly)) {
      new Chart(cWeekly, {
        type: "bar",
        data: {
          labels: data.weekly.map((d) => d.label),
          datasets: [
            {
              label: "Analyses",
              data: data.weekly.map((d) => d.count),
              backgroundColor: "#06b6d4",
              borderRadius: 6,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { ticks: { color: TEXT_MUTED }, grid: { display: false } },
            y: { beginAtZero: true, ticks: { precision: 0, color: TEXT_MUTED }, grid: { color: GRID_COLOR } },
          },
        },
      });
    }

    // 5. Monthly Analysis Statistics (Last 12 Months)
    if (cMonthly && Array.isArray(data.monthly)) {
      new Chart(cMonthly, {
        type: "bar",
        data: {
          labels: data.monthly.map((d) => d.label),
          datasets: [
            {
              label: "Analyses",
              data: data.monthly.map((d) => d.count),
              backgroundColor: "#8b5cf6",
              borderRadius: 6,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { ticks: { color: TEXT_MUTED }, grid: { display: false } },
            y: { beginAtZero: true, ticks: { precision: 0, color: TEXT_MUTED }, grid: { color: GRID_COLOR } },
          },
        },
      });
    }
  });
})();
