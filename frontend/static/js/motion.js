/**
 * EmotionAI — Cinematic Motion Engine (Pure Vanilla JS, Zero Dependencies)
 *
 * Enhancements:
 *   1. Hairline scroll progress bar & frosted topbar elevation
 *   2. Staggered scroll-triggered reveal animations (IntersectionObserver)
 *   3. Cursor-tracking radial spotlight sheen on cards (desktop pointers)
 *   4. Subtle 3D perspective tilt on the hero AI scanner stage
 *   5. Smooth count-up animation for real integer KPI numbers
 *   6. Respects `prefers-reduced-motion: reduce` automatically
 */

(function () {
  "use strict";

  const reducedMotion = window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function initScrollChrome() {
    const header = document.querySelector(".site-header, .topbar");
    const bar = document.createElement("div");
    bar.className = "scroll-progress-bar";
    bar.setAttribute("aria-hidden", "true");
    document.body.appendChild(bar);

    let ticking = false;
    function update() {
      const scrollY = window.scrollY || document.documentElement.scrollTop || 0;
      const docHeight = document.documentElement.scrollHeight - window.innerHeight;
      const progress = docHeight > 0 ? Math.min(1, Math.max(0, scrollY / docHeight)) : 0;
      bar.style.transform = `scaleX(${progress})`;
      if (header) header.classList.toggle("is-scrolled", scrollY > 12);
      ticking = false;
    }

    window.addEventListener("scroll", () => {
      if (!ticking) {
        window.requestAnimationFrame(update);
        ticking = true;
      }
    }, { passive: true });
    update();
  }

  function initScrollReveals() {
    const selector = [
      ".section-head",
      ".step-card",
      ".feature-card",
      ".cta-banner",
      ".welcome-banner",
      ".kpi-card",
      ".chart-card",
      ".result-hero",
      ".result-image-card",
      ".face-card",
    ].join(", ");

    const targets = Array.from(document.querySelectorAll(selector));
    if (!targets.length) return;

    if (reducedMotion || !("IntersectionObserver" in window)) {
      targets.forEach((el) => el.classList.add("is-visible"));
      return;
    }

    // Group siblings for crisp stagger cadence
    targets.forEach((el) => {
      const parent = el.parentElement;
      const siblings = parent
        ? Array.from(parent.children).filter((c) => targets.includes(c))
        : [];
      const idx = siblings.indexOf(el);
      el.classList.add("reveal");
      if (idx >= 0 && idx < 6) {
        el.classList.add(`stagger-${idx + 1}`);
      }
    });

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.08, rootMargin: "0px 0px -24px 0px" }
    );

    targets.forEach((el) => observer.observe(el));

    // Failsafe: ensure above-the-fold elements show quickly
    window.setTimeout(() => {
      targets.forEach((el) => {
        const rect = el.getBoundingClientRect();
        if (rect.top < window.innerHeight * 1.1) {
          el.classList.add("is-visible");
          observer.unobserve(el);
        }
      });
    }, 350);
  }

  function initSpotlightCards() {
    if (reducedMotion || (window.matchMedia && !window.matchMedia("(pointer: fine)").matches)) {
      return;
    }
    document.querySelectorAll(".card").forEach((card) => {
      let raf = 0;
      card.addEventListener("pointermove", (e) => {
        if (raf) return;
        const clientX = e.clientX;
        const clientY = e.clientY;
        raf = window.requestAnimationFrame(() => {
          const rect = card.getBoundingClientRect();
          card.style.setProperty("--mx", `${clientX - rect.left}px`);
          card.style.setProperty("--my", `${clientY - rect.top}px`);
          raf = 0;
        });
      }, { passive: true });
    });
  }

  function initHeroTilt() {
    if (reducedMotion || (window.matchMedia && !window.matchMedia("(pointer: fine)").matches)) {
      return;
    }
    const stage = document.querySelector(".hero-visual-stage");
    if (!stage) return;

    stage.addEventListener("pointermove", (e) => {
      const rect = stage.getBoundingClientRect();
      const px = (e.clientX - rect.left) / rect.width - 0.5;
      const py = (e.clientY - rect.top) / rect.height - 0.5;
      stage.style.animation = "none";
      stage.style.transform = `perspective(1100px) rotateX(${(-py * 7).toFixed(2)}deg) rotateY(${(px * 9).toFixed(2)}deg) translateY(-4px)`;
    }, { passive: true });

    stage.addEventListener("pointerleave", () => {
      stage.style.transform = "";
      stage.style.animation = "";
    });
  }

  function initKpiCountUp() {
    if (reducedMotion) return;
    document.querySelectorAll(".kpi-value, .result-confidence-value").forEach((el) => {
      const raw = (el.textContent || "").trim();
      const match = raw.match(/^(\d+(?:\.\d+)?)(%?)$/);
      if (!match) return; // Skip non-numeric text like "Happy" or "—"
      const target = parseFloat(match[1]);
      const suffix = match[2] || "";
      const decimals = (match[1].split(".")[1] || "").length;
      if (!Number.isFinite(target) || target <= 0 || target > 100000) return;

      const duration = el.classList.contains("result-confidence-value") ? 960 : 780;
      const start = performance.now();
      el.textContent = `${(0).toFixed(decimals)}${suffix}`;

      function step(now) {
        const t = Math.min(1, (now - start) / duration);
        // Smooth easeOutQuart
        const eased = 1 - Math.pow(1 - t, 4);
        const current = target * eased;
        el.textContent = `${current.toFixed(decimals)}${suffix}`;
        if (t < 1) {
          window.requestAnimationFrame(step);
        } else {
          el.textContent = `${target.toFixed(decimals)}${suffix}`;
        }
      }
      window.requestAnimationFrame(step);
    });
  }

  function initNavLoadingBar() {
    const bar = document.createElement("div");
    bar.className = "nav-loading-bar";
    bar.setAttribute("aria-hidden", "true");
    document.body.appendChild(bar);

    document.addEventListener("click", (e) => {
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const link = e.target.closest && e.target.closest("a[href]");
      if (!link) return;
      const href = link.getAttribute("href") || "";
      if (
        !href ||
        href.startsWith("#") ||
        href.startsWith("javascript:") ||
        link.target === "_blank" ||
        link.hasAttribute("download")
      ) {
        return;
      }
      try {
        const dest = new URL(link.href, window.location.origin);
        if (dest.origin === window.location.origin && dest.pathname !== window.location.pathname) {
          bar.classList.add("is-active");
        }
      } catch (_err) {}
    });

    window.addEventListener("pageshow", () => {
      bar.classList.remove("is-active");
      bar.style.width = "";
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initNavLoadingBar();
    if (!reducedMotion) initScrollChrome();
    initScrollReveals();
    initSpotlightCards();
    initHeroTilt();
    initKpiCountUp();
  });
})();
