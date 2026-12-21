"""Gunicorn settings, read automatically by `gunicorn app:app` (Render's start
command is unchanged). PadhaiDost keeps its data cache in memory, so it must run
as ONE process; threads let many visitors use it at the same time."""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '10000')}"
workers = 1  # one process: the in-memory store is the single source of truth
worker_class = "gthread"
threads = int(os.environ.get("GUNICORN_THREADS", "8"))
timeout = 120
graceful_timeout = 30
keepalive = 5
accesslog = "-"
access_log_format = '%(h)s "%(r)s" %(s)s %(b)s %(M)sms'
