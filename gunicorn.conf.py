"""
Gunicorn production configuration for IntelliHire AI.

Reference: https://docs.gunicorn.org/en/stable/settings.html

Usage:
    gunicorn wsgi:app -c gunicorn.conf.py
"""
import multiprocessing
import os

# ── Binding ──────────────────────────────────────────────────────────────────
# Render/Railway inject PORT into the environment; default 5000 for local runs.
port = os.environ.get("PORT", "5000")
bind = f"0.0.0.0:{port}"

# ── Workers ──────────────────────────────────────────────────────────────────
# Standard Gunicorn recommendation: 2–4 × CPU cores + 1
# Capped at 4 to stay within free-tier memory constraints on Render/Railway.
workers = min(multiprocessing.cpu_count() * 2 + 1, 4)

# Threads per worker — useful for I/O-bound workloads (DB + API calls)
threads = 2

# Worker class — sync is safe with Flask (no async views)
worker_class = "sync"

# ── Timeouts ─────────────────────────────────────────────────────────────────
# Generous timeout: AI analysis and PDF parsing can be slow
timeout = 120          # kill worker if silent for 120 s
keepalive = 5          # keep-alive for idle connections (seconds)
graceful_timeout = 30  # time allowed for in-flight requests on shutdown

# ── Logging ──────────────────────────────────────────────────────────────────
# Log everything to stdout so Render/Railway capture it automatically.
accesslog = "-"   # stdout
errorlog  = "-"   # stdout
loglevel  = os.environ.get("GUNICORN_LOG_LEVEL", "info")
access_log_format = '%(h)s "%(r)s" %(s)s %(b)s %(D)sµs'

# ── Security ─────────────────────────────────────────────────────────────────
# Limit request line / header sizes to protect against oversized requests
limit_request_line   = 8190
limit_request_fields = 100

# ── Process naming ───────────────────────────────────────────────────────────
proc_name = "intellihire-ai"

# ── Preload ──────────────────────────────────────────────────────────────────
# Preload the app before forking workers — shares memory, speeds cold start
# NOTE: Disable if using SQLAlchemy connection pooling with forking issues.
preload_app = True
