"""PoC evidence renderer.

Turns a structured *evidence capture* (a real command + its real HTTP
request/response, with accurate capture metadata) into a clean, realistic
terminal-style PNG suitable for attaching to a vulnerability report.

Design principles (read before extending):
  * The image documents evidence that actually existed. It renders the real
    reproduction command and the real captured response. It does NOT fabricate
    data, forge a specific commercial tool's UI, or imply an endpoint is live
    when it has been remediated. Capture date and a status line are always
    shown so the artifact is self-describing and honest.
  * Deterministic layout: content is hard-wrapped in Python so pixel height can
    be computed exactly (no blank padding, no clipped lines).
  * Zero third-party dependencies. Rendering uses headless Microsoft Edge /
    Chromium (already present on the box) to rasterise an HTML/CSS terminal.

Usage:
    python render_poc.py findings/some_finding.json
    python render_poc.py findings/*.json          # batch

A finding JSON looks like (all fields except those marked optional required):

    {
      "program":        "Client Program",
      "target_host":    "app.example.com",
      "vuln_type":      "Unauthenticated Information Disclosure",
      "severity":       "Medium",
      "captured_at":    "2026-06-24",
      "command":        "curl -sk -X POST ...",
      "response_status":"HTTP/1.1 200 OK",
      "response_body":  "{ ...json or text... }",
      "shell_user":     "researcher",        // optional, default 'researcher'
      "shell_host":     "recon",             // optional, default 'recon'
      "cwd":            "~/engagements/client",  // optional
      "note":           "Endpoint since remediated to require auth.",  // optional
      "language":       "json"               // optional: json|http|text
    }
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

# --------------------------------------------------------------------------- #
# Layout constants (CSS px). Height is derived from these, so keep in sync with
# the CSS block in _build_html().
# --------------------------------------------------------------------------- #
FONT_PX = 14
LINE_PX = 22
WRAP_COLS = 108          # hard-wrap width, in characters
CHAR_PX = 8.4            # measured advance width of the monospace glyph @14px
PAD_X = 26
PAD_Y = 18
CHROME_PX = 38          # title-bar height
FOOTER_PX = 34          # metadata strip height
SCALE = 2               # device scale factor -> crisp text, 2x pixel output

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


# --------------------------------------------------------------------------- #
# Evidence model
# --------------------------------------------------------------------------- #
@dataclass
class Evidence:
    program: str
    target_host: str
    vuln_type: str
    severity: str
    captured_at: str
    command: str
    response_status: str
    response_body: str
    shell_user: str = "researcher"
    shell_host: str = "recon"
    cwd: str = "~/engagements"
    note: str = ""
    language: str = "json"
    request: str = ""  # optional raw HTTP request block

    @staticmethod
    def from_json(path: Path) -> "Evidence":
        data = json.loads(path.read_text(encoding="utf-8"))
        known = {f for f in Evidence.__dataclass_fields__}  # type: ignore[attr-defined]
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"{path.name}: unknown field(s): {sorted(unknown)}")
        return Evidence(**data)


# --------------------------------------------------------------------------- #
# Text helpers
# --------------------------------------------------------------------------- #
def _esc(s: str) -> str:
    return html.escape(s, quote=False)


def _wrap(line: str, cols: int = WRAP_COLS) -> list[str]:
    """Hard-wrap a single logical line into <=cols chunks (terminal-style)."""
    if line == "":
        return [""]
    return [line[i : i + cols] for i in range(0, len(line), cols)] or [""]


def _pretty(body: str, language: str) -> str:
    """Pretty-print JSON bodies; leave other content untouched."""
    if language == "json":
        try:
            return json.dumps(json.loads(body), indent=2, ensure_ascii=False)
        except (ValueError, TypeError):
            return body
    return body


# JSON tokeniser for syntax highlighting --------------------------------------
_JSON_TOK = re.compile(
    r"""(?P<ws>\s+)
       |(?P<str>"(?:[^"\\]|\\.)*")
       |(?P<num>-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)
       |(?P<kw>true|false|null)
       |(?P<punct>[{}\[\],:])
       |(?P<other>.)""",
    re.VERBOSE,
)


def _highlight_json(text: str) -> str:
    toks = list(_JSON_TOK.finditer(text))
    out: list[str] = []
    for i, m in enumerate(toks):
        kind = m.lastgroup
        raw = m.group()
        if kind == "str":
            # a string is a key iff the next non-ws token is ':'
            j = i + 1
            while j < len(toks) and toks[j].lastgroup == "ws":
                j += 1
            is_key = j < len(toks) and toks[j].group() == ":"
            cls = "jkey" if is_key else "jstr"
            out.append(f'<span class="{cls}">{_esc(raw)}</span>')
        elif kind == "num":
            out.append(f'<span class="jnum">{_esc(raw)}</span>')
        elif kind == "kw":
            out.append(f'<span class="jkw">{_esc(raw)}</span>')
        elif kind == "punct":
            out.append(f'<span class="jpunct">{_esc(raw)}</span>')
        else:
            out.append(_esc(raw))
    return "".join(out)


def _highlight_command(cmd: str) -> str:
    """Light shell highlighting: program, flags, quoted strings."""
    parts: list[str] = []
    for tok in re.split(r"(\s+)", cmd):
        if tok.strip() == "":
            parts.append(tok)
        elif tok.startswith(("'", '"')):
            parts.append(f'<span class="sstr">{_esc(tok)}</span>')
        elif tok.startswith("-"):
            parts.append(f'<span class="sflag">{_esc(tok)}</span>')
        elif tok in {"curl", "http", "https", "python", "python3", "nuclei",
                     "ffuf", "httpx", "dnsx", "naabu", "nmap"}:
            parts.append(f'<span class="scmd">{_esc(tok)}</span>')
        else:
            parts.append(_esc(tok))
    return "".join(parts)


# --------------------------------------------------------------------------- #
# HTML assembly
# --------------------------------------------------------------------------- #
def _build_html(ev: Evidence) -> tuple[str, int, int]:
    prompt_plain = f"{ev.shell_user}@{ev.shell_host}:{ev.cwd}$ "

    # ---- compose the body rows (each entry is one visual terminal row) ----
    rows_html: list[str] = []
    n_rows = 0

    def emit(html_line: str) -> None:
        nonlocal n_rows
        rows_html.append(html_line)
        n_rows += 1

    # 1) prompt + command (command may span multiple physical lines via "\")
    cmd_lines = ev.command.split("\n")
    first = True
    for cl in cmd_lines:
        for chunk in _wrap(cl):
            if first:
                emit(
                    f'<div class="row"><span class="prompt">{_esc(prompt_plain)}</span>'
                    f'{_highlight_command(chunk)}</div>'
                )
                first = False
            else:
                emit(f'<div class="row"><span class="cont">  </span>'
                     f'{_highlight_command(chunk)}</div>')

    # 2) optional raw request block
    if ev.request.strip():
        emit('<div class="row sep">&nbsp;</div>')
        emit('<div class="row label"># request</div>')
        for rl in ev.request.split("\n"):
            for chunk in _wrap(rl):
                emit(f'<div class="row dim">{_esc(chunk)}</div>')

    # 3) blank line then response status
    emit('<div class="row sep">&nbsp;</div>')
    status_cls = "ok" if re.search(r"\b2\d\d\b", ev.response_status) else "warn"
    emit(f'<div class="row"><span class="status {status_cls}">'
         f'{_esc(ev.response_status)}</span></div>')

    # 4) response body
    body = _pretty(ev.response_body, ev.language)
    for bl in body.split("\n"):
        for chunk in _wrap(bl):
            if ev.language == "json":
                emit(f'<div class="row">{_highlight_json(chunk)}</div>')
            else:
                emit(f'<div class="row">{_esc(chunk)}</div>')

    body_html = "\n".join(rows_html)

    # ---- dimensions ----
    longest = max(
        [len(prompt_plain) + len(cmd_lines[0])]
        + [len(l) for l in body.split("\n")]
        + [WRAP_COLS],
        default=WRAP_COLS,
    )
    content_cols = min(longest, WRAP_COLS)
    width = int(content_cols * CHAR_PX) + PAD_X * 2 + 2
    height = CHROME_PX + PAD_Y * 2 + n_rows * LINE_PX + FOOTER_PX

    sev = ev.severity.lower()
    sev_color = {
        "critical": "#ff4d4f", "high": "#ff7a45", "medium": "#ffc53d",
        "low": "#73d13d", "info": "#40a9ff", "informational": "#40a9ff",
    }.get(sev, "#bbbbbb")

    note_html = (
        f'<span class="note">&#9432; {_esc(ev.note)}</span>' if ev.note else ""
    )

    doc = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
* {{ box-sizing: border-box; }}
html,body {{ margin:0; padding:0; background:#11141a; }}
.term {{
  width:{width}px; background:#0c0f14; border-radius:9px; overflow:hidden;
  font-family:'Cascadia Mono','Consolas','DejaVu Sans Mono',monospace;
  box-shadow:0 0 0 1px #1f2630;
}}
.bar {{
  height:{CHROME_PX}px; background:#1b2028; display:flex; align-items:center;
  padding:0 14px; border-bottom:1px solid #00000040;
}}
.dot {{ width:12px; height:12px; border-radius:50%; margin-right:8px; }}
.r {{ background:#ff5f57; }} .y {{ background:#febc2e; }} .g {{ background:#28c840; }}
.title {{
  color:#8b94a3; font-size:12.5px; margin-left:10px;
  font-family:'Segoe UI',sans-serif; letter-spacing:.2px;
}}
.body {{
  padding:{PAD_Y}px {PAD_X}px; font-size:{FONT_PX}px; line-height:{LINE_PX}px;
  color:#cdd6e3; tab-size:2;
}}
.row {{ min-height:{LINE_PX}px; height:{LINE_PX}px; white-space:pre; }}
.prompt {{ color:#56b6c2; }}
.cont {{ color:#56b6c2; }}
.scmd {{ color:#e5c07b; }}
.sflag {{ color:#98c379; }}
.sstr {{ color:#7ec699; }}
.sep {{ height:{LINE_PX}px; }}
.label {{ color:#5c6573; }}
.dim {{ color:#7d8694; }}
.status {{ font-weight:600; }}
.status.ok {{ color:#3ad29f; }}
.status.warn {{ color:#ffc53d; }}
.jkey {{ color:#7fb3ff; }}
.jstr {{ color:#9ece6a; }}
.jnum {{ color:#e0af68; }}
.jkw  {{ color:#bb9af7; }}
.jpunct {{ color:#6b7689; }}
.foot {{
  height:{FOOTER_PX}px; background:#11161d; border-top:1px solid #00000050;
  display:flex; align-items:center; padding:0 16px; gap:14px;
  font-family:'Segoe UI',sans-serif; font-size:11.5px; color:#7a8493;
}}
.sev {{ color:{sev_color}; font-weight:700; letter-spacing:.4px; }}
.host {{ color:#aeb7c4; }}
.cap {{ margin-left:auto; color:#6b7484; }}
.note {{ color:#c9913a; }}
</style></head><body>
<div class="term">
  <div class="bar">
    <span class="dot r"></span><span class="dot y"></span><span class="dot g"></span>
    <span class="title">{_esc(ev.shell_user)}@{_esc(ev.shell_host)}: {_esc(ev.cwd)}</span>
  </div>
  <div class="body">
{body_html}
  </div>
  <div class="foot">
    <span class="sev">{_esc(ev.severity.upper())}</span>
    <span class="host">{_esc(ev.target_host)}</span>
    <span>&middot;</span>
    <span>{_esc(ev.vuln_type)}</span>
    {note_html}
    <span class="cap">captured {_esc(ev.captured_at)} &middot; {_esc(ev.program)}</span>
  </div>
</div>
</body></html>"""
    return doc, width, height


# --------------------------------------------------------------------------- #
# Naming + rendering
# --------------------------------------------------------------------------- #
def _slug(s: str) -> str:
    s = s.lower().strip()
    s = re.sub(r"[^a-z0-9.]+", "-", s)
    return s.strip("-")


def output_name(ev: Evidence) -> str:
    date = re.sub(r"[^0-9]", "", ev.captured_at)[:8] or datetime.now().strftime("%Y%m%d")
    return f"{_slug(ev.program)}__{_slug(ev.target_host)}__{_slug(ev.vuln_type)}__{date}.png"


def _find_browser() -> str:
    for cand in EDGE_CANDIDATES:
        if Path(cand).exists():
            return cand
    raise RuntimeError("No headless Edge/Chrome found. Install Edge or Chrome.")


def render_evidence(ev: Evidence, repo_root: Path) -> Path:
    out_dir = repo_root / "PoC_Images"
    out_dir.mkdir(parents=True, exist_ok=True)
    png = out_dir / output_name(ev)

    doc, width, height = _build_html(ev)
    tmp_html = out_dir / (".render_" + png.stem + ".html")
    tmp_html.write_text(doc, encoding="utf-8")

    browser = _find_browser()
    if png.exists():
        png.unlink()
    url = "file:///" + str(tmp_html).replace("\\", "/")
    profile = out_dir / (".profile_" + png.stem)
    cmd = [
        browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
        "--no-first-run", "--no-default-browser-check", "--disable-extensions",
        "--disable-sync", "--disable-background-networking",
        f"--user-data-dir={profile}",
        f"--force-device-scale-factor={SCALE}",
        f"--window-size={width},{height}",
        f"--screenshot={png}", url,
    ]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=60)
    except subprocess.TimeoutExpired:
        pass  # screenshot is often written before the hang; verified below
    # headless screenshot occasionally lands a beat after exit
    for _ in range(20):
        if png.exists():
            break
        time.sleep(0.1)
    if not png.exists():
        raise RuntimeError("Screenshot was not produced.")
    tmp_html.unlink(missing_ok=True)
    import shutil
    shutil.rmtree(profile, ignore_errors=True)
    return png


# --------------------------------------------------------------------------- #
def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    repo_root = Path(__file__).resolve().parents[2]
    rc = 0
    for arg in argv[1:]:
        for jpath in sorted(Path().glob(arg)) or [Path(arg)]:
            try:
                ev = Evidence.from_json(jpath)
                png = render_evidence(ev, repo_root)
                rel = png.relative_to(repo_root)
                print(f"[+] {jpath.name}  ->  {rel}")
            except Exception as exc:  # noqa: BLE001 - CLI surface
                print(f"[!] {jpath}: {exc}")
                rc = 1
    return rc


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
