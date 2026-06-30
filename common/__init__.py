"""Cross-cutting primitives: errors, config, db pool, logging.

Kept deliberately thin — modules add to this only when a phase needs it, never
speculatively (§0: do not over-engineer).
"""
