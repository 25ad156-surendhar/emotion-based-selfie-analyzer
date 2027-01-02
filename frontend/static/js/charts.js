/**
 * High-DPI HTML5 Canvas Chart Suite (Zero External CDN Dependencies)
 *
 * Powers:
 *   1. Result page horizontal bar chart (#emotion-distribution-chart)
 *   2. Emotion distribution pie chart   ([data-chart="pie"])
 *   3. Emotion frequency bar chart      ([data-chart="frequency"])
 *   4. Emotion analysis over time line  ([data-chart="timeline"])
 *   5. Weekly analysis activity bars    ([data-chart="weekly"])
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
  const TEXT_SECONDARY = "#cbd5e1";
  const TEXT_MUTED = "#94a3b8";
  const TRACK_BG = "rgba(148, 163, 184, 0.14)";
  const CUTOUT_BG = "#0b1124";

  function setupCanvas(canvas, cssW, cssH) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
    canvas.style.width = `${cssW}px`;
    canvas.style.height = `${cssH}px`;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cssW, cssH);
    return ctx;
  }

  function roundRect(ctx, x, y, w, h, r) {
    const radius = Math.max(0, Math.min(r, w / 2, h / 2));
    ctx.beginPath();
    ctx.moveTo(x + radius, y);
    ctx.arcTo(x + w, y, x + w, y + h, radius);
    ctx.arcTo(x + w, y + h, x, y + h, radius);
    ctx.arcTo(x, y + h, x, y, radius);
    ctx.arcTo(x, y, x + w, y, radius);
    ctx.closePath();
  }

  function parseChartData(canvas) {
    try {
      const parsed = JSON.parse(canvas.getAttribute("data-values") || "[]");
      return Array.isArray(parsed) ? parsed : [];
    } catch (_e) {
      return [];
    }
  }

  function animate(drawFn) {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) {
      drawFn(1);
      return;
    }
    const start = performance.now();
    const duration = 520;
    function frame(now) {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      drawFn(eased);
      if (t < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  function attachTooltip(canvas, getHit) {
    const wrap = canvas.closest(".chart-wrap");
    if (!wrap) return;
    let tip = wrap.querySelector(".chart-tooltip");
    if (!tip) {
      tip = document.createElement("div");
      tip.className = "chart-tooltip";
      tip.hidden = true;
      wrap.appendChild(tip);
    }
    canvas.addEventListener("mousemove", (event) => {
      const rect = canvas.getBoundingClientRect();
      const mx = event.clientX - rect.left;
      const my = event.clientY - rect.top;
      const hit = getHit(mx, my);
      if (hit) {
        tip.textContent = hit.text;
        tip.style.left = `${Math.min(Math.max(8, rect.width - 170), Math.max(8, mx + 12))}px`;
        tip.style.top = `${Math.max(6, my - 34)}px`;
        tip.hidden = false;
      } else {
        tip.hidden = true;
      }
    });
    canvas.addEventListener("mouseleave", () => {
      tip.hidden = true;
      getHit(-1, -1);
    });
  }

  /* ---------- 1. Result Page Horizontal Distribution Bar Chart ---------- */
  function initResultHorizontalChart() {
    const canvas = document.getElementById("emotion-distribution-chart");
    if (!canvas) return;
    let items = [];
    try {
      items = JSON.parse(canvas.getAttribute("data-probabilities") || "[]");
    } catch (_e) {
      return;
    }
    if (!items.length) return;

    let bars = [];
    let hovered = -1;

    function draw(progress) {
      const width = Math.max(280, canvas.parentElement?.clientWidth || 620);
      const rowH = 38;
      const padT = 14, padB = 34, padL = 92, padR = 64;
      const height = padT + padB + items.length * rowH;
      const ctx = setupCanvas(canvas, width, height);
      const chartW = Math.max(80, width - padL - padR);

      ctx.font = '500 11.5px "Segoe UI", system-ui, sans-serif';
      ctx.textAlign = "center";
      ctx.textBaseline = "top";
      [0, 25, 50, 75, 100].forEach((tick) => {
        const x = padL + (tick / 100) * chartW;
        ctx.strokeStyle = GRID_COLOR;
        ctx.beginPath();
        ctx.moveTo(x, padT);
        ctx.lineTo(x, height - padB);
        ctx.stroke();
        ctx.fillStyle = TEXT_MUTED;
        ctx.fillText(`${tick}%`, x, height - padB + 8);
      });

      bars = [];
      items.forEach((item, idx) => {
        const cy = padT + idx * rowH + rowH / 2;
        const pct = Math.max(0, Math.min(100, Number(item.confidence_percent) || 0));
        const fillW = (pct / 100) * chartW * progress;
        if (idx === hovered) {
          ctx.fillStyle = "rgba(139, 92, 246, 0.12)";
          ctx.fillRect(4, padT + idx * rowH + 2, width - 8, rowH - 4);
        }
        ctx.font = idx === 0 ? '700 13px "Segoe UI", system-ui, sans-serif' : '600 13px "Segoe UI", system-ui, sans-serif';
        ctx.fillStyle = TEXT_PRIMARY;
        ctx.textAlign = "right";
        ctx.textBaseline = "middle";
        ctx.fillText(item.display_label || item.name, padL - 12, cy);

        ctx.fillStyle = TRACK_BG;
        roundRect(ctx, padL, cy - 10, chartW, 20, 6);
        ctx.fill();

        if (fillW > 1) {
          ctx.fillStyle = EMOTION_COLORS[item.name] || "#8b5cf6";
          roundRect(ctx, padL, cy - 10, Math.max(6, fillW), 20, 6);
          ctx.fill();
        }
        ctx.font = '600 12.5px "Segoe UI", system-ui, sans-serif';
        ctx.fillStyle = TEXT_SECONDARY;
        ctx.textAlign = "left";
        ctx.fillText(`${pct.toFixed(2)}%`, padL + chartW + 10, cy);
        bars.push({ y1: padT + idx * rowH, y2: padT + (idx + 1) * rowH, item });
      });
    }

    animate(draw);
    window.addEventListener("resize", () => draw(1));
    attachTooltip(canvas, (mx, my) => {
      const idx = mx < 0 ? -1 : bars.findIndex((b) => my >= b.y1 && my <= b.y2);
      if (idx !== hovered) {
        hovered = idx;
        draw(1);
      }
      if (idx >= 0) {
        const it = bars[idx].item;
        return { text: `${it.display_label}: ${Number(it.confidence_percent).toFixed(2)}%` };
      }
      return null;
    });
  }

  /* ---------- 2. Emotion Distribution Pie / Donut Chart ---------- */
  function initPieCharts() {
    document.querySelectorAll('canvas[data-chart="pie"]').forEach((canvas) => {
      const items = parseChartData(canvas).filter((d) => Number(d.count) > 0);
      if (!items.length) return;
      const total = items.reduce((sum, d) => sum + Number(d.count), 0);
      let slices = [];
      let hovered = -1;

      function draw(progress) {
        const size = Math.min(190, Math.max(150, canvas.parentElement?.clientWidth || 190));
        const ctx = setupCanvas(canvas, size, size);
        const cx = size / 2;
        const cy = size / 2;
        const outerR = size / 2 - 12;
        const innerR = outerR * 0.56;

        slices = [];
        let angle = -Math.PI / 2;
        items.forEach((item, idx) => {
          const frac = Number(item.count) / total;
          const sweep = frac * Math.PI * 2 * progress;
          const r = idx === hovered ? outerR + 5 : outerR;
          ctx.beginPath();
          ctx.moveTo(cx, cy);
          ctx.arc(cx, cy, r, angle, angle + sweep);
          ctx.closePath();
          ctx.fillStyle = EMOTION_COLORS[item.name] || "#4f46e5";
          ctx.fill();
          ctx.lineWidth = 2;
          ctx.strokeStyle = CUTOUT_BG;
          ctx.stroke();

          slices.push({ start: angle, end: angle + sweep, item });
          angle += sweep;
        });

        // Donut cutout
        ctx.beginPath();
        ctx.arc(cx, cy, innerR, 0, Math.PI * 2);
        ctx.fillStyle = CUTOUT_BG;
        ctx.fill();

        ctx.fillStyle = TEXT_PRIMARY;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.font = '800 22px "Segoe UI", system-ui, sans-serif';
        ctx.fillText(String(total), cx, cy - 6);
        ctx.fillStyle = TEXT_MUTED;
        ctx.font = '600 11px "Segoe UI", system-ui, sans-serif';
        ctx.fillText("TOTAL", cx, cy + 14);
      }

      animate(draw);
      window.addEventListener("resize", () => draw(1));
      attachTooltip(canvas, (mx, my) => {
        if (mx < 0) {
          if (hovered !== -1) {
            hovered = -1;
            draw(1);
          }
          return null;
        }
        const rect = canvas.getBoundingClientRect();
        const cx = rect.width / 2;
        const cy = rect.height / 2;
        const dx = mx - cx;
        const dy = my - cy;
        const dist = Math.hypot(dx, dy);
        let idx = -1;
        if (dist >= cx * 0.45 && dist <= cx) {
          let ang = Math.atan2(dy, dx);
          if (ang < -Math.PI / 2) ang += Math.PI * 2;
          idx = slices.findIndex((s) => ang >= s.start && ang <= s.end);
        }
        if (idx !== hovered) {
          hovered = idx;
          draw(1);
        }
        if (idx >= 0) {
          const it = slices[idx].item;
          return { text: `${it.display_label}: ${it.count} (${it.percentage}%)` };
        }
        return null;
      });
    });
  }

  /* ---------- 3 & 5. Vertical Bar Chart (Frequency / Weekly) ---------- */
  function initVerticalBarCharts(selector, useEmotionColors) {
    document.querySelectorAll(selector).forEach((canvas) => {
      const items = parseChartData(canvas);
      if (!items.length) return;
      let bars = [];
      let hovered = -1;

      function draw(progress) {
        const width = Math.max(260, canvas.parentElement?.clientWidth || 440);
        const height = 235;
        const padT = 22, padB = 42, padL = 38, padR = 16;
        const ctx = setupCanvas(canvas, width, height);
        const chartW = width - padL - padR;
        const chartH = height - padT - padB;
        const maxVal = Math.max(1, ...items.map((d) => Number(d.count) || 0));
        const steps = Math.min(4, maxVal);

        ctx.font = '500 11px "Segoe UI", system-ui, sans-serif';
        ctx.textAlign = "right";
        ctx.textBaseline = "middle";
        for (let s = 0; s <= steps; s++) {
          const val = Math.round((maxVal * s) / steps);
          const y = padT + chartH - (val / maxVal) * chartH;
          ctx.strokeStyle = GRID_COLOR;
          ctx.beginPath();
          ctx.moveTo(padL, y);
          ctx.lineTo(width - padR, y);
          ctx.stroke();
          ctx.fillStyle = TEXT_MUTED;
          ctx.fillText(String(val), padL - 8, y);
        }

        const slotW = chartW / items.length;
        const barW = Math.min(38, Math.max(14, slotW * 0.56));
        bars = [];

        items.forEach((item, idx) => {
          const count = Number(item.count) || 0;
          const barH = (count / maxVal) * chartH * progress;
          const x = padL + idx * slotW + (slotW - barW) / 2;
          const y = padT + chartH - barH;
          const color = useEmotionColors
            ? EMOTION_COLORS[item.name] || "#8b5cf6"
            : idx === hovered
            ? "#22d3ee"
            : "#06b6d4";

          if (idx === hovered) {
            ctx.fillStyle = "rgba(139, 92, 246, 0.12)";
            ctx.fillRect(padL + idx * slotW + 2, padT, slotW - 4, chartH);
          }

          if (count > 0 && barH > 0) {
            ctx.fillStyle = color;
            roundRect(ctx, x, y, barW, Math.max(4, barH), 6);
            ctx.fill();

            ctx.fillStyle = TEXT_PRIMARY;
            ctx.textAlign = "center";
            ctx.textBaseline = "bottom";
            ctx.font = '700 11px "Segoe UI", system-ui, sans-serif';
            ctx.fillText(String(count), x + barW / 2, y - 4);
          }

          ctx.fillStyle = TEXT_SECONDARY;
          ctx.textAlign = "center";
          ctx.textBaseline = "top";
          ctx.font = '600 11.5px "Segoe UI", system-ui, sans-serif';
          const lbl = String(item.display_label || item.label || item.name || "");
          ctx.fillText(lbl.length > 8 ? lbl.slice(0, 7) + "…" : lbl, padL + idx * slotW + slotW / 2, height - padB + 10);

          bars.push({ x1: padL + idx * slotW, x2: padL + (idx + 1) * slotW, item });
        });
      }

      animate(draw);
      window.addEventListener("resize", () => draw(1));
      attachTooltip(canvas, (mx, _my) => {
        const idx = mx < 0 ? -1 : bars.findIndex((b) => mx >= b.x1 && mx <= b.x2);
        if (idx !== hovered) {
          hovered = idx;
          draw(1);
        }
        if (idx >= 0) {
          const it = bars[idx].item;
          const name = it.display_label || it.date || it.label;
          return { text: `${name}: ${it.count} analysis${it.count === 1 ? "" : "es"}` };
        }
        return null;
      });
    });
  }

  /* ---------- 4. Line / Area Chart (Over Time) ---------- */
  function initTimelineCharts() {
    document.querySelectorAll('canvas[data-chart="timeline"]').forEach((canvas) => {
      const items = parseChartData(canvas);
      if (!items.length) return;
      let points = [];
      let hovered = -1;

      function draw(progress) {
        const width = Math.max(260, canvas.parentElement?.clientWidth || 440);
        const height = 235;
        const padT = 22, padB = 42, padL = 38, padR = 16;
        const ctx = setupCanvas(canvas, width, height);
        const chartW = width - padL - padR;
        const chartH = height - padT - padB;
        const maxVal = Math.max(1, ...items.map((d) => Number(d.count) || 0));
        const steps = Math.min(4, maxVal);

        ctx.font = '500 11px "Segoe UI", system-ui, sans-serif';
        ctx.textAlign = "right";
        ctx.textBaseline = "middle";
        for (let s = 0; s <= steps; s++) {
          const val = Math.round((maxVal * s) / steps);
          const y = padT + chartH - (val / maxVal) * chartH;
          ctx.strokeStyle = GRID_COLOR;
          ctx.beginPath();
          ctx.moveTo(padL, y);
          ctx.lineTo(width - padR, y);
          ctx.stroke();
          ctx.fillStyle = TEXT_MUTED;
          ctx.fillText(String(val), padL - 8, y);
        }

        const denom = Math.max(1, items.length - 1);
        points = items.map((item, idx) => {
          const count = Number(item.count) || 0;
          return {
            x: padL + (idx / denom) * chartW,
            y: padT + chartH - (count / maxVal) * chartH * progress,
            item,
          };
        });

        // Subtle area fill
        const grad = ctx.createLinearGradient(0, padT, 0, padT + chartH);
        grad.addColorStop(0, "rgba(139, 92, 246, 0.34)");
        grad.addColorStop(1, "rgba(6, 182, 212, 0.02)");
        ctx.beginPath();
        ctx.moveTo(points[0].x, padT + chartH);
        points.forEach((p) => ctx.lineTo(p.x, p.y));
        ctx.lineTo(points[points.length - 1].x, padT + chartH);
        ctx.closePath();
        ctx.fillStyle = grad;
        ctx.fill();

        // Line stroke
        ctx.beginPath();
        points.forEach((p, idx) => {
          if (idx === 0) ctx.moveTo(p.x, p.y);
          else ctx.lineTo(p.x, p.y);
        });
        ctx.strokeStyle = "#22d3ee";
        ctx.lineWidth = 2.5;
        ctx.lineJoin = "round";
        ctx.stroke();

        // Dots on non-zero or hovered
        points.forEach((p, idx) => {
          if (Number(p.item.count) > 0 || idx === hovered) {
            ctx.beginPath();
            ctx.arc(p.x, p.y, idx === hovered ? 5.5 : 3.5, 0, Math.PI * 2);
            ctx.fillStyle = idx === hovered ? "#a78bfa" : "#22d3ee";
            ctx.fill();
            ctx.lineWidth = 1.5;
            ctx.strokeStyle = CUTOUT_BG;
            ctx.stroke();
          }
        });

        // Sparse X-axis labels
        const labelStride = Math.max(1, Math.floor(items.length / 5));
        ctx.fillStyle = TEXT_MUTED;
        ctx.font = '500 11px "Segoe UI", system-ui, sans-serif';
        ctx.textAlign = "center";
        ctx.textBaseline = "top";
        items.forEach((item, idx) => {
          if (idx % labelStride === 0 || idx === items.length - 1) {
            ctx.fillText(item.label || item.date, points[idx].x, height - padB + 10);
          }
        });
      }

      animate(draw);
      window.addEventListener("resize", () => draw(1));
      attachTooltip(canvas, (mx, _my) => {
        if (mx < 0) {
          if (hovered !== -1) {
            hovered = -1;
            draw(1);
          }
          return null;
        }
        let best = -1;
        let bestDist = Infinity;
        points.forEach((p, idx) => {
          const d = Math.abs(p.x - mx);
          if (d < bestDist && d < 28) {
            bestDist = d;
            best = idx;
          }
        });
        if (best !== hovered) {
          hovered = best;
          draw(1);
        }
        if (best >= 0) {
          const it = points[best].item;
          return { text: `${it.date}: ${it.count} analysis${it.count === 1 ? "" : "es"}` };
        }
        return null;
      });
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initResultHorizontalChart();
    initPieCharts();
    initVerticalBarCharts('canvas[data-chart="frequency"]', true);
    initVerticalBarCharts('canvas[data-chart="weekly"]', false);
    initTimelineCharts();
  });
})();
