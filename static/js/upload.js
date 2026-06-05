/**
 * IntelliHire AI - Resume upload UI
 * Drag-and-drop, client validation, XHR upload with real progress bar
 */
(function () {
    "use strict";

    const ALLOWED_EXT = ["pdf", "docx"];
    const MAX_BYTES_DEFAULT = 16 * 1024 * 1024;

    function getExtension(name) {
        const parts = name.split(".");
        return parts.length > 1 ? parts.pop().toLowerCase() : "";
    }

    function formatSize(bytes) {
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
        return (bytes / (1024 * 1024)).toFixed(1) + " MB";
    }

    function initUploadPage() {
        const form = document.getElementById("uploadForm");
        const dropzone = document.getElementById("dropzone");
        const fileInput = document.getElementById("resumeFile");
        const browseBtn = document.getElementById("browseBtn");
        const fileNameEl = document.getElementById("fileName");
        const progressWrap = document.getElementById("progressWrap");
        const progressBar = document.getElementById("progressBar");
        const progressPercent = document.getElementById("progressPercent");
        const progressLabel = document.getElementById("progressLabel");
        const submitBtn = document.getElementById("submitBtn");
        const csrfToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute("content") || "";

        if (!form || !fileInput) return;

        const maxBytes = parseInt(form.dataset.maxBytes, 10) || MAX_BYTES_DEFAULT;

        function updateFilePreview(file) {
            if (!file) {
                fileNameEl.textContent = "";
                const emptyIcon = document.createElement("i");
                emptyIcon.className = "fa-solid fa-file-lines me-1";
                fileNameEl.appendChild(emptyIcon);
                fileNameEl.appendChild(document.createTextNode("No file selected"));
                dropzone.classList.remove("has-file");
                return;
            }
            fileNameEl.textContent = "";
            const okIcon = document.createElement("i");
            okIcon.className = "fa-solid fa-file-circle-check text-accent me-1";
            fileNameEl.appendChild(okIcon);
            fileNameEl.appendChild(document.createTextNode(file.name + " "));
            const size = document.createElement("span");
            size.className = "text-muted";
            size.textContent = "(" + formatSize(file.size) + ")";
            fileNameEl.appendChild(size);
            dropzone.classList.add("has-file");
        }

        function validateClient(file) {
            if (!file) return "Please select a file.";
            const ext = getExtension(file.name);
            if (!ALLOWED_EXT.includes(ext)) {
                return "Only PDF and DOCX files are allowed.";
            }
            if (file.size > maxBytes) {
                return "File exceeds maximum size of " + formatSize(maxBytes) + ".";
            }
            if (file.size === 0) return "The file is empty.";
            return null;
        }

        browseBtn?.addEventListener("click", (e) => {
            e.stopPropagation();
            fileInput.click();
        });

        dropzone?.addEventListener("click", () => fileInput.click());

        fileInput.addEventListener("change", () => {
            updateFilePreview(fileInput.files[0]);
        });

        ["dragenter", "dragover"].forEach((ev) => {
            dropzone?.addEventListener(ev, (e) => {
                e.preventDefault();
                dropzone.classList.add("dragover");
            });
        });

        ["dragleave", "drop"].forEach((ev) => {
            dropzone?.addEventListener(ev, (e) => {
                e.preventDefault();
                dropzone.classList.remove("dragover");
            });
        });

        dropzone?.addEventListener("drop", (e) => {
            const files = e.dataTransfer?.files;
            if (files?.length) {
                fileInput.files = files;
                updateFilePreview(files[0]);
            }
        });

        function setProgress(percent) {
            progressWrap?.classList.remove("d-none");
            const p = Math.min(100, Math.round(percent));
            progressBar.style.width = p + "%";
            progressBar.setAttribute("aria-valuenow", p);
            progressPercent.textContent = p + "%";
        }

        function setUploading(active) {
            submitBtn.disabled = active;
            submitBtn.classList.toggle("uploading", active);
            if (active) {
                progressLabel.textContent = "Uploading…";
            }
        }

        form.addEventListener("submit", (e) => {
            e.preventDefault();
            const file = fileInput.files[0];
            const err = validateClient(file);
            if (err) {
                alert(err);
                return;
            }

            const formData = new FormData(form);
            const xhr = new XMLHttpRequest();

            setUploading(true);
            setProgress(0);

            xhr.upload.addEventListener("progress", (ev) => {
                if (ev.lengthComputable) {
                    setProgress((ev.loaded / ev.total) * 100);
                }
            });

            xhr.addEventListener("load", () => {
                setUploading(false);
                let data;
                try {
                    data = JSON.parse(xhr.responseText);
                } catch {
                    // Non-JSON — reload to show flash messages
                    window.location.reload();
                    return;
                }

                if (xhr.status >= 200 && xhr.status < 300 && data.success) {
                    setProgress(100);
                    progressLabel.textContent = "Complete!";
                    progressBar.classList.remove("progress-bar-animated");
                    progressBar.classList.add("bg-success");
                    setTimeout(() => {
                        window.location.href = data.redirect || "/my-resumes";
                    }, 400);
                } else {
                    progressBar.classList.add("bg-danger");
                    progressLabel.textContent = data.message || "Upload failed";
                    alert(data.message || "Upload failed. Please try again.");
                }
            });

            xhr.addEventListener("error", () => {
                setUploading(false);
                alert("Network error. Please check your connection and try again.");
            });

            xhr.open("POST", form.action);
            xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");
            xhr.setRequestHeader("Accept", "application/json");
            if (csrfToken) {
                xhr.setRequestHeader("X-CSRFToken", csrfToken);
            }
            xhr.send(formData);
        });
    }

    document.addEventListener("DOMContentLoaded", initUploadPage);
})();
