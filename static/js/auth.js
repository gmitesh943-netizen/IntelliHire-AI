/**
 * IntelliHire AI - Authentication UI helpers
 * Password visibility toggle and client-side form validation
 */
(function () {
    "use strict";

    const MIN_PASSWORD_LENGTH = 8;
    const EMAIL_REGEX = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/;

    /**
     * Toggle password field visibility
     */
    function initPasswordToggles() {
        document.querySelectorAll(".password-toggle").forEach((btn) => {
            btn.addEventListener("click", () => {
                const targetId = btn.getAttribute("data-target");
                const input = document.getElementById(targetId);
                if (!input) return;

                const isPassword = input.type === "password";
                input.type = isPassword ? "text" : "password";
                const icon = btn.querySelector("i");
                if (icon) {
                    icon.className = isPassword ? "fa-solid fa-eye-slash" : "fa-solid fa-eye";
                }
            });
        });
    }

    /**
     * Show inline validation message on a field
     */
    function setFieldError(input, message) {
        input.classList.add("is-invalid");
        let feedback = input.parentElement.querySelector(".client-invalid-feedback");
        if (!feedback && input.parentElement.classList.contains("input-group")) {
            feedback = input.parentElement.parentElement.querySelector(".client-invalid-feedback");
        }
        if (!feedback) {
            feedback = document.createElement("div");
            feedback.className = "invalid-feedback d-block client-invalid-feedback";
            const container = input.closest(".mb-3") || input.parentElement;
            container.appendChild(feedback);
        }
        feedback.textContent = message;
    }

    function clearFieldErrors(form) {
        form.querySelectorAll(".is-invalid").forEach((el) => el.classList.remove("is-invalid"));
        form.querySelectorAll(".client-invalid-feedback").forEach((el) => el.remove());
    }

    /**
     * Client-side validation before submit (enhances HTML5 validation)
     */
    function initAuthFormValidation() {
        document.querySelectorAll(".auth-form").forEach((form) => {
            form.addEventListener("submit", (e) => {
                clearFieldErrors(form);
                let valid = true;

                const email = form.querySelector('[name="email"]');
                if (email && email.value.trim()) {
                    if (!EMAIL_REGEX.test(email.value.trim())) {
                        setFieldError(email, "Please enter a valid email address.");
                        valid = false;
                    }
                }

                const password = form.querySelector('[name="password"]');
                if (password && password.hasAttribute("minlength")) {
                    if (password.value && password.value.length < MIN_PASSWORD_LENGTH) {
                        setFieldError(password, `Password must be at least ${MIN_PASSWORD_LENGTH} characters.`);
                        valid = false;
                    }
                }

                const confirm = form.querySelector('[name="confirm_password"]');
                if (confirm && password) {
                    if (confirm.value !== password.value) {
                        setFieldError(confirm, "Passwords do not match.");
                        valid = false;
                    }
                }

                if (!valid) {
                    e.preventDefault();
                }
            });
        });
    }

    document.addEventListener("DOMContentLoaded", () => {
        initPasswordToggles();
        initAuthFormValidation();
    });
})();
