"""ui_theme.py - shared flat SaaS design system (CSS variables + base components)
used by both the static site (scripts/build_site.py) and login-app pages (webapp/templates_html.py).

Offline-only (no external fonts/CDNs). WCAG AA contrast (>= 4.5:1) in light and dark mode.
"""

TOKENS = """
:root{color-scheme:light dark;
--bg:#f8fafc;--surface:#ffffff;--surface2:#f1f5f9;--text:#0f172a;--muted:#475569;--border:#cbd5e1;
--accent:#0369a1;--accent-ink:#ffffff;--focus:#0284c7;--accent-soft:#e0f2fe;
--apply:#15803d;--apply-bg:#dcfce7;--maybe:#b45309;--maybe-bg:#fef3c7;--low:#475569;--low-bg:#e2e8f0;
--bad:#b91c1c;--bad-bg:#fee2e2;--blue:#0369a1;--blue-bg:#e0f2fe;--violet:#6d28d9;--violet-bg:#ede9fe;
--code:#e2e8f0;--pre:#0f172a;--pre-ink:#e2e8f0;--toast:#0f172a;--toast-ink:#f8fafc;--toast-link:#38bdf8;
--s1:4px;--s2:8px;--s3:12px;--s4:16px;--s5:24px;--s6:40px;--radius:12px;--radius-s:8px;
--shadow:0 1px 2px rgba(15,23,42,.05);
--font:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
@media (prefers-color-scheme:dark){:root{--bg:#090f1c;--surface:#111a2c;--surface2:#182338;--text:#f1f5f9;--muted:#94a3b8;
--border:#26354f;--accent:#38bdf8;--accent-ink:#082f49;--focus:#7dd3fc;--accent-soft:#0c2d48;
--apply:#4ade80;--apply-bg:#0d3320;--maybe:#fbbf24;--maybe-bg:#382609;--low:#cbd5e1;--low-bg:#243247;
--bad:#f87171;--bad-bg:#3b1416;--blue:#38bdf8;--blue-bg:#0c2d48;--violet:#c4b5fd;--violet-bg:#2e1065;
--code:#1e293b;--pre:#060a13;--toast:#f1f5f9;--toast-ink:#090f1c;--toast-link:#0369a1;
--shadow:0 1px 2px rgba(0,0,0,.35)}}
"""

BASE = """
*,*::before,*::after{box-sizing:border-box}html{-webkit-text-size-adjust:100%;scroll-padding-top:116px}
body{font:15px/1.55 var(--font);margin:0;color:var(--text);background:var(--bg);-webkit-font-smoothing:antialiased}
a{color:var(--accent)}h1,h2,h3{line-height:1.25;margin:1.3em 0 .45em;letter-spacing:-.015em}
h1{font-size:1.6rem;margin-top:.2em;font-weight:700}h2{font-size:1.2rem;font-weight:700}h3{font-size:1rem;font-weight:600}
:focus-visible{outline:2px solid var(--focus);outline-offset:2px;border-radius:6px}
.skip{position:absolute;left:8px;top:-60px;background:var(--accent);color:var(--accent-ink);padding:10px 16px;border-radius:var(--radius-s);z-index:100;font-weight:700}
.skip:focus{top:8px}
.top{background:var(--surface);border-bottom:1px solid var(--border);position:sticky;top:0;z-index:20}
.top-in{max-width:1120px;margin:0 auto;padding:8px 18px;display:flex;align-items:center;gap:6px 18px;flex-wrap:wrap}
.brand{font-weight:800;font-size:1.08rem;letter-spacing:-.02em;color:var(--text);text-decoration:none;padding:6px 0;display:inline-flex;align-items:center;gap:8px}
.brand b{color:var(--accent)}
.who{display:flex;align-items:center;gap:8px;font-size:.85rem;color:var(--muted);margin-left:auto;order:2}
.who a{color:var(--text);font-weight:600;text-decoration:none;border:1px solid var(--border);padding:0 12px;border-radius:var(--radius-s);
min-height:38px;display:inline-flex;align-items:center;transition:background .15s,border-color .15s;cursor:pointer}
.who a:hover{background:var(--surface2);border-color:var(--accent)}
.tabs{display:flex;gap:4px;flex:1;min-width:0;overflow-x:auto;scrollbar-width:none;order:3;scroll-snap-type:x proximity;padding:2px 0}
.tabs::-webkit-scrollbar{display:none}
.tabs a{color:var(--muted);text-decoration:none;font-weight:600;font-size:.9rem;padding:0 13px;min-height:38px;display:inline-flex;
align-items:center;border-radius:var(--radius-s);white-space:nowrap;scroll-snap-align:center;transition:background .15s,color .15s}
.tabs a:hover{background:var(--surface2);color:var(--text)}.tabs a.on{background:var(--accent-soft);color:var(--accent)}
main{max-width:1120px;margin:0 auto;padding:22px 18px 60px}main:focus{outline:none}
.foot{max-width:1120px;margin:0 auto;padding:0 18px 32px;color:var(--muted);font-size:.82rem}
.muted,small{color:var(--muted)}.ok{color:var(--apply);font-weight:600}.bad{color:var(--bad);font-weight:600}
code{background:var(--code);padding:1px 6px;border-radius:5px;font:13px/1.4 var(--mono)}
pre{background:var(--pre);color:var(--pre-ink);padding:14px;border-radius:var(--radius-s);overflow:auto;font:13px/1.45 var(--mono)}
hr{border:0;border-top:1px solid var(--border);margin:22px 0}
ul,ol{padding-left:22px}li{margin:3px 0}[hidden]{display:none!important}
.card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:var(--s4);box-shadow:var(--shadow)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;text-align:center;text-decoration:none;font:inherit;
font-weight:600;font-size:.9rem;min-height:42px;padding:0 14px;border-radius:var(--radius-s);border:1px solid var(--border);
color:var(--text);background:var(--surface);cursor:pointer;-webkit-tap-highlight-color:transparent;
transition:background .15s,border-color .15s,color .15s}
.btn:hover{background:var(--surface2)}.btn.primary{background:var(--accent);border-color:var(--accent);color:var(--accent-ink)}
.btn.primary:hover{filter:brightness(1.08)}.btn.good{color:var(--apply);border-color:color-mix(in srgb,var(--apply) 45%,var(--border))}
.btn.good:hover{background:var(--apply-bg);border-color:var(--apply)}
.btn.quiet{color:var(--muted)}.btn[disabled],.btn[aria-disabled=true]{opacity:.55;cursor:not-allowed}.btn[aria-busy=true]{cursor:progress}
.pill{display:inline-flex;align-items:center;gap:4px;border-radius:999px;padding:2px 10px;font-size:.76rem;font-weight:700;white-space:nowrap;
background:var(--low-bg);color:var(--low)}
.pill.s-applied,.pill.s-evaluated,.pill.s-ready{background:var(--blue-bg);color:var(--blue)}
.pill.s-followed-up{background:var(--violet-bg);color:var(--violet)}.pill.s-interview{background:var(--maybe-bg);color:var(--maybe)}
.pill.s-offer{background:var(--apply-bg);color:var(--apply)}.pill.s-rejected{background:var(--bad-bg);color:var(--bad)}
.pill.warn{background:var(--bad-bg);color:var(--bad)}.pill.info{background:var(--blue-bg);color:var(--blue)}
.pill.bucket.apply{background:var(--apply-bg);color:var(--apply)}.pill.bucket.maybe{background:var(--maybe-bg);color:var(--maybe)}
label.f{display:block;font-size:.85rem;font-weight:600;color:var(--muted);margin:var(--s4) 0 var(--s1)}
input,select{font:inherit;font-size:15px;min-height:42px;padding:8px 12px;border:1px solid var(--border);border-radius:var(--radius-s);
background:var(--surface);color:var(--text);max-width:100%}
input:focus-visible,select:focus-visible{outline:2px solid var(--focus);outline-offset:0;border-color:var(--focus)}
.empty{background:var(--surface);border:1px dashed var(--border);border-radius:var(--radius);padding:28px 20px;text-align:center;color:var(--muted)}
.empty strong{display:block;color:var(--text);font-size:1.02rem;margin-bottom:4px}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}}
@media (max-width:640px){h1{font-size:1.38rem}.brand{padding:4px 0}.tabs{margin:0 -18px;padding:2px 18px 6px}
.top-in{padding-top:6px}.who a,.tabs a{min-height:44px}html{scroll-padding-top:116px}}
"""

THEME = TOKENS + BASE
