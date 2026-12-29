/**
 * Emotion-Based Selfie Analyzer — Vanilla JavaScript UI & Form Validation
 * Zero external frameworks or libraries.
 */

(function () {
  "use strict";

  const EMAIL_RE = /^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,63}$/;
  const USERNAME_RE = /^[A-Za-z0-9][A-Za-z0-9._\-]{2,39}$/;

  function evaluatePasswordRules(pw) {
    return {
      length: pw.length >= 8 && pw.length <= 128,
      upper: /[A-Z]/.test(pw),
      lower: /[a-z]/.test(pw),
      number: /\d/.test(pw),
      special: /[^A-Za-z0-9\s]/.test(pw),
    };
  }

  function formatPasswordErrors(pw) {
    const r = evaluatePasswordRules(pw);
    const missing = [];
    if (!r.length) missing.push("at least 8 characters");
    if (!r.upper) missing.push("one uppercase letter");
    if (!r.lower) missing.push("one lowercase letter");
    if (!r.number) missing.push("one number");
    if (!r.special) missing.push("one special character");
    return missing.length ? `Password must include ${missing.join(", ")}.` : "";
  }

  /* ---------- Alert Dismissal ---------- */
  function initAlerts() {
    document.querySelectorAll("[data-alert-dismiss]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const alert = btn.closest("[data-alert]");
        if (alert) alert.remove();
      });
    });
  }

  /* ---------- Mobile Sidebar Drawer ---------- */
  function initSidebar() {
    const sidebar = document.getElementById("app-sidebar");
    const openBtn = document.querySelector("[data-sidebar-open]");
    const closeBtns = document.querySelectorAll("[data-sidebar-close]");
    const backdrop = document.querySelector(".sidebar-backdrop");
    if (!sidebar || !openBtn) return;

    function setOpen(isOpen) {
      sidebar.classList.toggle("is-open", isOpen);
      if (backdrop) backdrop.classList.toggle("is-open", isOpen);
      openBtn.setAttribute("aria-expanded", String(isOpen));
      if (isOpen) {
        const firstLink = sidebar.querySelector("a, button");
        if (firstLink) firstLink.focus();
      }
    }

    openBtn.addEventListener("click", () => setOpen(true));
    closeBtns.forEach((btn) => btn.addEventListener("click", () => setOpen(false)));
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && sidebar.classList.contains("is-open")) {
        setOpen(false);
        openBtn.focus();
      }
    });
  }

  /* ---------- Password Visibility Toggle ---------- */
  function initPasswordToggles() {
    document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetId = btn.getAttribute("data-toggle-password");
        const input = document.getElementById(targetId);
        if (!input) return;
        const willShow = input.type === "password";
        input.type = willShow ? "text" : "password";
        btn.setAttribute("aria-label", willShow ? "Hide password" : "Show password");

        const useEl = btn.querySelector("use");
        if (useEl) {
          const href = useEl.getAttribute("href") || "";
          const base = href.split("#")[0];
          useEl.setAttribute("href", `${base}#${willShow ? "icon-eye-off" : "icon-eye"}`);
        }
      });
    });
  }

  /* ---------- Password Strength Meter ---------- */
  function initPasswordStrength() {
    document.querySelectorAll("[data-password-strength]").forEach((input) => {
      const meterId = input.getAttribute("data-password-strength");
      const meter = document.getElementById(meterId);
      if (!meter) return;

      const bar = meter.querySelector("[data-strength-bar]");
      const label = meter.querySelector("[data-strength-label]");
      const rulesEls = {
        length: meter.querySelector('[data-rule="length"]'),
        upper: meter.querySelector('[data-rule="upper"]'),
        lower: meter.querySelector('[data-rule="lower"]'),
        number: meter.querySelector('[data-rule="number"]'),
        special: meter.querySelector('[data-rule="special"]'),
      };

      function update() {
        const pw = input.value;
        const results = evaluatePasswordRules(pw);
        let score = 0;
        Object.keys(results).forEach((key) => {
          if (results[key]) score += 1;
          if (rulesEls[key]) rulesEls[key].classList.toggle("met", results[key]);
        });

        const pct = pw.length === 0 ? 0 : Math.round((score / 5) * 100);
        if (bar) {
          bar.style.width = `${pct}%`;
          if (score <= 2) bar.style.backgroundColor = "#dc2626";
          else if (score <= 4) bar.style.backgroundColor = "#d97706";
          else bar.style.backgroundColor = "#059669";
        }
        if (label) {
          if (pw.length === 0) label.textContent = "Password strength: Not entered";
          else if (score <= 2) label.textContent = "Password strength: Weak";
          else if (score <= 4) label.textContent = "Password strength: Moderate";
          else label.textContent = "Password strength: Strong";
        }
      }

      input.addEventListener("input", update);
      update();
    });
  }

  /* ---------- Profile Tabs ---------- */
  function initTabs() {
    document.querySelectorAll("[data-tabs]").forEach((tabList) => {
      const buttons = Array.from(tabList.querySelectorAll("[data-tab-target]"));

      function activate(btn) {
        const targetId = btn.getAttribute("data-tab-target");
        buttons.forEach((b) => {
          const active = b === btn;
          b.classList.toggle("is-active", active);
          b.setAttribute("aria-selected", String(active));
          const panel = document.getElementById(b.getAttribute("data-tab-target"));
          if (panel) panel.classList.toggle("is-active", active);
        });
        const targetPanel = document.getElementById(targetId);
        if (targetPanel) targetPanel.classList.add("is-active");
      }

      buttons.forEach((btn, idx) => {
        btn.addEventListener("click", () => activate(btn));
        btn.addEventListener("keydown", (event) => {
          if (event.key === "ArrowRight") {
            event.preventDefault();
            const next = buttons[(idx + 1) % buttons.length];
            next.focus();
            activate(next);
          } else if (event.key === "ArrowLeft") {
            event.preventDefault();
            const prev = buttons[(idx - 1 + buttons.length) % buttons.length];
            prev.focus();
            activate(prev);
          }
        });
      });
    });
  }

  /* ---------- Client-Side Form Validation ---------- */
  function setFieldError(form, fieldName, message) {
    const input = form.querySelector(`[name="${fieldName}"]`);
    const errorEl = form.querySelector(`[data-error-for="${fieldName}"]`);
    if (errorEl) errorEl.textContent = message;
    if (input) {
      input.classList.toggle("is-invalid", Boolean(message));
      input.classList.toggle("is-valid", !message && input.value.trim().length > 0);
      if (message) input.setAttribute("aria-invalid", "true");
      else input.removeAttribute("aria-invalid");
    }
  }

  function validateField(form, fieldName) {
    const input = form.querySelector(`[name="${fieldName}"]`);
    if (!input) return "";
    const val = input.value;
    const trimmed = val.trim();
    const formType = form.getAttribute("data-validate");

    switch (fieldName) {
      case "full_name":
        if (trimmed.length < 2) return "Full name must be at least 2 characters long.";
        if (trimmed.length > 120) return "Full name must not exceed 120 characters.";
        return "";
      case "email":
        if (!trimmed) return "Email address is required.";
        if (trimmed.length > 254 || !EMAIL_RE.test(trimmed)) return "Please enter a valid email address.";
        return "";
      case "username":
        if (!trimmed) return "Username is required.";
        if (trimmed.length < 3 || trimmed.length > 40) return "Username must be between 3 and 40 characters.";
        if (!USERNAME_RE.test(trimmed)) {
          return "Username must start with a letter or number and use only letters, numbers, dots, underscores, or hyphens.";
        }
        return "";
      case "identifier":
        return trimmed ? "" : "Please enter your username or email address.";
      case "current_password":
        return val ? "" : "Please enter your current password.";
      case "password":
        if (formType === "login") return val ? "" : "Please enter your password.";
        return formatPasswordErrors(val);
      case "new_password": {
        const msg = formatPasswordErrors(val);
        if (msg) return msg;
        const currentInput = form.querySelector('[name="current_password"]');
        if (currentInput && currentInput.value && currentInput.value === val) {
          return "New password must be different from your current password.";
        }
        return "";
      }
      case "confirm_password": {
        const refId = input.getAttribute("data-match-password");
        const refInput = refId ? document.getElementById(refId) : null;
        if (!val) return "Please confirm your password.";
        if (refInput && val !== refInput.value) return "Password and confirm password do not match.";
        return "";
      }
      default:
        return "";
    }
  }

  function initFormValidation() {
    const formFields = {
      register: ["full_name", "email", "username", "password", "confirm_password"],
      login: ["identifier", "password"],
      forgot: ["email"],
      reset: ["password", "confirm_password"],
      profile: ["full_name", "username", "email"],
      "change-password": ["current_password", "new_password", "confirm_password"],
    };

    document.querySelectorAll("form[data-validate]").forEach((form) => {
      const type = form.getAttribute("data-validate");
      const fields = formFields[type] || [];

      fields.forEach((fieldName) => {
        const input = form.querySelector(`[name="${fieldName}"]`);
        if (!input) return;

        input.addEventListener("blur", () => {
          setFieldError(form, fieldName, validateField(form, fieldName));
        });

        input.addEventListener("input", () => {
          if (input.classList.contains("is-invalid")) {
            setFieldError(form, fieldName, validateField(form, fieldName));
          }
          // Re-check confirm password dynamically when primary password changes
          if (fieldName === "password" || fieldName === "new_password") {
            const confirmInput = form.querySelector('[name="confirm_password"]');
            if (confirmInput && confirmInput.value) {
              setFieldError(form, "confirm_password", validateField(form, "confirm_password"));
            }
          }
        });
      });

      form.addEventListener("submit", (event) => {
        let firstInvalid = null;
        fields.forEach((fieldName) => {
          const message = validateField(form, fieldName);
          setFieldError(form, fieldName, message);
          if (message && !firstInvalid) {
            firstInvalid = form.querySelector(`[name="${fieldName}"]`);
          }
        });

        if (firstInvalid) {
          event.preventDefault();
          firstInvalid.focus();
        }
      });
    });
  }

  function initConfirmForms() {
    document.querySelectorAll("form[data-confirm]").forEach((form) => {
      form.addEventListener("submit", (event) => {
        const message = form.getAttribute("data-confirm") || "Are you sure?";
        if (!window.confirm(message)) {
          event.preventDefault();
        }
      });
    });
  }

  function initPWA() {
    if ("serviceWorker" in navigator) {
      window.addEventListener("load", () => {
        navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});
      });
    }

    const installBtn = document.getElementById("install-app-btn");
    let deferredPrompt = null;

    window.addEventListener("beforeinstallprompt", (event) => {
      event.preventDefault();
      deferredPrompt = event;
      if (installBtn) installBtn.hidden = false;
    });

    if (installBtn) {
      installBtn.addEventListener("click", async () => {
        if (!deferredPrompt) return;
        deferredPrompt.prompt();
        try {
          await deferredPrompt.userChoice;
        } catch (_e) {}
        deferredPrompt = null;
        installBtn.hidden = true;
      });
    }

    window.addEventListener("appinstalled", () => {
      deferredPrompt = null;
      if (installBtn) installBtn.hidden = true;
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initAlerts();
    initSidebar();
    initPasswordToggles();
    initPasswordStrength();
    initTabs();
    initFormValidation();
    initConfirmForms();
    initPWA();
  });
})();
