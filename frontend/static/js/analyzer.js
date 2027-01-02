/**
 * Selfie Analyzer client logic:
 *   - Upload Selfie (JPG, JPEG, PNG validation, drag-and-drop, preview)
 *   - Live Camera (getUserMedia permission, mirrored preview, Capture Selfie)
 *   - Progressive fetch submission to Flask POST /analyze (with CSRF header)
 */

(function () {
  "use strict";

  const ALLOWED_TYPES = new Set(["image/jpeg", "image/png"]);
  const ALLOWED_EXTS = new Set(["jpg", "jpeg", "png"]);

  function formatBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("analyze-form");
    if (!form) return;

    const maxBytes = (parseFloat(form.getAttribute("data-max-mb")) || 10) * 1024 * 1024;
    const csrfToken = form.querySelector('input[name="csrf_token"]')?.value || "";

    const errorBox = document.getElementById("analyzer-error");
    const errorText = document.getElementById("analyzer-error-text");
    const errorClose = document.getElementById("analyzer-error-close");

    const submitBtn = document.getElementById("analyze-submit-btn");
    const submitLabel = document.getElementById("analyze-submit-label");
    const readyHint = document.getElementById("analyze-ready-hint");
    const contextTagSelect = document.getElementById("context-tag-select");

    // Upload controls
    const dropzone = document.getElementById("upload-dropzone");
    const fileInput = document.getElementById("selfie-file-input");
    const previewCard = document.getElementById("upload-preview-card");
    const previewImg = document.getElementById("upload-preview-img");
    const fileNameEl = document.getElementById("upload-file-name");
    const fileSizeEl = document.getElementById("upload-file-size");
    const removeBtn = document.getElementById("upload-remove-btn");

    // Camera controls
    const placeholder = document.getElementById("camera-placeholder");
    const video = document.getElementById("camera-video");
    const snapshot = document.getElementById("camera-snapshot");
    const canvas = document.getElementById("camera-canvas");
    const startBtn = document.getElementById("camera-start-btn");
    const captureBtn = document.getElementById("camera-capture-btn");
    const stopBtn = document.getElementById("camera-stop-btn");
    const retakeBtn = document.getElementById("camera-retake-btn");
    const discardBtn = document.getElementById("camera-discard-btn");
    const controlsLive = document.getElementById("camera-controls-live");
    const controlsCaptured = document.getElementById("camera-controls-captured");

    // Cinematic face-scanning overlays
    const uploadScanOverlay = document.getElementById("upload-scan-overlay");
    const uploadScanTitle = document.getElementById("upload-scan-title");
    const uploadScanSub = document.getElementById("upload-scan-sub");
    const cameraScanOverlay = document.getElementById("camera-scan-overlay");
    const cameraScanTitle = document.getElementById("camera-scan-title");
    const cameraScanSub = document.getElementById("camera-scan-sub");

    function setScanOverlay(active, titleText, subText) {
      const overlay = activeMode === "camera" ? cameraScanOverlay : uploadScanOverlay;
      const titleEl = activeMode === "camera" ? cameraScanTitle : uploadScanTitle;
      const subEl = activeMode === "camera" ? cameraScanSub : uploadScanSub;
      if (uploadScanOverlay) uploadScanOverlay.hidden = true;
      if (cameraScanOverlay) cameraScanOverlay.hidden = true;
      if (active && overlay) {
        if (titleEl && titleText) titleEl.textContent = titleText;
        if (subEl && subText) subEl.textContent = subText;
        overlay.hidden = false;
      }
    }

    let activeMode = form.getAttribute("data-initial-mode") === "camera" ? "camera" : "upload";
    let selectedFile = null;
    let capturedBlob = null;
    let mediaStream = null;
    let previewObjectUrl = null;
    let snapshotObjectUrl = null;

    function showError(message) {
      if (errorText) errorText.textContent = message;
      if (errorBox) errorBox.hidden = false;
    }

    function clearError() {
      if (errorBox) errorBox.hidden = true;
      if (errorText) errorText.textContent = "";
    }

    function syncSubmitState() {
      const ready = (activeMode === "upload" && selectedFile !== null) ||
                    (activeMode === "camera" && capturedBlob !== null);
      submitBtn.disabled = !ready;
      if (readyHint) {
        readyHint.textContent = ready
          ? "Ready! Click Analyze Emotion to detect the face and classify expression."
          : "Select or capture a clear front-facing selfie to enable analysis.";
      }
    }

    if (errorClose) errorClose.addEventListener("click", clearError);

    /* ---------- Mode Switching ---------- */
    document.querySelectorAll("#analyzer-tabs [data-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeMode = btn.getAttribute("data-mode") || "upload";
        clearError();
        if (activeMode === "upload") stopCameraStream();
        syncSubmitState();
      });
    });

    /* ---------- Upload Selfie Validation & Preview ---------- */
    function clearUploadSelection() {
      selectedFile = null;
      if (fileInput) fileInput.value = "";
      if (previewObjectUrl) {
        URL.revokeObjectURL(previewObjectUrl);
        previewObjectUrl = null;
      }
      if (previewImg) previewImg.removeAttribute("src");
      if (previewCard) previewCard.hidden = true;
      if (dropzone) dropzone.hidden = false;
      syncSubmitState();
    }

    function handleChosenFile(file) {
      clearError();
      if (!file) return;

      const ext = (file.name.split(".").pop() || "").toLowerCase();
      if (!ALLOWED_EXTS.has(ext) || (file.type && !ALLOWED_TYPES.has(file.type))) {
        clearUploadSelection();
        showError("Unsupported file format. Please select a JPG, JPEG, or PNG image.");
        return;
      }

      if (file.size === 0) {
        clearUploadSelection();
        showError("The selected file is empty. Please choose a valid image.");
        return;
      }

      if (file.size > maxBytes) {
        clearUploadSelection();
        showError(`Image exceeds the maximum allowed size of ${Math.round(maxBytes / (1024 * 1024))} MB.`);
        return;
      }

      selectedFile = file;
      if (previewObjectUrl) URL.revokeObjectURL(previewObjectUrl);
      previewObjectUrl = URL.createObjectURL(file);
      previewImg.src = previewObjectUrl;
      fileNameEl.textContent = file.name;
      fileSizeEl.textContent = formatBytes(file.size);
      dropzone.hidden = true;
      previewCard.hidden = false;
      syncSubmitState();
    }

    if (dropzone && fileInput) {
      dropzone.addEventListener("click", (e) => {
        if (e.target !== fileInput) fileInput.click();
      });

      dropzone.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          fileInput.click();
        }
      });

      ["dragenter", "dragover"].forEach((ev) => {
        dropzone.addEventListener(ev, (e) => {
          e.preventDefault();
          dropzone.classList.add("is-dragover");
        });
      });

      ["dragleave", "drop"].forEach((ev) => {
        dropzone.addEventListener(ev, (e) => {
          e.preventDefault();
          dropzone.classList.remove("is-dragover");
        });
      });

      dropzone.addEventListener("drop", (e) => {
        const files = e.dataTransfer?.files;
        if (files && files.length > 0) {
          handleChosenFile(files[0]);
        }
      });

      fileInput.addEventListener("change", () => {
        if (fileInput.files && fileInput.files.length > 0) {
          handleChosenFile(fileInput.files[0]);
        }
      });
    }

    if (removeBtn) removeBtn.addEventListener("click", clearUploadSelection);

    /* ---------- Live Camera Capture ---------- */
    function stopCameraStream() {
      if (mediaStream) {
        mediaStream.getTracks().forEach((track) => track.stop());
        mediaStream = null;
      }
      if (video) {
        video.srcObject = null;
        video.hidden = true;
      }
      if (controlsLive) controlsLive.hidden = true;
    }

    function resetCameraUI() {
      stopCameraStream();
      capturedBlob = null;
      if (snapshotObjectUrl) {
        URL.revokeObjectURL(snapshotObjectUrl);
        snapshotObjectUrl = null;
      }
      if (snapshot) {
        snapshot.removeAttribute("src");
        snapshot.hidden = true;
      }
      if (controlsCaptured) controlsCaptured.hidden = true;
      if (placeholder) placeholder.hidden = false;
      syncSubmitState();
    }

    async function startCamera() {
      clearError();
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        showError(
          "Your browser does not support webcam capture here. " +
          "Use HTTPS or localhost in a modern browser, or upload a selfie instead."
        );
        return;
      }

      try {
        mediaStream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } },
          audio: false,
        });
      } catch (err) {
        if (err && err.name === "NotAllowedError") {
          showError("Camera permission was denied. Please allow webcam access in your browser settings and try again.");
        } else if (err && err.name === "NotFoundError") {
          showError("No webcam was detected on this device. Please use the Upload Selfie tab instead.");
        } else {
          showError("Could not start the webcam. Please close other camera apps or upload a selfie instead.");
        }
        return;
      }

      video.srcObject = mediaStream;
      placeholder.hidden = true;
      snapshot.hidden = true;
      controlsCaptured.hidden = true;
      video.hidden = false;
      controlsLive.hidden = false;
      capturedBlob = null;
      syncSubmitState();
    }

    /* ---------- Fast Mobile Image Compression ---------- */
    function compressImageForUpload(fileOrBlob, maxSide, quality) {
      return new Promise((resolve) => {
        if (!fileOrBlob || (fileOrBlob.size <= 220 * 1024 && fileOrBlob.type === "image/jpeg")) {
          resolve({ blob: fileOrBlob, name: fileOrBlob.name || "selfie.jpg" });
          return;
        }
        const img = new Image();
        const url = URL.createObjectURL(fileOrBlob);
        img.onload = () => {
          URL.revokeObjectURL(url);
          const origW = img.naturalWidth || img.width;
          const origH = img.naturalHeight || img.height;
          if (!origW || !origH) {
            resolve({ blob: fileOrBlob, name: fileOrBlob.name || "selfie.jpg" });
            return;
          }
          const scale = Math.min(1, maxSide / Math.max(origW, origH));
          const targetW = Math.max(48, Math.round(origW * scale));
          const targetH = Math.max(48, Math.round(origH * scale));
          const off = document.createElement("canvas");
          off.width = targetW;
          off.height = targetH;
          const octx = off.getContext("2d");
          if (!octx) {
            resolve({ blob: fileOrBlob, name: fileOrBlob.name || "selfie.jpg" });
            return;
          }
          octx.drawImage(img, 0, 0, targetW, targetH);
          off.toBlob(
            (outBlob) => {
              if (!outBlob || (outBlob.size >= fileOrBlob.size && scale === 1)) {
                resolve({ blob: fileOrBlob, name: fileOrBlob.name || "selfie.jpg" });
                return;
              }
              const baseName = (fileOrBlob.name || "selfie").replace(/\.[^.]+$/, "");
              resolve({ blob: outBlob, name: `${baseName}.jpg` });
            },
            "image/jpeg",
            quality
          );
        };
        img.onerror = () => {
          URL.revokeObjectURL(url);
          resolve({ blob: fileOrBlob, name: fileOrBlob.name || "selfie.jpg" });
        };
        img.src = url;
      });
    }

    function captureSelfie() {
      if (!video || !mediaStream || !video.videoWidth) {
        showError("Camera preview is not ready yet. Please wait a moment and try again.");
        return;
      }
      clearError();

      const rawW = video.videoWidth;
      const rawH = video.videoHeight;
      const camScale = Math.min(1, 720 / Math.max(rawW, rawH));
      const w = Math.max(48, Math.round(rawW * camScale));
      const h = Math.max(48, Math.round(rawH * camScale));
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext("2d");
      // Mirror horizontally to match preview orientation naturally
      ctx.save();
      ctx.translate(w, 0);
      ctx.scale(-1, 1);
      ctx.drawImage(video, 0, 0, w, h);
      ctx.restore();

      canvas.toBlob(
        (blob) => {
          if (!blob) {
            showError("Failed to capture image from webcam. Please try again.");
            return;
          }
          capturedBlob = blob;
          if (snapshotObjectUrl) URL.revokeObjectURL(snapshotObjectUrl);
          snapshotObjectUrl = URL.createObjectURL(blob);
          snapshot.src = snapshotObjectUrl;
          stopCameraStream();
          snapshot.hidden = false;
          controlsCaptured.hidden = false;
          syncSubmitState();
        },
        "image/jpeg",
        0.86
      );
    }

    if (startBtn) startBtn.addEventListener("click", startCamera);
    if (captureBtn) captureBtn.addEventListener("click", captureSelfie);
    if (stopBtn) stopBtn.addEventListener("click", resetCameraUI);
    if (discardBtn) discardBtn.addEventListener("click", resetCameraUI);
    if (retakeBtn) retakeBtn.addEventListener("click", startCamera);

    window.addEventListener("beforeunload", stopCameraStream);

    /* ---------- Form Submission (Progressive Fetch) ---------- */
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      clearError();

      const formData = new FormData();
      formData.append("csrf_token", csrfToken);
      if (contextTagSelect && contextTagSelect.value) {
        formData.append("context_tag", contextTagSelect.value);
      }

      if (activeMode === "upload") {
        if (!selectedFile) {
          showError("Please select a JPG, JPEG, or PNG selfie before analyzing.");
          return;
        }
      } else {
        if (!capturedBlob) {
          showError("Please capture a selfie from your webcam before analyzing.");
          return;
        }
      }

      submitBtn.disabled = true;
      submitBtn.classList.add("is-loading");
      const startedAt = performance.now();
      const stages = [
        "Optimizing image for fast upload...",
        "Detecting face with OpenCV...",
        "Aligning 48×48 grayscale crop...",
        "Classifying 7 facial expressions...",
        "Saving analysis to database...",
      ];
      submitLabel.textContent = "Optimizing... 0.0s";
      setScanOverlay(true, stages[0], "Elapsed: 0.0s");
      if (readyHint) {
        readyHint.textContent = "Compressing photo for fast mobile upload...";
      }

      // Shrink large 4-10 MB phone photos down to ~90 KB JPEG (same face accuracy, ~50x faster upload!)
      if (activeMode === "upload") {
        const optimized = await compressImageForUpload(selectedFile, 960, 0.85);
        formData.append("selfie", optimized.blob, optimized.name);
      } else {
        formData.append("selfie", capturedBlob, "webcam_selfie.jpg");
      }

      submitLabel.textContent = "Analyzing... 0.0s";
      setScanOverlay(true, stages[1], "Elapsed: 0.0s");
      if (readyHint) {
        readyHint.textContent = "Detecting faces and classifying expression...";
      }
      const timerId = window.setInterval(() => {
        const elapsed = (performance.now() - startedAt) / 1000;
        const stageIdx = Math.min(stages.length - 1, Math.floor(elapsed / 0.9));
        submitLabel.textContent = `Analyzing... ${elapsed.toFixed(1)}s`;
        setScanOverlay(true, stages[stageIdx], `Elapsed: ${elapsed.toFixed(1)}s`);
      }, 180);

      const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
      const timeoutId = controller ? window.setTimeout(() => controller.abort(), 110000) : null;

      try {
        let resp = null;
        try {
          resp = await fetch(form.action, {
            method: "POST",
            body: formData,
            headers: {
              "X-Requested-With": "fetch",
              "X-CSRF-Token": csrfToken,
              Accept: "application/json",
            },
            credentials: "same-origin",
            signal: controller ? controller.signal : undefined,
          });
        } catch (firstErr) {
          // One automatic retry on transient connection drop during a cloud restart
          if (firstErr && firstErr.name === "AbortError") throw firstErr;
          setScanOverlay(true, "Reconnecting to server...", "Retrying once automatically...");
          await new Promise((r) => window.setTimeout(r, 1500));
          resp = await fetch(form.action, {
            method: "POST",
            body: formData,
            headers: {
              "X-Requested-With": "fetch",
              "X-CSRF-Token": csrfToken,
              Accept: "application/json",
            },
            credentials: "same-origin",
            signal: controller ? controller.signal : undefined,
          });
        }

        const payload = await resp.json().catch(() => null);
        if (!resp.ok || !payload || !payload.ok) {
          const msg = payload?.error || "Analysis failed. Please check the image and try again.";
          showError(msg);
          return;
        }

        if (payload.timings && typeof payload.timings.total_ms === "number") {
          const sec = (payload.timings.total_ms / 1000).toFixed(2);
          submitLabel.textContent = `Done in ${sec}s!`;
          setScanOverlay(true, "Analysis complete!", `Opening result (${sec}s)...`);
          if (readyHint) {
            readyHint.textContent =
              `Total ${sec}s (detect ${payload.timings.detect_ms}ms, ` +
              `predict ${payload.timings.predict_ms}ms, save ${payload.timings.db_ms}ms). Opening result...`;
          }
        }

        stopCameraStream();
        window.location.href = payload.redirect_url;
      } catch (err) {
        if (err && err.name === "AbortError") {
          showError(
            "Analysis timed out because the cloud server took too long to respond " +
            "(it may be warming up TensorFlow or restarting). Please click Analyze Emotion again."
          );
        } else {
          showError("Network error while communicating with the Flask backend. Please try again.");
        }
      } finally {
        window.clearInterval(timerId);
        if (timeoutId) window.clearTimeout(timeoutId);
        setScanOverlay(false);
        submitBtn.classList.remove("is-loading");
        submitLabel.textContent = "Analyze Emotion";
        syncSubmitState();
      }
    });

    syncSubmitState();
  });
})();
