# PoC Evidence Renderer

Turns a real captured HTTP exchange into a clean, realistic terminal-style PNG
for attaching to a vulnerability report. One JSON per finding → one image in
`PoC_Images/`.

## Why this exists
Every confirmed vulnerability should ship with a screenshot-quality PoC. This
tool produces that artifact deterministically from the evidence we actually
captured — no manual screenshotting, no inconsistency between findings.

## Ground rules (do not break)
The image documents evidence that **actually existed**. It renders the real
reproduction command and the real captured response, and always stamps the
capture date + a self-describing footer.

It must **not**:
- fabricate data that was never observed,
- forge a specific commercial tool's interface to misrepresent provenance,
- imply an endpoint is live when it has been remediated (use the `note` field to
  state remediation honestly).

A triager rejects a finding the moment the evidence looks doctored. Honest,
clean evidence is both more defensible and more persuasive.

## Usage
```bash
cd tools/poc_evidence
python3 render_poc.py findings/<finding>.json      # single
python3 render_poc.py "findings/*.json"            # batch
```
Output lands in `recon_platform/PoC_Images/`.

## Naming convention
```
{program}__{host}__{vuln-type}__{YYYYMMDD}.png
```
e.g. `client-program__app.example.com__unauthenticated-info-disclosure__20260624.png`

Sortable, greppable, and unambiguous at a glance.

## Finding JSON schema
| field             | required | notes |
|-------------------|----------|-------|
| `program`         | yes | engagement / program name |
| `target_host`     | yes | host the evidence is against |
| `vuln_type`       | yes | short vulnerability title |
| `severity`        | yes | critical / high / medium / low / info |
| `captured_at`     | yes | ISO date the evidence was captured |
| `command`         | yes | reproduction command (use `\n` for multi-line) |
| `response_status` | yes | e.g. `HTTP/1.1 200 OK` |
| `response_body`   | yes | response text; JSON is auto-pretty-printed |
| `language`        | no  | `json` (default) / `http` / `text` |
| `shell_user`      | no  | prompt user, default `researcher` |
| `shell_host`      | no  | prompt host, default `recon` |
| `cwd`             | no  | prompt working dir |
| `note`            | no  | honesty footnote (e.g. remediation status) |
| `request`         | no  | raw HTTP request block to show above the response |

See `findings/_TEMPLATE.json` to start a new one.

## How it renders
Pure stdlib + headless Microsoft Edge / Chromium (already on the box). Content
is hard-wrapped in Python so the PNG height is computed exactly — no clipping,
no blank padding. Output is rasterised at 2× for crisp text.
