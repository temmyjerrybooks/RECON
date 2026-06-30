import React, { useState, useMemo } from "react";
import {
  LayoutDashboard, Crosshair, Network, GitCompareArrows, ListChecks,
  ShieldAlert, FileText, ScrollText, Search, ChevronDown, Circle,
  Radar, Lock, Unlock, ArrowUpRight, Plus, Minus, Dot, Activity,
  Eye, Sparkles, X, ChevronRight, Filter, Server, Globe, FileBadge,
  Cpu, CircleCheck, CircleSlash, ShieldCheck, SlidersHorizontal, User,
} from "lucide-react";
import {
  ResponsiveContainer, AreaChart, Area, XAxis, YAxis, CartesianGrid,
  Tooltip, PieChart, Pie, Cell,
} from "recharts";

/* ============================== design system ============================== */
const CSS = `
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&family=Inter:wght@400;450;500;600&family=JetBrains+Mono:wght@400;500;600&display=swap');

.rp-app{
  --ink-900:#0d131b; --ink-850:#0f1620; --ink-800:#121b26; --panel:#151e2a;
  --panel-2:#1a2533; --line:rgba(150,168,189,.12); --line-2:rgba(150,168,189,.22);
  --tx:#e2e9f1; --tx-dim:#93a3b4; --tx-faint:#5f6f7e;
  --brand:#5b9df0; --brand-soft:rgba(91,157,240,.14);
  --auth:#3ecf8e; --auth-soft:rgba(62,207,142,.13); --auth-line:rgba(62,207,142,.32);
  --deny:#fb5d76; --deny-soft:rgba(251,93,118,.13);
  --crit:#fb5d76; --high:#ff9152; --med:#f4c14b; --low:#6dc2ff; --info:#8593a3;
  --r:10px;
  font-family:'Inter',system-ui,sans-serif; color:var(--tx);
  background:var(--ink-900); min-height:100vh; -webkit-font-smoothing:antialiased;
}
.rp-app *{box-sizing:border-box; margin:0; padding:0}
.rp-app ::-webkit-scrollbar{width:10px;height:10px}
.rp-app ::-webkit-scrollbar-thumb{background:var(--line-2);border-radius:20px;border:3px solid transparent;background-clip:content-box}
.rp-app ::-webkit-scrollbar-track{background:transparent}
.mono{font-family:'JetBrains Mono',monospace}
.disp{font-family:'Space Grotesk',sans-serif}

.rp-shell{display:grid;grid-template-columns:248px 1fr;min-height:100vh}

/* rail */
.rail{background:var(--ink-850);border-right:1px solid var(--line);display:flex;flex-direction:column;position:sticky;top:0;height:100vh}
.brand{display:flex;align-items:center;gap:11px;padding:20px 20px 18px}
.brand-mark{width:32px;height:32px;border-radius:9px;display:grid;place-items:center;background:linear-gradient(150deg,#1c2a3a,#0f1924);border:1px solid var(--auth-line);color:var(--auth);box-shadow:0 0 0 1px rgba(62,207,142,.05),0 6px 18px -8px rgba(62,207,142,.4)}
.brand-name{font-family:'Space Grotesk';font-weight:600;font-size:15px;letter-spacing:.2px}
.brand-sub{font-size:10.5px;color:var(--tx-faint);letter-spacing:1.5px;text-transform:uppercase;margin-top:1px}
.nav{padding:6px 12px;flex:1;overflow-y:auto}
.nav-label{font-size:10px;letter-spacing:1.4px;text-transform:uppercase;color:var(--tx-faint);padding:16px 10px 7px;font-weight:600}
.nav-item{display:flex;align-items:center;gap:11px;width:100%;padding:8.5px 11px;border-radius:8px;color:var(--tx-dim);font-size:13.5px;font-weight:450;border:none;background:none;cursor:pointer;text-align:left;transition:.13s;position:relative}
.nav-item:hover{background:var(--panel);color:var(--tx)}
.nav-item.on{background:var(--brand-soft);color:#cfe2fb;font-weight:500}
.nav-item.on::before{content:"";position:absolute;left:-12px;top:8px;bottom:8px;width:3px;border-radius:0 3px 3px 0;background:var(--brand)}
.nav-item .cnt{margin-left:auto;font-size:11px;color:var(--tx-faint);font-family:'JetBrains Mono'}
.nav-item.on .cnt{color:var(--brand)}
.nav-item.locked{opacity:.4;cursor:not-allowed}

.plane{margin:10px 12px 14px;border:1px solid var(--line);border-radius:var(--r);padding:12px;background:var(--ink-800)}
.plane-row{display:flex;align-items:center;gap:9px;font-size:11.5px;color:var(--tx-dim);padding:3px 0}
.plane-row b{color:var(--tx);font-weight:500;margin-left:auto;font-family:'JetBrains Mono';font-size:11px}
.pulse{width:7px;height:7px;border-radius:50%;flex:none}
.pulse.live{background:var(--auth);box-shadow:0 0 0 0 var(--auth);animation:pl 2.4s infinite}
.pulse.idle{background:var(--tx-faint)}
@keyframes pl{0%{box-shadow:0 0 0 0 rgba(62,207,142,.5)}70%{box-shadow:0 0 0 6px rgba(62,207,142,0)}100%{box-shadow:0 0 0 0 rgba(62,207,142,0)}}

/* main */
.main{display:flex;flex-direction:column;min-width:0}
.topbar{display:flex;align-items:center;gap:14px;padding:13px 26px;border-bottom:1px solid var(--line);background:rgba(15,22,32,.7);backdrop-filter:blur(8px);position:sticky;top:0;z-index:20}
.search{display:flex;align-items:center;gap:9px;background:var(--ink-800);border:1px solid var(--line);border-radius:9px;padding:8px 12px;width:320px;color:var(--tx-faint)}
.search input{background:none;border:none;outline:none;color:var(--tx);font-size:13px;width:100%;font-family:inherit}
.search input::placeholder{color:var(--tx-faint)}
.search kbd{font-family:'JetBrains Mono';font-size:10px;border:1px solid var(--line-2);border-radius:5px;padding:1px 5px;color:var(--tx-faint)}
.spacer{flex:1}
.tbtn{display:flex;align-items:center;gap:7px;background:var(--ink-800);border:1px solid var(--line);border-radius:9px;padding:7px 11px;color:var(--tx-dim);font-size:12.5px;cursor:pointer;transition:.13s;font-family:inherit}
.tbtn:hover{border-color:var(--line-2);color:var(--tx)}
.seg{display:flex;background:var(--ink-800);border:1px solid var(--line);border-radius:9px;padding:3px}
.seg button{border:none;background:none;color:var(--tx-faint);font-size:12px;padding:5px 11px;border-radius:6px;cursor:pointer;font-family:inherit;display:flex;align-items:center;gap:6px;transition:.13s}
.seg button.on{background:var(--panel-2);color:var(--tx)}
.avatar{width:32px;height:32px;border-radius:9px;background:linear-gradient(150deg,#243348,#172230);border:1px solid var(--line-2);display:grid;place-items:center;color:var(--tx-dim);cursor:pointer}

/* authorization context — the signature */
.authbar{display:flex;align-items:stretch;gap:0;margin:20px 26px 4px;border:1px solid var(--auth-line);border-radius:13px;background:linear-gradient(100deg,var(--auth-soft),rgba(62,207,142,.02) 60%),var(--ink-850);overflow:hidden}
.authbar.locked{border-color:var(--line-2);background:var(--ink-850)}
.auth-seal{display:flex;align-items:center;gap:13px;padding:16px 20px;border-right:1px solid var(--line)}
.auth-ring{width:42px;height:42px;border-radius:12px;display:grid;place-items:center;background:var(--auth-soft);border:1px solid var(--auth-line);color:var(--auth);flex:none}
.authbar.locked .auth-ring{background:var(--panel);border-color:var(--line-2);color:var(--tx-faint)}
.auth-seal .lbl{font-size:10px;letter-spacing:1.4px;text-transform:uppercase;color:var(--auth);font-weight:600}
.authbar.locked .auth-seal .lbl{color:var(--tx-faint)}
.auth-seal .nm{font-family:'Space Grotesk';font-size:15px;font-weight:600;margin-top:3px;display:flex;align-items:center;gap:9px}
.auth-meta{display:flex;flex:1;align-items:center}
.auth-cell{padding:12px 22px;border-right:1px solid var(--line)}
.auth-cell .k{font-size:10px;letter-spacing:1px;text-transform:uppercase;color:var(--tx-faint);font-weight:600}
.auth-cell .v{font-size:13px;margin-top:5px;color:var(--tx);font-family:'JetBrains Mono';display:flex;align-items:center;gap:7px}
.roe-pips{display:flex;gap:3px}
.roe-pips i{width:16px;height:5px;border-radius:3px;background:var(--line-2)}
.roe-pips i.fill{background:var(--high)}
.eng-switch{margin-left:auto;display:flex;align-items:center;gap:8px;padding:0 18px;color:var(--tx-dim);font-size:12.5px;cursor:pointer;align-self:stretch;border-left:1px solid var(--line)}
.eng-switch:hover{background:var(--panel);color:var(--tx)}

.content{padding:24px 26px 60px;overflow-y:auto}
.page-head{display:flex;align-items:flex-end;gap:16px;margin-bottom:22px}
.page-head h1{font-family:'Space Grotesk';font-size:24px;font-weight:600;letter-spacing:-.3px}
.page-head p{color:var(--tx-dim);font-size:13.5px;margin-top:5px}
.page-head .spacer{flex:1}

/* primitives */
.panel{background:var(--panel);border:1px solid var(--line);border-radius:13px}
.panel-h{display:flex;align-items:center;gap:10px;padding:15px 18px;border-bottom:1px solid var(--line)}
.panel-h h3{font-size:13.5px;font-weight:600;font-family:'Space Grotesk';letter-spacing:.1px}
.panel-h .sub{color:var(--tx-faint);font-size:12px}
.panel-h .spacer{flex:1}
.link{color:var(--brand);font-size:12px;display:inline-flex;align-items:center;gap:3px;cursor:pointer;background:none;border:none;font-family:inherit}
.link:hover{text-decoration:underline}

.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:18px}
.kpi{background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:17px 18px;position:relative;overflow:hidden}
.kpi .ic{width:34px;height:34px;border-radius:9px;display:grid;place-items:center;margin-bottom:14px}
.kpi .v{font-family:'Space Grotesk';font-size:27px;font-weight:600;letter-spacing:-.5px;line-height:1}
.kpi .k{color:var(--tx-dim);font-size:12.5px;margin-top:6px}
.kpi .d{position:absolute;top:16px;right:16px;font-size:11px;font-family:'JetBrains Mono';display:flex;align-items:center;gap:3px}
.up{color:var(--auth)} .dn{color:var(--deny)}

.grid2{display:grid;grid-template-columns:1.55fr 1fr;gap:16px}
.grid2b{display:grid;grid-template-columns:1fr 1fr;gap:16px}

/* table */
.tbl{width:100%;border-collapse:collapse}
.tbl th{text-align:left;font-size:10.5px;letter-spacing:.8px;text-transform:uppercase;color:var(--tx-faint);font-weight:600;padding:11px 18px;border-bottom:1px solid var(--line)}
.tbl td{padding:12px 18px;border-bottom:1px solid var(--line);font-size:13px}
.tbl tr:last-child td{border-bottom:none}
.tbl tr.row{cursor:pointer;transition:.1s}
.tbl tbody tr.row:hover{background:var(--panel-2)}
.idn{font-family:'JetBrains Mono';font-size:12.5px;color:var(--tx)}
.kindtag{display:inline-flex;align-items:center;gap:6px;font-size:11px;color:var(--tx-dim);background:var(--ink-800);border:1px solid var(--line);padding:3px 8px;border-radius:6px}

/* badges */
.badge{display:inline-flex;align-items:center;gap:6px;font-size:11px;font-weight:500;padding:3px 9px;border-radius:20px;letter-spacing:.2px}
.sev{display:inline-flex;align-items:center;gap:6px;font-size:11.5px;font-weight:600;padding:3px 9px;border-radius:6px}
.sev .d{width:6px;height:6px;border-radius:50%}
.dotline{display:inline-flex;align-items:center;gap:7px;font-size:12px;color:var(--tx-dim)}

.conf{display:flex;align-items:center;gap:9px}
.conf .bar{width:64px;height:5px;border-radius:3px;background:var(--ink-800);overflow:hidden}
.conf .bar i{display:block;height:100%;border-radius:3px;background:linear-gradient(90deg,var(--brand),var(--auth))}
.conf .n{font-family:'JetBrains Mono';font-size:11.5px;color:var(--tx-dim)}

/* change feed */
.feed{display:flex;flex-direction:column}
.fitem{display:flex;gap:14px;padding:14px 18px;border-bottom:1px solid var(--line)}
.fitem:last-child{border-bottom:none}
.ftag{font-size:9.5px;font-weight:700;letter-spacing:.8px;padding:3px 7px;border-radius:5px;height:fit-content;flex:none;margin-top:2px}
.t-new{color:var(--auth);background:var(--auth-soft)}
.t-chg{color:var(--low);background:rgba(109,194,255,.12)}
.t-rem{color:var(--deny);background:var(--deny-soft)}
.fitem .body{flex:1;min-width:0}
.fitem .ttl{font-size:13px;color:var(--tx)}
.fitem .ttl b{font-family:'JetBrains Mono';font-weight:500}
.fitem .mt{font-size:11.5px;color:var(--tx-faint);margin-top:4px;display:flex;gap:10px;align-items:center}

/* triage */
.tri{display:flex;gap:14px;padding:15px 18px;border-bottom:1px solid var(--line);align-items:center}
.tri:last-child{border-bottom:none}
.score{width:46px;height:46px;border-radius:11px;display:grid;place-items:center;font-family:'Space Grotesk';font-weight:700;font-size:17px;flex:none;border:1px solid}
.tri .meat{flex:1;min-width:0}
.tri .meat .h{font-size:13.5px;font-weight:500;display:flex;align-items:center;gap:8px}
.tri .meat .r{font-size:12px;color:var(--tx-dim);margin-top:4px}
.tri .meat .a{font-family:'JetBrains Mono';font-size:11.5px;color:var(--brand);margin-top:5px}

.btn{display:inline-flex;align-items:center;gap:7px;border:1px solid var(--line-2);background:var(--panel-2);color:var(--tx);font-size:12.5px;font-weight:500;padding:8px 13px;border-radius:9px;cursor:pointer;font-family:inherit;transition:.13s}
.btn:hover{border-color:var(--brand);color:#fff}
.btn.pri{background:var(--brand);border-color:var(--brand);color:#06121f}
.btn.pri:hover{filter:brightness(1.08)}
.btn.ghost{background:none}

.chips{display:flex;gap:8px;flex-wrap:wrap}
.chip{font-size:12px;color:var(--tx-dim);border:1px solid var(--line);background:var(--ink-800);padding:6px 12px;border-radius:8px;cursor:pointer;font-family:inherit;display:flex;align-items:center;gap:7px;transition:.13s}
.chip.on{border-color:var(--brand);color:var(--tx);background:var(--brand-soft)}
.chip:hover{color:var(--tx)}

/* drawer */
.scrim{position:fixed;inset:0;background:rgba(6,10,15,.55);backdrop-filter:blur(2px);z-index:40;animation:fade .15s}
.drawer{position:fixed;top:0;right:0;bottom:0;width:480px;max-width:94vw;background:var(--ink-850);border-left:1px solid var(--line-2);z-index:41;display:flex;flex-direction:column;animation:slide .22s cubic-bezier(.2,.8,.2,1);box-shadow:-30px 0 60px -30px rgba(0,0,0,.6)}
@keyframes slide{from{transform:translateX(30px);opacity:.4}to{transform:none;opacity:1}}
@keyframes fade{from{opacity:0}to{opacity:1}}
.drawer-h{display:flex;align-items:flex-start;gap:12px;padding:20px;border-bottom:1px solid var(--line)}
.drawer-h .x{margin-left:auto;background:none;border:1px solid var(--line);border-radius:8px;color:var(--tx-dim);width:30px;height:30px;display:grid;place-items:center;cursor:pointer}
.drawer-h .x:hover{color:var(--tx);border-color:var(--line-2)}
.drawer-b{padding:20px;overflow-y:auto;flex:1}
.dl{display:grid;grid-template-columns:120px 1fr;gap:10px 14px;font-size:13px}
.dl dt{color:var(--tx-faint)}
.dl dd{color:var(--tx);font-family:'JetBrains Mono';font-size:12.5px}
.obs{border-left:1px solid var(--line-2);margin-left:6px;padding-left:18px;margin-top:8px}
.obs .o{position:relative;padding:11px 0;border-bottom:1px solid var(--line)}
.obs .o:last-child{border-bottom:none}
.obs .o::before{content:"";position:absolute;left:-23px;top:15px;width:9px;height:9px;border-radius:50%;background:var(--ink-850);border:2px solid var(--brand)}
.section-t{font-size:11px;letter-spacing:1px;text-transform:uppercase;color:var(--tx-faint);font-weight:600;margin:22px 0 11px}

.empty{display:flex;flex-direction:column;align-items:center;justify-content:center;padding:64px 20px;text-align:center;color:var(--tx-faint)}
.empty .ic{width:46px;height:46px;border-radius:12px;border:1px solid var(--line-2);display:grid;place-items:center;margin-bottom:14px;color:var(--tx-dim)}
.empty h4{color:var(--tx);font-family:'Space Grotesk';font-size:15px;margin-bottom:6px}

.roe-panel{display:flex;align-items:center;gap:16px;padding:16px 18px}
.roe-track{display:flex;gap:6px}
.roe-track i{width:34px;height:8px;border-radius:4px;background:var(--line-2)}
.roe-track i.f{background:var(--high)}

@media(max-width:1080px){.kpis{grid-template-columns:1fr 1fr}.grid2,.grid2b{grid-template-columns:1fr}.auth-meta{display:none}.search{width:200px}}
@media(prefers-reduced-motion){.pulse.live{animation:none}.drawer{animation:none}}
`;

/* ================================ mock data ================================ */
const ENGAGEMENTS = [
  { id:"eng-2026-014", name:"Acme Corp — Q3 External", kind:"Client pentest", status:"Active",
    window:"01 Jul → 14 Jul 2026", roe:3, inc:7, exc:2, assets:184, findings:6,
    targets:[
      {d:"include",t:"DOMAIN",p:"*.acme.com"},{d:"include",t:"CIDR",p:"203.0.113.0/24"},
      {d:"include",t:"URL",p:"https://app.acme.com/*"},{d:"exclude",t:"DOMAIN",p:"payments.acme.com"},
      {d:"exclude",t:"DOMAIN",p:"*.staging.acme.com"}],
    roeText:"Aggressive · automated exploitation on · destructive off" },
  { id:"h1-globex", name:"Globex Public VDP", kind:"Bounty program", status:"Active",
    window:"Open-ended", roe:2, inc:4, exc:1, assets:96, findings:3,
    targets:[{d:"include",t:"WILDCARD",p:"*.globex.io"},{d:"include",t:"CIDR",p:"198.51.100.0/24"},
      {d:"exclude",t:"URL",p:"blog.globex.io"}],
    roeText:"Standard · automated validation on · destructive off" },
];

const ASSETS = [
  { id:1, kind:"subdomain", ic:Globe, idn:"api.acme.com", src:"crt.sh, censys", conf:.92, live:true, first:"2026-06-02", last:"2026-06-18",
    obs:[{s:"crt.sh",t:"2026-06-02 04:12",c:.6,a:"CN=api.acme.com"},{s:"censys",t:"2026-06-18 09:30",c:.8,a:"443/https · nginx"}] },
  { id:2, kind:"subdomain", ic:Globe, idn:"vpn-new.acme.com", src:"certstream", conf:.6, live:true, first:"2026-06-17", last:"2026-06-17",
    obs:[{s:"certstream",t:"2026-06-17 22:41",c:.6,a:"new CT entry · Let's Encrypt"}] },
  { id:3, kind:"service", ic:Server, idn:"203.0.113.42:8443", src:"nmap (active)", conf:.85, live:true, first:"2026-07-02", last:"2026-07-02",
    obs:[{s:"nmap",t:"2026-07-02 11:05",c:.85,a:"Apache 2.4.58 · TLS1.3"}] },
  { id:4, kind:"certificate", ic:FileBadge, idn:"sha256:9f2a…c41b", src:"censys", conf:.88, live:true, first:"2026-05-20", last:"2026-06-15",
    obs:[{s:"censys",t:"2026-06-15 03:00",c:.88,a:"SAN: acme.com, *.acme.com"}] },
  { id:5, kind:"endpoint", ic:ArrowUpRight, idn:"https://app.acme.com/admin", src:"httpx (active)", conf:.79, live:true, first:"2026-07-03", last:"2026-07-03",
    obs:[{s:"httpx",t:"2026-07-03 14:22",c:.79,a:"200 · login form detected"}] },
  { id:6, kind:"technology", ic:Cpu, idn:"GitLab 16.8.1", src:"correlation", conf:.71, live:true, first:"2026-07-02", last:"2026-07-02",
    obs:[{s:"correlation",t:"2026-07-02 11:40",c:.71,a:"banner + favicon hash"}] },
  { id:7, kind:"subdomain", ic:Globe, idn:"old.acme.com", src:"passivedns", conf:.55, live:false, first:"2025-11-01", last:"2026-05-30",
    obs:[{s:"passivedns",t:"2026-05-30 00:00",c:.55,a:"last seen · NXDOMAIN since"}] },
];

const CHANGES = [
  { tag:"NEW", cls:"t-new", t:"New subdomain appeared in CT logs", asset:"vpn-new.acme.com", src:"certstream", when:"6m ago", sig:88 },
  { tag:"NEW", cls:"t-new", t:"Admin login endpoint discovered", asset:"app.acme.com/admin", src:"httpx", when:"2h ago", sig:81 },
  { tag:"CHG", cls:"t-chg", t:"Service banner changed — version bump", asset:"203.0.113.42:8443", src:"nmap", when:"5h ago", sig:46 },
  { tag:"NEW", cls:"t-new", t:"Certificate added covering new host", asset:"sha256:9f2a…c41b", src:"censys", when:"1d ago", sig:34 },
  { tag:"REM", cls:"t-rem", t:"Host stopped resolving — marked not-live", asset:"old.acme.com", src:"passivedns", when:"2d ago", sig:22 },
];

const TRIAGE = [
  { sig:88, c:"crit", h:"Fresh VPN gateway, never assessed", r:"New subdomain on a sensitive keyword, surfaced 6 minutes ago. Likely a freshly-provisioned remote-access surface.", a:"vpn-new.acme.com" },
  { sig:81, c:"high", h:"Exposed admin interface", r:"Login form on an in-scope endpoint with no rate-limiting observed in passive headers.", a:"app.acme.com/admin" },
  { sig:71, c:"med", h:"Self-managed GitLab on known-vuln version", r:"GitLab 16.8.1 correlates to several CVEs in the feed. Confirm before reporting.", a:"203.0.113.42 · GitLab 16.8.1" },
];

const FINDINGS = [
  { id:"F-2026-031", sev:"Critical", c:"crit", t:"Unauthenticated admin panel access", a:"app.acme.com/admin", st:"Validated", when:"2h ago" },
  { id:"F-2026-029", sev:"High", c:"high", t:"GitLab RCE (CVE-2024-xxxx) — exploit confirmed", a:"203.0.113.42:8443", st:"Validated", when:"5h ago" },
  { id:"F-2026-028", sev:"High", c:"high", t:"Subdomain takeover via dangling CNAME", a:"promo.acme.com", st:"Reported", when:"1d ago" },
  { id:"F-2026-024", sev:"Medium", c:"med", t:"TLS 1.0 still enabled on edge", a:"203.0.113.42:8443", st:"Triaged", when:"2d ago" },
  { id:"F-2026-019", sev:"Low", c:"low", t:"Verbose server header discloses version", a:"api.acme.com", st:"Open", when:"3d ago" },
];

const REPORTS = [
  { id:"R-014-02", t:"Acme Q3 External — Interim", eng:"Acme Corp — Q3 External", when:"2026-07-04", findings:6, fmt:"PDF" },
  { id:"R-014-01", t:"Acme Q3 External — Recon Baseline", eng:"Acme Corp — Q3 External", when:"2026-07-01", findings:0, fmt:"PDF" },
  { id:"R-glx-01", t:"Globex VDP — Monthly Summary", eng:"Globex Public VDP", when:"2026-06-30", findings:3, fmt:"Markdown" },
];

const AUDIT = [
  { dec:"allow", act:"active_test.exploit", tgt:"203.0.113.42:8443", actor:"system:worker", reason:"in scope · RoE permits", when:"11:05:22" },
  { dec:"deny", act:"active_recon.scan", tgt:"payments.acme.com", actor:"system:worker", reason:"matches an exclusion (payments.acme.com)", when:"11:04:18" },
  { dec:"allow", act:"active_recon.httpx", tgt:"app.acme.com/admin", actor:"system:worker", reason:"in scope · within window", when:"14:22:01" },
  { dec:"deny", act:"active_recon.scan", tgt:"db.staging.acme.com", actor:"system:worker", reason:"matches an exclusion (*.staging.acme.com)", when:"09:51:40" },
  { dec:"deny", act:"active_test.exploit", tgt:"acme.com.attacker.net", actor:"system:worker", reason:"not within any authorized inclusion", when:"09:50:12" },
  { dec:"allow", act:"report.generate", tgt:"eng-2026-014", actor:"operator:lead", reason:"engagement active", when:"08:30:55" },
];

const SURFACE = [
  { d:"W-7", a:121, n:4 },{ d:"W-6", a:128, n:7 },{ d:"W-5", a:139, n:11 },{ d:"W-4", a:144, n:5 },
  { d:"W-3", a:158, n:14 },{ d:"W-2", a:170, n:12 },{ d:"W-1", a:179, n:9 },{ d:"Now", a:184, n:6 },
];
const SEVDIST = [
  { n:"Critical", v:1, c:"#fb5d76" },{ n:"High", v:2, c:"#ff9152" },
  { n:"Medium", v:1, c:"#f4c14b" },{ n:"Low", v:2, c:"#6dc2ff" },
];
const SEVC = { Critical:"#fb5d76", High:"#ff9152", Medium:"#f4c14b", Low:"#6dc2ff", Info:"#8593a3" };
const SCOREC = { crit:"#fb5d76", high:"#ff9152", med:"#f4c14b", low:"#6dc2ff" };

/* ================================ helpers ================================ */
const Sev = ({ s }) => (
  <span className="sev" style={{ color: SEVC[s], background: SEVC[s] + "1f" }}>
    <span className="d" style={{ background: SEVC[s] }} /> {s}
  </span>
);
const Conf = ({ v }) => (
  <span className="conf"><span className="bar"><i style={{ width: v * 100 + "%" }} /></span>
    <span className="n">{v.toFixed(2)}</span></span>
);

function ChartTip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div style={{ background:"#0c1420", border:"1px solid rgba(150,168,189,.22)", borderRadius:9, padding:"9px 12px", fontSize:12 }}>
      <div style={{ color:"#5f6f7e", fontSize:10, letterSpacing:1, textTransform:"uppercase", marginBottom:5 }}>{label}</div>
      {payload.map((p,i)=>(
        <div key={i} className="mono" style={{ color:p.color, fontSize:12 }}>
          {p.name==="a"?"Assets":"New"}: {p.value}
        </div>))}
    </div>
  );
}

/* ================================== app =================================== */
export default function App() {
  const [view, setView] = useState("overview");
  const [engId, setEngId] = useState("eng-2026-014");
  const [role, setRole] = useState("operator");
  const [asset, setAsset] = useState(null);
  const [engOpen, setEngOpen] = useState(null);
  const [cf, setCf] = useState("ALL");

  const eng = ENGAGEMENTS.find(e => e.id === engId);
  const isClient = role === "client";

  const NAV = [
    { id:"overview", label:"Overview", icon:LayoutDashboard },
    { id:"engagements", label:"Engagements", icon:Crosshair, cnt:ENGAGEMENTS.length, op:true },
    { id:"assets", label:"Asset surface", icon:Network, cnt:184 },
    { id:"changes", label:"Changes", icon:GitCompareArrows, cnt:5 },
    { id:"triage", label:"Triage queue", icon:ListChecks, cnt:3, op:true },
    { id:"findings", label:"Findings", icon:ShieldAlert, cnt:6 },
    { id:"reports", label:"Reports", icon:FileText },
    { id:"audit", label:"Audit log", icon:ScrollText, op:true },
  ];
  const visibleNav = NAV.filter(n => !(isClient && n.op));
  const filteredChanges = cf === "ALL" ? CHANGES : CHANGES.filter(c => c.tag === cf);

  return (
    <div className="rp-app">
      <style>{CSS}</style>
      <div className="rp-shell">

        {/* ---------------- rail ---------------- */}
        <aside className="rail">
          <div className="brand">
            <div className="brand-mark"><Radar size={18} /></div>
            <div>
              <div className="brand-name">Sentinel</div>
              <div className="brand-sub">Recon Platform</div>
            </div>
          </div>
          <nav className="nav">
            <div className="nav-label">Operations</div>
            {visibleNav.map(n => {
              const I = n.icon;
              return (
                <button key={n.id} className={"nav-item" + (view === n.id ? " on" : "")} onClick={() => setView(n.id)}>
                  <I size={16.5} /> {n.label}
                  {n.cnt != null && <span className="cnt">{n.cnt}</span>}
                </button>
              );
            })}
          </nav>
          <div className="plane">
            <div className="plane-row"><span className="pulse live" /> Passive plane <b>live</b></div>
            <div className="plane-row">
              <span className={"pulse " + (eng ? "live" : "idle")} /> Active plane
              <b style={{ color: eng ? "var(--auth)" : "var(--tx-faint)" }}>{eng ? "engaged" : "idle"}</b>
            </div>
          </div>
        </aside>

        {/* ---------------- main ---------------- */}
        <div className="main">
          <header className="topbar">
            <div className="search">
              <Search size={15} />
              <input placeholder="Search assets, findings, hosts…" />
              <kbd>⌘K</kbd>
            </div>
            <div className="spacer" />
            <div className="seg">
              <button className={role === "operator" ? "on" : ""} onClick={() => { setRole("operator"); }}>
                <SlidersHorizontal size={13} /> Operator
              </button>
              <button className={role === "client" ? "on" : ""} onClick={() => { setRole("client"); setView("overview"); }}>
                <Eye size={13} /> Client view
              </button>
            </div>
            <button className="tbtn"><Plus size={14} /> New engagement</button>
            <div className="avatar"><User size={16} /></div>
          </header>

          {/* authorization context — signature */}
          <AuthBar eng={eng} onSwitch={() => setView("engagements")} isClient={isClient} />

          <div className="content">
            {view === "overview" && <Overview eng={eng} isClient={isClient} onGo={setView} />}
            {view === "engagements" && !isClient && <Engagements onOpen={setEngOpen} activeId={engId} onSelect={setEngId} />}
            {view === "assets" && <Assets onOpen={setAsset} />}
            {view === "changes" && <Changes cf={cf} setCf={setCf} list={filteredChanges} />}
            {view === "triage" && !isClient && <Triage />}
            {view === "findings" && <Findings />}
            {view === "reports" && <Reports />}
            {view === "audit" && !isClient && <Audit />}
          </div>
        </div>
      </div>

      {/* drawers */}
      {asset && <AssetDrawer a={asset} onClose={() => setAsset(null)} />}
      {engOpen && <EngDrawer e={engOpen} onClose={() => setEngOpen(null)} />}
    </div>
  );
}

/* ============================ authorization bar ============================ */
function AuthBar({ eng, onSwitch, isClient }) {
  if (!eng) return (
    <div className="authbar locked">
      <div className="auth-seal">
        <div className="auth-ring"><Lock size={19} /></div>
        <div><div className="lbl">No engagement selected</div>
          <div className="nm">Active capability locked</div></div>
      </div>
    </div>
  );
  return (
    <div className="authbar">
      <div className="auth-seal">
        <div className="auth-ring"><ShieldCheck size={20} /></div>
        <div>
          <div className="lbl">Authorized engagement</div>
          <div className="nm">{eng.name}<span className="badge" style={{ color:"var(--auth)", background:"var(--auth-soft)" }}><Circle size={7} fill="currentColor" /> {eng.status}</span></div>
        </div>
      </div>
      <div className="auth-meta">
        <div className="auth-cell"><div className="k">Scope</div>
          <div className="v"><span style={{ color:"var(--auth)" }}>{eng.inc} in</span> · <span style={{ color:"var(--deny)" }}>{eng.exc} excluded</span></div></div>
        <div className="auth-cell"><div className="k">Window</div><div className="v">{eng.window}</div></div>
        <div className="auth-cell"><div className="k">Rules of engagement</div>
          <div className="v"><span className="roe-pips">{[0,1,2,3].map(i=><i key={i} className={i<eng.roe?"fill":""} />)}</span> L{eng.roe}</div></div>
        {!isClient && (
          <div className="eng-switch" onClick={onSwitch} role="button"><GitCompareArrows size={14} /> Switch <ChevronDown size={13} /></div>
        )}
      </div>
    </div>
  );
}

/* ================================ overview ================================ */
function Overview({ eng, isClient, onGo }) {
  return (
    <>
      <div className="page-head">
        <div><h1>Overview</h1><p>Live situational picture for {eng ? eng.name : "your engagements"}.</p></div>
      </div>

      <div className="kpis">
        <Kpi ic={Network} col="#5b9df0" v="184" k="Assets tracked" d="+12" up />
        <Kpi ic={Sparkles} col="#3ecf8e" v="6" k="New surface (7d)" d="+2" up />
        <Kpi ic={ShieldAlert} col="#fb5d76" v="6" k="Open findings" d="1 crit" />
        <Kpi ic={Activity} col="#f4c14b" v="2" k="Active engagements" />
      </div>

      <div className="grid2" style={{ marginBottom:16 }}>
        <div className="panel">
          <div className="panel-h"><Network size={15} color="#5b9df0" /><h3>Attack surface over time</h3>
            <span className="sub">· authorized scope</span><div className="spacer" />
            <span className="dotline"><Circle size={7} fill="#5b9df0" color="#5b9df0"/> Total</span>
            <span className="dotline" style={{ marginLeft:12 }}><Circle size={7} fill="#3ecf8e" color="#3ecf8e"/> New</span></div>
          <div style={{ padding:"16px 10px 10px", height:248 }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={SURFACE} margin={{ top:6, right:14, left:-18, bottom:0 }}>
                <defs>
                  <linearGradient id="ga" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#5b9df0" stopOpacity={.35}/><stop offset="100%" stopColor="#5b9df0" stopOpacity={0}/></linearGradient>
                  <linearGradient id="gn" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#3ecf8e" stopOpacity={.3}/><stop offset="100%" stopColor="#3ecf8e" stopOpacity={0}/></linearGradient>
                </defs>
                <CartesianGrid stroke="rgba(150,168,189,.08)" vertical={false} />
                <XAxis dataKey="d" stroke="#5f6f7e" fontSize={11} tickLine={false} axisLine={false} />
                <YAxis stroke="#5f6f7e" fontSize={11} tickLine={false} axisLine={false} />
                <Tooltip content={<ChartTip />} />
                <Area type="monotone" dataKey="a" stroke="#5b9df0" strokeWidth={2} fill="url(#ga)" />
                <Area type="monotone" dataKey="n" stroke="#3ecf8e" strokeWidth={2} fill="url(#gn)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="panel">
          <div className="panel-h"><ShieldAlert size={15} color="#fb5d76" /><h3>Findings by severity</h3></div>
          <div style={{ display:"flex", alignItems:"center", padding:"10px 8px", height:248 }}>
            <ResponsiveContainer width="55%" height="100%">
              <PieChart>
                <Pie data={SEVDIST} dataKey="v" nameKey="n" innerRadius={48} outerRadius={76} paddingAngle={3} stroke="none">
                  {SEVDIST.map((e,i)=><Cell key={i} fill={e.c} />)}
                </Pie>
                <Tooltip content={<ChartTip />} />
              </PieChart>
            </ResponsiveContainer>
            <div style={{ flex:1, paddingRight:8 }}>
              {SEVDIST.map(s=>(
                <div key={s.n} style={{ display:"flex", alignItems:"center", gap:9, padding:"7px 0", fontSize:13 }}>
                  <span style={{ width:8, height:8, borderRadius:2, background:s.c }} />
                  <span style={{ color:"var(--tx-dim)" }}>{s.n}</span>
                  <span className="mono" style={{ marginLeft:"auto", color:"var(--tx)" }}>{s.v}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      <div className="grid2">
        <div className="panel">
          <div className="panel-h"><GitCompareArrows size={15} color="#6dc2ff" /><h3>Recent changes</h3><div className="spacer" />
            <button className="link" onClick={()=>onGo("changes")}>Open feed <ChevronRight size={13} /></button></div>
          <div className="feed">
            {CHANGES.slice(0,4).map((c,i)=>(
              <div className="fitem" key={i}>
                <span className={"ftag "+c.cls}>{c.tag}</span>
                <div className="body"><div className="ttl">{c.t} · <b>{c.asset}</b></div>
                  <div className="mt"><span>{c.src}</span><Dot size={12} /><span>{c.when}</span></div></div>
              </div>
            ))}
          </div>
        </div>

        <div className="panel">
          <div className="panel-h"><ListChecks size={15} color="#f4c14b" /><h3>Top triage</h3><div className="spacer" />
            {!isClient && <button className="link" onClick={()=>onGo("triage")}>Triage queue <ChevronRight size={13} /></button>}</div>
          <div>
            {TRIAGE.slice(0,3).map((t,i)=>(
              <div className="tri" key={i}>
                <div className="score" style={{ color:SCOREC[t.c], borderColor:SCOREC[t.c]+"55", background:SCOREC[t.c]+"12" }}>{t.sig}</div>
                <div className="meat"><div className="h">{t.h}</div><div className="a mono">{t.a}</div></div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}
const Kpi = ({ ic:I, col, v, k, d, up }) => (
  <div className="kpi">
    <div className="ic" style={{ background:col+"1c", color:col }}><I size={18} /></div>
    {d && <div className={"d "+(up?"up":"dn")}>{up&&<ArrowUpRight size={12} />}{d}</div>}
    <div className="v">{v}</div><div className="k">{k}</div>
  </div>
);

/* ============================== engagements =============================== */
function Engagements({ onOpen, activeId, onSelect }) {
  return (
    <>
      <div className="page-head"><div><h1>Engagements</h1><p>Each engagement binds active capability to an authorized scope and a Rules-of-Engagement level.</p></div>
        <div className="spacer" /><button className="btn pri"><Plus size={15} /> New engagement</button></div>
      <div className="panel">
        <table className="tbl">
          <thead><tr><th>Engagement</th><th>Type</th><th>Scope</th><th>RoE</th><th>Window</th><th>Findings</th><th></th></tr></thead>
          <tbody>
            {ENGAGEMENTS.map(e=>(
              <tr className="row" key={e.id} onClick={()=>onOpen(e)}>
                <td><div style={{ display:"flex", alignItems:"center", gap:10 }}>
                  <span className="pulse live" />
                  <div><div style={{ fontWeight:500 }}>{e.name}</div><div className="mono" style={{ fontSize:11, color:"var(--tx-faint)", marginTop:2 }}>{e.id}</div></div>
                </div></td>
                <td><span className="kindtag">{e.kind==="Bounty program"?<Crosshair size={12}/>:<ShieldCheck size={12}/>}{e.kind}</span></td>
                <td className="mono" style={{ fontSize:12 }}><span style={{ color:"var(--auth)" }}>{e.inc}</span> / <span style={{ color:"var(--deny)" }}>{e.exc}</span></td>
                <td><span className="roe-pips" style={{ display:"inline-flex" }}>{[0,1,2,3].map(i=><i key={i} className={i<e.roe?"fill":""} />)}</span></td>
                <td style={{ color:"var(--tx-dim)", fontSize:12.5 }}>{e.window}</td>
                <td className="mono">{e.findings}</td>
                <td style={{ textAlign:"right" }}>
                  {activeId===e.id
                    ? <span className="badge" style={{ color:"var(--auth)", background:"var(--auth-soft)" }}>Selected</span>
                    : <button className="btn ghost" onClick={(ev)=>{ev.stopPropagation();onSelect(e.id);}}>Select</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/* ================================= assets ================================= */
function Assets({ onOpen }) {
  const [k, setK] = useState("all");
  const kinds = ["all","subdomain","service","endpoint","certificate","technology"];
  const list = k==="all"?ASSETS:ASSETS.filter(a=>a.kind===k);
  return (
    <>
      <div className="page-head"><div><h1>Asset surface</h1><p>The living, append-only model of authorized attack surface. Every value carries source provenance.</p></div></div>
      <div className="chips" style={{ marginBottom:16 }}>
        {kinds.map(x=><button key={x} className={"chip"+(k===x?" on":"")} onClick={()=>setK(x)}>{x==="all"?<Filter size={13}/>:null}{x[0].toUpperCase()+x.slice(1)}</button>)}
      </div>
      <div className="panel">
        <table className="tbl">
          <thead><tr><th>Identifier</th><th>Kind</th><th>Sources</th><th>Confidence</th><th>First seen</th><th>Last seen</th><th>Live</th></tr></thead>
          <tbody>
            {list.map(a=>{ const I=a.ic; return (
              <tr className="row" key={a.id} onClick={()=>onOpen(a)}>
                <td><span className="idn">{a.idn}</span></td>
                <td><span className="kindtag"><I size={12} />{a.kind}</span></td>
                <td style={{ color:"var(--tx-dim)", fontSize:12 }}>{a.src}</td>
                <td><Conf v={a.conf} /></td>
                <td className="mono" style={{ fontSize:11.5, color:"var(--tx-dim)" }}>{a.first}</td>
                <td className="mono" style={{ fontSize:11.5, color:"var(--tx-dim)" }}>{a.last}</td>
                <td>{a.live
                  ? <span className="dotline"><Circle size={7} fill="#3ecf8e" color="#3ecf8e" /> live</span>
                  : <span className="dotline" style={{ color:"var(--tx-faint)" }}><Circle size={7} fill="#5f6f7e" color="#5f6f7e" /> gone</span>}</td>
              </tr>
            );})}
          </tbody>
        </table>
      </div>
    </>
  );
}

/* ================================ changes ================================= */
function Changes({ cf, setCf, list }) {
  const opts = [["ALL","All"],["NEW","New"],["CHG","Changed"],["REM","Removed"]];
  return (
    <>
      <div className="page-head"><div><h1>Changes</h1><p>Speed-to-know. What entered, shifted, or left your authorized surface — derived from observation history.</p></div></div>
      <div className="chips" style={{ marginBottom:16 }}>
        {opts.map(([v,l])=><button key={v} className={"chip"+(cf===v?" on":"")} onClick={()=>setCf(v)}>{l}</button>)}
      </div>
      <div className="panel">
        {list.length?(
          <div className="feed">
            {list.map((c,i)=>(
              <div className="fitem" key={i}>
                <span className={"ftag "+c.cls}>{c.tag}</span>
                <div className="body"><div className="ttl">{c.t} · <b>{c.asset}</b></div>
                  <div className="mt"><span>via {c.src}</span><Dot size={12} /><span>{c.when}</span><Dot size={12} /><span>signal {c.sig}</span></div></div>
                <ChevronRight size={16} color="#5f6f7e" style={{ alignSelf:"center" }} />
              </div>
            ))}
          </div>
        ):<Empty icon={GitCompareArrows} h="No changes of this type" p="Nothing has matched this filter in the current window." />}
      </div>
    </>
  );
}

/* ================================= triage ================================= */
function Triage() {
  return (
    <>
      <div className="page-head"><div><h1>Triage queue</h1><p>Signals ranked by interestingness, so you look at what matters first.</p></div></div>
      <div className="panel">
        {TRIAGE.map((t,i)=>(
          <div className="tri" key={i} style={{ padding:"18px" }}>
            <div className="score" style={{ color:SCOREC[t.c], borderColor:SCOREC[t.c]+"55", background:SCOREC[t.c]+"12" }}>{t.sig}</div>
            <div className="meat">
              <div className="h">{t.h}</div>
              <div className="r">{t.r}</div>
              <div className="a mono">{t.a}</div>
            </div>
            <div style={{ display:"flex", gap:8 }}>
              <button className="btn ghost">Dismiss</button>
              <button className="btn">Investigate <ArrowUpRight size={14} /></button>
            </div>
          </div>
        ))}
      </div>
    </>
  );
}

/* ================================ findings ================================ */
function Findings() {
  const [sev, setSev] = useState("all");
  const opts = ["all","Critical","High","Medium","Low"];
  const list = sev==="all"?FINDINGS:FINDINGS.filter(f=>f.sev===sev);
  return (
    <>
      <div className="page-head"><div><h1>Findings</h1><p>Confirmed, evidence-backed issues across the engagement.</p></div></div>
      <div className="chips" style={{ marginBottom:16 }}>
        {opts.map(o=><button key={o} className={"chip"+(sev===o?" on":"")} onClick={()=>setSev(o)}>{o==="all"?"All severities":o}</button>)}
      </div>
      <div className="panel">
        <table className="tbl">
          <thead><tr><th>ID</th><th>Severity</th><th>Finding</th><th>Asset</th><th>Status</th><th>Found</th></tr></thead>
          <tbody>
            {list.map(f=>(
              <tr className="row" key={f.id}>
                <td className="mono" style={{ fontSize:12, color:"var(--tx-dim)" }}>{f.id}</td>
                <td><Sev s={f.sev} /></td>
                <td style={{ fontWeight:450 }}>{f.t}</td>
                <td className="idn" style={{ fontSize:12 }}>{f.a}</td>
                <td><span className="badge" style={{ color:"var(--tx-dim)", background:"var(--ink-800)", border:"1px solid var(--line)" }}>
                  {f.st==="Validated"&&<CircleCheck size={12} color="#3ecf8e" />}{f.st}</span></td>
                <td style={{ color:"var(--tx-faint)", fontSize:12 }}>{f.when}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/* ================================ reports ================================= */
function Reports() {
  return (
    <>
      <div className="page-head"><div><h1>Reports</h1><p>Client- and program-ready deliverables generated from findings and evidence.</p></div>
        <div className="spacer" /><button className="btn pri"><Plus size={15} /> Generate report</button></div>
      <div className="grid2b">
        {REPORTS.map(r=>(
          <div className="panel" key={r.id} style={{ padding:18, display:"flex", gap:14, alignItems:"flex-start" }}>
            <div style={{ width:40, height:40, borderRadius:10, background:"var(--brand-soft)", color:"var(--brand)", display:"grid", placeItems:"center", flex:"none" }}><FileText size={19} /></div>
            <div style={{ flex:1 }}>
              <div style={{ fontWeight:500, fontSize:14 }}>{r.t}</div>
              <div style={{ color:"var(--tx-faint)", fontSize:12, marginTop:4 }}>{r.eng}</div>
              <div className="mt" style={{ display:"flex", gap:10, alignItems:"center", marginTop:10, color:"var(--tx-dim)", fontSize:12 }}>
                <span className="mono">{r.when}</span><Dot size={12} /><span>{r.findings} findings</span><Dot size={12} /><span className="badge" style={{ color:"var(--tx-dim)", background:"var(--ink-800)", border:"1px solid var(--line)" }}>{r.fmt}</span>
              </div>
            </div>
            <button className="btn ghost">Open</button>
          </div>
        ))}
      </div>
    </>
  );
}

/* ================================== audit ================================= */
function Audit() {
  return (
    <>
      <div className="page-head"><div><h1>Audit log</h1><p>Append-only record of every scope decision. This is the evidence that each action was authorized.</p></div>
        <div className="spacer" /><span className="badge" style={{ color:"var(--auth)", background:"var(--auth-soft)" }}><Lock size={12} /> Immutable · WORM-backed</span></div>
      <div className="panel">
        <table className="tbl">
          <thead><tr><th>Decision</th><th>Action</th><th>Target</th><th>Reason</th><th>Actor</th><th>Time</th></tr></thead>
          <tbody>
            {AUDIT.map((a,i)=>(
              <tr key={i} style={a.dec==="deny"?{ background:"rgba(251,93,118,.045)" }:null}>
                <td>{a.dec==="allow"
                  ? <span className="badge" style={{ color:"var(--auth)", background:"var(--auth-soft)" }}><CircleCheck size={12} /> allow</span>
                  : <span className="badge" style={{ color:"var(--deny)", background:"var(--deny-soft)" }}><CircleSlash size={12} /> deny</span>}</td>
                <td className="mono" style={{ fontSize:12 }}>{a.act}</td>
                <td className="idn" style={{ fontSize:12 }}>{a.tgt}</td>
                <td style={{ color:"var(--tx-dim)", fontSize:12.5 }}>{a.reason}</td>
                <td className="mono" style={{ fontSize:11.5, color:"var(--tx-faint)" }}>{a.actor}</td>
                <td className="mono" style={{ fontSize:11.5, color:"var(--tx-faint)" }}>{a.when}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/* ================================ drawers ================================= */
function AssetDrawer({ a, onClose }) {
  const I = a.ic;
  return (
    <>
      <div className="scrim" onClick={onClose} />
      <div className="drawer">
        <div className="drawer-h">
          <div style={{ width:38, height:38, borderRadius:10, background:"var(--brand-soft)", color:"var(--brand)", display:"grid", placeItems:"center", flex:"none" }}><I size={19} /></div>
          <div><div className="idn" style={{ fontSize:14 }}>{a.idn}</div>
            <div style={{ color:"var(--tx-faint)", fontSize:12, marginTop:3 }}>{a.kind}</div></div>
          <button className="x" onClick={onClose}><X size={16} /></button>
        </div>
        <div className="drawer-b">
          <dl className="dl">
            <dt>Confidence</dt><dd><Conf v={a.conf} /></dd>
            <dt>Live</dt><dd>{a.live?<span style={{ color:"var(--auth)" }}>yes</span>:<span style={{ color:"var(--tx-faint)" }}>no</span>}</dd>
            <dt>First seen</dt><dd>{a.first}</dd>
            <dt>Last seen</dt><dd>{a.last}</dd>
            <dt>Sources</dt><dd>{a.src}</dd>
          </dl>
          <div className="section-t">Observation history · append-only</div>
          <div className="obs">
            {a.obs.map((o,i)=>(
              <div className="o" key={i}>
                <div style={{ display:"flex", alignItems:"center", gap:8 }}>
                  <span className="mono" style={{ fontSize:12, color:"var(--brand)" }}>{o.s}</span>
                  <span style={{ marginLeft:"auto", fontSize:11 }} className="mono">conf {o.c.toFixed(2)}</span>
                </div>
                <div style={{ fontSize:12.5, color:"var(--tx)", marginTop:5 }} className="mono">{o.a}</div>
                <div style={{ fontSize:11, color:"var(--tx-faint)", marginTop:4 }} className="mono">{o.t}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}

function EngDrawer({ e, onClose }) {
  return (
    <>
      <div className="scrim" onClick={onClose} />
      <div className="drawer">
        <div className="drawer-h">
          <div className="auth-ring" style={{ width:38, height:38 }}><ShieldCheck size={19} /></div>
          <div><div style={{ fontFamily:"'Space Grotesk'", fontWeight:600, fontSize:15 }}>{e.name}</div>
            <div className="mono" style={{ color:"var(--tx-faint)", fontSize:11.5, marginTop:3 }}>{e.id}</div></div>
          <button className="x" onClick={onClose}><X size={16} /></button>
        </div>
        <div className="drawer-b">
          <dl className="dl">
            <dt>Type</dt><dd>{e.kind}</dd><dt>Status</dt><dd style={{ color:"var(--auth)" }}>{e.status}</dd>
            <dt>Window</dt><dd>{e.window}</dd><dt>Assets</dt><dd>{e.assets}</dd>
          </dl>

          <div className="section-t">Rules of engagement</div>
          <div className="panel"><div className="roe-panel">
            <div className="roe-track">{[0,1,2,3].map(i=><i key={i} className={i<e.roe?"f":""} />)}</div>
            <div style={{ fontSize:12.5, color:"var(--tx-dim)" }}>Level {e.roe} · {e.roeText}</div>
          </div></div>

          <div className="section-t">Authorized scope</div>
          <div className="panel">
            {e.targets.map((t,i)=>(
              <div key={i} style={{ display:"flex", alignItems:"center", gap:11, padding:"11px 16px", borderBottom:i<e.targets.length-1?"1px solid var(--line)":"none" }}>
                {t.d==="include"
                  ? <Plus size={15} color="#3ecf8e" />
                  : <Minus size={15} color="#fb5d76" />}
                <span className="idn" style={{ fontSize:12.5 }}>{t.p}</span>
                <span className="kindtag" style={{ marginLeft:"auto" }}>{t.t}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}

/* ================================= empty ================================== */
const Empty = ({ icon:I, h, p }) => (
  <div className="empty"><div className="ic"><I size={22} /></div><h4>{h}</h4><p style={{ maxWidth:320, fontSize:13 }}>{p}</p></div>
);
