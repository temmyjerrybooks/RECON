const __vite__mapDeps=(i,m=__vite__mapDeps,d=(m.f||(m.f=["assets/Overview-DhEaFUOR.js","assets/react-DVO1Rx7y.js","assets/sparkles-D51P1P1R.js","assets/recharts-B8Yewi5b.js","assets/dot-BnzllJfQ.js","assets/Engagements-Bljf2Wsn.js","assets/Assets-DWXvg2m0.js","assets/Changes-DXQbYLPD.js","assets/Triage-B0KVGc0t.js","assets/Findings-CsPrBYFJ.js","assets/Reports-BHypMm4P.js","assets/Audit-D8oG51fS.js"])))=>i.map(i=>d[i]);
var T=Object.defineProperty;var V=(s,t,a)=>t in s?T(s,t,{enumerable:!0,configurable:!0,writable:!0,value:a}):s[t]=a;var b=(s,t,a)=>V(s,typeof t!="symbol"?t+"":t,a);import{r as c,j as e,u as _,N as q,B as D,a as $,b as y,d as R,O as H,e as B}from"./react-DVO1Rx7y.js";(function(){const t=document.createElement("link").relList;if(t&&t.supports&&t.supports("modulepreload"))return;for(const r of document.querySelectorAll('link[rel="modulepreload"]'))i(r);new MutationObserver(r=>{for(const n of r)if(n.type==="childList")for(const l of n.addedNodes)l.tagName==="LINK"&&l.rel==="modulepreload"&&i(l)}).observe(document,{childList:!0,subtree:!0});function a(r){const n={};return r.integrity&&(n.integrity=r.integrity),r.referrerPolicy&&(n.referrerPolicy=r.referrerPolicy),r.crossOrigin==="use-credentials"?n.credentials="include":r.crossOrigin==="anonymous"?n.credentials="omit":n.credentials="same-origin",n}function i(r){if(r.ep)return;r.ep=!0;const n=a(r);fetch(r.href,n)}})();const F="modulepreload",G=function(s){return"/"+s},C={},v=function(t,a,i){let r=Promise.resolve();if(a&&a.length>0){document.getElementsByTagName("link");const l=document.querySelector("meta[property=csp-nonce]"),o=(l==null?void 0:l.nonce)||(l==null?void 0:l.getAttribute("nonce"));r=Promise.allSettled(a.map(u=>{if(u=G(u),u in C)return;C[u]=!0;const x=u.endsWith(".css"),m=x?'[rel="stylesheet"]':"";if(document.querySelector(`link[href="${u}"]${m}`))return;const d=document.createElement("link");if(d.rel=x?"stylesheet":F,x||(d.as="script"),d.crossOrigin="",d.href=u,o&&d.setAttribute("nonce",o),document.head.appendChild(d),x)return new Promise((p,j)=>{d.addEventListener("load",p),d.addEventListener("error",()=>j(new Error(`Unable to preload CSS for ${u}`)))})}))}function n(l){const o=new Event("vite:preloadError",{cancelable:!0});if(o.payload=l,window.dispatchEvent(o),!o.defaultPrevented)throw l}return r.then(l=>{for(const o of l||[])o.status==="rejected"&&n(o.reason);return t().catch(n)})};/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const K=s=>s.replace(/([a-z0-9])([A-Z])/g,"$1-$2").toLowerCase(),O=(...s)=>s.filter((t,a,i)=>!!t&&t.trim()!==""&&i.indexOf(t)===a).join(" ").trim();/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */var U={xmlns:"http://www.w3.org/2000/svg",width:24,height:24,viewBox:"0 0 24 24",fill:"none",stroke:"currentColor",strokeWidth:2,strokeLinecap:"round",strokeLinejoin:"round"};/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const W=c.forwardRef(({color:s="currentColor",size:t=24,strokeWidth:a=2,absoluteStrokeWidth:i,className:r="",children:n,iconNode:l,...o},u)=>c.createElement("svg",{ref:u,...U,width:t,height:t,stroke:s,strokeWidth:i?Number(a)*24/Number(t):a,className:O("lucide",r),...o},[...l.map(([x,m])=>c.createElement(x,m)),...Array.isArray(n)?n:[n]]));/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const h=(s,t)=>{const a=c.forwardRef(({className:i,...r},n)=>c.createElement(W,{ref:n,iconNode:t,className:O(`lucide-${K(s)}`,i),...r}));return a.displayName=`${s}`,a};/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const Y=h("ChevronDown",[["path",{d:"m6 9 6 6 6-6",key:"qrunsl"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const X=h("Circle",[["circle",{cx:"12",cy:"12",r:"10",key:"1mglay"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const J=h("Crosshair",[["circle",{cx:"12",cy:"12",r:"10",key:"1mglay"}],["line",{x1:"22",x2:"18",y1:"12",y2:"12",key:"l9bcsi"}],["line",{x1:"6",x2:"2",y1:"12",y2:"12",key:"13hhkx"}],["line",{x1:"12",x2:"12",y1:"6",y2:"2",key:"10w3f3"}],["line",{x1:"12",x2:"12",y1:"22",y2:"18",key:"15g9kq"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const Z=h("Eye",[["path",{d:"M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0",key:"1nclc0"}],["circle",{cx:"12",cy:"12",r:"3",key:"1v7zrd"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const L=h("GitCompareArrows",[["circle",{cx:"5",cy:"6",r:"3",key:"1qnov2"}],["path",{d:"M12 6h5a2 2 0 0 1 2 2v7",key:"1yj91y"}],["path",{d:"m15 9-3-3 3-3",key:"1lwv8l"}],["circle",{cx:"19",cy:"18",r:"3",key:"1qljk2"}],["path",{d:"M12 18H7a2 2 0 0 1-2-2V9",key:"16sdep"}],["path",{d:"m9 15 3 3-3 3",key:"1m3kbl"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const Q=h("LayoutDashboard",[["rect",{width:"7",height:"9",x:"3",y:"3",rx:"1",key:"10lvy0"}],["rect",{width:"7",height:"5",x:"14",y:"3",rx:"1",key:"16une8"}],["rect",{width:"7",height:"9",x:"14",y:"12",rx:"1",key:"1hutg5"}],["rect",{width:"7",height:"5",x:"3",y:"16",rx:"1",key:"ldoo1y"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const ee=h("ListChecks",[["path",{d:"m3 17 2 2 4-4",key:"1jhpwq"}],["path",{d:"m3 7 2 2 4-4",key:"1obspn"}],["path",{d:"M13 6h8",key:"15sg57"}],["path",{d:"M13 12h8",key:"h98zly"}],["path",{d:"M13 18h8",key:"oe0vm4"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const se=h("Lock",[["rect",{width:"18",height:"11",x:"3",y:"11",rx:"2",ry:"2",key:"1w4ew1"}],["path",{d:"M7 11V7a5 5 0 0 1 10 0v4",key:"fwvmzm"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const te=h("Menu",[["line",{x1:"4",x2:"20",y1:"12",y2:"12",key:"1e0a9i"}],["line",{x1:"4",x2:"20",y1:"6",y2:"6",key:"1owob3"}],["line",{x1:"4",x2:"20",y1:"18",y2:"18",key:"yk5zj1"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const re=h("Network",[["rect",{x:"16",y:"16",width:"6",height:"6",rx:"1",key:"4q2zg0"}],["rect",{x:"2",y:"16",width:"6",height:"6",rx:"1",key:"8cvhb9"}],["rect",{x:"9",y:"2",width:"6",height:"6",rx:"1",key:"1egb70"}],["path",{d:"M5 16v-3a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v3",key:"1jsf9p"}],["path",{d:"M12 12V8",key:"2874zd"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const ae=h("Plus",[["path",{d:"M5 12h14",key:"1ays0h"}],["path",{d:"M12 5v14",key:"s699le"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const ne=h("Radar",[["path",{d:"M19.07 4.93A10 10 0 0 0 6.99 3.34",key:"z3du51"}],["path",{d:"M4 6h.01",key:"oypzma"}],["path",{d:"M2.29 9.62A10 10 0 1 0 21.31 8.35",key:"qzzz0"}],["path",{d:"M16.24 7.76A6 6 0 1 0 8.23 16.67",key:"1yjesh"}],["path",{d:"M12 18h.01",key:"mhygvu"}],["path",{d:"M17.99 11.66A6 6 0 0 1 15.77 16.67",key:"1u2y91"}],["circle",{cx:"12",cy:"12",r:"2",key:"1c9p78"}],["path",{d:"m13.41 10.59 5.66-5.66",key:"mhq4k0"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const ie=h("RefreshCw",[["path",{d:"M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8",key:"v9h5vc"}],["path",{d:"M21 3v5h-5",key:"1q7to0"}],["path",{d:"M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16",key:"3uifl3"}],["path",{d:"M8 16H3v5",key:"1cv678"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const S=h("ScrollText",[["path",{d:"M15 12h-5",key:"r7krc0"}],["path",{d:"M15 8h-5",key:"1khuty"}],["path",{d:"M19 17V5a2 2 0 0 0-2-2H4",key:"zz82l3"}],["path",{d:"M8 21h12a2 2 0 0 0 2-2v-1a1 1 0 0 0-1-1H11a1 1 0 0 0-1 1v1a2 2 0 1 1-4 0V5a2 2 0 1 0-4 0v2a1 1 0 0 0 1 1h3",key:"1ph1d7"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const le=h("Search",[["circle",{cx:"11",cy:"11",r:"8",key:"4ej97u"}],["path",{d:"m21 21-4.3-4.3",key:"1qie3q"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const ce=h("ShieldAlert",[["path",{d:"M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z",key:"oel41y"}],["path",{d:"M12 8v4",key:"1got3b"}],["path",{d:"M12 16h.01",key:"1drbdi"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const oe=h("ShieldCheck",[["path",{d:"M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z",key:"oel41y"}],["path",{d:"m9 12 2 2 4-4",key:"dzmm74"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const de=h("SlidersHorizontal",[["line",{x1:"21",x2:"14",y1:"4",y2:"4",key:"obuewd"}],["line",{x1:"10",x2:"3",y1:"4",y2:"4",key:"1q6298"}],["line",{x1:"21",x2:"12",y1:"12",y2:"12",key:"1iu8h1"}],["line",{x1:"8",x2:"3",y1:"12",y2:"12",key:"ntss68"}],["line",{x1:"21",x2:"16",y1:"20",y2:"20",key:"14d8ph"}],["line",{x1:"12",x2:"3",y1:"20",y2:"20",key:"m0wm8r"}],["line",{x1:"14",x2:"14",y1:"2",y2:"6",key:"14e1ph"}],["line",{x1:"8",x2:"8",y1:"10",y2:"14",key:"1i6ji0"}],["line",{x1:"16",x2:"16",y1:"18",y2:"22",key:"1lctlv"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const he=h("TriangleAlert",[["path",{d:"m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3",key:"wmoenq"}],["path",{d:"M12 9v4",key:"juzpu7"}],["path",{d:"M12 17h.01",key:"p32p05"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const ue=h("User",[["path",{d:"M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2",key:"975kel"}],["circle",{cx:"12",cy:"7",r:"4",key:"17ys0d"}]]);/**
 * @license lucide-react v0.468.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const xe=h("X",[["path",{d:"M18 6 6 18",key:"1bl5f8"}],["path",{d:"m6 6 12 12",key:"d8bk6v"}]]),me="".replace(/\/$/,"");class g extends Error{constructor(a,i,r=""){super(i);b(this,"status");b(this,"hint");this.name="ApiError",this.status=a,this.hint=r}}function A(s){switch(s){case 401:return"Your session is not authenticated. Sign in again.";case 403:return"Your role is not authorized for this data. Switch to an account that is.";case 404:return"The requested resource does not exist or is outside your scope.";case 0:return"Could not reach the API. Check that the backend is running and VITE_API_BASE is correct.";default:return s>=500?"The server failed to handle the request. Check the API logs.":"Unexpected response from the API."}}async function M(s,t={}){const a=new Headers(t.headers);a.set("Accept","application/json");let i;try{i=await fetch(`${me}${s}`,{...t,headers:a,credentials:"include"})}catch{throw new g(0,"Network request failed",A(0))}if(!i.ok){let r=i.statusText;try{const n=await i.json();r=(n==null?void 0:n.detail)??r}catch{}throw new g(i.status,String(r),A(i.status))}if(i.status!==204)return await i.json()}const ye=(s,t)=>M(s,{method:"GET",signal:t}),Pe=(s,t)=>M(s,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(t)});function P(s,t=[]){const[a,i]=c.useState(null),[r,n]=c.useState(null),[l,o]=c.useState(s!==null),[u,x]=c.useState(0),m=c.useRef(0),d=c.useCallback(()=>x(p=>p+1),[]);return c.useEffect(()=>{const p=++m.current,j=()=>p===m.current;if(s===null){i(null),n(null),o(!1);return}const k=new AbortController;return o(!0),n(null),ye(s,k.signal).then(f=>{j()&&(i(f),n(null),o(!1))}).catch(f=>{!j()||k.signal.aborted||(n(f instanceof g?f:new g(0,String(f))),o(!1))}),()=>{m.current++,k.abort()}},[s,u,...t]),{data:a,error:r,loading:l,reload:d}}const I=c.createContext(null);function E(){const s=c.useContext(I);if(!s)throw new Error("useSession must be used within <SessionProvider>");return s}function pe({children:s}){const t=P("/api/session/me"),[a,i]=c.useState(null),[r,n]=c.useState(void 0),l=c.useCallback(x=>i(x),[]),o=c.useCallback(x=>n(x),[]),u=c.useMemo(()=>{if(!t.data)return null;const x=t.data,m=x.role==="operator",d=a&&(a==="client"||m)?a:x.role,p=r===void 0?x.engagement_id:r;return{principal:x,viewRole:d,canBeOperator:m,setViewRole:l,engagementId:p,setEngagementId:o}},[t.data,a,r,l,o]);return t.loading?e.jsx(z,{text:"Establishing session…"}):t.error||!u?e.jsx(z,{error:!0,text:t.error?`${t.error.message} — ${t.error.hint}`:"No active session."}):e.jsx(I.Provider,{value:u,children:s})}function z({text:s,error:t}){return e.jsx("div",{className:"rp-app",children:e.jsx("div",{style:{minHeight:"100vh",display:"grid",placeItems:"center"},children:e.jsxs("div",{className:"state"+(t?" err":""),style:{padding:0},children:[e.jsx("h4",{className:"disp",children:t?"Session error":"Sentinel"}),e.jsx("p",{style:{maxWidth:360,fontSize:13},children:s})]})})})}function ve(){const{engagementId:s,viewRole:t}=E(),a=_(),i=P(s?`/api/engagements/${s}`:null,[s]),r=i.data;if(!s||i.error||!r)return e.jsx("div",{className:"authbar locked",children:e.jsxs("div",{className:"auth-seal",children:[e.jsx("div",{className:"auth-ring",children:e.jsx(se,{size:19})}),e.jsxs("div",{children:[e.jsx("div",{className:"lbl",children:"No engagement selected"}),e.jsx("div",{className:"nm disp",children:"Active capability locked"})]})]})});const n=[0,1,2,3];return e.jsxs("div",{className:"authbar",children:[e.jsxs("div",{className:"auth-seal",children:[e.jsx("div",{className:"auth-ring",children:e.jsx(oe,{size:20})}),e.jsxs("div",{children:[e.jsx("div",{className:"lbl",children:"Authorized engagement"}),e.jsxs("div",{className:"nm disp",children:[r.name,e.jsxs("span",{className:"badge",style:{color:"var(--auth)",background:"var(--auth-soft)"},children:[e.jsx(X,{size:7,fill:"currentColor"})," ",je(r.status)]})]})]})]}),e.jsxs("div",{className:"auth-meta",children:[e.jsxs("div",{className:"auth-cell",children:[e.jsx("div",{className:"k",children:"Scope"}),e.jsxs("div",{className:"v",children:[e.jsxs("span",{style:{color:"var(--auth)"},children:[r.includes," in"]})," ·"," ",e.jsxs("span",{style:{color:"var(--deny)"},children:[r.excludes," excluded"]})]})]}),e.jsxs("div",{className:"auth-cell",children:[e.jsx("div",{className:"k",children:"Window"}),e.jsx("div",{className:"v",children:r.window})]}),e.jsxs("div",{className:"auth-cell",children:[e.jsx("div",{className:"k",children:"Rules of engagement"}),e.jsxs("div",{className:"v",children:[e.jsx("span",{className:"roe-pips",children:n.map(l=>e.jsx("i",{className:l<r.roe_level?"fill":""},l))})," ","L",r.roe_level]})]}),t==="operator"&&e.jsxs("div",{className:"eng-switch",role:"button",tabIndex:0,onClick:()=>a("/engagements"),onKeyDown:l=>l.key==="Enter"&&a("/engagements"),children:[e.jsx(L,{size:14})," Switch ",e.jsx(Y,{size:13})]})]})]})}function je(s){return s.charAt(0).toUpperCase()+s.slice(1)}const fe=[{to:"/",label:"Overview",icon:Q},{to:"/engagements",label:"Engagements",icon:J,operatorOnly:!0},{to:"/assets",label:"Asset surface",icon:re},{to:"/changes",label:"Changes",icon:L},{to:"/triage",label:"Triage queue",icon:ee,operatorOnly:!0},{to:"/findings",label:"Findings",icon:ce},{to:"/reports",label:"Reports",icon:S},{to:"/audit",label:"Audit log",icon:S,operatorOnly:!0}];function ge({children:s}){const{viewRole:t,canBeOperator:a,setViewRole:i,engagementId:r}=E(),n=_(),[l,o]=c.useState(!1),u=t==="client",x=fe.filter(d=>!(u&&d.operatorOnly)),m=d=>{i(d),d==="client"&&n("/"),o(!1)};return e.jsx("div",{className:"rp-app",children:e.jsxs("div",{className:"rp-shell",children:[e.jsxs("aside",{className:"rail"+(l?" open":""),children:[e.jsxs("div",{className:"brand",children:[e.jsx("div",{className:"brand-mark",children:e.jsx(ne,{size:18})}),e.jsxs("div",{children:[e.jsx("div",{className:"brand-name disp",children:"Sentinel"}),e.jsx("div",{className:"brand-sub",children:"Recon Platform"})]})]}),e.jsxs("nav",{className:"nav","aria-label":"Primary",children:[e.jsx("div",{className:"nav-label",children:"Operations"}),x.map(d=>{const p=d.icon;return e.jsxs(q,{to:d.to,end:d.to==="/",className:({isActive:j})=>"nav-item"+(j?" on":""),onClick:()=>o(!1),children:[e.jsx(p,{size:16.5})," ",d.label]},d.to)})]}),e.jsxs("div",{className:"plane",children:[e.jsxs("div",{className:"plane-row",children:[e.jsx("span",{className:"pulse live"})," Passive plane ",e.jsx("b",{children:"live"})]}),e.jsxs("div",{className:"plane-row",children:[e.jsx("span",{className:"pulse "+(r?"live":"idle")})," Active plane",e.jsx("b",{style:{color:r?"var(--auth)":"var(--tx-faint)"},children:r?"engaged":"idle"})]})]})]}),e.jsxs("div",{className:"main",children:[e.jsxs("header",{className:"topbar",children:[e.jsx("button",{className:"tbtn","aria-label":"Toggle navigation",style:{padding:8},onClick:()=>o(d=>!d),children:e.jsx(te,{size:16})}),e.jsxs("div",{className:"search",children:[e.jsx(le,{size:15}),e.jsx("input",{placeholder:"Search assets, findings, hosts…","aria-label":"Search"}),e.jsx("kbd",{children:"⌘K"})]}),e.jsx("div",{className:"spacer"}),e.jsxs("div",{className:"seg",role:"group","aria-label":"View as",children:[e.jsxs("button",{className:u?"":"on",disabled:!a,title:a?"Operator view":"Your account is client-scoped",onClick:()=>m("operator"),children:[e.jsx(de,{size:13})," Operator"]}),e.jsxs("button",{className:u?"on":"",onClick:()=>m("client"),children:[e.jsx(Z,{size:13})," Client view"]})]}),!u&&e.jsxs("button",{className:"tbtn",onClick:()=>n("/engagements"),children:[e.jsx(ae,{size:14})," New engagement"]}),e.jsx("div",{className:"avatar","aria-label":"Account",children:e.jsx(ue,{size:16})})]}),e.jsx(ve,{}),e.jsx("div",{className:"content",children:s})]})]})})}const ke={Critical:"#fb5d76",High:"#ff9152",Medium:"#f4c14b",Low:"#6dc2ff",Info:"#8593a3"},Ie={crit:"#fb5d76",high:"#ff9152",med:"#f4c14b",low:"#6dc2ff"},Te={new:{label:"NEW",cls:"t-new"},changed:{label:"CHG",cls:"t-chg"},removed:{label:"REM",cls:"t-rem"}};function Ve({s}){const t=ke[s];return e.jsxs("span",{className:"sev",style:{color:t,background:t+"1f"},children:[e.jsx("span",{className:"d",style:{background:t}})," ",s]})}function qe({v:s}){return e.jsxs("span",{className:"conf",children:[e.jsx("span",{className:"bar",children:e.jsx("i",{style:{width:Math.max(0,Math.min(1,s))*100+"%"}})}),e.jsx("span",{className:"n",children:s.toFixed(2)})]})}function De({ic:s,col:t,v:a,k:i,d:r,up:n}){return e.jsxs("div",{className:"kpi",children:[e.jsx("div",{className:"ic",style:{background:t+"1c",color:t},children:e.jsx(s,{size:18})}),r&&e.jsx("div",{className:"d "+(n?"up":"dn"),children:r}),e.jsx("div",{className:"v",children:a}),e.jsx("div",{className:"k",children:i})]})}function $e({icon:s,h:t,p:a}){return e.jsxs("div",{className:"empty",children:[e.jsx("div",{className:"ic",children:e.jsx(s,{size:22})}),e.jsx("h4",{children:t}),e.jsx("p",{style:{maxWidth:320,fontSize:13},children:a})]})}function N({label:s="Loading…"}){return e.jsxs("div",{className:"state",role:"status","aria-live":"polite",children:[e.jsx("div",{className:"ic skeleton"}),e.jsx("h4",{children:s})]})}function be({error:s,onRetry:t}){return e.jsxs("div",{className:"state err",role:"alert",children:[e.jsx("div",{className:"ic",children:e.jsx(he,{size:22})}),e.jsx("h4",{children:"Couldn’t load this"}),e.jsxs("p",{style:{maxWidth:360,fontSize:13},children:[s.message,s.hint?` — ${s.hint}`:""]}),t&&e.jsxs("button",{className:"btn",style:{marginTop:14},onClick:t,children:[e.jsx(ie,{size:14})," Retry"]})]})}function He({icon:s,iconColor:t,title:a,subtitle:i,onClose:r,children:n}){return c.useEffect(()=>{const l=o=>{o.key==="Escape"&&r()};return window.addEventListener("keydown",l),()=>window.removeEventListener("keydown",l)},[r]),e.jsxs(e.Fragment,{children:[e.jsx("div",{className:"scrim",onClick:r}),e.jsxs("aside",{className:"drawer",role:"dialog","aria-modal":"true","aria-label":typeof a=="string"?a:"Details",children:[e.jsxs("div",{className:"drawer-h",children:[e.jsx("div",{className:"ic",style:{background:(t??"#5b9df0")+"1c",color:t??"#5b9df0",width:34,height:34,borderRadius:9,display:"grid",placeItems:"center"},children:e.jsx(s,{size:17})}),e.jsxs("div",{children:[e.jsx("h3",{style:{margin:0,fontSize:15},children:a}),i&&e.jsx("div",{className:"sub",style:{marginTop:2},children:i})]}),e.jsx("button",{className:"x",onClick:r,"aria-label":"Close",children:e.jsx(xe,{size:15})})]}),e.jsx("div",{className:"drawer-b",children:n})]})]})}function Be({q:s,children:t,loadingLabel:a}){return s.loading?e.jsx(N,{label:a}):s.error?e.jsx(be,{error:s.error,onRetry:s.reload}):s.data==null?e.jsx(N,{label:a}):e.jsx(e.Fragment,{children:t(s.data)})}const we=c.lazy(()=>v(()=>import("./Overview-DhEaFUOR.js"),__vite__mapDeps([0,1,2,3,4])).then(s=>({default:s.Overview}))),Ne=c.lazy(()=>v(()=>import("./Engagements-Bljf2Wsn.js"),__vite__mapDeps([5,1])).then(s=>({default:s.Engagements}))),Ee=c.lazy(()=>v(()=>import("./Assets-DWXvg2m0.js"),__vite__mapDeps([6,1])).then(s=>({default:s.Assets}))),Ce=c.lazy(()=>v(()=>import("./Changes-DXQbYLPD.js"),__vite__mapDeps([7,1,4])).then(s=>({default:s.Changes}))),Se=c.lazy(()=>v(()=>import("./Triage-B0KVGc0t.js"),__vite__mapDeps([8,1,2])).then(s=>({default:s.Triage}))),Ae=c.lazy(()=>v(()=>import("./Findings-CsPrBYFJ.js"),__vite__mapDeps([9,1])).then(s=>({default:s.Findings}))),ze=c.lazy(()=>v(()=>import("./Reports-BHypMm4P.js"),__vite__mapDeps([10,1])).then(s=>({default:s.Reports}))),_e=c.lazy(()=>v(()=>import("./Audit-D8oG51fS.js"),__vite__mapDeps([11,1])).then(s=>({default:s.Audit})));function w({children:s}){const{viewRole:t}=E();return t!=="operator"?e.jsx(R,{to:"/",replace:!0}):e.jsx(e.Fragment,{children:s})}function Re(){return e.jsx(D,{children:e.jsx(pe,{children:e.jsx($,{children:e.jsxs(y,{element:e.jsx(Oe,{}),children:[e.jsx(y,{index:!0,element:e.jsx(we,{})}),e.jsx(y,{path:"engagements",element:e.jsx(w,{children:e.jsx(Ne,{})})}),e.jsx(y,{path:"assets",element:e.jsx(Ee,{})}),e.jsx(y,{path:"changes",element:e.jsx(Ce,{})}),e.jsx(y,{path:"triage",element:e.jsx(w,{children:e.jsx(Se,{})})}),e.jsx(y,{path:"findings",element:e.jsx(Ae,{})}),e.jsx(y,{path:"reports",element:e.jsx(ze,{})}),e.jsx(y,{path:"audit",element:e.jsx(w,{children:e.jsx(_e,{})})}),e.jsx(y,{path:"*",element:e.jsx(R,{to:"/",replace:!0})})]})})})})}function Oe(){return e.jsx(ge,{children:e.jsx(c.Suspense,{fallback:e.jsx(N,{label:"Loading view…"}),children:e.jsx(H,{})})})}B.createRoot(document.getElementById("root")).render(e.jsx(c.StrictMode,{children:e.jsx(Re,{})}));export{g as A,Te as C,He as D,be as E,L as G,De as K,ee as L,re as N,ae as P,Be as R,ce as S,P as a,$e as b,h as c,ke as d,N as e,Ie as f,J as g,oe as h,Pe as i,qe as j,Ve as k,S as l,E as u};
