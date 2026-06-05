/**
 * IntelliHire AI - Main JavaScript
 * Navbar scroll effects, scroll animations, stats counter, upload dropzone
 */

(function () {
    "use strict";

    /**
     * Navbar: add shadow/background on scroll
     */
    function initNavbarScroll() {
        const navbar = document.getElementById("mainNavbar");
        if (!navbar) return;

        const onScroll = () => {
            if (window.scrollY > 20) {
                navbar.classList.add("scrolled");
            } else {
                navbar.classList.remove("scrolled");
            }
        };

        window.addEventListener("scroll", onScroll, { passive: true });
        onScroll();
    }

    /**
     * Intersection Observer: reveal elements on scroll
     */
    function initScrollAnimations() {
        const elements = document.querySelectorAll(".animate-on-scroll");
        if (!elements.length) return;

        const observer = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        entry.target.classList.add("visible");
                        observer.unobserve(entry.target);
                    }
                });
            },
            { threshold: 0.15, rootMargin: "0px 0px -40px 0px" }
        );

        elements.forEach((el) => observer.observe(el));
    }

    /**
     * Animate statistic numbers when stats section is visible
     */
    function initStatsCounter() {
        const statNumbers = document.querySelectorAll(".stat-number[data-target]");
        if (!statNumbers.length) return;

        const animateValue = (el, target, duration = 2000) => {
            const start = 0;
            const startTime = performance.now();

            const step = (currentTime) => {
                const elapsed = currentTime - startTime;
                const progress = Math.min(elapsed / duration, 1);
                const eased = 1 - Math.pow(1 - progress, 3);
                const current = Math.floor(start + (target - start) * eased);
                el.textContent = current.toLocaleString();

                if (progress < 1) {
                    requestAnimationFrame(step);
                } else {
                    el.textContent = target.toLocaleString();
                }
            };

            requestAnimationFrame(step);
        };

        const observer = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        const el = entry.target;
                        const target = parseInt(el.getAttribute("data-target"), 10);
                        animateValue(el, target);
                        observer.unobserve(el);
                    }
                });
            },
            { threshold: 0.5 }
        );

        statNumbers.forEach((el) => observer.observe(el));
    }

    /**
     * Auto-dismiss flash alerts after 5 seconds
     */
    function initFlashDismiss() {
        document.querySelectorAll(".flash-container .alert").forEach((alert) => {
            setTimeout(() => {
                const closeBtn = alert.querySelector(".btn-close");
                closeBtn?.click();
            }, 5000);
        });
    }

    /**
     * Smooth scroll for in-page anchor links
     */
    function initSmoothAnchors() {
        document.querySelectorAll('a[href^="#"]').forEach((anchor) => {
            anchor.addEventListener("click", function (e) {
                const id = this.getAttribute("href");
                if (id === "#") return;
                const target = document.querySelector(id);
                if (target) {
                    e.preventDefault();
                    target.scrollIntoView({ behavior: "smooth", block: "start" });
                }
            });
        });
    }

    // Initialize on DOM ready
    document.addEventListener("DOMContentLoaded", () => {
        initNavbarScroll();
        initScrollAnimations();
        initStatsCounter();
        initFlashDismiss();
        initSmoothAnchors();
    });
})();
