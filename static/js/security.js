/**
 * IntelliHire AI - Security helpers
 * CSRF token propagation for forms and same-origin fetch requests.
 */
(function () {
    "use strict";

    function getCsrfToken() {
        const meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.getAttribute("content") || "" : "";
    }

    function isUnsafeMethod(method) {
        return ["POST", "PUT", "PATCH", "DELETE"].includes((method || "GET").toUpperCase());
    }

    function sameOrigin(url) {
        try {
            return new URL(url, window.location.href).origin === window.location.origin;
        } catch {
            return false;
        }
    }

    function addCsrfToForms() {
        const token = getCsrfToken();
        if (!token) return;

        document.querySelectorAll("form").forEach((form) => {
            const method = (form.getAttribute("method") || "GET").toUpperCase();
            if (!isUnsafeMethod(method)) return;
            if (form.querySelector('input[name="csrf_token"]')) return;

            const input = document.createElement("input");
            input.type = "hidden";
            input.name = "csrf_token";
            input.value = token;
            form.prepend(input);
        });
    }

    function patchFetch() {
        if (!window.fetch || window.__intellihireFetchPatched) return;

        const originalFetch = window.fetch.bind(window);
        window.fetch = function (input, init = {}) {
            const request = typeof input === "string" ? { url: input } : { url: input.url, method: input.method };
            const method = (init.method || request.method || "GET").toUpperCase();
            const url = request.url || input;
            const headers = new Headers(init.headers || (input && input.headers) || {});
            const token = getCsrfToken();

            if (isUnsafeMethod(method) && token && sameOrigin(url)) {
                headers.set("X-CSRFToken", token);
            }

            return originalFetch(input, { ...init, headers });
        };
        window.__intellihireFetchPatched = true;
    }

    document.addEventListener("DOMContentLoaded", () => {
        addCsrfToForms();
        patchFetch();
    });
})();
