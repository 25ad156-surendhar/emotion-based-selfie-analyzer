/**
 * EmotionAI Wellness Studio & Daily Motivation Engine (Pure Vanilla JS)
 *   1. Interactive 4-4-6 Breathing Exercise (animated circle, timer, cycle count)
 *   2. Offline Emotion-Based Music Recommendations switcher
 *   3. Non-repeating Daily Positive Motivation Quote cycler (dashboard)
 */

(function () {
  "use strict";

  /* ---------- 1. Breathing Exercise ---------- */
  function initBreathingExercise() {
    const circle = document.getElementById("breath-circle");
    const phaseEl = document.getElementById("breath-phase");
    const countEl = document.getElementById("breath-countdown");
    const instEl = document.getElementById("breath-instruction");
    const timerEl = document.getElementById("breath-timer");
    const cyclesEl = document.getElementById("breath-cycles");
    const startBtn = document.getElementById("breath-start-btn");
    const stopBtn = document.getElementById("breath-stop-btn");
    if (!circle || !startBtn || !stopBtn) return;

    const PHASES = [
      { key: "inhale", label: "Inhale", secs: 4, instruction: "Breathe in slowly and gently through your nose..." },
      { key: "hold", label: "Hold", secs: 4, instruction: "Hold softly — relax your shoulders and jaw." },
      { key: "exhale", label: "Exhale", secs: 6, instruction: "Exhale slowly and completely through your mouth..." },
    ];

    let running = false;
    let tickId = null;
    let sessionSecs = 0;
    let phaseIdx = 0;
    let phaseLeft = PHASES[0].secs;
    let cycles = 0;

    function fmtTime(s) {
      const m = Math.floor(s / 60);
      const r = s % 60;
      return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
    }

    function render() {
      const p = PHASES[phaseIdx];
      circle.className = `breath-circle phase-${p.key}`;
      if (phaseEl) phaseEl.textContent = p.label;
      if (countEl) countEl.textContent = `${phaseLeft}s`;
      if (instEl) instEl.textContent = p.instruction;
      if (timerEl) timerEl.textContent = fmtTime(sessionSecs);
      if (cyclesEl) cyclesEl.textContent = `${cycles} cycle${cycles === 1 ? "" : "s"}`;
    }

    function start() {
      if (running) return;
      running = true;
      sessionSecs = 0;
      phaseIdx = 0;
      phaseLeft = PHASES[0].secs;
      cycles = 0;
      startBtn.disabled = true;
      stopBtn.disabled = false;
      render();

      tickId = window.setInterval(() => {
        sessionSecs += 1;
        phaseLeft -= 1;
        if (phaseLeft <= 0) {
          phaseIdx = (phaseIdx + 1) % PHASES.length;
          if (phaseIdx === 0) cycles += 1;
          phaseLeft = PHASES[phaseIdx].secs;
        }
        render();
      }, 1000);
    }

    function stop() {
      running = false;
      if (tickId !== null) {
        window.clearInterval(tickId);
        tickId = null;
      }
      startBtn.disabled = false;
      stopBtn.disabled = true;
      circle.className = "breath-circle";
      if (phaseEl) phaseEl.textContent = "Ready";
      if (countEl) countEl.textContent = "4-4-6";
      if (instEl) {
        instEl.textContent =
          cycles > 0
            ? `Nice work! You completed ${cycles} calm breathing cycle${cycles === 1 ? "" : "s"} (${fmtTime(sessionSecs)}).`
            : "Press Start to begin a calm guided breathing cycle.";
      }
    }

    startBtn.addEventListener("click", start);
    stopBtn.addEventListener("click", stop);
    window.addEventListener("beforeunload", stop);
  }

  /* ---------- 2. Offline Music & Suggestions Switcher ---------- */
  function initMusicSwitcher() {
    const section = document.getElementById("music-section");
    const select = document.getElementById("music-emotion-select");
    const badge = document.getElementById("music-mood-badge");
    const desc = document.getElementById("music-description");
    const grid = document.getElementById("music-playlist-grid");
    const sugHeading = document.getElementById("wellness-suggestions-heading");
    const sugGrid = document.getElementById("wellness-suggestions-grid");
    if (!section || !select || !grid) return;

    let map = {};
    try {
      map = JSON.parse(section.getAttribute("data-music-map") || "{}");
    } catch (_e) {
      return;
    }

    function renderPlaylists(pack) {
      if (!pack) return;
      if (badge) badge.textContent = pack.mood_label || "";
      if (desc) desc.textContent = pack.description || "";
      const cards = (pack.playlists || []).map((pl) => {
        const card = document.createElement("article");
        card.className = "playlist-card";
        const head = document.createElement("div");
        head.style.cssText = "display:flex;justify-content:space-between;align-items:start;gap:8px;margin-bottom:6px;";
        const title = document.createElement("strong");
        title.textContent = pl.title;
        const tempo = document.createElement("span");
        tempo.className = "badge badge-primary tabular";
        tempo.textContent = pl.tempo;
        head.append(title, tempo);
        const style = document.createElement("div");
        style.style.cssText = "font-size:12.5px;color:#67e8f9;margin-bottom:4px;";
        style.textContent = pl.style;
        const tip = document.createElement("p");
        tip.style.cssText = "font-size:13px;color:var(--text-secondary);margin:0;";
        tip.textContent = pl.tip;
        card.append(head, style, tip);
        return card;
      });
      grid.replaceChildren(...cards);
    }

    select.addEventListener("change", async () => {
      const slug = select.value;
      renderPlaylists(map[slug]);
      if (sugHeading) {
        sugHeading.textContent = `Personalized Suggestions for ${slug.charAt(0).toUpperCase() + slug.slice(1)}`;
      }
      try {
        const resp = await fetch(`/api/wellness/music?emotion=${encodeURIComponent(slug)}`, { credentials: "same-origin" });
        const data = await resp.json().catch(() => null);
        if (data && data.ok && sugGrid && Array.isArray(data.suggestions)) {
          const tiles = data.suggestions.map((s) => {
            const art = document.createElement("article");
            art.className = "suggestion-tile";
            const st = document.createElement("strong");
            st.textContent = s.title;
            const p = document.createElement("p");
            p.textContent = s.detail;
            art.append(st, p);
            return art;
          });
          sugGrid.replaceChildren(...tiles);
        }
      } catch (_err) {
        // Offline music map already updated locally
      }
    });
  }

  /* ---------- 3. Non-Repeating Daily Positive Motivation ---------- */
  function initMotivationCycler() {
    const card = document.getElementById("daily-motivation-card");
    const btn = document.getElementById("next-motivation-btn");
    const quoteEl = document.getElementById("motivation-quote");
    const themeEl = document.getElementById("motivation-theme");
    if (!card || !btn || !quoteEl) return;

    let pool = [];
    try {
      pool = JSON.parse(card.getAttribute("data-motivations") || "[]");
    } catch (_e) {
      return;
    }
    if (pool.length <= 1) return;

    let currentIdx = parseInt(card.getAttribute("data-index") || "0", 10) || 0;
    btn.addEventListener("click", () => {
      // Never show the same message twice in a row
      let nextIdx = (currentIdx + 1) % pool.length;
      if (nextIdx === currentIdx && pool.length > 1) {
        nextIdx = (currentIdx + 2) % pool.length;
      }
      currentIdx = nextIdx;
      const item = pool[currentIdx];
      quoteEl.textContent = `“${item.quote}”`;
      if (themeEl) themeEl.textContent = item.theme || "Daily Inspiration";
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initBreathingExercise();
    initMusicSwitcher();
    initMotivationCycler();
  });
})();
