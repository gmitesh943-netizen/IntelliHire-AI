/**
 * IntelliHire AI — Theme Manager & UI Interactions v2.0
 * Handles dark/light mode toggle, scroll effects, animations
 */

'use strict';

// ─── Theme Management ──────────────────────────────────────────────────────
const Theme = (() => {
    const STORAGE_KEY = 'intellihire_theme';
    const DARK = 'dark';
    const LIGHT = 'light';

    function getCurrent() {
        return localStorage.getItem(STORAGE_KEY) ||
            (window.matchMedia('(prefers-color-scheme: dark)').matches ? DARK : LIGHT);
    }

    function apply(theme) {
        document.documentElement.setAttribute('data-theme', theme);
        localStorage.setItem(STORAGE_KEY, theme);
        _updateToggleBtn(theme);
    }

    function toggle() {
        const current = getCurrent();
        apply(current === DARK ? LIGHT : DARK);
    }

    function _updateToggleBtn(theme) {
        const btn = document.getElementById('themeToggle');
        if (!btn) return;
        const icon = btn.querySelector('i');
        if (!icon) return;
        if (theme === DARK) {
            icon.className = 'fa-solid fa-sun';
            btn.setAttribute('title', 'Switch to light mode');
        } else {
            icon.className = 'fa-solid fa-moon';
            btn.setAttribute('title', 'Switch to dark mode');
        }
    }

    function init() {
        apply(getCurrent());
        const btn = document.getElementById('themeToggle');
        if (btn) {
            btn.addEventListener('click', toggle);
        }
        // Listen for OS preference changes
        window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (e) => {
            if (!localStorage.getItem(STORAGE_KEY)) {
                apply(e.matches ? DARK : LIGHT);
            }
        });
    }

    return { init, toggle, getCurrent };
})();

// ─── Navbar Scroll Effect ──────────────────────────────────────────────────
function initNavbarScroll() {
    const navbar = document.getElementById('mainNavbar');
    if (!navbar) return;
    const handler = () => {
        navbar.classList.toggle('scrolled', window.scrollY > 20);
    };
    window.addEventListener('scroll', handler, { passive: true });
    handler(); // run once on load
}

// ─── Scroll Animations (Intersection Observer) ─────────────────────────────
function initScrollAnimations() {
    const elements = document.querySelectorAll('.animate-on-scroll');
    if (!elements.length) return;

    const observer = new IntersectionObserver((entries) => {
        entries.forEach((entry, i) => {
            if (entry.isIntersecting) {
                // stagger by index within visible group
                entry.target.style.transitionDelay = (i * 0.07) + 's';
                entry.target.classList.add('visible');
                observer.unobserve(entry.target);
            }
        });
    }, { threshold: 0.12, rootMargin: '0px 0px -40px 0px' });

    elements.forEach(el => observer.observe(el));
}

// ─── Number Counter Animation ──────────────────────────────────────────────
function initCounters() {
    const counters = document.querySelectorAll('[data-target]');
    if (!counters.length) return;

    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (!entry.isIntersecting) return;
            const el = entry.target;
            const target = parseInt(el.getAttribute('data-target'), 10);
            const duration = 1800;
            const start = performance.now();
            const startVal = 0;

            function step(now) {
                const elapsed = now - start;
                const progress = Math.min(elapsed / duration, 1);
                // Ease out cubic
                const ease = 1 - Math.pow(1 - progress, 3);
                el.textContent = Math.floor(ease * (target - startVal) + startVal).toLocaleString();
                if (progress < 1) requestAnimationFrame(step);
                else el.textContent = target.toLocaleString();
            }
            requestAnimationFrame(step);
            observer.unobserve(el);
        });
    }, { threshold: 0.5 });

    counters.forEach(c => observer.observe(c));
}

// ─── Progress Bar Animation ────────────────────────────────────────────────
function initProgressBars() {
    const bars = document.querySelectorAll('.progress-bar[data-width]');
    if (!bars.length) return;

    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (!entry.isIntersecting) return;
            const bar = entry.target;
            bar.style.width = bar.getAttribute('data-width') + '%';
            observer.unobserve(bar);
        });
    }, { threshold: 0.3 });

    bars.forEach(b => {
        b.style.width = '0';
        b.style.transition = 'width 1.2s cubic-bezier(0.4, 0, 0.2, 1)';
        observer.observe(b);
    });
}

// ─── Flash Message Auto-dismiss ────────────────────────────────────────────
function initFlashMessages() {
    const alerts = document.querySelectorAll('.flash-container .alert');
    alerts.forEach(alert => {
        setTimeout(() => {
            const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
            bsAlert.close();
        }, 5000);
    });
}

// ─── Admin Sidebar Mobile Toggle ───────────────────────────────────────────
function initAdminSidebar() {
    const toggle = document.getElementById('menu-toggle');
    const wrapper = document.getElementById('wrapper');
    if (!toggle || !wrapper) return;

    toggle.addEventListener('click', (e) => {
        e.preventDefault();
        wrapper.classList.toggle('toggled');
    });

    // Close sidebar when clicking outside on mobile
    document.addEventListener('click', (e) => {
        if (window.innerWidth < 992 &&
            wrapper.classList.contains('toggled') &&
            !e.target.closest('#sidebar-wrapper') &&
            !e.target.closest('#menu-toggle')) {
            wrapper.classList.remove('toggled');
        }
    });
}

// ─── Initialize All ────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
    Theme.init();
    initNavbarScroll();
    initScrollAnimations();
    initCounters();
    initProgressBars();
    initFlashMessages();
    initAdminSidebar();
});

// Expose for inline handlers
window.IntelliHire = { Theme };
