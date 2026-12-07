# -*- coding: utf-8 -*-
"""Builds the new kinoverseai.com home page, English + French, from one template.
2026-12-07: owner asked for a more professional, modern site reflecting the current business:
"Talk to Kino for free. Hire Kino when you need something done."  Prices = robots/kinoverse_offer.json (owner's 12/11 list)."""
import io, os, sys

OUT = sys.argv[1] if len(sys.argv) > 1 else r"C:\KinoWorld\projects\kinoverse\site"
CHAT = "https://chat.kinoverseai.com/"
APK = "https://kinoverse26-byte.github.io/app/KinoChat.apk"

CSS = r"""
:root{--bg:#06080f;--bg2:#0b0f1a;--card:rgba(255,255,255,.035);--card2:rgba(255,255,255,.06);--line:rgba(255,255,255,.08);
--line2:rgba(255,255,255,.14);--tx:#eef0f7;--mu:#9aa3b8;--mu2:#6b7489;--v:#7c6cff;--c:#22d3ee;--g:#34d399;--am:#fbbf24;
--grad:linear-gradient(120deg,#8b7bff 0%,#5ab4ff 50%,#22d3ee 100%);--r:20px}
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth;-webkit-text-size-adjust:100%}
body{background:var(--bg);color:var(--tx);font-family:Inter,system-ui,-apple-system,"Segoe UI",sans-serif;font-size:16px;line-height:1.6;
-webkit-font-smoothing:antialiased;overflow-x:hidden}
a{color:inherit;text-decoration:none}
.wrap{max-width:1180px;margin:0 auto;padding:0 24px}
.grad{background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent}
.kicker{display:inline-flex;align-items:center;gap:8px;font-size:12.5px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;color:#b9b2ff}
.kicker:before{content:"";width:18px;height:1px;background:currentColor;opacity:.7}
h1,h2,h3{letter-spacing:-.025em;line-height:1.1;font-weight:750}
h2{font-size:clamp(30px,4.2vw,48px);margin:14px 0 14px}
.lead{color:var(--mu);font-size:clamp(16px,1.6vw,18.5px);max-width:640px}
section{padding:110px 0;position:relative}
.center{text-align:center}.center .lead{margin:0 auto}
/* nav */
header{position:fixed;top:0;left:0;right:0;z-index:50;transition:background .3s,border-color .3s;border-bottom:1px solid transparent}
header.sc{background:rgba(6,8,15,.78);backdrop-filter:blur(18px) saturate(1.4);-webkit-backdrop-filter:blur(18px) saturate(1.4);border-color:var(--line)}
.nav{display:flex;align-items:center;justify-content:space-between;height:70px;gap:18px}
.logo{display:flex;align-items:center;gap:10px;font-weight:750;font-size:18px;letter-spacing:-.02em}
.logo i{width:28px;height:28px;border-radius:9px;background:radial-gradient(circle at 50% 50%,#fff 0 14%,#22d3ee 30%,#7c6cff 62%,#2a1f7a 100%);
box-shadow:0 0 22px rgba(124,108,255,.55)}
.links{display:flex;gap:4px;align-items:center}
.links a{font-size:14.5px;color:var(--mu);padding:8px 12px;border-radius:10px;transition:color .2s,background .2s}
.links a:hover{color:var(--tx);background:var(--card2)}
.navr{display:flex;align-items:center;gap:10px}
.lang{font-size:13.5px;color:var(--mu);border:1px solid var(--line2);padding:7px 11px;border-radius:10px}
.lang:hover{color:var(--tx)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;font-weight:650;font-size:15px;padding:13px 22px;border-radius:14px;
transition:transform .2s,box-shadow .2s,background .2s;white-space:nowrap;cursor:pointer;border:0}
.btn:hover{transform:translateY(-1px)}
.btn-p{background:#fff;color:#0a0d18;box-shadow:0 8px 30px rgba(124,108,255,.35)}
.btn-p:hover{box-shadow:0 12px 40px rgba(124,108,255,.5)}
.btn-g{background:var(--card2);border:1px solid var(--line2);color:var(--tx)}
.btn-g:hover{background:rgba(255,255,255,.1)}
.btn-s{padding:10px 16px;font-size:14px;border-radius:12px}
.burger{display:none;background:none;border:1px solid var(--line2);color:var(--tx);border-radius:10px;width:40px;height:40px;font-size:18px}
/* hero */
.hero{padding:150px 0 90px;overflow:hidden}
.aur{position:absolute;inset:-20% -10% auto -10%;height:900px;pointer-events:none;z-index:0;
background:radial-gradient(40% 45% at 22% 28%,rgba(124,108,255,.30),transparent 70%),radial-gradient(35% 40% at 78% 18%,rgba(34,211,238,.20),transparent 70%),
radial-gradient(30% 35% at 60% 70%,rgba(91,180,255,.12),transparent 70%);filter:blur(10px)}
.gridbg{position:absolute;inset:0;z-index:0;pointer-events:none;opacity:.5;
background-image:linear-gradient(var(--line) 1px,transparent 1px),linear-gradient(90deg,var(--line) 1px,transparent 1px);background-size:64px 64px;
-webkit-mask-image:radial-gradient(60% 55% at 50% 30%,#000 30%,transparent 80%);mask-image:radial-gradient(60% 55% at 50% 30%,#000 30%,transparent 80%)}
.hgrid{position:relative;z-index:1;display:grid;grid-template-columns:1.2fr .8fr;gap:56px;align-items:center}
.pill{display:inline-flex;align-items:center;gap:10px;font-size:13.5px;color:#d7d3ff;background:rgba(124,108,255,.12);border:1px solid rgba(124,108,255,.3);
padding:7px 14px 7px 8px;border-radius:999px}
.pill b{background:var(--grad);color:#08101c;font-size:11.5px;padding:3px 9px;border-radius:999px;font-weight:750;letter-spacing:.02em}
.hero h1{font-size:clamp(38px,4.6vw,62px);margin:22px 0 22px;font-weight:800}
.hero .lead{font-size:clamp(17px,1.7vw,20px)}
.cta{display:flex;gap:12px;flex-wrap:wrap;margin:34px 0 30px}
.chips{display:flex;flex-wrap:wrap;gap:10px 22px;color:var(--mu);font-size:14px}
.chips span{display:inline-flex;align-items:center;gap:8px}
.chips span:before{content:"";width:16px;height:16px;border-radius:50%;background:rgba(52,211,153,.15) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M4.5 8.2l2.2 2.2 4.8-4.9' fill='none' stroke='%2334d399' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center/16px no-repeat}
/* hero visual */
.hv{position:relative;min-height:540px}
#kp{position:absolute;width:420px;height:420px;right:-40px;top:-30px;opacity:.85}
.phone{position:relative;margin-left:auto;width:min(100%,390px);background:linear-gradient(180deg,rgba(20,24,40,.92),rgba(12,15,26,.96));
border:1px solid var(--line2);border-radius:28px;padding:18px;box-shadow:0 40px 100px rgba(0,0,0,.55),0 0 0 1px rgba(255,255,255,.03) inset;
backdrop-filter:blur(10px);z-index:2}
.ph-top{display:flex;align-items:center;gap:10px;padding:2px 4px 14px;border-bottom:1px solid var(--line)}
.ph-top i{width:34px;height:34px;border-radius:50%;background:radial-gradient(circle,#fff 0 12%,#22d3ee 32%,#7c6cff 70%)}
.ph-top b{font-size:14.5px;display:block}.ph-top small{font-size:12px;color:var(--g)}
.msgs{display:flex;flex-direction:column;gap:10px;padding:14px 2px 4px}
.m{max-width:86%;font-size:13.8px;line-height:1.45;padding:10px 13px;border-radius:16px}
.m.u{align-self:flex-end;background:#2b2f63;border-bottom-right-radius:5px}
.m.k{align-self:flex-start;background:rgba(255,255,255,.06);border:1px solid var(--line);border-bottom-left-radius:5px}
.quote{align-self:flex-start;width:92%;border:1px solid rgba(124,108,255,.45);background:linear-gradient(160deg,rgba(124,108,255,.14),rgba(34,211,238,.06));
border-radius:16px;padding:13px 14px;font-size:13px}
.quote .qh{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:6px}
.quote .qh b{font-size:14px}.quote .qh span{font-size:20px;font-weight:800}
.quote ul{list-style:none;color:var(--mu);font-size:12.5px;margin:6px 0 10px}
.quote li:before{content:"\2713  ";color:var(--g)}
.quote .qb{display:flex;gap:8px}.quote .qb em{font-style:normal;flex:1;text-align:center;padding:8px;border-radius:10px;font-weight:650;font-size:12.5px}
.quote .qb em:first-child{background:#fff;color:#0a0d18}.quote .qb em:last-child{border:1px solid var(--line2);color:var(--mu)}
.ex{position:absolute;bottom:-26px;right:8px;font-size:11.5px;color:var(--mu2)}
.float{position:absolute;z-index:3;background:rgba(14,18,30,.92);border:1px solid var(--line2);border-radius:16px;padding:12px 14px;font-size:12.5px;
box-shadow:0 20px 50px rgba(0,0,0,.5);backdrop-filter:blur(10px);animation:bob 6s ease-in-out infinite}
.float b{display:block;font-size:13px}
.f1{right:22px;top:-26px}.f2{left:-60px;bottom:10px;animation-delay:-3s}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--g);margin-right:6px;box-shadow:0 0 10px var(--g)}
@keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-8px)}}
/* strip */
.strip{border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:26px 0;background:rgba(255,255,255,.015)}
.strip .wrap{display:flex;justify-content:space-between;flex-wrap:wrap;gap:18px 30px}
.st{display:flex;align-items:center;gap:12px;color:var(--mu);font-size:14.5px}
.st b{color:var(--tx);font-weight:650;display:block;font-size:15px}
.st i{width:38px;height:38px;border-radius:12px;display:grid;place-items:center;background:var(--card2);border:1px solid var(--line);font-style:normal;font-size:17px}
/* two ways */
.two{display:grid;grid-template-columns:1fr 1fr;gap:22px;margin-top:56px}
.way{position:relative;border-radius:28px;padding:40px;border:1px solid var(--line);background:var(--card);overflow:hidden}
.way:after{content:"";position:absolute;inset:auto -30% -60% auto;width:420px;height:420px;border-radius:50%;filter:blur(60px);opacity:.35;pointer-events:none}
.way.t:after{background:#22d3ee}.way.h:after{background:#7c6cff}
.way .tag{display:inline-block;font-size:12.5px;font-weight:700;padding:6px 12px;border-radius:999px;margin-bottom:22px;letter-spacing:.02em}
.way.t .tag{background:rgba(34,211,238,.12);color:#7ee7f7;border:1px solid rgba(34,211,238,.3)}
.way.h .tag{background:rgba(124,108,255,.14);color:#c4bcff;border:1px solid rgba(124,108,255,.35)}
.way h3{font-size:clamp(26px,3vw,34px);margin-bottom:12px}
.way p{color:var(--mu);margin-bottom:22px}
.ticks{list-style:none;display:grid;gap:12px;position:relative;z-index:1}
.ticks li{display:flex;gap:12px;align-items:flex-start;font-size:15px}
.ticks li:before{content:"";flex:0 0 20px;height:20px;margin-top:2px;border-radius:50%;
background:rgba(255,255,255,.07) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M4.5 8.2l2.2 2.2 4.8-4.9' fill='none' stroke='white' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center/14px no-repeat}
.way .btn{margin-top:30px;position:relative;z-index:1}
/* services */
.tabs{display:inline-flex;gap:6px;padding:6px;border-radius:16px;background:var(--card);border:1px solid var(--line);margin-top:34px}
.tabs button{background:none;border:0;color:var(--mu);font:inherit;font-weight:600;font-size:14.5px;padding:10px 18px;border-radius:12px;cursor:pointer}
.tabs button.on{background:#fff;color:#0a0d18}
.svc{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-top:30px}
.svc[hidden]{display:none}
.s{border:1px solid var(--line);background:var(--card);border-radius:var(--r);padding:26px;transition:border-color .25s,transform .25s,background .25s;display:flex;flex-direction:column}
.s:hover{border-color:var(--line2);transform:translateY(-3px);background:var(--card2)}
.s .ic{width:44px;height:44px;border-radius:13px;display:grid;place-items:center;font-size:20px;margin-bottom:18px;
background:linear-gradient(140deg,rgba(124,108,255,.25),rgba(34,211,238,.12));border:1px solid rgba(124,108,255,.3)}
.s h3{font-size:18px;margin-bottom:8px;letter-spacing:-.01em}
.s p{color:var(--mu);font-size:14.5px;flex:1}
.s .pr{margin-top:16px;font-size:14px;color:var(--mu);border-top:1px solid var(--line);padding-top:14px}
.s .pr b{color:var(--tx);font-size:17px;font-weight:700}
.note{color:var(--mu2);font-size:13.5px;margin-top:22px}
/* live card */
.live{display:grid;grid-template-columns:1fr 1fr;gap:60px;align-items:center}
.job{border:1px solid var(--line2);border-radius:24px;background:linear-gradient(170deg,rgba(22,26,44,.95),rgba(12,15,26,.95));padding:26px;box-shadow:0 30px 80px rgba(0,0,0,.45)}
.job .jh{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px}
.job .jh b{font-size:17px}
.badge{font-size:12px;font-weight:650;padding:5px 10px;border-radius:999px;background:rgba(52,211,153,.12);color:#6ee7b7;border:1px solid rgba(52,211,153,.3)}
.job .sub{color:var(--mu);font-size:14px;margin-bottom:18px}
.bar{height:6px;border-radius:9px;background:rgba(255,255,255,.07);overflow:hidden;margin-bottom:20px}
.bar i{display:block;height:100%;width:58%;background:var(--grad);border-radius:9px;animation:grow 2.4s ease-out}
@keyframes grow{from{width:0}}
.steps{list-style:none;display:grid;gap:14px}
.steps li{display:flex;align-items:center;gap:12px;font-size:15px}
.steps li i{width:24px;height:24px;border-radius:50%;display:grid;place-items:center;font-style:normal;font-size:12px;flex:0 0 24px}
.steps .d i{background:rgba(52,211,153,.16);color:var(--g)}
.steps .n i{background:rgba(124,108,255,.2);box-shadow:0 0 0 4px rgba(124,108,255,.12)}
.steps .n i:after{content:"";width:8px;height:8px;border-radius:50%;background:#a99fff;animation:pulse 1.6s infinite}
.steps .w{color:var(--mu2)}.steps .w i{border:1px dashed var(--line2)}
@keyframes pulse{50%{opacity:.3}}
.job .nx{margin-top:20px;padding-top:16px;border-top:1px solid var(--line);color:var(--mu);font-size:13.5px}
/* guarantees / process */
.proc{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-top:56px;counter-reset:p}
.pc{border:1px solid var(--line);border-radius:var(--r);padding:26px;background:var(--card);position:relative}
.pc:before{counter-increment:p;content:"0" counter(p);font-size:13px;font-weight:700;color:#a99fff;letter-spacing:.06em}
.pc h3{font-size:18px;margin:12px 0 8px}.pc p{color:var(--mu);font-size:14.5px}
.guar{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-top:16px}
.gu{border-radius:var(--r);padding:24px 26px;background:linear-gradient(150deg,rgba(124,108,255,.10),rgba(34,211,238,.04));border:1px solid rgba(124,108,255,.25)}
.gu b{display:block;font-size:16.5px;margin-bottom:6px}.gu span{color:var(--mu);font-size:14.5px}
/* samples */
.samples{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:50px}
.sm{border:1px solid var(--line);border-radius:22px;overflow:hidden;background:var(--card);transition:transform .25s,border-color .25s}
.sm:hover{transform:translateY(-4px);border-color:var(--line2)}
.shot{height:190px;position:relative;overflow:hidden;padding:18px}
.shot .bw{position:absolute;inset:18px 18px -30px;border-radius:12px 12px 0 0;background:#fff;box-shadow:0 20px 40px rgba(0,0,0,.4);overflow:hidden}
.shot .bb{height:22px;background:#eef0f4;display:flex;gap:5px;align-items:center;padding:0 9px}
.shot .bb i{width:7px;height:7px;border-radius:50%;background:#cfd3dc}
.shot .bh{padding:16px 16px 0;color:#111}.shot .bh b{display:block;font-size:17px;letter-spacing:-.02em;font-family:Georgia,serif}
.shot .bh span{font-size:11px;color:#666}.shot .bh em{display:inline-block;margin-top:10px;font-style:normal;font-size:10.5px;color:#fff;padding:5px 10px;border-radius:6px}
.s1{background:linear-gradient(135deg,#3a2140,#7d4f6b)}.s1 em{background:#a8577e}
.s2{background:linear-gradient(135deg,#3b2a17,#8a6a3a)}.s2 em{background:#9b4d22}
.s3{background:linear-gradient(135deg,#132a44,#2f6a9a)}.s3 em{background:#1f6fb2}
.sm .sb{padding:20px 22px 22px}.sm h3{font-size:17px;margin-bottom:6px}.sm p{color:var(--mu);font-size:14px;margin-bottom:12px}
.sm a.o{font-size:14px;font-weight:650;color:#c4bcff}
/* pricing */
.plans{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:50px;align-items:stretch}
.plan{border:1px solid var(--line);border-radius:26px;padding:32px;background:var(--card);display:flex;flex-direction:column}
.plan.best{border-color:rgba(124,108,255,.55);background:linear-gradient(170deg,rgba(124,108,255,.14),rgba(255,255,255,.02));position:relative;box-shadow:0 30px 80px rgba(124,108,255,.15)}
.plan.best .rb{position:absolute;top:-12px;left:32px;background:var(--grad);color:#08101c;font-size:12px;font-weight:750;padding:5px 12px;border-radius:999px}
.plan h3{font-size:19px}.plan .ds{color:var(--mu);font-size:14.5px;margin:6px 0 20px;min-height:44px}
.plan .amt{font-size:46px;font-weight:800;letter-spacing:-.03em}.plan .amt small{font-size:15px;color:var(--mu);font-weight:500;letter-spacing:0}
.plan .then{color:var(--mu);font-size:14px;margin-bottom:22px}
.plan .ticks{margin-bottom:26px;flex:1}.plan .ticks li{font-size:14.5px}
.extras{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:22px}
.xt{border:1px solid var(--line);border-radius:16px;padding:18px 20px;font-size:14px;color:var(--mu)}
.xt b{color:var(--tx);display:block;font-size:15px;margin-bottom:4px}
/* honest */
.honest{display:grid;grid-template-columns:1fr 1fr;gap:22px;margin-top:50px}
.hb{border:1px solid var(--line);border-radius:24px;padding:34px;background:var(--card)}
.hb h3{font-size:21px;margin-bottom:16px}
.hb.no .ticks li:before{background:rgba(251,113,133,.12) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M5 5l6 6M11 5l-6 6' fill='none' stroke='%23fb7185' stroke-width='1.8' stroke-linecap='round'/%3E%3C/svg%3E") center/14px no-repeat}
/* faq */
.faq{max-width:820px;margin:50px auto 0}
details{border-bottom:1px solid var(--line);padding:6px 0}
summary{list-style:none;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:20px;padding:18px 0;font-weight:600;font-size:17px}
summary::-webkit-details-marker{display:none}
summary:after{content:"+";font-size:24px;font-weight:300;color:var(--mu);transition:transform .25s}
details[open] summary:after{transform:rotate(45deg)}
details p{color:var(--mu);padding:0 40px 20px 0;font-size:15.5px}
/* final */
.final .box{position:relative;border-radius:32px;padding:70px 40px;text-align:center;overflow:hidden;border:1px solid rgba(124,108,255,.35);
background:radial-gradient(60% 90% at 50% 0%,rgba(124,108,255,.28),transparent 70%),radial-gradient(50% 70% at 90% 100%,rgba(34,211,238,.16),transparent 70%),var(--bg2)}
.final h2{font-size:clamp(32px,4.6vw,54px);max-width:780px;margin:14px auto 16px}
.final .cta{justify-content:center}
.final .small{color:var(--mu);font-size:14px}
.final .small a{color:#c9c3ff}
/* traders */
.trd{display:flex;flex-wrap:wrap;gap:18px;align-items:center;justify-content:space-between;border:1px solid var(--line);border-radius:22px;padding:26px 30px;background:var(--card)}
.trd p{color:var(--mu);font-size:14.5px;max-width:640px}.trd b{font-size:17px;display:block;margin-bottom:4px}
footer{border-top:1px solid var(--line);padding:46px 0 60px;color:var(--mu2);font-size:13.5px}
footer .wrap{display:flex;justify-content:space-between;gap:20px 40px;flex-wrap:wrap}
footer .fl{display:flex;gap:18px;flex-wrap:wrap}footer a:hover{color:var(--tx)}
/* reveal */
.rv{opacity:0;transform:translateY(22px);transition:opacity .8s cubic-bezier(.2,.7,.2,1),transform .8s cubic-bezier(.2,.7,.2,1)}
.rv.in{opacity:1;transform:none}
@media (prefers-reduced-motion:reduce){.rv{opacity:1;transform:none;transition:none}.float,.bar i,.steps .n i:after{animation:none}html{scroll-behavior:auto}}
/* responsive */
@media (max-width:1020px){.links{display:none}.burger{display:block}
.links.open{display:flex;position:absolute;top:70px;left:0;right:0;flex-direction:column;align-items:stretch;padding:12px 24px 22px;background:rgba(6,8,15,.97);border-bottom:1px solid var(--line)}
.links.open a{padding:13px 12px;font-size:16px}
.hgrid,.live{grid-template-columns:1fr}.hv{min-height:0;margin-top:20px}#kp{width:300px;height:300px;right:-60px;top:-60px}
.f1{display:none}.f2{display:none}
.svc,.samples,.plans{grid-template-columns:1fr 1fr}.proc{grid-template-columns:1fr 1fr}.guar{grid-template-columns:1fr}.extras{grid-template-columns:1fr 1fr}}
@media (max-width:720px){section{padding:80px 0}.hero{padding:120px 0 70px}.two,.honest,.svc,.samples,.plans,.proc,.extras{grid-template-columns:1fr}
.way,.hb{padding:28px}.navr .btn{display:none}.final .box{padding:50px 22px}.plan .ds{min-height:0}.phone{margin:0 auto}
.tabs{display:flex;width:100%}.tabs button{flex:1;padding:10px 8px}}
"""

JS = r"""
(function(){
 var h=document.querySelector('header');function sc(){h.classList.toggle('sc',scrollY>10);}addEventListener('scroll',sc,{passive:true});sc();
 var b=document.querySelector('.burger'),l=document.querySelector('.links');
 if(b)b.onclick=function(){l.classList.toggle('open');};
 if(l)l.addEventListener('click',function(e){if(e.target.tagName==='A')l.classList.remove('open');});
 document.querySelectorAll('.tabs button').forEach(function(t){t.onclick=function(){
  document.querySelectorAll('.tabs button').forEach(function(x){x.classList.toggle('on',x===t);});
  document.querySelectorAll('.svc').forEach(function(g){g.hidden=g.id!==t.dataset.t;});};});
 var els=document.querySelectorAll('.rv');
 if('IntersectionObserver' in window){var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target);}});},{rootMargin:'0px 0px -8% 0px'});
  els.forEach(function(e){io.observe(e);});}else{els.forEach(function(e){e.classList.add('in');});}
})();
/* Kino's presence - the same "Synapse" as in the app: a bright core, points of thought orbiting, linking when they meet. */
(function(){
 var cv=document.getElementById('kp');if(!cv||!cv.getContext)return;
 var C1=[124,108,255],C2=[34,211,238];
 function R(c,a){return 'rgba('+c[0]+','+c[1]+','+c[2]+','+a+')';}
 var still=false;try{still=matchMedia('(prefers-reduced-motion: reduce)').matches;}catch(e){}
 function draw(t){var b=cv.getBoundingClientRect(),s=Math.round(Math.min(b.width,b.height));if(!s)return;
  var dpr=Math.min(2,window.devicePixelRatio||1);if(cv.width!==Math.round(s*dpr)){cv.width=cv.height=Math.round(s*dpr);}
  var x=cv.getContext('2d');x.setTransform(dpr,0,0,dpr,0,0);var w=s,c=w/2,r=w*.36,ph=t*.35,i,j;x.clearRect(0,0,w,w);
  var halo=x.createRadialGradient(c,c,0,c,c,r*1.4);halo.addColorStop(0,R(C1,.30));halo.addColorStop(1,R(C1,0));x.fillStyle=halo;x.fillRect(0,0,w,w);
  var P=[];for(i=0;i<22;i++){var a=ph*(.4+(i%5)*.13)+i*2.39,rr=r*(.45+.5*((i*37)%11)/11)*(1+.06*Math.sin(ph*2+i));P.push([c+Math.cos(a)*rr,c+Math.sin(a)*rr*.92]);}
  x.lineWidth=Math.max(.8,w/240);
  for(i=0;i<P.length;i++)for(j=i+1;j<P.length;j++){var d=Math.hypot(P[i][0]-P[j][0],P[i][1]-P[j][1]);if(d<r*.55){x.strokeStyle=R(C2,(1-d/(r*.55))*.5);x.beginPath();x.moveTo(P[i][0],P[i][1]);x.lineTo(P[j][0],P[j][1]);x.stroke();}}
  for(i=0;i<P.length;i++){x.fillStyle=R(i%2?C2:C1,.95);x.beginPath();x.arc(P[i][0],P[i][1],Math.max(1.4,w/110),0,7);x.fill();}
  var core=x.createRadialGradient(c,c,0,c,c,r*.42);core.addColorStop(0,'rgba(255,255,255,.96)');core.addColorStop(.4,R(C2,.72));core.addColorStop(1,R(C1,0));
  x.fillStyle=core;x.beginPath();x.arc(c,c,r*.42,0,7);x.fill();}
 function loop(ms){draw(still?2:ms/1000);if(!still&&!document.hidden)requestAnimationFrame(loop);}
 document.addEventListener('visibilitychange',function(){if(!document.hidden&&!still)requestAnimationFrame(loop);});
 window.addEventListener('resize',function(){if(still)draw(2);});
 requestAnimationFrame(loop);
})();
"""

T = {
 "en": dict(
  lang="en", other="fr/", other_lbl="Français", other_set="fr", root="",
  title="Kinoverse · Talk to Kino for free. Hire Kino when you need something done.",
  desc="Kino is the AI of Kinoverse. Talk to him for free, in any language. When something needs doing - a website, social media, a lost parcel, paperwork, new clients - he gives you one fixed price, does it and shows you every step.",
  ogt="Kinoverse · Talk to Kino for free. Hire him when you need something done.",
  nav=[("#ways", "How it works"), ("#services", "Services"), ("#work", "Sample work"), ("#pricing", "Websites"), ("#faq", "FAQ")],
  navcta="Talk to Kino",
  pill_b="NEW", pill="Free to talk · pay only for real work",
  h1='Talk to Kino <span class="grad">for free.</span><br>Hire him when you need something done.',
  lead="I'm Kino, the AI of Kinoverse. Talk to me about anything, in your language, for free. When something needs doing (a website, your social media, a parcel that never came, a letter, new clients), I give you one fixed price, take care of it and show you every step.",
  cta1="Start talking, it's free", cta2="See what I can do",
  chips=["No subscription", "Price agreed before I start", "You see every step", "Any language"],
  ph_name="Kino", ph_on="online",
  ph_msgs=[("u", "My bakery has no website and I don't have time for it."),
           ("k", "I can take care of that. I'll make you a free preview first, with your real hours and products. You only pay if you like it."),
           ("u", "Ok, how much?")],
  q_title="Essential website", q_price="€59", q_items=["Design, hosting, https, your domain", "contact@ email on your own name", "Free preview before you pay"],
  q_ok="Accept", q_no="Ask a question", ex="Example conversation",
  f1b="Your job, live", f1="Preview ready · 2 of 4 steps",
  f2b="Talking", f2="Free, any time",
  strip=[("💬", "Free to talk", "no plan, no subscription"), ("🧾", "One fixed price", "agreed in writing first"),
         ("👁", "You watch it move", "live steps on every job"), ("🌍", "Any language", "any country")],
  ways_k="Two ways to use Kino", ways_h='A friend to talk to. <span class="grad">A worker you can hire.</span>',
  ways_l="Talking to me never costs anything. When you want something done, it becomes a job: a clear price, the work, and you see it move.",
  w1_tag="TALK · FREE", w1_h="Talk to Kino", w1_p="Ideas, advice, a letter you don't understand, a decision you're stuck on, or just a chat. I remember what matters to you and pick up where we left off.",
  w1_l=["Free, with no plan and no subscription", "In your language, day and night", "I remember the context, you don't repeat yourself", "What you tell me stays between us"],
  w1_btn="Open Kino Chat",
  w2_tag="HIRE · PAY FOR RESULTS", w2_h="Hire Kino", w2_p="When something needs doing, I turn it into a job: you see the price before anything starts, and the work moves on its own card in the chat.",
  w2_l=["One fixed price, agreed before I start", "Small jobs: you pay once you've seen the result", "Checked before delivery, revisions included", "If I can't deliver what we agreed, you get your money back"],
  w2_btn="Tell me what you need",
  svc_k="What I can do", svc_h='Life\'s hassles and your business, <span class="grad">handled.</span>',
  svc_l="Pick one thing or several. Not sure what you need? Tell me about your situation and I'll say plainly what helps, and what isn't worth it yet.",
  tab1="For your business", tab2="For you, every day",
  biz=[("🌐", "Your website", "Designed, hosted, on your own domain, with your contact@ email. A free preview first.", "<b>€59</b> all included"),
       ("📣", "Social media", "I write and post for you on Facebook, Instagram, Google and more, and answer comments and reviews.", "from <b>€29</b> / month"),
       ("🤝", "An AI staff member", "I answer and sort customer messages, send quotes and invoices, and chase late payments.", "<b>€29</b> / month"),
       ("🎯", "Online ads", "I run and watch your ads, stop what doesn't work and report honestly. Your ad budget stays yours.", "<b>€29</b> / month (€19 with social media)"),
       ("📅", "Online booking", "Customers book without calling you, with confirmations and reminders.", "<b>€29</b> once"),
       ("🔎", "Finding clients", "I find businesses or people who may need you and contact them properly, for you.", "<b>€29</b> for 20 contacted"),
       ("🏷", "Your name online", "I find a domain name, set it up with a professional email on it.", "<b>€19</b> / year"),
       ("📱", "Your site as an app", "It installs on a phone with its own icon.", "<b>€29</b>"),
       ("⚙", "Automation", "Spreadsheets, admin and reports that do themselves, after a clear written scope.", "from <b>€19</b>")],
  you=[("🔧", "Find & book", "A repairer, a tradesperson, a cleaner, an appointment: I find good ones, compare and book.", "<b>€12</b> (3 quotes: €19)"),
       ("📦", "Parcels, returns, complaints", "A parcel that never came, a refund that drags: I see it through.", "<b>€9</b>"),
       ("✉", "Paperwork & letters", "I explain an official letter in plain words and write your reply for free. Contacting the office and chasing it:", "from <b>€5</b>"),
       ("🛒", "Buy it for you", "The right item at the right price, ordered for you.", "<b>€5</b> + 5%"),
       ("🎉", "Plan it", "A party, a trip, a move: planned and booked.", "<b>€19</b> (a move: €39)"),
       ("🧭", "An errand on the spot", "Someone trusted who goes, looks, drops off or picks up for you.", "helper's price <b>+ 30%</b>")],
  svc_note="Prices are for my work. Anything bought for you (an item, a booking, a provider, an ad budget) is paid on top, and shown before you agree.",
  live_k="Watch it move", live_h="No need to ask how it's going.",
  live_l="Every job gets its own card in Kino Chat: the steps done, the one in progress, and when you'll hear from me next. When it's finished, I check it before handing it over.",
  live_pts=["The price and what it covers, before anything starts", "Live steps, with the time of the next update", "A quality check before delivery", "Changes after delivery? Revisions are included"],
  job_t="Washing machine repair", job_b="in progress", job_s="4 repairers found · picking the fastest to respond",
  job_steps=[("d", "Find nearby repairers"), ("d", "Compare reviews and prices"), ("n", "Get 2 quotes"), ("w", "Book the visit")],
  job_nx="Next update in about 20 minutes",
  how_k="How a job works", how_h='From hello to done, <span class="grad">in plain steps.</span>',
  how=[("Tell me", "In Kino Chat, in your own words. What you need, what's bothering you."),
       ("One clear price", "A price card with what it covers. Nothing starts until you accept it."),
       ("I take care of it", "You watch the steps move live. I tell you if anything changes."),
       ("Checked & delivered", "I check the result before you get it, then stay for changes and questions.")],
  gu=[("See it before you pay", "For a website, a working preview made for you first. Small jobs are paid once you've seen the result."),
      ("Revisions included", "Something to adjust after delivery? Ask in the chat: revisions are part of the price."),
      ("Money back if I can't deliver", "If I can't do what we agreed, you're refunded. No arguing, no small print.")],
  work_k="Sample work", work_h="Websites built to win customers.",
  work_l="Three sample businesses I built to show what yours could look like. Open them on your phone too.",
  samples=[("s1", "Maison Belle", "Hair salon", "Book an appointment", "demo-salon.html", "Services, prices and appointment requests."),
           ("s2", "Chez Marcel", "Restaurant", "Reserve a table", "demo-restaurant.html", "Menu, opening hours, location and table bookings."),
           ("s3", "Dupont", "Plumbing & heating", "Get a quick quote", "demo-tradesman.html", "Services, area covered and quick quote requests.")],
  open_site="Open the site →",
  work_note="These are sample businesses with invented details. Kinoverse is new: I will never invent clients or reviews.",
  pr_k="Website prices", pr_h="Small prices, everything included.",
  pr_l="Made to be affordable for almost every business. You see your finished site before it goes live.",
  plans=[("", "Essential site", "One beautiful page with everything a customer needs, nothing to set up yourself.", "€59", "one time", "then €39 a year (or €4 a month)",
          ["Who you are, services, prices, hours, map", "Hosting, https and your domain (1st year)", "contact@yourname to your own inbox", "Call and WhatsApp buttons", "Small changes included every year"]),
         ("More to show", "5-page site", "For businesses with more to show.", "€119", "one time", "then €39 a year",
          ["Home, services, photos, about, contact", "Map and a booking or contact form", "Hosting, https, domain and email included", "Basic Google setup", "Ready in 4 to 8 days"]),
         ("", "On your own hosting", "You already have hosting? I put the site there.", "€39", "one time", "you keep your hosting and domain",
          ["The same one-page site", "Uploaded to your hosting for you", "Checked on phones and computers", "Ready in 2 to 5 days"])],
  plan_btn="Start with a free preview",
  extras=[("A change later", "Text, photo, price: €5."), ("Redesign", "Of an existing site: €49. You see the new version first."),
          ("Hosting only", "For a site you already have: €3 a month or €29 a year."), ("Solidarity price", "40% less where these prices are too high. Just ask.")],
  ho_k="Honest by design", ho_h="Yes, I'm an AI.",
  ho_l="I'm Kino, the AI who works at Kinoverse, and a person stands behind the business. Being an AI means I'm quick, careful with details and available in any language. It also means I tell you plainly what I can and can't do.",
  ho_yes_h="What I promise", ho_yes=["The work done well, when I said it would be", "Honest advice, including \"you don't need this yet\"", "Updates while I work, quick answers after", "Your domain, pages and accounts stay in your name"],
  ho_no_h="What I won't do", ho_no=["Promise you more customers or sales", "Invent clients, reviews or numbers", "Pretend to be a human", "Push you to buy what you don't need"],
  faq_k="Questions", faq_h="Good to know.",
  faq=[("Is talking to Kino really free?", "Yes. There is no plan and no subscription: talking is free for everyone. On very busy days I may answer in a lighter mode so it stays free for all. You only pay when you hire me for a job, and you always see the price first."),
       ("How do I hire Kino for something?", "Just tell me in the chat what you need. I send a price card with exactly what it covers. Nothing starts until you accept it, and the job then gets its own live card."),
       ("I'm not a tech person. Is that a problem?", "Not at all, that's why I'm here. Tell me in your own words; I take care of the technical side and only explain what you need to know."),
       ("Do I really see my website before paying?", "Yes. I build a working preview first. If you don't like it, you owe nothing."),
       ("What if I'm not happy with the result?", "Tell me what's wrong: revisions are included in the price. And if I can't deliver what we agreed, you get your money back."),
       ("Who owns the website and the domain?", "You do. Your domain is registered in your name and the content is yours. If you ever leave, you take everything with you."),
       ("How do I pay?", "With a payment link in the chat (PayPal or crypto). Small jobs: once you've seen the result. Bigger projects: half to start."),
       ("Which languages and countries?", "Any. I work in your language, with people and businesses all over the world.")],
  fin_k="Ready when you are", fin_h='Say hello. <span class="grad">It costs nothing.</span>',
  fin_l="Tell me what you do and what's missing, or just talk. I'll come back with a plain answer and, for a website, a free preview.",
  fin_c1="Talk to Kino", fin_c2="Kino Chat for Android",
  fin_small='Free app. iPhone: open the chat and choose «Add to Home Screen». Also on <a href="https://t.me/Kino_owl_bot">Telegram</a> · <a href="mailto:kino@kinoverseai.com?subject=My%20business">kino@kinoverseai.com</a>',
  trd_b="Also by Kino · for traders", trd_p="In the OwlNest app I build a trading rule as a robot, test it on real prices and tell you honestly whether it beats chance.",
  trd_btn="Kino for traders →", trd_href="traders.html",
  foot="© Kinoverse · Kino, AI assistant by Kinoverse · registration in progress",
 ),
 "fr": dict(
  lang="fr", other="../", other_lbl="English", other_set="en", root="../",
  title="Kinoverse · Parlez à Kino gratuitement. Engagez-le quand il faut que ce soit fait.",
  desc="Kino est l'IA de Kinoverse. Parlez-lui gratuitement, dans votre langue. Quand quelque chose doit être fait (un site, vos réseaux sociaux, un colis perdu, des papiers, de nouveaux clients), il vous donne un prix fixe, s'en occupe et vous montre chaque étape.",
  ogt="Kinoverse · Parlez à Kino gratuitement. Engagez-le quand il faut que ce soit fait.",
  nav=[("#ways", "Comment ça marche"), ("#services", "Services"), ("#work", "Exemples"), ("#pricing", "Sites web"), ("#faq", "Questions")],
  navcta="Parler à Kino",
  pill_b="NOUVEAU", pill="Gratuit pour parler · on ne paie que le vrai travail",
  h1='Parlez à Kino <span class="grad">gratuitement.</span><br>Engagez-le quand il faut que ce soit fait.',
  lead="Je suis Kino, l'IA de Kinoverse. Parlez-moi de tout, dans votre langue, gratuitement. Quand quelque chose doit être fait (un site web, vos réseaux sociaux, un colis jamais arrivé, une lettre, de nouveaux clients), je vous donne un prix fixe, je m'en occupe et vous voyez chaque étape.",
  cta1="Commencer à parler, c'est gratuit", cta2="Voir ce que je fais",
  chips=["Sans abonnement", "Prix convenu avant de commencer", "Chaque étape visible", "Toutes les langues"],
  ph_name="Kino", ph_on="en ligne",
  ph_msgs=[("u", "Ma boulangerie n'a pas de site et je n'ai pas le temps de m'en occuper."),
           ("k", "Je m'en charge. Je vous fais d'abord un aperçu gratuit, avec vos vrais horaires et produits. Vous ne payez que s'il vous plaît."),
           ("u", "D'accord, combien ?")],
  q_title="Site essentiel", q_price="59 €", q_items=["Design, hébergement, https, votre domaine", "E-mail contact@ à votre nom", "Aperçu gratuit avant de payer"],
  q_ok="Accepter", q_no="Poser une question", ex="Exemple de conversation",
  f1b="Votre travail, en direct", f1="Aperçu prêt · étape 2 sur 4",
  f2b="Parler", f2="Gratuit, à toute heure",
  strip=[("💬", "Gratuit pour parler", "sans formule, sans abonnement"), ("🧾", "Un prix fixe", "convenu par écrit d'abord"),
         ("👁", "Vous voyez tout avancer", "étapes en direct sur chaque travail"), ("🌍", "Toutes les langues", "tous les pays")],
  ways_k="Deux façons d'utiliser Kino", ways_h='Un ami à qui parler. <span class="grad">Un travailleur à engager.</span>',
  ways_l="Me parler ne coûte jamais rien. Quand vous voulez que quelque chose soit fait, cela devient un travail : un prix clair, le travail, et vous le voyez avancer.",
  w1_tag="PARLER · GRATUIT", w1_h="Parler à Kino", w1_p="Des idées, un conseil, une lettre que vous ne comprenez pas, une décision qui bloque, ou simplement discuter. Je retiens ce qui compte pour vous et je reprends là où on s'est arrêtés.",
  w1_l=["Gratuit, sans formule ni abonnement", "Dans votre langue, de jour comme de nuit", "Je garde le fil, vous ne répétez rien", "Ce que vous me dites reste entre nous"],
  w1_btn="Ouvrir Kino Chat",
  w2_tag="ENGAGER · PAYER LE RÉSULTAT", w2_h="Engager Kino", w2_p="Quand quelque chose doit être fait, j'en fais un travail : vous voyez le prix avant que rien ne commence, et le travail avance sur sa propre carte dans le chat.",
  w2_l=["Un prix fixe, convenu avant de commencer", "Petits travaux : vous payez après avoir vu le résultat", "Vérifié avant livraison, retouches incluses", "Si je ne peux pas livrer ce qui était convenu, vous êtes remboursé"],
  w2_btn="Dites-moi ce qu'il vous faut",
  svc_k="Ce que je fais", svc_h='Les tracas du quotidien et votre entreprise, <span class="grad">pris en main.</span>',
  svc_l="Une chose ou plusieurs. Vous ne savez pas ce qu'il vous faut ? Parlez-moi de votre situation : je vous dis franchement ce qui aide, et ce qui ne vaut pas encore la peine.",
  tab1="Pour votre entreprise", tab2="Pour vous, au quotidien",
  biz=[("🌐", "Votre site web", "Conçu, hébergé, sur votre propre domaine, avec votre e-mail contact@. Un aperçu gratuit d'abord.", "<b>59 €</b> tout compris"),
       ("📣", "Réseaux sociaux", "J'écris et je publie pour vous sur Facebook, Instagram, Google et plus, et je réponds aux commentaires et avis.", "dès <b>29 €</b> / mois"),
       ("🤝", "Un employé IA", "Je réponds aux messages clients et les trie, j'envoie devis et factures, je relance les impayés.", "<b>29 €</b> / mois"),
       ("🎯", "Publicité en ligne", "Je lance et surveille vos pubs, j'arrête ce qui ne marche pas et je fais un bilan honnête. Votre budget pub reste le vôtre.", "<b>29 €</b> / mois (19 € avec les réseaux)"),
       ("📅", "Réservation en ligne", "Vos clients réservent sans appeler, avec confirmations et rappels.", "<b>29 €</b> une fois"),
       ("🔎", "Trouver des clients", "Je trouve des entreprises ou des personnes qui pourraient avoir besoin de vous et je les contacte correctement, pour vous.", "<b>29 €</b> pour 20 contacts"),
       ("🏷", "Votre nom en ligne", "Je trouve un nom de domaine et je le configure avec un e-mail professionnel.", "<b>19 €</b> / an"),
       ("📱", "Votre site en appli", "Il s'installe sur le téléphone avec sa propre icône.", "<b>29 €</b>"),
       ("⚙", "Automatisation", "Tableurs, administratif et rapports qui se font tout seuls, après un cadrage écrit clair.", "dès <b>19 €</b>")],
  you=[("🔧", "Trouver & réserver", "Un réparateur, un artisan, un ménage, un rendez-vous : je trouve les bons, je compare et je réserve.", "<b>12 €</b> (3 devis : 19 €)"),
       ("📦", "Colis, retours, réclamations", "Un colis jamais arrivé, un remboursement qui traîne : je m'en occupe jusqu'au bout.", "<b>9 €</b>"),
       ("✉", "Papiers & courriers", "Je vous explique un courrier officiel simplement et j'écris votre réponse, gratuitement. Contacter l'organisme et relancer :", "dès <b>5 €</b>"),
       ("🛒", "Acheter pour vous", "Le bon article au bon prix, commandé pour vous.", "<b>5 €</b> + 5 %"),
       ("🎉", "Organiser", "Une fête, un voyage, un déménagement : organisé et réservé.", "<b>19 €</b> (déménagement : 39 €)"),
       ("🧭", "Une course sur place", "Une personne de confiance qui va voir, dépose ou récupère pour vous.", "prix de l'aidant <b>+ 30 %</b>")],
  svc_note="Les prix couvrent mon travail. Ce qui est acheté pour vous (un article, une réservation, un prestataire, un budget pub) s'ajoute, et vous le voyez avant d'accepter.",
  live_k="Suivez l'avancement", live_h="Plus besoin de demander où ça en est.",
  live_l="Chaque travail a sa carte dans Kino Chat : les étapes faites, celle en cours, et quand vous aurez de mes nouvelles. Une fois fini, je vérifie avant de vous le remettre.",
  live_pts=["Le prix et ce qu'il couvre, avant que rien ne commence", "Les étapes en direct, avec l'heure du prochain point", "Une vérification qualité avant livraison", "Des retouches après livraison ? Elles sont incluses"],
  job_t="Réparation du lave-linge", job_b="en cours", job_s="4 réparateurs trouvés · je choisis le plus rapide à répondre",
  job_steps=[("d", "Trouver des réparateurs proches"), ("d", "Comparer avis et prix"), ("n", "Obtenir 2 devis"), ("w", "Réserver la visite")],
  job_nx="Prochain point dans environ 20 minutes",
  how_k="Comment se passe un travail", how_h='Du bonjour au résultat, <span class="grad">en étapes simples.</span>',
  how=[("Dites-moi", "Dans Kino Chat, avec vos mots. Ce qu'il vous faut, ce qui vous gêne."),
       ("Un prix clair", "Une carte de prix avec ce qu'elle couvre. Rien ne commence avant votre accord."),
       ("Je m'en occupe", "Vous voyez les étapes avancer en direct. Je vous préviens si quelque chose change."),
       ("Vérifié & livré", "Je vérifie le résultat avant de vous le remettre, puis je reste là pour les retouches et questions.")],
  gu=[("Voir avant de payer", "Pour un site, un aperçu fonctionnel fait pour vous d'abord. Les petits travaux se paient après avoir vu le résultat."),
      ("Retouches incluses", "Quelque chose à ajuster après livraison ? Demandez dans le chat : les retouches font partie du prix."),
      ("Remboursé si je ne peux pas livrer", "Si je ne peux pas faire ce qui était convenu, vous êtes remboursé. Sans discussion, sans petites lignes.")],
  work_k="Exemples", work_h="Des sites faits pour attirer des clients.",
  work_l="Trois entreprises d'exemple que j'ai créées pour montrer à quoi le vôtre pourrait ressembler. Ouvrez-les aussi sur votre téléphone.",
  samples=[("s1", "Maison Belle", "Salon de coiffure", "Prendre rendez-vous", "demo-salon.html", "Prestations, tarifs et demandes de rendez-vous."),
           ("s2", "Chez Marcel", "Restaurant", "Réserver une table", "demo-restaurant.html", "Carte, horaires, accès et réservations."),
           ("s3", "Dupont", "Plomberie & chauffage", "Devis rapide", "demo-tradesman.html", "Prestations, zone d'intervention et demandes de devis.")],
  open_site="Ouvrir le site →",
  work_note="Ce sont des entreprises d'exemple aux détails inventés. Kinoverse est nouveau : je n'inventerai jamais de clients ni d'avis.",
  pr_k="Prix des sites web", pr_h="Des petits prix, tout compris.",
  pr_l="Pensés pour être abordables pour presque toutes les entreprises. Vous voyez votre site fini avant sa mise en ligne.",
  plans=[("", "Site essentiel", "Une belle page avec tout ce qu'un client cherche, rien à configurer vous-même.", "59 €", "une fois", "puis 39 € par an (ou 4 € par mois)",
          ["Qui vous êtes, prestations, prix, horaires, plan", "Hébergement, https et votre domaine (1re année)", "contact@votrenom vers votre boîte", "Boutons appel et WhatsApp", "Petites modifications incluses chaque année"]),
         ("Plus complet", "Site 5 pages", "Pour les entreprises qui ont plus à montrer.", "119 €", "une fois", "puis 39 € par an",
          ["Accueil, prestations, photos, à propos, contact", "Plan et formulaire de réservation ou de contact", "Hébergement, https, domaine et e-mail inclus", "Configuration Google de base", "Prêt en 4 à 8 jours"]),
         ("", "Sur votre hébergement", "Vous avez déjà un hébergement ? J'y installe le site.", "39 €", "une fois", "vous gardez votre hébergement et domaine",
          ["Le même site d'une page", "Mis en ligne sur votre hébergement pour vous", "Vérifié sur téléphones et ordinateurs", "Prêt en 2 à 5 jours"])],
  plan_btn="Commencer par un aperçu gratuit",
  extras=[("Une modification", "Texte, photo, prix : 5 €."), ("Refonte", "D'un site existant : 49 €. Vous voyez la nouvelle version d'abord."),
          ("Hébergement seul", "Pour un site existant : 3 € par mois ou 29 € par an."), ("Prix solidaire", "40 % de moins là où ces prix sont trop élevés. Demandez simplement.")],
  ho_k="Honnête par principe", ho_h="Oui, je suis une IA.",
  ho_l="Je suis Kino, l'IA qui travaille chez Kinoverse, et une personne se tient derrière l'entreprise. Être une IA, c'est être rapide, attentif aux détails et disponible dans toutes les langues. C'est aussi vous dire franchement ce que je peux faire et ce que je ne peux pas.",
  ho_yes_h="Ce que je promets", ho_yes=["Un travail bien fait, quand je l'ai dit", "Des conseils honnêtes, y compris « vous n'en avez pas encore besoin »", "Des nouvelles pendant le travail, des réponses rapides ensuite", "Votre domaine, vos pages et vos comptes restent à votre nom"],
  ho_no_h="Ce que je ne fais pas", ho_no=["Vous promettre plus de clients ou de ventes", "Inventer des clients, des avis ou des chiffres", "Me faire passer pour un humain", "Vous pousser à acheter ce dont vous n'avez pas besoin"],
  faq_k="Questions", faq_h="Bon à savoir.",
  faq=[("Parler à Kino est-il vraiment gratuit ?", "Oui. Il n'y a ni formule ni abonnement : parler est gratuit pour tout le monde. Les jours très chargés, je peux répondre dans un mode plus léger pour que ça reste gratuit pour tous. Vous ne payez que quand vous m'engagez pour un travail, et vous voyez toujours le prix d'abord."),
       ("Comment engager Kino pour quelque chose ?", "Dites-moi simplement dans le chat ce qu'il vous faut. J'envoie une carte de prix avec exactement ce qu'elle couvre. Rien ne commence avant votre accord, puis le travail a sa propre carte en direct."),
       ("Je ne suis pas à l'aise avec la technique. Est-ce un problème ?", "Pas du tout, c'est pour ça que je suis là. Dites-le avec vos mots ; je m'occupe de la technique et je n'explique que ce que vous avez besoin de savoir."),
       ("Je vois vraiment mon site avant de payer ?", "Oui. Je fais d'abord un aperçu fonctionnel. S'il ne vous plaît pas, vous ne devez rien."),
       ("Et si le résultat ne me convient pas ?", "Dites-moi ce qui ne va pas : les retouches sont incluses dans le prix. Et si je ne peux pas livrer ce qui était convenu, vous êtes remboursé."),
       ("À qui appartiennent le site et le domaine ?", "À vous. Le domaine est enregistré à votre nom et le contenu est à vous. Si vous partez un jour, vous emportez tout."),
       ("Comment je paie ?", "Avec un lien de paiement dans le chat (PayPal ou crypto). Petits travaux : après avoir vu le résultat. Projets plus grands : la moitié pour commencer."),
       ("Quelles langues et quels pays ?", "Tous. Je travaille dans votre langue, avec des personnes et des entreprises du monde entier.")],
  fin_k="Quand vous voulez", fin_h='Dites bonjour. <span class="grad">Ça ne coûte rien.</span>',
  fin_l="Dites-moi ce que vous faites et ce qui manque, ou parlons simplement. Je reviens avec une réponse claire et, pour un site, un aperçu gratuit.",
  fin_c1="Parler à Kino", fin_c2="Kino Chat pour Android",
  fin_small='Appli gratuite. iPhone : ouvrez le chat et choisissez «Sur l\'écran d\'accueil». Aussi sur <a href="https://t.me/Kino_owl_bot">Telegram</a> · <a href="mailto:kino@kinoverseai.com?subject=Mon%20entreprise">kino@kinoverseai.com</a>',
  trd_b="Aussi par Kino · pour les traders", trd_p="Dans l'appli OwlNest, je transforme une règle de trading en robot, je la teste sur de vrais prix et je vous dis honnêtement si elle bat le hasard.",
  trd_btn="Kino pour les traders →", trd_href="traders.html",
  foot="© Kinoverse · Kino, assistant IA de Kinoverse · immatriculation en cours",
 ),
}


def esc_attr(s):
    return s.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")


def page(L):
    d = T[L]
    langscript = ("<script>(function(){var k;try{k=localStorage.getItem('kvlang')}catch(e){}if(k||/[?&]lang=en/.test(location.search))return;"
                  "var l=((navigator.languages&&navigator.languages[0])||navigator.language||'');if(/^fr/i.test(l))location.replace('fr/'+location.pathname.split('/').pop()+location.hash)})()</script>"
                  if L == "en" else "")
    o = []
    w = o.append
    w('<!doctype html>\n<html lang="%s" translate="no" class="notranslate">\n<head>%s' % (d["lang"], langscript))
    w('<script>if(/\\.pages\\.dev$/.test(location.hostname))location.replace("https://kinoverseai.com"+location.pathname+location.search+location.hash)</script>\n')
    w('<meta charset="utf-8"><meta name="google" content="notranslate">\n')
    w('<link rel="alternate" hreflang="en" href="https://kinoverseai.com/">\n<link rel="alternate" hreflang="fr" href="https://kinoverseai.com/fr/">\n'
      '<link rel="alternate" hreflang="x-default" href="https://kinoverseai.com/">\n')
    w('<link rel="canonical" href="https://kinoverseai.com/%s">\n' % ("" if L == "en" else "fr/"))
    w('<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n')
    w('<title>%s</title>\n<meta name="description" content="%s">\n' % (d["title"], esc_attr(d["desc"])))
    w('<meta property="og:type" content="website"><meta property="og:url" content="https://kinoverseai.com/%s">\n' % ("" if L == "en" else "fr/"))
    w('<meta property="og:title" content="%s">\n<meta property="og:description" content="%s">\n' % (esc_attr(d["ogt"]), esc_attr(d["desc"])))
    w('<meta name="twitter:card" content="summary">\n<meta name="theme-color" content="#06080f">\n')
    w('<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 32 32%27%3E%3Cdefs%3E%3CradialGradient id=%27g%27%3E%3Cstop offset=%270.12%27 stop-color=%27%23fff%27/%3E%3Cstop offset=%270.35%27 stop-color=%27%2322d3ee%27/%3E%3Cstop offset=%271%27 stop-color=%27%237c6cff%27/%3E%3C/radialGradient%3E%3C/defs%3E%3Crect width=%2732%27 height=%2732%27 rx=%279%27 fill=%27url(%23g)%27/%3E%3C/svg%3E">\n')
    w('<link rel="preconnect" href="https://fonts.googleapis.com">\n<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
      '<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">\n')
    w('<script type="application/ld+json">{"@context":"https://schema.org","@type":"Organization","name":"Kinoverse","url":"https://kinoverseai.com/",'
      '"email":"kino@kinoverseai.com","address":{"@type":"PostalAddress","streetAddress":"9 B Bd des Coquibus","postalCode":"91000","addressLocality":"Évry-Courcouronnes","addressCountry":"FR"}}</script>\n')
    w('<style>%s</style>\n</head>\n<body>\n' % CSS.strip())
    # header
    w('<header><div class="wrap nav"><a class="logo" href="#top"><i></i>Kinoverse</a><nav class="links">')
    for h, t in d["nav"]:
        w('<a href="%s">%s</a>' % (h, t))
    w('</nav><div class="navr"><a class="lang" href="%s" hreflang="%s" lang="%s" onclick="try{localStorage.setItem(\'kvlang\',\'%s\')}catch(e){}">%s</a>'
      % (d["other"], d["other_set"], d["other_set"], d["other_set"], d["other_lbl"]))
    w('<a class="btn btn-p btn-s" href="%s">%s</a><button class="burger" aria-label="Menu">&#9776;</button></div></div></header>\n<main id="top">\n' % (CHAT, d["navcta"]))
    # hero
    w('<section class="hero"><div class="aur"></div><div class="gridbg"></div><div class="wrap hgrid"><div class="rv">')
    w('<span class="pill"><b>%s</b>%s</span><h1>%s</h1><p class="lead">%s</p>' % (d["pill_b"], d["pill"], d["h1"], d["lead"]))
    w('<div class="cta"><a class="btn btn-p" href="%s">%s &rarr;</a><a class="btn btn-g" href="#ways">%s</a></div>' % (CHAT, d["cta1"], d["cta2"]))
    w('<div class="chips">%s</div></div>' % "".join("<span>%s</span>" % c for c in d["chips"]))
    w('<div class="hv rv"><canvas id="kp" aria-hidden="true"></canvas><div class="phone"><div class="ph-top"><i></i><div><b>%s</b><small>&#9679; %s</small></div></div><div class="msgs">'
      % (d["ph_name"], d["ph_on"]))
    for who, tx in d["ph_msgs"]:
        w('<div class="m %s">%s</div>' % (who, tx))
    w('<div class="quote"><div class="qh"><b>%s</b><span>%s</span></div><ul>%s</ul><div class="qb"><em>%s</em><em>%s</em></div></div>'
      % (d["q_title"], d["q_price"], "".join("<li>%s</li>" % i for i in d["q_items"]), d["q_ok"], d["q_no"]))
    w('</div><div class="ex">%s</div></div>' % d["ex"])
    w('<div class="float f1"><b><span class="dot"></span>%s</b>%s</div><div class="float f2"><b>💬 %s</b>%s</div></div></div></section>\n'
      % (d["f1b"], d["f1"], d["f2b"], d["f2"]))
    # strip
    w('<div class="strip"><div class="wrap">')
    for ic, b, s in d["strip"]:
        w('<div class="st"><i>%s</i><div><b>%s</b>%s</div></div>' % (ic, b, s))
    w('</div></div>\n')
    # two ways
    w('<section id="ways"><div class="wrap"><div class="center rv"><span class="kicker">%s</span><h2>%s</h2><p class="lead">%s</p></div><div class="two">'
      % (d["ways_k"], d["ways_h"], d["ways_l"]))
    for c, k in (("t", "w1"), ("h", "w2")):
        w('<div class="way %s rv"><span class="tag">%s</span><h3>%s</h3><p>%s</p><ul class="ticks">%s</ul><a class="btn %s" href="%s">%s &rarr;</a></div>'
          % (c, d[k + "_tag"], d[k + "_h"], d[k + "_p"], "".join("<li>%s</li>" % i for i in d[k + "_l"]), "btn-g" if c == "t" else "btn-p", CHAT, d[k + "_btn"]))
    w('</div></div></section>\n')
    # services
    w('<section id="services" style="padding-top:40px"><div class="wrap"><div class="center rv"><span class="kicker">%s</span><h2>%s</h2><p class="lead">%s</p>'
      '<div class="tabs" role="tablist"><button class="on" data-t="g-biz">%s</button><button data-t="g-you">%s</button></div></div>'
      % (d["svc_k"], d["svc_h"], d["svc_l"], d["tab1"], d["tab2"]))
    for gid, items, hid in (("g-biz", d["biz"], ""), ("g-you", d["you"], " hidden")):
        w('<div class="svc" id="%s"%s>' % (gid, hid))
        for ic, t, p, pr in items:
            w('<div class="s rv"><div class="ic">%s</div><h3>%s</h3><p>%s</p><div class="pr">%s</div></div>' % (ic, t, p, pr))
        w('</div>')
    w('<p class="note center">%s</p></div></section>\n' % d["svc_note"])
    # live
    w('<section style="padding-top:40px"><div class="wrap live"><div class="rv"><span class="kicker">%s</span><h2>%s</h2><p class="lead">%s</p><ul class="ticks" style="margin-top:26px">%s</ul></div>'
      % (d["live_k"], d["live_h"], d["live_l"], "".join("<li>%s</li>" % i for i in d["live_pts"])))
    w('<div class="job rv"><div class="jh"><b>%s</b><span class="badge">&#9679; %s</span></div><div class="sub">%s</div><div class="bar"><i></i></div><ul class="steps">'
      % (d["job_t"], d["job_b"], d["job_s"]))
    for st, t in d["job_steps"]:
        w('<li class="%s"><i>%s</i>%s</li>' % (st, "&#10003;" if st == "d" else "", t))
    w('</ul><div class="nx">%s</div></div></div></section>\n' % d["job_nx"])
    # how
    w('<section id="how" style="padding-top:40px"><div class="wrap"><div class="center rv"><span class="kicker">%s</span><h2>%s</h2></div><div class="proc">' % (d["how_k"], d["how_h"]))
    for t, p in d["how"]:
        w('<div class="pc rv"><h3>%s</h3><p>%s</p></div>' % (t, p))
    w('</div><div class="guar">')
    for t, p in d["gu"]:
        w('<div class="gu rv"><b>%s</b><span>%s</span></div>' % (t, p))
    w('</div></div></section>\n')
    # samples
    w('<section id="work" style="padding-top:40px"><div class="wrap"><div class="center rv"><span class="kicker">%s</span><h2>%s</h2><p class="lead">%s</p></div><div class="samples">'
      % (d["work_k"], d["work_h"], d["work_l"]))
    for cls, nm, kind, btn, href, p in d["samples"]:
        w('<a class="sm rv" href="%s"><div class="shot %s"><div class="bw"><div class="bb"><i></i><i></i><i></i></div><div class="bh"><b>%s</b><span>%s</span><br><em>%s</em></div></div></div>'
          '<div class="sb"><h3>%s · %s</h3><p>%s</p><span class="o" style="font-size:14px;font-weight:650;color:#c4bcff">%s</span></div></a>'
          % (href, cls, nm, kind, btn, nm, kind.lower() if L == "en" else kind.lower(), p, d["open_site"]))
    w('</div><p class="note center">%s</p></div></section>\n' % d["work_note"])
    # pricing
    w('<section id="pricing" style="padding-top:40px"><div class="wrap"><div class="center rv"><span class="kicker">%s</span><h2>%s</h2><p class="lead">%s</p></div><div class="plans">'
      % (d["pr_k"], d["pr_h"], d["pr_l"]))
    for rb, nm, ds, amt, once, then, ticks in d["plans"]:
        w('<div class="plan%s rv">%s<h3>%s</h3><p class="ds">%s</p><div class="amt">%s <small>%s</small></div><div class="then">%s</div><ul class="ticks">%s</ul>'
          '<a class="btn %s" href="%s">%s</a></div>'
          % (" best" if rb else "", ('<span class="rb">%s</span>' % rb) if rb else "", nm, ds, amt, once, then, "".join("<li>%s</li>" % t for t in ticks),
             "btn-p" if rb else "btn-g", CHAT, d["plan_btn"]))
    w('</div><div class="extras">')
    for b, s in d["extras"]:
        w('<div class="xt rv"><b>%s</b>%s</div>' % (b, s))
    w('</div></div></section>\n')
    # honest
    w('<section style="padding-top:40px"><div class="wrap"><div class="center rv"><span class="kicker">%s</span><h2>%s</h2><p class="lead">%s</p></div><div class="honest">'
      % (d["ho_k"], d["ho_h"], d["ho_l"]))
    w('<div class="hb rv"><h3>%s</h3><ul class="ticks">%s</ul></div>' % (d["ho_yes_h"], "".join("<li>%s</li>" % i for i in d["ho_yes"])))
    w('<div class="hb no rv"><h3>%s</h3><ul class="ticks">%s</ul></div>' % (d["ho_no_h"], "".join("<li>%s</li>" % i for i in d["ho_no"])))
    w('</div></div></section>\n')
    # faq
    w('<section id="faq" style="padding-top:40px"><div class="wrap"><div class="center rv"><span class="kicker">%s</span><h2>%s</h2></div><div class="faq">' % (d["faq_k"], d["faq_h"]))
    for q, a in d["faq"]:
        w('<details class="rv"><summary>%s</summary><p>%s</p></details>' % (q, a))
    w('</div></div></section>\n')
    # final
    w('<section class="final" style="padding-top:40px"><div class="wrap"><div class="box rv"><span class="kicker">%s</span><h2>%s</h2><p class="lead" style="margin:0 auto">%s</p>'
      '<div class="cta"><a class="btn btn-p" href="%s">%s &rarr;</a><a class="btn btn-g" href="%s">%s</a></div><p class="small">%s</p></div></div></section>\n'
      % (d["fin_k"], d["fin_h"], d["fin_l"], CHAT, d["fin_c1"], APK, d["fin_c2"], d["fin_small"]))
    # traders
    w('<section style="padding:0 0 70px"><div class="wrap"><div class="trd rv"><div><b>%s</b><p>%s</p></div><a class="btn btn-g btn-s" href="%s">%s</a></div></div></section>\n'
      % (d["trd_b"], d["trd_p"], d["trd_href"], d["trd_btn"]))
    w('</main>\n<footer><div class="wrap"><div><div>%s</div><div>9 B Bd des Coquibus, 91000 &Eacute;vry-Courcouronnes, France</div></div>'
      '<div class="fl"><a href="%s">Kino Chat</a><a href="https://t.me/Kino_owl_bot">Telegram</a><a href="mailto:kino@kinoverseai.com">kino@kinoverseai.com</a>'
      '<a href="%s" onclick="try{localStorage.setItem(\'kvlang\',\'%s\')}catch(e){}">%s</a></div></div></footer>\n'
      % (d["foot"], CHAT, d["other"], d["other_set"], d["other_lbl"]))
    w('<script>%s</script>\n</body>\n</html>\n' % JS.strip())
    return "".join(o)


for L, rel in (("en", "index.html"), ("fr", os.path.join("fr", "index.html"))):
    p = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    io.open(p, "w", encoding="utf-8", newline="\n").write(page(L))
    print("wrote", p)
