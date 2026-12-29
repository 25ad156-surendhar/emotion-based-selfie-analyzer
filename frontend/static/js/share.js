/**
 * Native Share App & Share Result Card dialogs (zero external libraries).
 *
 * Privacy-safe:
 *   - Share App shares the detected Wi-Fi/LAN URL or active origin.
 *   - Share Result generates a client-side Canvas PNG card and plain-text
 *     summary without exposing private `/uploads/` or auth-protected URLs.
 */

(function () {
  "use strict";

  async function copyText(text, btn) {
    let copied = false;
    if (navigator.clipboard && window.isSecureContext) {
      try {
        await navigator.clipboard.writeText(text);
        copied = true;
      } catch (_e) {
        copied = false;
      }
    }
    if (!copied) {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try {
        copied = document.execCommand("copy");
      } catch (_e) {
        copied = false;
      }
      ta.remove();
    }
    if (btn && copied) {
      const span = btn.querySelector("span");
      const orig = span ? span.textContent : btn.textContent;
      if (span) span.textContent = "Copied!";
      else btn.textContent = "Copied!";
      btn.classList.add("is-copied");
      setTimeout(() => {
        if (span) span.textContent = orig;
        else btn.textContent = orig;
        btn.classList.remove("is-copied");
      }, 1800);
    }
  }

  function wireDialogTriggers() {
    document.querySelectorAll("[data-open-dialog]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-open-dialog");
        const dlg = id ? document.getElementById(id) : null;
        if (dlg && typeof dlg.showModal === "function") {
          dlg.showModal();
        }
      });
    });

    document.querySelectorAll("[data-close-dialog]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-close-dialog");
        const dlg = id ? document.getElementById(id) : null;
        if (dlg && dlg.open) dlg.close();
      });
    });

    document.querySelectorAll("dialog.share-dialog").forEach((dlg) => {
      dlg.addEventListener("click", (e) => {
        if (e.target === dlg) dlg.close();
      });
    });
  }

  function setupShareApp() {
    const input = document.getElementById("share-app-url");
    const copyBtn = document.getElementById("copy-app-url-btn");
    const nativeBtn = document.getElementById("native-share-app-btn");
    const waBtn = document.getElementById("whatsapp-share-app-btn");
    if (!input) return;

    const origin = window.location.origin;
    const isLocal = /^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/i.test(origin);
    const lanUrl = (input.value || "").trim();
    const shareUrl = !isLocal ? origin : (lanUrl || origin);
    input.value = shareUrl;

    const shareMessage =
      `Try EmotionAI — Emotion-Based Selfie Analyzer!\n${shareUrl}`;

    if (waBtn) {
      waBtn.href = `https://wa.me/?text=${encodeURIComponent(shareMessage)}`;
    }
    if (copyBtn) {
      copyBtn.addEventListener("click", () => copyText(shareUrl, copyBtn));
    }
    if (nativeBtn) {
      nativeBtn.addEventListener("click", async () => {
        if (navigator.share) {
          try {
            await navigator.share({
              title: "EmotionAI — Selfie Analyzer",
              text: "Try EmotionAI — Emotion-Based Selfie Analyzer!",
              url: shareUrl,
            });
            return;
          } catch (_err) {
            // User cancelled or browser rejected share sheet; fall back to copy
          }
        }
        copyText(shareUrl, nativeBtn);
      });
    }
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function drawShareCard(canvas, data) {
    const ctx = canvas.getContext("2d");
    const W = canvas.width;
    const H = canvas.height;

    const bg = ctx.createLinearGradient(0, 0, W, H);
    bg.addColorStop(0, "#0f172a");
    bg.addColorStop(1, "#312e81");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    // Inner card
    roundRect(ctx, 40, 40, W - 80, H - 80, 24);
    ctx.fillStyle = "rgba(255, 255, 255, 0.96)";
    ctx.fill();

    // Brand header
    ctx.fillStyle = "#4f46e5";
    ctx.font = "700 20px system-ui, -apple-system, Segoe UI, sans-serif";
    ctx.fillText("EMOTIONAI  •  SELFIE EXPRESSION SUMMARY", 80, 96);

    // Main emotion & confidence
    ctx.fillStyle = "#0f172a";
    ctx.font = "800 54px system-ui, -apple-system, Segoe UI, sans-serif";
    ctx.fillText(String(data.emotion || "Unknown"), 80, 166);

    ctx.fillStyle = "#4f46e5";
    ctx.font = "800 40px system-ui, -apple-system, Segoe UI, sans-serif";
    ctx.textAlign = "right";
    ctx.fillText(String(data.confidence || "N/A"), W - 80, 162);
    ctx.textAlign = "left";

    // Meta row
    const metaParts = [`${data.date} ${data.time}`];
    if (data.face_count > 1) metaParts.push(`${data.face_count} Faces Detected`);
    if (data.context_tag) metaParts.push(`Tag: ${data.context_tag}`);
    ctx.fillStyle = "#475569";
    ctx.font = "500 18px system-ui, -apple-system, Segoe UI, sans-serif";
    ctx.fillText(metaParts.join("  •  "), 80, 204);

    // Divider
    ctx.strokeStyle = "#e2e8f0";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(80, 228);
    ctx.lineTo(W - 80, 228);
    ctx.stroke();

    // Top probability bars
    ctx.fillStyle = "#334155";
    ctx.font = "700 16px system-ui, -apple-system, Segoe UI, sans-serif";
    ctx.fillText("TOP EXPRESSION SCORES", 80, 266);

    const scores = Array.isArray(data.top_scores) ? data.top_scores.slice(0, 5) : [];
    const barX = 240;
    const barW = W - 80 - 110 - barX;
    scores.forEach((item, i) => {
      const y = 304 + i * 48;
      const pct = Math.max(0, Math.min(100, Number(item.confidence_percent) || 0));

      ctx.fillStyle = "#0f172a";
      ctx.font = i === 0 ? "700 19px system-ui, sans-serif" : "500 18px system-ui, sans-serif";
      ctx.fillText(String(item.display_label || item.name || ""), 80, y + 6);

      roundRect(ctx, barX, y - 10, barW, 20, 10);
      ctx.fillStyle = "#e2e8f0";
      ctx.fill();

      const fillW = Math.max(6, (pct / 100) * barW);
      roundRect(ctx, barX, y - 10, fillW, 20, 10);
      ctx.fillStyle = i === 0 ? "#4f46e5" : "#64748b";
      ctx.fill();

      ctx.fillStyle = "#0f172a";
      ctx.font = "700 18px system-ui, sans-serif";
      ctx.textAlign = "right";
      ctx.fillText(`${pct.toFixed(1)}%`, W - 80, y + 6);
      ctx.textAlign = "left";
    });

    // Footer disclaimer
    ctx.fillStyle = "#64748b";
    ctx.font = "400 14px system-ui, -apple-system, Segoe UI, sans-serif";
    ctx.fillText(
      "Estimated facial expression learned from FER-2013 — not a guaranteed description of actual feelings.",
      80,
      H - 72
    );
  }

  function setupShareResult() {
    const dlg = document.getElementById("share-result-dialog");
    if (!dlg) return;
    let data = null;
    try {
      data = JSON.parse(dlg.getAttribute("data-share-result") || "null");
    } catch (_e) {
      return;
    }
    if (!data) return;

    const canvas = document.getElementById("share-card-canvas");
    if (canvas) drawShareCard(canvas, data);

    const lines = [
      `EmotionAI Analysis Summary`,
      `Predicted Expression: ${data.emotion} (${data.confidence})`,
      `Date: ${data.date} ${data.time}`,
    ];
    if (data.context_tag) lines.push(`Context Tag: ${data.context_tag}`);
    if (data.face_count > 1 && Array.isArray(data.faces) && data.faces.length) {
      const faceList = data.faces.map((emo, i) => `Face ${i + 1}: ${emo || "Unknown"}`).join(", ");
      lines.push(`Group Photo (${data.face_count} faces): ${faceList}`);
    }
    lines.push("Note: Estimated facial expression, not a guaranteed description of actual feelings.");
    const summaryText = lines.join("\n");

    const textArea = document.getElementById("share-result-text");
    if (textArea) textArea.value = summaryText;

    const waBtn = document.getElementById("whatsapp-share-result-btn");
    if (waBtn) waBtn.href = `https://wa.me/?text=${encodeURIComponent(summaryText)}`;

    const copyBtn = document.getElementById("copy-result-text-btn");
    if (copyBtn) copyBtn.addEventListener("click", () => copyText(summaryText, copyBtn));

    const downloadBtn = document.getElementById("download-share-card-btn");
    if (downloadBtn && canvas) {
      downloadBtn.addEventListener("click", () => {
        const a = document.createElement("a");
        a.href = canvas.toDataURL("image/png");
        a.download = `emotionai-result-${data.id}.png`;
        a.click();
      });
    }

    const nativeBtn = document.getElementById("native-share-result-btn");
    if (nativeBtn) {
      nativeBtn.addEventListener("click", async () => {
        if (navigator.share) {
          try {
            if (canvas && navigator.canShare) {
              const blob = await new Promise((res) => canvas.toBlob(res, "image/png"));
              if (blob) {
                const file = new File([blob], `emotionai-result-${data.id}.png`, { type: "image/png" });
                if (navigator.canShare({ files: [file] })) {
                  await navigator.share({ title: "EmotionAI Analysis Summary", text: summaryText, files: [file] });
                  return;
                }
              }
            }
            await navigator.share({ title: "EmotionAI Analysis Summary", text: summaryText });
            return;
          } catch (_err) {
            // Cancelled or unsupported; fall back to copying summary
          }
        }
        copyText(summaryText, nativeBtn);
      });
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    wireDialogTriggers();
    setupShareApp();
    setupShareResult();
  });
})();
