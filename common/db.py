"""Async Postgres pool with RLS-aware per-request sessions.

Every authenticated request gets a short transaction that:
  1. drops into the non-privileged `recon_app` role (SET LOCAL ROLE), so RLS
     applies even if the pool connects as a more privileged login role, and
  2. sets the tenant GUCs the RLS policies in migration 002 read:
        app.current_org, app.current_role, app.current_engagement.

This is the application half of the §7 multi-tenancy backstop; the database half
is the RLS policies themselves. asyncpg is imported lazily so importing this
module does not require asyncpg to be installed.
"""
from __future__ import annotations

import re
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any, AsyncIterator, Optional

if TYPE_CHECKING:  # pragma: no cover
    import asyncpg

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _quote_ident(name: str) -> str:
    if not _IDENT.match(name):
        raise ValueError(f"unsafe SQL identifier: {name!r}")
    return '"' + name + '"'


class Database:
    """Owns the asyncpg pool and hands out tenant-scoped connections."""

    def __init__(self, dsn: str, *, app_role: str, min_size: int = 1, max_size: int = 10) -> None:
        self._dsn = dsn
        self._app_role = app_role
        self._role_ident = _quote_ident(app_role)
        self._min = min_size
        self._max = max_size
        self._pool: Optional["asyncpg.Pool"] = None

    async def connect(self) -> None:
        import asyncpg

        self._pool = await asyncpg.create_pool(
            self._dsn, min_size=self._min, max_size=self._max
        )

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    @property
    def pool(self) -> "asyncpg.Pool":
        if self._pool is None:
            raise RuntimeError("Database.connect() has not been called")
        return self._pool

    @asynccontextmanager
    async def role_conn(self) -> AsyncIterator["asyncpg.Connection"]:
        """A connection in the app role with NO tenant context — for auth lookups
        against non-RLS tables (e.g. app_users by token hash) before a principal
        is known. Never use this for tenant data."""
        async with self.pool.acquire() as conn:
            tr = conn.transaction()
            await tr.start()
            try:
                await conn.execute(f"SET LOCAL ROLE {self._role_ident}")
                yield conn
                await tr.commit()
            except BaseException:
                await tr.rollback()
                raise

    @asynccontextmanager
    async def tenant_conn(
        self,
        *,
        org_id: str,
        role: str,
        engagement_id: Optional[str],
    ) -> AsyncIterator["asyncpg.Connection"]:
        """A connection scoped to one tenant. RLS narrows every query to the
        org (and, for clients, the engagement). Fails closed: a blank GUC matches
        no rows."""
        async with self.pool.acquire() as conn:
            tr = conn.transaction()
            await tr.start()
            try:
                await conn.execute(f"SET LOCAL ROLE {self._role_ident}")
                # set_config(key, val, is_local=true) == SET LOCAL, parameterized.
                await conn.execute("SELECT set_config('app.current_org', $1, true)", str(org_id))
                await conn.execute("SELECT set_config('app.current_role', $1, true)", role)
                await conn.execute(
                    "SELECT set_config('app.current_engagement', $1, true)",
                    str(engagement_id) if engagement_id else "",
                )
                yield conn
                await tr.commit()
            except BaseException:
                await tr.rollback()
                raise


async def fetch_all(conn: Any, sql: str, *args: Any) -> list[dict[str, Any]]:
    """Convenience: rows as plain dicts."""
    rows = await conn.fetch(sql, *args)
    return [dict(r) for r in rows]
