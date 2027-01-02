/**
 * Grouped Side-by-Side Comparison Chart (Pure HTML5 Canvas — Zero CDN).
 * Renders Analysis A vs Analysis B probabilities across all 7 emotions.
 */

(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", () => {
    const canvas = document.getElementById("compare-grouped-chart");
    if (!canvas) return;

    let deltas = [];
    try {
      deltas = JSON.parse(canvas.getAttribute("data-deltas") || "[]");
    } catch (_e) {
      return;
    }
    if (!deltas.length) return;

    const labelA = canvas.getAttribute("data-label-a") || "Analysis A";
    const labelB = canvas.getAttribute("data-label-b") || "Analysis B";

    function draw() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const width = Math.max(300, canvas.parentElement?.clientWidth || 680);
      const height = 270;
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;

      const ctx = canvas.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);

      const padT = 36, padB = 42, padL = 44, padR = 16;
      const chartW = width - padL - padR;
      const chartH = height - padT - padB;

      // Legend
      ctx.font = '600 12px "Segoe UI", system-ui, sans-serif';
      ctx.textBaseline = "middle";
      ctx.fillStyle = "#8b5cf6";
      ctx.fillRect(padL, 10, 12, 12);
      ctx.fillStyle = "#f1f5f9";
      ctx.textAlign = "left";
      ctx.fillText(labelA, padL + 18, 16);

      ctx.fillStyle = "#22d3ee";
      ctx.fillRect(padL + 115, 10, 12, 12);
      ctx.fillStyle = "#f1f5f9";
      ctx.fillText(labelB, padL + 133, 16);

      // Gridlines (0..100%)
      ctx.font = '500 11px "Segoe UI", system-ui, sans-serif';
      ctx.textAlign = "right";
      [0, 25, 50, 75, 100].forEach((tick) => {
        const y = padT + chartH - (tick / 100) * chartH;
        ctx.strokeStyle = "rgba(148, 163, 184, 0.14)";
        ctx.beginPath();
        ctx.moveTo(padL, y);
        ctx.lineTo(width - padR, y);
        ctx.stroke();
        ctx.fillStyle = "#94a3b8";
        ctx.fillText(`${tick}%`, padL - 8, y);
      });

      const slotW = chartW / deltas.length;
      const barW = Math.min(24, Math.max(8, slotW * 0.30));
      const gap = 4;

      deltas.forEach((d, idx) => {
        const cx = padL + idx * slotW + slotW / 2;
        const hA = (Math.max(0, Math.min(100, d.a_percent)) / 100) * chartH;
        const hB = (Math.max(0, Math.min(100, d.b_percent)) / 100) * chartH;

        ctx.fillStyle = "#8b5cf6";
        ctx.fillRect(cx - barW - gap / 2, padT + chartH - hA, barW, hA);

        ctx.fillStyle = "#22d3ee";
        ctx.fillRect(cx + gap / 2, padT + chartH - hB, barW, hB);

        ctx.fillStyle = "#cbd5e1";
        ctx.font = '600 11.5px "Segoe UI", system-ui, sans-serif';
        ctx.textAlign = "center";
        ctx.textBaseline = "top";
        ctx.fillText(d.display_label, cx, height - padB + 10);
      });
    }

    draw();
    window.addEventListener("resize", draw);
  });
})();
