"""Storage backends for the asset graph.

The write path (`ingest.py`) holds ALL the rollup logic and talks to storage only
through the narrow `AssetStore` interface — primitive CRUD plus one aggregate
(`latest_confidence_per_source`). Keeping the business logic out of the store
means the in-memory and Postgres backends can't disagree about *semantics*; they
only differ in where bytes live.

  * `InMemoryAssetStore` — faithful, dependency-free; what the unit tests run on.
  * `PostgresAssetStore` — asyncpg over db/001_core_schema.sql; imported lazily so
    this module loads (and tests run) without asyncpg installed.
"""
from __future__ import annotations

import asyncio
import uuid
from abc import ABC, abstractmethod
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Optional

from .models import Asset, AssetKind, Edge, EdgeKind
from .sources import attests_presence, presence_sources


class AssetStore(ABC):
    """Narrow persistence contract for the asset graph write path."""

    @abstractmethod
    def atomic_asset(self, asset_id: str) -> AbstractAsyncContextManager[None]:
        """Serialize the derived-state rollup for one asset against concurrent
        ingest. Postgres takes a row lock (SELECT … FOR UPDATE) inside a
        transaction; the in-memory store uses a per-asset lock. The writer holds
        this around recompute+update so two simultaneous observations of the same
        asset cannot lose a confidence/last_seen update."""

    @abstractmethod
    async def find_or_create_asset(
        self,
        *,
        organization_id: str,
        kind: AssetKind,
        canonical_key: str,
        observed_at: datetime,
        display_label: Optional[str],
        attributes: dict[str, Any],
        confidence: float,
    ) -> tuple[str, bool]:
        """Return (asset_id, created). Dedup on (organization_id, kind, canonical_key)."""

    @abstractmethod
    async def add_observation(
        self,
        *,
        asset_id: str,
        engagement_id: Optional[str],
        source: str,
        observed_at: datetime,
        attributes: dict[str, Any],
        confidence: float,
        run_id: Optional[str] = None,
    ) -> int:
        """Append an immutable observation row; return its id."""

    # ----- monitoring / diff support (Phase 3) -------------------------------

    @abstractmethod
    async def create_run(
        self, *, organization_id: str, engagement_id: Optional[str], source: str, scope: list[str]
    ) -> str:
        """Open a collection run (status='running'); return its id."""

    @abstractmethod
    async def finish_run(
        self, run_id: str, *, status: str, observed_count: int, error: Optional[str] = None
    ) -> None:
        ...

    @abstractmethod
    async def set_asset_live(self, asset_id: str, is_live: bool) -> None:
        ...

    @abstractmethod
    async def record_change_event(self, event: Any) -> None:
        """Append a ChangeEvent (monitoring.models.ChangeEvent)."""

    @abstractmethod
    async def assets_covered_by_source(
        self, organization_id: str, source: str, scope: list[str]
    ) -> list[tuple[str, AssetKind, str]]:
        """Assets this source has observed before, within scope (apex domains).
        Empty scope = all assets the source has seen. Returns (id, kind, key)."""

    @abstractmethod
    async def recent_observations(self, asset_id: str, limit: int = 2) -> list[dict[str, Any]]:
        """Most-recent observations (desc): dicts with source/observed_at/attributes/run_id."""

    @abstractmethod
    async def observed_in_latest_successful_runs(
        self, organization_id: str, asset_id: str
    ) -> bool:
        """True iff the asset was observed in the latest SUCCESSFUL run of at least
        one source that has ever observed it. This is the run-driven liveness
        predicate: False (and it was live) => REMOVED."""

    @abstractmethod
    async def latest_confidence_per_source(self, asset_id: str) -> dict[str, float]:
        """Map each distinct source -> confidence of its most recent observation."""

    @abstractmethod
    async def get_asset(self, asset_id: str) -> Asset:
        """Fetch current asset state."""

    @abstractmethod
    async def update_asset_rollup(
        self,
        *,
        asset_id: str,
        first_seen: datetime,
        last_seen: datetime,
        confidence: float,
        attributes: dict[str, Any],
        display_label: Optional[str] = None,
    ) -> None:
        """Persist recomputed current-state rollups for an asset. Does NOT touch
        is_live — liveness is owned by the monitoring/diff engine (run-driven),
        not by ingest. A new asset starts live at creation; only the diff loop
        flips it (REMOVED / REAPPEARED)."""

    @abstractmethod
    async def find_or_create_edge(
        self,
        *,
        src_asset_id: str,
        dst_asset_id: str,
        kind: EdgeKind,
        observed_at: datetime,
        attributes: dict[str, Any],
    ) -> tuple[str, bool]:
        """Return (edge_id, created). Dedup on (src, dst, kind)."""

    @abstractmethod
    async def get_edge(self, edge_id: str) -> Edge:
        ...

    @abstractmethod
    async def update_edge_rollup(
        self,
        *,
        edge_id: str,
        first_seen: datetime,
        last_seen: datetime,
        attributes: dict[str, Any],
        is_live: bool,
    ) -> None:
        ...


# ---------------------------------------------------------------------------
# In-memory backend (tests / dry runs)
# ---------------------------------------------------------------------------


class InMemoryAssetStore(AssetStore):
    """Dict-backed faithful implementation of the AssetStore contract."""

    def __init__(self) -> None:
        self._assets: dict[str, Asset] = {}
        self._asset_index: dict[tuple[str, AssetKind, str], str] = {}
        self._observations: list[dict[str, Any]] = []
        self._edges: dict[str, Edge] = {}
        self._edge_index: dict[tuple[str, str, EdgeKind], str] = {}
        self._next_obs_id = 1
        self._asset_locks: dict[str, asyncio.Lock] = {}
        self._runs: dict[str, dict[str, Any]] = {}
        self._changes: list[Any] = []

    @asynccontextmanager
    async def atomic_asset(self, asset_id: str) -> AsyncIterator[None]:
        lock = self._asset_locks.setdefault(asset_id, asyncio.Lock())
        async with lock:
            yield

    async def find_or_create_asset(
        self,
        *,
        organization_id: str,
        kind: AssetKind,
        canonical_key: str,
        observed_at: datetime,
        display_label: Optional[str],
        attributes: dict[str, Any],
        confidence: float,
    ) -> tuple[str, bool]:
        idx = (organization_id, kind, canonical_key)
        existing = self._asset_index.get(idx)
        if existing is not None:
            return existing, False
        asset_id = str(uuid.uuid4())
        self._assets[asset_id] = Asset(
            id=asset_id,
            organization_id=organization_id,
            kind=kind,
            canonical_key=canonical_key,
            display_label=display_label,
            attributes=dict(attributes),
            first_seen=observed_at,
            last_seen=observed_at,
            confidence=confidence,
            is_live=True,
        )
        self._asset_index[idx] = asset_id
        return asset_id, True

    async def add_observation(
        self,
        *,
        asset_id: str,
        engagement_id: Optional[str],
        source: str,
        observed_at: datetime,
        attributes: dict[str, Any],
        confidence: float,
        run_id: Optional[str] = None,
    ) -> int:
        obs_id = self._next_obs_id
        self._next_obs_id += 1
        self._observations.append(
            {
                "id": obs_id,
                "asset_id": asset_id,
                "engagement_id": engagement_id,
                "source": source,
                "observed_at": observed_at,
                "attributes": dict(attributes),
                "confidence": confidence,
                "run_id": run_id,
            }
        )
        return obs_id

    # ----- monitoring / diff support -----------------------------------------

    async def create_run(
        self, *, organization_id: str, engagement_id: Optional[str], source: str, scope: list[str]
    ) -> str:
        run_id = str(uuid.uuid4())
        self._runs[run_id] = {
            "id": run_id,
            "organization_id": organization_id,
            "engagement_id": engagement_id,
            "source": source,
            "scope": list(scope),
            "status": "running",
            "started_at": datetime.now(timezone.utc),
            "finished_at": None,
            "observed_count": 0,
        }
        return run_id

    async def finish_run(
        self, run_id: str, *, status: str, observed_count: int, error: Optional[str] = None
    ) -> None:
        run = self._runs[run_id]
        run["status"] = status
        run["observed_count"] = observed_count
        run["finished_at"] = datetime.now(timezone.utc)
        run["error"] = error

    async def set_asset_live(self, asset_id: str, is_live: bool) -> None:
        self._assets[asset_id].is_live = is_live

    async def record_change_event(self, event: Any) -> None:
        self._changes.append(event)

    def _key_in_scope(self, key: str, scope: list[str]) -> bool:
        if not scope:
            return True
        return any(key == apex or key.endswith("." + apex) for apex in scope)

    async def assets_covered_by_source(
        self, organization_id: str, source: str, scope: list[str]
    ) -> list[tuple[str, AssetKind, str]]:
        seen_by_source = {
            o["asset_id"] for o in self._observations if o["source"] == source
        }
        out: list[tuple[str, AssetKind, str]] = []
        for aid in seen_by_source:
            a = self._assets.get(aid)
            if a is None or a.organization_id != organization_id:
                continue
            if self._key_in_scope(a.canonical_key, scope):
                out.append((aid, a.kind, a.canonical_key))
        return out

    async def recent_observations(self, asset_id: str, limit: int = 2) -> list[dict[str, Any]]:
        obs = [o for o in self._observations if o["asset_id"] == asset_id]
        obs.sort(key=lambda o: (o["observed_at"], o["id"]), reverse=True)
        return obs[:limit]

    async def observed_in_latest_successful_runs(
        self, organization_id: str, asset_id: str
    ) -> bool:
        # Only PRESENCE-attesting sources may veto a removal. A historical source
        # (CT) "still seeing" a logged host is not evidence it is still live, so it
        # must not keep the asset alive forever (asset_graph.sources).
        sources = {
            o["source"]
            for o in self._observations
            if o["asset_id"] == asset_id and attests_presence(o["source"])
        }
        for source in sources:
            runs = [
                r
                for r in self._runs.values()
                if r["organization_id"] == organization_id
                and r["source"] == source
                and r["status"] == "success"
            ]
            if not runs:
                continue
            latest = max(runs, key=lambda r: r["started_at"])
            if any(
                o["asset_id"] == asset_id and o["run_id"] == latest["id"]
                for o in self._observations
            ):
                return True
        return False

    def change_events(self) -> list[Any]:
        """Test/inspection helper."""
        return list(self._changes)

    async def latest_confidence_per_source(self, asset_id: str) -> dict[str, float]:
        latest: dict[str, tuple[datetime, float]] = {}
        for obs in self._observations:
            if obs["asset_id"] != asset_id:
                continue
            src = obs["source"]
            prev = latest.get(src)
            if prev is None or obs["observed_at"] >= prev[0]:
                latest[src] = (obs["observed_at"], obs["confidence"])
        return {src: conf for src, (_, conf) in latest.items()}

    async def get_asset(self, asset_id: str) -> Asset:
        return self._assets[asset_id]

    async def update_asset_rollup(
        self,
        *,
        asset_id: str,
        first_seen: datetime,
        last_seen: datetime,
        confidence: float,
        attributes: dict[str, Any],
        display_label: Optional[str] = None,
    ) -> None:
        a = self._assets[asset_id]
        a.first_seen = first_seen
        a.last_seen = last_seen
        a.confidence = confidence
        a.attributes = dict(attributes)
        # is_live intentionally untouched here — owned by the diff engine.
        if display_label is not None:
            a.display_label = display_label

    async def find_or_create_edge(
        self,
        *,
        src_asset_id: str,
        dst_asset_id: str,
        kind: EdgeKind,
        observed_at: datetime,
        attributes: dict[str, Any],
    ) -> tuple[str, bool]:
        idx = (src_asset_id, dst_asset_id, kind)
        existing = self._edge_index.get(idx)
        if existing is not None:
            return existing, False
        edge_id = str(uuid.uuid4())
        self._edges[edge_id] = Edge(
            id=edge_id,
            src_asset_id=src_asset_id,
            dst_asset_id=dst_asset_id,
            kind=kind,
            attributes=dict(attributes),
            first_seen=observed_at,
            last_seen=observed_at,
            is_live=True,
        )
        self._edge_index[idx] = edge_id
        return edge_id, True

    async def get_edge(self, edge_id: str) -> Edge:
        return self._edges[edge_id]

    async def update_edge_rollup(
        self,
        *,
        edge_id: str,
        first_seen: datetime,
        last_seen: datetime,
        attributes: dict[str, Any],
        is_live: bool,
    ) -> None:
        e = self._edges[edge_id]
        e.first_seen = first_seen
        e.last_seen = last_seen
        e.attributes = dict(attributes)
        e.is_live = is_live

    # Test/inspection helpers (not part of the abstract contract).
    def asset_count(self) -> int:
        return len(self._assets)

    def observation_count(self, asset_id: Optional[str] = None) -> int:
        if asset_id is None:
            return len(self._observations)
        return sum(1 for o in self._observations if o["asset_id"] == asset_id)

    def edge_count(self) -> int:
        return len(self._edges)


# ---------------------------------------------------------------------------
# Postgres backend (asyncpg, lazy import)
# ---------------------------------------------------------------------------


class PostgresAssetStore(AssetStore):
    """asyncpg-backed store over db/001_core_schema.sql.

    Takes anything with asyncpg's `fetchrow`/`fetchval`/`execute`/`fetch` — a
    pool acquires a connection per call; pass a single connection/transaction
    when you need the whole upsert atomic. JSONB columns are passed as text and
    cast in SQL to avoid a hard dependency on a codec being registered.
    """

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    @asynccontextmanager
    async def atomic_asset(self, asset_id: str) -> AsyncIterator[None]:
        # Row lock inside a transaction: serializes concurrent rollups of this
        # asset across connections. The writer's recompute+UPDATE run inside, so
        # the second writer to acquire the lock sees the first's committed
        # observation and writes the correctly merged confidence.
        tr = self._conn.transaction()
        await tr.start()
        try:
            await self._conn.execute("SELECT id FROM assets WHERE id = $1 FOR UPDATE", asset_id)
            yield
            await tr.commit()
        except BaseException:
            await tr.rollback()
            raise

    async def find_or_create_asset(
        self,
        *,
        organization_id: str,
        kind: AssetKind,
        canonical_key: str,
        observed_at: datetime,
        display_label: Optional[str],
        attributes: dict[str, Any],
        confidence: float,
    ) -> tuple[str, bool]:
        import json

        row = await self._conn.fetchrow(
            """
            INSERT INTO assets (organization_id, kind, canonical_key, display_label,
                                attributes, first_seen, last_seen, confidence, is_live)
            VALUES ($1, $2, $3, $4, $5::jsonb, $6, $6, $7, true)
            ON CONFLICT (organization_id, kind, canonical_key) DO NOTHING
            RETURNING id
            """,
            organization_id,
            kind.value,
            canonical_key,
            display_label,
            json.dumps(attributes),
            observed_at,
            confidence,
        )
        if row is not None:
            return str(row["id"]), True
        existing = await self._conn.fetchval(
            "SELECT id FROM assets WHERE organization_id=$1 AND kind=$2 AND canonical_key=$3",
            organization_id,
            kind.value,
            canonical_key,
        )
        return str(existing), False

    async def add_observation(
        self,
        *,
        asset_id: str,
        engagement_id: Optional[str],
        source: str,
        observed_at: datetime,
        attributes: dict[str, Any],
        confidence: float,
        run_id: Optional[str] = None,
    ) -> int:
        import json

        return int(
            await self._conn.fetchval(
                """
                INSERT INTO asset_observations
                    (asset_id, engagement_id, source, observed_at, attributes, confidence, run_id)
                VALUES ($1, $2, $3, $4, $5::jsonb, $6, $7)
                RETURNING id
                """,
                asset_id,
                engagement_id,
                source,
                observed_at,
                json.dumps(attributes),
                confidence,
                run_id,
            )
        )

    # ----- monitoring / diff support -----------------------------------------

    async def create_run(
        self, *, organization_id: str, engagement_id: Optional[str], source: str, scope: list[str]
    ) -> str:
        row = await self._conn.fetchval(
            """
            INSERT INTO collection_runs (organization_id, engagement_id, source, scope, status)
            VALUES ($1, $2, $3, $4, 'running')
            RETURNING id
            """,
            organization_id,
            engagement_id,
            source,
            scope,
        )
        return str(row)

    async def finish_run(
        self, run_id: str, *, status: str, observed_count: int, error: Optional[str] = None
    ) -> None:
        await self._conn.execute(
            """
            UPDATE collection_runs
               SET status = $2::collection_run_status, observed_count = $3,
                   error = $4, finished_at = now()
             WHERE id = $1
            """,
            run_id,
            status,
            observed_count,
            error,
        )

    async def set_asset_live(self, asset_id: str, is_live: bool) -> None:
        await self._conn.execute("UPDATE assets SET is_live = $2 WHERE id = $1", asset_id, is_live)

    async def record_change_event(self, event: Any) -> None:
        import json

        await self._conn.execute(
            """
            INSERT INTO change_events
                (organization_id, engagement_id, change_type, title, asset, source,
                 signal, detail, asset_id, run_id)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8::jsonb, $9, $10)
            """,
            event.organization_id,
            event.engagement_id,
            event.change_type.value,
            event.title,
            event.asset,
            event.source,
            event.signal,
            json.dumps(event.detail),
            event.asset_id,
            event.run_id,
        )

    async def assets_covered_by_source(
        self, organization_id: str, source: str, scope: list[str]
    ) -> list[tuple[str, AssetKind, str]]:
        rows = await self._conn.fetch(
            """
            SELECT DISTINCT a.id, a.kind, a.canonical_key
            FROM assets a
            JOIN asset_observations o ON o.asset_id = a.id
            WHERE a.organization_id = $1
              AND o.source = $2
              AND (cardinality($3::text[]) = 0
                   OR EXISTS (SELECT 1 FROM unnest($3::text[]) ap
                              WHERE a.canonical_key = ap OR a.canonical_key LIKE '%.' || ap))
            """,
            organization_id,
            source,
            scope,
        )
        return [(str(r["id"]), AssetKind(r["kind"]), r["canonical_key"]) for r in rows]

    async def recent_observations(self, asset_id: str, limit: int = 2) -> list[dict[str, Any]]:
        import json

        rows = await self._conn.fetch(
            """
            SELECT source, observed_at, attributes, run_id
            FROM asset_observations
            WHERE asset_id = $1
            ORDER BY observed_at DESC, id DESC
            LIMIT $2
            """,
            asset_id,
            limit,
        )
        out = []
        for r in rows:
            attrs = r["attributes"]
            if isinstance(attrs, str):
                attrs = json.loads(attrs)
            out.append(
                {
                    "source": r["source"],
                    "observed_at": r["observed_at"],
                    "attributes": attrs or {},
                    "run_id": str(r["run_id"]) if r["run_id"] else None,
                }
            )
        return out

    async def observed_in_latest_successful_runs(
        self, organization_id: str, asset_id: str
    ) -> bool:
        # Only PRESENCE-attesting sources may veto a removal (see asset_graph.sources);
        # $3 restricts the considered sources to that allowlist so a historical source
        # can't keep an asset alive forever.
        return bool(
            await self._conn.fetchval(
                """
                WITH srcs AS (
                    SELECT DISTINCT source FROM asset_observations
                    WHERE asset_id = $2 AND source = ANY($3::text[])
                ),
                latest AS (
                    SELECT DISTINCT ON (cr.source) cr.id
                    FROM collection_runs cr
                    JOIN srcs ON srcs.source = cr.source
                    WHERE cr.organization_id = $1 AND cr.status = 'success'
                    ORDER BY cr.source, cr.started_at DESC
                )
                SELECT EXISTS (
                    SELECT 1 FROM asset_observations o
                    JOIN latest ON latest.id = o.run_id
                    WHERE o.asset_id = $2
                )
                """,
                organization_id,
                asset_id,
                presence_sources(),
            )
        )

    async def latest_confidence_per_source(self, asset_id: str) -> dict[str, float]:
        rows = await self._conn.fetch(
            """
            SELECT DISTINCT ON (source) source, confidence
              FROM asset_observations
             WHERE asset_id = $1
             ORDER BY source, observed_at DESC, id DESC
            """,
            asset_id,
        )
        return {r["source"]: float(r["confidence"]) for r in rows}

    async def get_asset(self, asset_id: str) -> Asset:
        import json

        r = await self._conn.fetchrow("SELECT * FROM assets WHERE id = $1", asset_id)
        attrs = r["attributes"]
        if isinstance(attrs, str):
            attrs = json.loads(attrs)
        return Asset(
            id=str(r["id"]),
            organization_id=str(r["organization_id"]),
            kind=AssetKind(r["kind"]),
            canonical_key=r["canonical_key"],
            display_label=r["display_label"],
            attributes=attrs or {},
            first_seen=r["first_seen"],
            last_seen=r["last_seen"],
            confidence=float(r["confidence"]),
            is_live=r["is_live"],
        )

    async def update_asset_rollup(
        self,
        *,
        asset_id: str,
        first_seen: datetime,
        last_seen: datetime,
        confidence: float,
        attributes: dict[str, Any],
        display_label: Optional[str] = None,
    ) -> None:
        import json

        # is_live deliberately not updated here — the diff engine owns liveness.
        await self._conn.execute(
            """
            UPDATE assets
               SET first_seen = LEAST(first_seen, $2),
                   last_seen = GREATEST(last_seen, $3),
                   confidence = $4,
                   attributes = $5::jsonb,
                   display_label = COALESCE($6, display_label)
             WHERE id = $1
            """,
            asset_id,
            first_seen,
            last_seen,
            confidence,
            json.dumps(attributes),
            display_label,
        )

    async def find_or_create_edge(
        self,
        *,
        src_asset_id: str,
        dst_asset_id: str,
        kind: EdgeKind,
        observed_at: datetime,
        attributes: dict[str, Any],
    ) -> tuple[str, bool]:
        import json

        row = await self._conn.fetchrow(
            """
            INSERT INTO asset_edges (src_asset_id, dst_asset_id, kind, attributes,
                                     first_seen, last_seen, is_live)
            VALUES ($1, $2, $3, $4::jsonb, $5, $5, true)
            ON CONFLICT (src_asset_id, dst_asset_id, kind) DO NOTHING
            RETURNING id
            """,
            src_asset_id,
            dst_asset_id,
            kind.value,
            json.dumps(attributes),
            observed_at,
        )
        if row is not None:
            return str(row["id"]), True
        existing = await self._conn.fetchval(
            "SELECT id FROM asset_edges WHERE src_asset_id=$1 AND dst_asset_id=$2 AND kind=$3",
            src_asset_id,
            dst_asset_id,
            kind.value,
        )
        return str(existing), False

    async def get_edge(self, edge_id: str) -> Edge:
        import json

        r = await self._conn.fetchrow("SELECT * FROM asset_edges WHERE id = $1", edge_id)
        attrs = r["attributes"]
        if isinstance(attrs, str):
            attrs = json.loads(attrs)
        return Edge(
            id=str(r["id"]),
            src_asset_id=str(r["src_asset_id"]),
            dst_asset_id=str(r["dst_asset_id"]),
            kind=EdgeKind(r["kind"]),
            attributes=attrs or {},
            first_seen=r["first_seen"],
            last_seen=r["last_seen"],
            is_live=r["is_live"],
        )

    async def update_edge_rollup(
        self,
        *,
        edge_id: str,
        first_seen: datetime,
        last_seen: datetime,
        attributes: dict[str, Any],
        is_live: bool,
    ) -> None:
        import json

        await self._conn.execute(
            """
            UPDATE asset_edges
               SET first_seen = LEAST(first_seen, $2),
                   last_seen = GREATEST(last_seen, $3),
                   attributes = $4::jsonb,
                   is_live = $5
             WHERE id = $1
            """,
            edge_id,
            first_seen,
            last_seen,
            json.dumps(attributes),
            is_live,
        )
