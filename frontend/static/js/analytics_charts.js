/**
 * Emotion Analytics Chart.js Renderer
 *
 * Uses Chart.js (`window.Chart`) when loaded to render all 4 real MySQL charts:
 *   - Emotion distribution (doughnut)
 *   - Daily analysis statistics (last 30 days line chart)
 *   - Weekly analysis statistics (last 7 days bar chart)
 *   - Monthly analysis statistics (last 12 months bar chart)
 *
 * Gracefully displays an honest note if Chart.js CDN cannot be reached offline.
 */

(function () {
  "use strict";

  const EMOTION_COLORS = {
    angry: "#ef4444",
    disgust: "#84cc16",
    fear: "#8b5cf6",
    happy: "#10b981",
    neutral: "#64748b",
    sad: "#3b82f6",
    surprise: "#f59e0b",
  };

  function showChartFallback(canvas) {
    const parent = canvas?.parentElement;
    if (!parent) return;
    const notice = document.createElement("div");
    notice.className = "chart-empty";
    notice.innerHTML =
      "<strong>Chart.js unavailable offline</strong>" +
      "<span>Connect to the internet or place chart.umd.min.js locally to render this chart. " +
      "All exact figures remain available in the table below.</span>";
    parent.replaceChildren(notice);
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
    const cDaily = document.getElementById("cjs-daily");
    const cWeekly = document.getElementById("cjs-weekly");
    const cMonthly = document.getElementById("cjs-monthly");

    if (typeof window.Chart === "undefined") {
      [cDist, cDaily, cWeekly, cMonthly].forEach((c) => {
        if (c) showChartFallback(c);
      });
      return;
    }

    const Chart = window.Chart;
    Chart.defaults.font.family = '"Segoe UI", system-ui, -apple-system, sans-serif';
    Chart.defaults.color = "#475569";

    // 1. Emotion Distribution (Doughnut)
    if (cDist && Array.isArray(data.distribution) && data.distribution.length > 0) {
      new Chart(cDist, {
        type: "doughnut",
        data: {
          labels: data.distribution.map((d) => d.display_label),
          datasets: [
            {
              data: data.distribution.map((d) => d.count),
              backgroundColor: data.distribution.map((d) => EMOTION_COLORS[d.name] || "#4f46e5"),
              borderWidth: 2,
              borderColor: "#ffffff",
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "58%",
          plugins: {
            legend: { position: "bottom", labels: { boxWidth: 12, padding: 14 } },
          },
        },
      });
    }

    // 2. Daily Analysis Statistics (Last 30 Days)
    if (cDaily && Array.isArray(data.daily)) {
      new Chart(cDaily, {
        type: "line",
        data: {
          labels: data.daily.map((d) => d.label),
          datasets: [
            {
              label: "Analyses",
              data: data.daily.map((d) => d.count),
              borderColor: "#4f46e5",
              backgroundColor: "rgba(79, 70, 229, 0.14)",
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
            x: { ticks: { maxTicksLimit: 7 } },
            y: { beginAtZero: true, ticks: { precision: 0 } },
          },
        },
      });
    }

    // 3. Weekly Analysis Statistics (Last 7 Days)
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
            y: { beginAtZero: true, ticks: { precision: 0 } },
          },
        },
      });
    }

    // 4. Monthly Analysis Statistics (Last 12 Months)
    if (cMonthly && Array.isArray(data.monthly)) {
      new Chart(cMonthly, {
        type: "bar",
        data: {
          labels: data.monthly.map((d) => d.label),
          datasets: [
            {
              label: "Analyses",
              data: data.monthly.map((d) => d.count),
              backgroundColor: "#4f46e5",
              borderRadius: 6,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            y: { beginAtZero: true, ticks: { precision: 0 } },
          },
        },
      });
    }
  });
})();
