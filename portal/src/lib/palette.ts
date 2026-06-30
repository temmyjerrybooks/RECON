// Severity / score color ramp — the only place these hex values live on the
// client. Mirrors the --crit/--high/--med/--low/--info tokens in theme.css.
import type { ScoreClass, SeverityName } from "./types";

export const SEVERITY_COLOR: Record<SeverityName, string> = {
  Critical: "#fb5d76",
  High: "#ff9152",
  Medium: "#f4c14b",
  Low: "#6dc2ff",
  Info: "#8593a3",
};

export const SCORE_COLOR: Record<ScoreClass, string> = {
  crit: "#fb5d76",
  high: "#ff9152",
  med: "#f4c14b",
  low: "#6dc2ff",
};

export const CHANGE_TAG: Record<string, { label: string; cls: string }> = {
  new: { label: "NEW", cls: "t-new" },
  changed: { label: "CHG", cls: "t-chg" },
  removed: { label: "REM", cls: "t-rem" },
};
