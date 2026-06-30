// Changes — speed-to-know. The full feed of what entered, shifted, or left the
// authorized surface, derived from observation history (Phase 3). Filterable by
// change type. Both roles (RLS scopes to the tenant/engagement).
import { useState } from "react";
import { Dot, GitCompareArrows } from "lucide-react";

import { useApi } from "@/lib/api";
import { useSession } from "@/auth/SessionContext";
import { CHANGE_TAG } from "@/lib/palette";
import { Empty, Resolved } from "@/components/primitives";
import type { ChangeEvent, ChangeType } from "@/lib/types";

const FILTERS: { key: "all" | ChangeType; label: string }[] = [
  { key: "all", label: "All" },
  { key: "new", label: "New" },
  { key: "changed", label: "Changed" },
  { key: "removed", label: "Removed" },
];

export function Changes() {
  const { engagementId } = useSession();
  const [filter, setFilter] = useState<"all" | ChangeType>("all");
  const path = `/api/changes?limit=100${filter === "all" ? "" : `&type=${filter}`}`;
  const q = useApi<ChangeEvent[]>(path, [engagementId, filter]);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Changes</h1>
          <p>
            What entered, shifted, or left your authorized surface — derived from
            observation history. First to know.
          </p>
        </div>
      </div>

      <div className="panel">
        <div className="panel-h">
          <GitCompareArrows size={15} color="#6dc2ff" />
          <h3>Change feed</h3>
          <div className="spacer" />
          <div className="chips">
            {FILTERS.map((f) => (
              <button
                key={f.key}
                className={"chip" + (filter === f.key ? " on" : "")}
                onClick={() => setFilter(f.key)}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>

        <Resolved q={q} loadingLabel="Loading changes…">
          {(data) =>
            data.length === 0 ? (
              <Empty
                icon={GitCompareArrows}
                h="No changes in view"
                p="Nothing matching this filter has entered or left your surface."
              />
            ) : (
              <div className="feed">
                {data.map((c) => {
                  const tag = CHANGE_TAG[c.type] ?? { label: c.type.toUpperCase(), cls: "t-chg" };
                  return (
                    <div className="fitem" key={c.id}>
                      <span className={"ftag " + tag.cls}>{tag.label}</span>
                      <div className="body">
                        <div className="ttl">
                          {c.title} · <b>{c.asset}</b>
                        </div>
                        <div className="mt">
                          <span>{c.source}</span>
                          <Dot size={12} />
                          <span>{c.at}</span>
                          <Dot size={12} />
                          <span>signal {c.signal}</span>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )
          }
        </Resolved>
      </div>
    </>
  );
}
