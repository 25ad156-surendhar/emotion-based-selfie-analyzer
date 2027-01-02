/**
 * Emotion AI Assistant client script.
 *   - Renders emotion indicator pill with emoji for every assistant reply
 *   - Smooth scrolling & animated typing indicator while awaiting response
 *   - Full CSRF-protected fetch against /assistant/message
 *   - Empty-message validation & clear error bubbles
 */

(function () {
  "use strict";

  function localTimestamp() {
    const now = new Date();
    return now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
  }

  document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("assistant-form");
    const input = document.getElementById("assistant-input");
    const submitBtn = document.getElementById("assistant-submit-btn");
    const messages = document.getElementById("chat-messages");
    if (!form || !input || !messages) return;

    const csrfToken = form.querySelector('input[name="csrf_token"]')?.value || "";

    function scrollToBottom(smooth) {
      messages.scrollTo({
        top: messages.scrollHeight,
        behavior: smooth ? "smooth" : "auto",
      });
    }

    scrollToBottom(false);

    const userInitial = messages.getAttribute("data-user-initials") || "U";

    function appendEntry(role, text, timestamp, options) {
      const opts = options || {};
      const entry = document.createElement("div");
      entry.className = `chat-entry ${role}`;

      const row = document.createElement("div");
      row.className = `chat-row ${role}`;

      const avatar = document.createElement("span");
      avatar.className = `chat-msg-avatar ${role}`;
      avatar.setAttribute("aria-hidden", "true");
      avatar.textContent = role === "bot" ? "AI" : userInitial;

      const col = document.createElement("div");
      col.className = "chat-bubble-col";

      if (role === "bot" && (opts.emoji || opts.emotionLabel)) {
        const pill = document.createElement("span");
        const emoSlug = (opts.emotion || "general").replace(/[^a-z_]/gi, "");
        pill.className = `chat-emotion-pill emo-${emoSlug}`;

        const emojiSpan = document.createElement("span");
        emojiSpan.setAttribute("aria-hidden", "true");
        emojiSpan.textContent = opts.emoji || "💬";

        const labelSpan = document.createElement("span");
        labelSpan.textContent = opts.emotionLabel || "Emotion AI Assistant";

        pill.appendChild(emojiSpan);
        pill.appendChild(labelSpan);
        col.appendChild(pill);
      }

      const bubble = document.createElement("div");
      bubble.className = `chat-msg ${role}${opts.isError ? " is-error" : ""}`;
      bubble.textContent = text;

      const timeEl = document.createElement("span");
      timeEl.className = "chat-time tabular";
      timeEl.textContent = timestamp || localTimestamp();

      col.appendChild(bubble);
      col.appendChild(timeEl);
      row.appendChild(avatar);
      row.appendChild(col);
      entry.appendChild(row);
      messages.appendChild(entry);
      scrollToBottom(true);
      return entry;
    }

    function appendTypingIndicator() {
      const entry = document.createElement("div");
      entry.className = "chat-entry bot";
      entry.setAttribute("data-typing", "true");
      entry.setAttribute("aria-label", "Emotion AI Assistant is typing");

      const bubble = document.createElement("div");
      bubble.className = "chat-msg bot typing-bubble";
      bubble.innerHTML = "<span></span><span></span><span></span>";

      entry.appendChild(bubble);
      messages.appendChild(entry);
      scrollToBottom(true);
      return entry;
    }

    async function sendQuestion(rawQuestion) {
      const question = rawQuestion.trim();
      if (!question) {
        input.focus();
        return;
      }

      const userEntry = appendEntry("user", question, localTimestamp(), {});
      input.value = "";
      input.disabled = true;
      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.classList.add("is-loading");
      }

      const typingEl = appendTypingIndicator();
      const fd = new FormData();
      fd.append("csrf_token", csrfToken);
      fd.append("question", question);

      try {
        const resp = await fetch(form.action, {
          method: "POST",
          body: fd,
          headers: {
            "X-CSRF-Token": csrfToken,
            Accept: "application/json",
          },
          credentials: "same-origin",
        });
        const data = await resp.json().catch(() => null);
        typingEl.remove();

        if (!resp.ok || !data || !data.ok) {
          appendEntry(
            "bot",
            data?.error || "Unable to generate a response right now. Please try again.",
            data?.bot_message?.timestamp || localTimestamp(),
            { isError: true, emotion: "general", emoji: "⚠️", emotionLabel: "Error" }
          );
          return;
        }

        const uTime = userEntry.querySelector(".chat-time");
        if (uTime && data.user_message?.timestamp) {
          uTime.textContent = data.user_message.timestamp;
        }

        const meta = data.emotion_meta || {};
        appendEntry("bot", data.reply, data.bot_message?.timestamp || localTimestamp(), {
          emotion: meta.emotion || "general",
          emoji: meta.emoji || "💬",
          emotionLabel: meta.label || "Emotion AI Assistant",
        });
      } catch (_err) {
        typingEl.remove();
        appendEntry(
          "bot",
          "Network error while contacting Emotion AI Assistant. Please check your connection and try again.",
          localTimestamp(),
          { isError: true, emotion: "general", emoji: "⚠️", emotionLabel: "Connection Error" }
        );
      } finally {
        input.disabled = false;
        if (submitBtn) {
          submitBtn.disabled = false;
          submitBtn.classList.remove("is-loading");
        }
        input.focus();
      }
    }

    form.addEventListener("submit", (event) => {
      event.preventDefault();
      sendQuestion(input.value);
    });

    document.querySelectorAll("[data-prompt-chip]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (!input.disabled) {
          sendQuestion(btn.getAttribute("data-prompt-chip") || btn.textContent || "");
        }
      });
    });
  });
})();
