"""arq worker package — the recon scheduler process (passive plane).

Low-concurrency background jobs only; this process NEVER contacts a target. See
workers/settings.py for the WorkerSettings entrypoint (`arq workers.settings.WorkerSettings`).
"""
