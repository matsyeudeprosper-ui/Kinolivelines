# -*- coding: utf-8 -*-
"""Builds kinoverseai.com (English at /, French at /fr/) from one template.

2026-12-07 (1st version): "Talk to Kino for free. Hire Kino when you need something done."
2026-12-07 (owner site review, 15 points): Kino first - companion, everyday life, personal projects, business; a short home page
with a real "Meet Kino" box (kino_meet.chat_kv through /meet_chat: hard limits, spend guard); the catalogue and website packages
on services.html; every price read from robots/kinoverse_offer.json (no hardcoded number, no public automatic discount);
only the payment rails really live (PayPal, crypto via NOWPayments); legal notice, privacy, terms, refunds; fictional demos
labelled; links into Kino Chat carry the request (?ask=) and the place they came from (?src=)."""
import io, json, os, re, sys, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else r"C:\KinoWorld\projects\kinoverse\site"
OFFER = os.path.join(HERE, "..", "robots", "kinoverse_offer.json")
SITE = "https://kinoverseai.com/"
CHATAPP = "https://chat.kinoverseai.com/kinochat"
MEET_API = "https://chat.kinoverseai.com/meet_chat"
APK = "https://kinoverse26-byte.github.io/app/KinoChat.apk"
EMAIL = "kino@kinoverseai.com"
UPDATED = {"en": "7 December 2026", "fr": "7 décembre 2026"}

# 2026-12-08: Kino's face on the site = the approved sphere (pictures made by review/ui2/make_presence.py)
def _face(px):
    import base64
    from PIL import Image
    b = io.BytesIO()
    Image.open(os.path.join(HERE, "ui2", "orb_still.png")).resize((px, px), Image.LANCZOS).save(b, "WEBP", quality=82)
    return "data:image/webp;base64," + base64.b64encode(b.getvalue()).decode()
FACE64 = _face(72)
OF = json.load(io.open(OFFER, encoding="utf-8"))
SVC = {s["name"]: s for s in OF["services"]}
ADDRESS = OF.get("postal_address") or ""


def svc(name):
    if name not in SVC:
        raise SystemExit("kinoverse_offer.json has no service named %r - the site never invents a price" % name)
    return SVC[name]


def eur(n, L):
    n = ("%g" % float(n))
    return ("€" + n) if L == "en" else (n.replace(".", ",") + " €")


PER = {"en": {"month": "/ month", "year": "/ year"}, "fr": {"month": "/ mois", "year": "/ an"}}


def price(name, L, bold=True):
    """the price line of one offer service, in the page language - straight from kinoverse_offer.json"""
    s = svc(name)
    b = (lambda x: "<b>%s</b>" % x) if bold else (lambda x: x)
    if s.get("price_eur") is not None:
        p = b(eur(s["price_eur"], L))
    elif s.get("from_eur") is not None:
        p = ("from " if L == "en" else "dès ") + b(eur(s["from_eur"], L))
    else:
        return ""
    if s.get("per"):
        p += " " + PER[L][s["per"]]
    return p


def num(name, key):
    return svc(name)[key]


def then_numbers(name):
    """the yearly / monthly follow-up of a package, read from its 'then' text in the offer (numbers only)"""
    t = svc(name).get("then") or ""
    ns = re.findall(r"(\d+(?:[.,]\d+)?)\s*EUR", t)
    return ns[0] if ns else None, ns[1] if len(ns) > 1 else None


def days(name, L):
    d = str(svc(name).get("delivery_days") or "")
    if re.fullmatch(r"\d+-\d+", d):
        a, z = d.split("-")
        return ("Ready in %s to %s days" % (a, z)) if L == "en" else ("Prêt en %s à %s jours" % (a, z))
    return ""


def chat(src, ask=""):
    q = {"src": src}
    if ask:
        q["ask"] = ask
    return CHATAPP + "?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)


def esc(s):
    return str(s).replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")


CSS = r"""
:root{--bg:#06080f;--bg2:#0b0f1a;--card:rgba(255,255,255,.035);--card2:rgba(255,255,255,.06);--line:rgba(255,255,255,.09);
--line2:rgba(255,255,255,.16);--tx:#eef0f7;--mu:#a3abbf;--mu2:#8a93a8;--v:#7c6cff;--c:#22d3ee;--g:#34d399;
--grad:linear-gradient(120deg,#8b7bff 0%,#5ab4ff 50%,#22d3ee 100%);--r:20px}
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth;-webkit-text-size-adjust:100%;scroll-padding-top:84px}
body{background:var(--bg);color:var(--tx);font-family:Inter,system-ui,-apple-system,"Segoe UI",sans-serif;font-size:16px;line-height:1.6;
-webkit-font-smoothing:antialiased;overflow-x:hidden}
img,canvas{max-width:100%}
a{color:inherit;text-decoration:none}
:focus-visible{outline:2px solid #a99fff;outline-offset:3px;border-radius:8px}
.skip{position:absolute;left:-9999px;top:8px;z-index:100;background:#fff;color:#0a0d18;padding:10px 14px;border-radius:10px;font-weight:650}
.skip:focus{left:12px}
.wrap{max-width:1180px;margin:0 auto;padding:0 24px}
.grad{background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent}
.kicker{display:inline-flex;align-items:center;gap:8px;font-size:12.5px;font-weight:650;letter-spacing:.1em;text-transform:uppercase;color:#c4bcff}
.kicker:before{content:"";width:18px;height:1px;background:currentColor;opacity:.7}
h1,h2,h3{letter-spacing:-.025em;line-height:1.12;font-weight:750;overflow-wrap:break-word}
h2{font-size:clamp(28px,4vw,46px);margin:14px 0}
.lead{color:var(--mu);font-size:clamp(16px,1.6vw,18.5px);max-width:640px}
section{padding:96px 0;position:relative}
.center{text-align:center}.center .lead{margin:0 auto}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;font-weight:650;font-size:15px;padding:13px 22px;border-radius:14px;
transition:transform .2s,box-shadow .2s,background .2s;cursor:pointer;border:0;text-align:center;max-width:100%;line-height:1.3}
.btn:hover{transform:translateY(-1px)}
.btn-p{background:#fff;color:#0a0d18;box-shadow:0 8px 30px rgba(124,108,255,.35)}
.btn-p:hover{box-shadow:0 12px 40px rgba(124,108,255,.5)}
.btn-g{background:var(--card2);border:1px solid var(--line2);color:var(--tx)}
.btn-g:hover{background:rgba(255,255,255,.1)}
.btn-s{padding:9px 15px;font-size:14px;border-radius:12px}
/* header */
header{position:fixed;top:0;left:0;right:0;z-index:50;transition:background .3s,border-color .3s;border-bottom:1px solid transparent}
header.sc,header.op{background:rgba(6,8,15,.9);backdrop-filter:blur(18px) saturate(1.4);-webkit-backdrop-filter:blur(18px) saturate(1.4);border-color:var(--line)}
/* a blurred header becomes the box its fixed children sit in: the open menu would stop at the header's bottom */
header.op{background:#06080f;backdrop-filter:none;-webkit-backdrop-filter:none}
.nav{display:flex;align-items:center;justify-content:space-between;height:68px;gap:14px}
.logo{display:flex;align-items:center;gap:10px;font-weight:750;font-size:18px;letter-spacing:-.02em;flex:0 0 auto}
.logo i{width:28px;height:28px;border-radius:9px;border-radius:50%;background:var(--kf) center/118% no-repeat;
box-shadow:0 0 18px rgba(40,220,170,.45)}
.links{display:flex;gap:4px;align-items:center}
.links a{font-size:14.5px;color:var(--mu);padding:8px 12px;border-radius:10px;transition:color .2s,background .2s}
.links a:hover,.links a[aria-current]{color:var(--tx);background:var(--card2)}
.navr{display:flex;align-items:center;gap:10px}
.lang{font-size:13.5px;color:var(--mu);border:1px solid var(--line2);padding:7px 11px;border-radius:10px;font-weight:600}
.lang:hover{color:var(--tx)}
.signin{font-size:14.5px;color:var(--tx);font-weight:600;padding:8px 6px;border-radius:10px}.signin:hover{color:#a99fff}
.links .mo{display:none}
.burger{display:none;background:none;border:1px solid var(--line2);color:var(--tx);border-radius:10px;width:42px;height:42px;font-size:19px;cursor:pointer}
/* hero */
.hero{padding:132px 0 70px;overflow:hidden}
.aur{position:absolute;inset:-20% -10% auto -10%;height:900px;pointer-events:none;z-index:0;
background:radial-gradient(40% 45% at 22% 28%,rgba(124,108,255,.30),transparent 70%),radial-gradient(35% 40% at 78% 18%,rgba(34,211,238,.20),transparent 70%),
radial-gradient(30% 35% at 60% 70%,rgba(91,180,255,.12),transparent 70%);filter:blur(10px)}
.hgrid{position:relative;z-index:1;display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,.95fr);gap:56px;align-items:center}
.orb{display:block;width:150px;height:150px;margin:0 0 6px -18px}
.hero h1{font-size:clamp(34px,4.6vw,60px);margin:16px 0 18px;font-weight:800}
.hero .lead{font-size:clamp(17px,1.7vw,20px)}
.cta{display:flex;gap:12px;flex-wrap:wrap;margin:30px 0 12px}
.fine{color:var(--mu);font-size:14px}
/* meet box */
.meet{position:relative;background:linear-gradient(180deg,rgba(20,24,40,.94),rgba(12,15,26,.97));border:1px solid var(--line2);border-radius:26px;
padding:18px;box-shadow:0 40px 100px rgba(0,0,0,.55);width:100%;max-width:470px;margin-left:auto;text-align:left}
.mt{display:flex;align-items:center;gap:10px;padding:2px 4px 14px;border-bottom:1px solid var(--line)}
.mt i{width:34px;height:34px;border-radius:50%;flex:0 0 34px;background:var(--kf) center/118% no-repeat}
.mt b{font-size:15px;display:block}.mt small{font-size:12.5px;color:var(--g)}
.log{display:flex;flex-direction:column;gap:10px;padding:14px 2px;min-height:150px;max-height:340px;overflow-y:auto;overscroll-behavior:contain}
.m{max-width:88%;font-size:14.5px;line-height:1.5;padding:10px 13px;border-radius:16px;overflow-wrap:anywhere;white-space:pre-wrap}
.m.u{align-self:flex-end;background:#2b2f63;border-bottom-right-radius:5px}
.m.k{align-self:flex-start;background:rgba(255,255,255,.06);border:1px solid var(--line);border-bottom-left-radius:5px}
.m.n{align-self:stretch;max-width:100%;background:rgba(124,108,255,.1);border:1px solid rgba(124,108,255,.3);font-size:14px}
.m.n a{display:inline-block;margin-top:8px;font-weight:650;color:#d7d3ff;text-decoration:underline}
.typing{align-self:flex-start;padding:12px 14px;border-radius:16px;background:rgba(255,255,255,.06)}
.typing span{display:inline-block;width:6px;height:6px;margin:0 2px;border-radius:50%;background:#a99fff;animation:blink 1.2s infinite}
.typing span:nth-child(2){animation-delay:.2s}.typing span:nth-child(3){animation-delay:.4s}
@keyframes blink{50%{opacity:.25}}
.mf{display:flex;gap:8px;border-top:1px solid var(--line);padding-top:12px}
.mf label{position:absolute;left:-9999px}
.mf input{flex:1;min-width:0;background:rgba(255,255,255,.06);border:1px solid var(--line2);border-radius:14px;color:var(--tx);font:inherit;font-size:16px;padding:11px 14px}
.mf input::placeholder{color:var(--mu2)}
.mf button{flex:0 0 auto;background:#fff;color:#0a0d18;border:0;border-radius:14px;font:inherit;font-weight:700;padding:0 16px;cursor:pointer}
.mf button[disabled]{opacity:.5;cursor:default}
.mnote{color:var(--mu2);font-size:12.5px;margin-top:10px;line-height:1.45}
.mnote a{color:#c4bcff;text-decoration:underline}
.tag2{text-align:center;color:var(--mu);font-size:14px;margin-top:14px;font-weight:600}
/* areas */
.areas{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;margin-top:48px}
.ar{border:1px solid var(--line);background:var(--card);border-radius:var(--r);padding:26px;display:flex;flex-direction:column;transition:border-color .25s,background .25s}
.ar:hover{border-color:var(--line2);background:var(--card2)}
.ar .ic{width:46px;height:46px;border-radius:14px;display:grid;place-items:center;font-size:21px;margin-bottom:16px;
background:linear-gradient(140deg,rgba(124,108,255,.25),rgba(34,211,238,.12));border:1px solid rgba(124,108,255,.3)}
.ar h3{font-size:19px;margin-bottom:8px}
.ar p{color:var(--mu);font-size:14.5px}
.ar ul{list-style:none;margin:14px 0 18px;display:grid;gap:7px;flex:1}
.ar li{font-size:14px;color:var(--tx);padding-left:18px;position:relative}
.ar li:before{content:"";position:absolute;left:0;top:.62em;width:7px;height:7px;border-radius:50%;background:var(--grad)}
.ar .go{font-size:14.5px;font-weight:650;color:#d7d3ff}
.ar .go:hover{text-decoration:underline}
/* steps */
.proc{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;margin-top:48px;counter-reset:p}
.pc{border:1px solid var(--line);border-radius:var(--r);padding:24px;background:var(--card)}
.pc:before{counter-increment:p;content:"0" counter(p);font-size:13px;font-weight:700;color:#b5acff;letter-spacing:.06em}
.pc h3{font-size:18px;margin:10px 0 8px}.pc p{color:var(--mu);font-size:14.5px}
.fair{margin:22px auto 0;max-width:820px;border:1px solid rgba(124,108,255,.28);background:linear-gradient(150deg,rgba(124,108,255,.10),rgba(34,211,238,.04));
border-radius:var(--r);padding:20px 24px;color:var(--mu);font-size:14.5px}
.fair b{color:var(--tx)}
/* price examples */
.ex3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;margin-top:44px}
.px{border:1px solid var(--line);border-radius:var(--r);padding:24px;background:var(--card);display:flex;flex-direction:column}
.px span{color:var(--mu);font-size:13.5px;font-weight:600;text-transform:uppercase;letter-spacing:.06em}
.px h3{font-size:18px;margin:8px 0 6px}.px p{color:var(--mu);font-size:14.5px;flex:1}
.px .pr{margin-top:14px;font-size:15px;color:var(--mu)}.px .pr b{color:var(--tx);font-size:20px}
.more{margin-top:26px}
/* honest */
.honest{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px;margin-top:44px}
.hb{border:1px solid var(--line);border-radius:24px;padding:30px;background:var(--card)}
.hb h3{font-size:20px;margin-bottom:14px}
.ticks{list-style:none;display:grid;gap:11px}
.ticks li{display:flex;gap:12px;align-items:flex-start;font-size:15px}
.ticks li:before{content:"";flex:0 0 20px;height:20px;margin-top:2px;border-radius:50%;
background:rgba(255,255,255,.07) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M4.5 8.2l2.2 2.2 4.8-4.9' fill='none' stroke='white' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center/14px no-repeat}
.hb.no .ticks li:before{background:rgba(251,113,133,.12) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M5 5l6 6M11 5l-6 6' fill='none' stroke='%23fb7185' stroke-width='1.8' stroke-linecap='round'/%3E%3C/svg%3E") center/14px no-repeat}
/* faq */
.faq{max-width:820px;margin:40px auto 0}
details{border-bottom:1px solid var(--line);padding:4px 0}
summary{list-style:none;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:20px;padding:17px 0;font-weight:600;font-size:17px}
summary::-webkit-details-marker{display:none}
summary:after{content:"+";font-size:24px;font-weight:300;color:var(--mu);transition:transform .25s;flex:0 0 auto}
details[open] summary:after{transform:rotate(45deg)}
details p{color:var(--mu);padding:0 0 18px;font-size:15.5px}
details a,.doc a,.note a{color:#c9c3ff;text-decoration:underline}
/* final */
.final .box{position:relative;border-radius:32px;padding:64px 36px;text-align:center;overflow:hidden;border:1px solid rgba(124,108,255,.35);
background:radial-gradient(60% 90% at 50% 0%,rgba(124,108,255,.28),transparent 70%),radial-gradient(50% 70% at 90% 100%,rgba(34,211,238,.16),transparent 70%),var(--bg2)}
.final h2{font-size:clamp(30px,4.4vw,52px);max-width:780px;margin:14px auto 14px}
.final .cta{justify-content:center}
.final .fine a{color:#c9c3ff;text-decoration:underline}
/* services page */
.phead{padding:130px 0 30px;overflow:hidden}
.dsec{padding:120px 0 40px}
.phead h1{font-size:clamp(32px,4.4vw,54px);margin:14px 0}
.jump{display:flex;flex-wrap:wrap;gap:8px;margin-top:26px}
.jump a{border:1px solid var(--line2);border-radius:999px;padding:8px 14px;font-size:14px;color:var(--mu)}
.jump a:hover{color:var(--tx);background:var(--card2)}
.grp{padding:56px 0 10px}
.grp h2{font-size:clamp(24px,3vw,34px)}
.svc{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;margin-top:26px}
.s{border:1px solid var(--line);background:var(--card);border-radius:var(--r);padding:24px;display:flex;flex-direction:column}
.s h3{font-size:17.5px;margin-bottom:8px}
.s p{color:var(--mu);font-size:14.5px;flex:1}
.s .pr{margin-top:14px;font-size:14px;color:var(--mu);border-top:1px solid var(--line);padding-top:12px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
.s .pr b{color:var(--tx);font-size:17px}
.s .pr a{font-weight:650;color:#d7d3ff;font-size:14px}
.s .pr a:hover{text-decoration:underline}
.note{color:var(--mu2);font-size:13.5px;margin-top:18px}
.plans{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px;margin-top:28px;align-items:stretch}
.plan{border:1px solid var(--line);border-radius:24px;padding:28px;background:var(--card);display:flex;flex-direction:column}
.plan h3{font-size:19px}.plan .ds{color:var(--mu);font-size:14.5px;margin:6px 0 18px}
.plan .amt{font-size:clamp(34px,5vw,44px);font-weight:800;letter-spacing:-.03em}.plan .amt small{font-size:15px;color:var(--mu);font-weight:500;letter-spacing:0}
.plan .then{color:var(--mu);font-size:14px;margin-bottom:20px}
.plan .ticks{margin-bottom:24px;flex:1}.plan .ticks li{font-size:14.5px}
.samples{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px;margin-top:28px}
.sm{border:1px solid var(--line);border-radius:22px;overflow:hidden;background:var(--card);display:block}
.sm:hover{border-color:var(--line2)}
.shot{height:170px;position:relative;overflow:hidden;padding:18px}
.shot .bw{position:absolute;inset:18px 18px -30px;border-radius:12px 12px 0 0;background:#fff;box-shadow:0 20px 40px rgba(0,0,0,.4);overflow:hidden}
.shot .bb{height:22px;background:#eef0f4;display:flex;gap:5px;align-items:center;padding:0 9px}
.shot .bb i{width:7px;height:7px;border-radius:50%;background:#cfd3dc}
.shot .bh{padding:14px 16px 0;color:#111}.shot .bh b{display:block;font-size:17px;font-family:Georgia,serif}
.shot .bh span{font-size:11px;color:#555}
.demo{position:absolute;top:12px;right:12px;z-index:2;background:#fbbf24;color:#1a1300;font-size:11.5px;font-weight:750;padding:4px 9px;border-radius:999px;letter-spacing:.03em}
.s1{background:linear-gradient(135deg,#3a2140,#7d4f6b)}.s2{background:linear-gradient(135deg,#3b2a17,#8a6a3a)}.s3{background:linear-gradient(135deg,#132a44,#2f6a9a)}
.sm .sb{padding:18px 20px 20px}.sm h3{font-size:16.5px;margin-bottom:6px}.sm p{color:var(--mu);font-size:14px}
/* documents */
.doc{max-width:820px}
.doc h1{font-size:clamp(30px,4vw,44px);margin:12px 0 6px}
.doc .upd{color:var(--mu2);font-size:14px;margin-bottom:26px}
.doc h2{font-size:21px;margin:30px 0 10px}
.doc p,.doc li{color:var(--mu);font-size:15.5px}
.doc p{margin-bottom:10px}
.doc ul{margin:0 0 12px 20px}
.doc .todo{border:1px dashed rgba(251,191,36,.5);border-radius:14px;padding:12px 16px;color:#fcd98a;font-size:14.5px;margin:12px 0}
/* sticky mobile CTA */
.sticky{position:fixed;right:14px;bottom:calc(14px + env(safe-area-inset-bottom));z-index:45;display:none;align-items:center;gap:8px;
background:#fff;color:#0a0d18;font-weight:700;font-size:14.5px;padding:11px 16px;border-radius:999px;box-shadow:0 10px 30px rgba(0,0,0,.45),0 0 0 1px rgba(124,108,255,.4);
transition:opacity .25s,transform .25s;opacity:0;transform:translateY(16px);pointer-events:none}
.sticky i{width:18px;height:18px;border-radius:50%;background:var(--kf) center/118% no-repeat}
.sticky.on{opacity:1;transform:none;pointer-events:auto}
footer{border-top:1px solid var(--line);padding:42px 0 90px;color:var(--mu2);font-size:13.5px}
footer .wrap{display:flex;justify-content:space-between;gap:20px 40px;flex-wrap:wrap}
footer .fl{display:flex;gap:10px 18px;flex-wrap:wrap}footer a:hover{color:var(--tx)}
footer .trd{margin-top:8px}footer .trd a{text-decoration:underline}
.rv{opacity:0;transform:translateY(20px);transition:opacity .8s cubic-bezier(.2,.7,.2,1),transform .8s cubic-bezier(.2,.7,.2,1)}
.rv.in{opacity:1;transform:none}
@media (prefers-reduced-motion:reduce){.rv{opacity:1;transform:none;transition:none}.typing span{animation:none}html{scroll-behavior:auto}}
@media (max-width:1020px){.links{display:none}.burger{display:block}
.links.open{display:flex;position:fixed;top:68px;left:0;right:0;bottom:0;flex-direction:column;align-items:stretch;gap:2px;padding:14px 18px 28px;
background:#06080f;border-top:1px solid var(--line);overflow-y:auto}
.links.open a{padding:15px 14px;font-size:17px;color:var(--tx);border-bottom:1px solid var(--line);border-radius:0}
.signin{display:none}.links.open .mo{display:block}.links .mcta{display:none}.links.open .mcta{display:flex;margin-top:18px;border:0;border-radius:14px;justify-content:center;color:#0a0d18}
.hgrid{grid-template-columns:minmax(0,1fr);gap:34px}.meet{margin:0 auto}
.areas{grid-template-columns:repeat(2,minmax(0,1fr))}.proc{grid-template-columns:repeat(2,minmax(0,1fr))}
.svc,.samples,.plans{grid-template-columns:repeat(2,minmax(0,1fr))}.ex3{grid-template-columns:minmax(0,1fr)}}
@media (min-width:1021px){.links .mcta{display:none}}
@media (max-width:720px){section{padding:56px 0}.ar ul{display:none}.ar p{margin-bottom:14px;flex:1}.ar .ic{width:40px;height:40px;font-size:18px;margin-bottom:12px}
.areas{gap:12px;margin-top:32px}.proc{gap:10px;margin-top:32px}.pc{padding:16px}.pc h3{font-size:16px;margin:6px 0 4px}.pc p{font-size:13.5px}.ex3{gap:12px;margin-top:32px}.px{padding:18px}.hero{padding:96px 0 50px}.hero .wrap{text-align:center}.orb{margin:0 auto;width:120px;height:120px}
.cta{justify-content:center}.hero .lead{margin:0 auto}
.areas,.honest,.svc,.samples,.plans{grid-template-columns:minmax(0,1fr)}
.navr .btn{display:none}.final .box{padding:46px 20px}.hb{padding:24px}.sticky{display:inline-flex}.phead{padding:104px 0 20px}.dsec{padding:96px 0 30px}}
@media (max-width:400px){.wrap{padding:0 16px}.meet{padding:14px;border-radius:22px}.btn{padding:12px 16px;font-size:14.5px}.logo{font-size:16.5px}
.lang{padding:6px 9px}.ar,.pc,.px,.s,.plan{padding:20px}}
"""

JS = r"""
(function(){
 var h=document.querySelector('header');function sc(){h.classList.toggle('sc',scrollY>10);}addEventListener('scroll',sc,{passive:true});sc();
 var b=document.querySelector('.burger'),l=document.getElementById('menu');
 function setMenu(on){if(!b||!l)return;l.classList.toggle('open',on);h.classList.toggle('op',on);b.setAttribute('aria-expanded',on?'true':'false');
  b.setAttribute('aria-label',on?KV.close:KV.menu);b.innerHTML=on?'&#10005;':'&#9776;';document.body.style.overflow=on?'hidden':'';
  if(on){var f=l.querySelector('a');if(f)f.focus();}}
 if(b)b.onclick=function(){setMenu(!l.classList.contains('open'));};
 if(l)l.addEventListener('click',function(e){if(e.target.closest('a'))setMenu(false);});
 document.addEventListener('keydown',function(e){if(e.key==='Escape'&&l&&l.classList.contains('open')){setMenu(false);b.focus();}
  if(e.key==='Tab'&&l&&l.classList.contains('open')){var a=[b].concat([].slice.call(l.querySelectorAll('a'))),i=a.indexOf(document.activeElement);
   if(e.shiftKey&&i<=0){e.preventDefault();a[a.length-1].focus();}else if(!e.shiftKey&&i===a.length-1){e.preventDefault();a[0].focus();}}});
 addEventListener('resize',function(){if(innerWidth>1020&&l&&l.classList.contains('open'))setMenu(false);});
 var els=document.querySelectorAll('.rv');
 if('IntersectionObserver' in window){var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target);}});},{rootMargin:'0px 0px -6% 0px'});
  els.forEach(function(e){io.observe(e);});}else{els.forEach(function(e){e.classList.add('in');});}
 /* the discreet "Talk to Kino" pill on phones: shown once the hero is out of sight, hidden over the final call and while typing */
 var st=document.querySelector('.sticky'),hero=document.querySelector('.hero,.phead'),fin=document.querySelector('.final');
 if(st&&'IntersectionObserver' in window){var vis={hero:!!hero,fin:false},typing=false;up();
  function up(){st.classList.toggle('on',!vis.hero&&!vis.fin&&!typing);}
  if(hero)new IntersectionObserver(function(es){vis.hero=es[0].isIntersecting;up();}).observe(hero);
  if(fin)new IntersectionObserver(function(es){vis.fin=es[0].isIntersecting;up();}).observe(fin);
  document.addEventListener('focusin',function(e){if(e.target.tagName==='INPUT'){typing=true;up();}});
  document.addEventListener('focusout',function(){typing=false;up();});}
})();
/* Meet Kino: the homepage box. A few free messages, no account; the server keeps the limits (kino_meet.chat_kv). */
(function(){
 var f=document.getElementById('mform');if(!f)return;
 var inp=document.getElementById('min'),log=document.getElementById('mlog'),btn=f.querySelector('button'),H=[{who:'kino',text:KV.hello}],busy=false,done=false,lastAsk='';
 function add(cls,txt){var d=document.createElement('div');d.className='m '+cls;d.textContent=txt;log.appendChild(d);log.scrollTop=log.scrollHeight;return d;}
 function cont(msg){if(done)return;var d=add('n',msg);var a=document.createElement('a');a.href=KV.chat+'?src=meet'+(lastAsk?'&ask='+encodeURIComponent(lastAsk):'');
  a.textContent=KV.cont;d.appendChild(document.createElement('br'));d.appendChild(a);log.scrollTop=log.scrollHeight;}
 f.addEventListener('submit',function(e){e.preventDefault();var t=(inp.value||'').trim().slice(0,500);if(!t||busy||done)return;
  busy=true;btn.disabled=true;inp.value='';lastAsk=t;add('u',t);H.push({who:'me',text:t});
  var ty=document.createElement('div');ty.className='typing';ty.setAttribute('aria-label',KV.typing);ty.innerHTML='<span></span><span></span><span></span>';log.appendChild(ty);log.scrollTop=log.scrollHeight;
  var x=new XMLHttpRequest();x.open('POST',KV.api,true);x.setRequestHeader('Content-Type','text/plain;charset=UTF-8');x.timeout=60000;
  function fin(j){ty.remove();busy=false;btn.disabled=false;
   if(j&&j.ok&&j.reply){add('k',j.reply);H.push({who:'kino',text:j.reply});var n=H.filter(function(m){return m.who==='me'}).length;
    if(j.left===0){cont(KV.last);done=true;inp.disabled=true;btn.disabled=true;}else if(n===2)cont(KV.nudge);}
   else if(j&&j.err==='limit'){cont(KV.limit);done=true;inp.disabled=true;btn.disabled=true;}
   else if(j&&j.err==='busy'){cont(KV.busy);done=true;inp.disabled=true;btn.disabled=true;}
   else{H.pop();cont(KV.down);}
   if(!done)inp.focus();}
  x.onload=function(){var j=null;try{j=JSON.parse(x.responseText);}catch(e){}fin(j);};
  x.onerror=x.ontimeout=function(){fin(null);};
  x.send(JSON.stringify({m:'kv',h:H.slice(-8)}));});
})();
"""
# 2026-12-08: the approved sphere - the very script the app uses (live/kino_presence.js, written by review/ui2/make_presence.py)
JS += open(os.path.join(HERE, "..", "kino_presence.js"), encoding="utf-8").read()
# ---------------------------------------------------------------- words (EN / FR kept side by side, same keys)
T = {
 "en": dict(
  other_lbl="Français", other_set="fr", menu="Open the menu", close="Close the menu", skip="Skip to content",
  nav=[("index.html#meet", "Meet Kino"), ("index.html#areas", "What he does"), ("services.html", "Services & prices"), ("index.html#faq", "FAQ")],
  navcta="Talk to Kino", sticky="Talk to Kino", signin="Sign in", signup="Create a free account", acct="Members",
  title="Kinoverse · Tell Kino what you need",
  desc="Kino is your AI assistant for everyday life, personal projects and business. Tell him what you need: he can research, compare options and help organize the next steps. Clear prices before paid work. No subscription, no commitment.",
  ogt="Tell Kino what you need. He helps you get things done.",
  kick="Meet Kino", h1='Tell Kino what you need. <span class="grad">He takes care of the next steps.</span>',
  lead="I'm Kino, your AI assistant. Need a service, a supplier, a solution or help with your business? I research, compare and organize the options, then agree the next steps with you.",
  cta1="Talk to Kino for free", fine="No subscription. No commitment.",
  m_name="Kino", m_on="online · here, no account needed",
  hello="Hello! I'm Kino. What shall we do today?", ph="Tell me what you need...", send="Send", lbl="Your message to Kino",
  m_note='A few free messages here, nothing saved to an account. To keep talking with Kino remembering you, <a href="{chat}">open Kino Chat</a> - it is free too.',
  tag2="Talk for free. Pay only for work.",
  js=dict(typing="Kino is writing", cont="Continue in Kino Chat →",
          nudge="Want me to remember this conversation? Let's continue in Kino Chat - free, and your message goes with you.",
          last="That was the last free message on this page today. Let's continue in Kino Chat - it's free.",
          limit="That's all for today on this page. Let's continue in Kino Chat - it's free.",
          busy="Lots of visitors today, so this box is resting. Kino Chat is open - and free.",
          down="I can't answer here right now. Find me in Kino Chat - it's free."),
  ar_k="What Kino brings", ar_h='Someone to talk to. <span class="grad">Someone who gets things done.</span>',
  ar_l="Talking is always free. When you want something done, he says the price first - and you decide.",
  areas=[("💬", "Companion", "Someone to talk to, any time, in your language - who remembers what matters to you.",
          ["A chat at the end of the day", "Thinking a decision through", "Ideas, advice, a second opinion"], "Talk with Kino",
          "Hi Kino! I just feel like talking."),
         ("🧭", "Everyday life", "The small hassles that eat your time, taken off your hands.",
          ["A parcel, a return, a complaint", "Find and compare repairers", "Plan a trip, a party, a move"], "Get a hand",
          "Hi Kino, I need a hand with something in my daily life: "),
         ("✨", "Personal projects", "The thing you have wanted to start for months, with someone by your side.",
          ["Writing, a CV, a letter", "Research and a clear plan", "A small website or tool of your own"], "Start a project",
          "Hi Kino, I have a personal project I'd like help with: "),
         ("💼", "Business", "Real work for small businesses and independents, at small prices.",
          ["Websites", "Social media and ads", "An AI staff member, automations"], "Talk about my business",
          "Hi Kino, I'd like help for my business: ")],
  how_k="How it works", how_h='Free to talk. <span class="grad">Clear when it\'s work.</span>',
  how=[("Tell Kino what you need", "In Kino Chat, in your own words. Talking is free, within fair-use limits."),
       ("Explore the options", "Kino researches, compares and explains what he can do, what needs checking and what comes next."),
       ("One clear price", "A price card with what it covers. Nothing starts until you accept."),
       ("Follow the work", "You see the steps on the job's card. Kino reports verified results and tells you what still needs confirmation.")],
  fair="<b>Fair use, honestly.</b> Talking is free for everyone, with no subscription. To keep it free, there is a daily limit: today, about {free} full replies a day, then shorter replies, and it renews every day. These numbers may change as we learn - the current ones are always in Kino Chat.",
  px_k="A few examples", px_h="Small prices, said before anything starts.",
  px=[("Everyday life", "Sort out a delivery, return or complaint", "A parcel that never came, a refund that drags: seen through to the end."),
      ("Everyday life", "Find and book someone", "A repairer, a tradesperson, an appointment: find options and compare them; bookings depend on availability and your agreement."),
      ("Business", "Essential website, all included", "One page, hosting, domain and a contact@ email, with a free preview first.")],
  px_note="Prices are for Kino's work. Anything bought for you (an item, a booking, a provider) is paid on top and shown before you agree.",
  px_more="All services and prices",
  ho_k="Honest by design", ho_h="Yes, Kino is an AI.",
  ho_l="Kinoverse is the company; Kino is the AI you talk to, and a person stands behind the business. Kino will say plainly what he can and cannot do.",
  ho_yes_h="What you can count on", ho_yes=["The price before any work starts", "Honest advice, including \"you don't need this yet\"", "Your domain, pages and accounts stay in your name"],
  ho_no_h="What Kino won't do", ho_no=["Promise more customers, sales or results", "Invent clients, reviews or numbers", "Pretend to be a human"],
  faq_k="Questions", faq_h="Good to know.",
  faq=[("Is talking to Kino really free?", "Yes. No subscription, no commitment. There is a fair-use limit per day so it stays free for everyone (see above). You only pay when you ask Kino to do a piece of work, and you see the price first."),
       ("How do I hire Kino?", "Tell him in Kino Chat what you need. He sends a price card with exactly what it covers. Nothing starts until you accept it. Small jobs are paid once you have seen the result; bigger ones, half to start."),
       ("How do I pay?", "With the payment link on the price card. You can pay by card (secure checkout by Whop), PayPal or crypto."),
       ("What about my conversations?", 'They are kept so Kino can remember you, they are never sold and never used for advertising, and you can ask for them to be deleted. Details in the <a href="privacy.html">privacy policy</a>.'),
       ("Which languages and countries?", "Kino talks in your language, with people all over the world. Some work depends on where you are - he tells you before anything starts.")],
  fin_k="Ready when you are", fin_h='Say hello. <span class="grad">It costs nothing.</span>',
  fin_l="Tell Kino what's on your mind, or what needs doing.", fin_c1="Talk to Kino for free", fin_c2="Kino Chat for Android",
  fin_small='iPhone: open the chat and choose "Add to Home Screen". Also by email: <a href="mailto:{email}">{email}</a>',
  foot="© Kinoverse · Kino, AI assistant by Kinoverse · company registration in progress",
  f_links=[("services.html", "Services & prices"), ("legal.html", "Legal notice"), ("privacy.html", "Privacy"), ("terms.html", "Terms"), ("refunds.html", "Cancellation & refunds")],
  trd='Also by Kino, for traders: <a href="traders.html">Kino for traders</a>',
  # services page
  s_title="Kinoverse · Services and prices - what you can hire Kino for",
  s_desc="Everything you can hire Kino for, with the starting prices: everyday life, personal projects, business and websites. Talking stays free. No subscription.",
  s_k="Services & prices", s_h='Talk for free. <span class="grad">Hire Kino when you need something done.</span>',
  s_l="Starting prices for Kino's work. The exact price is agreed in Kino Chat before anything starts - you can always just ask.",
  s_jump=[("#fixed", "Small jobs"), ("#life", "Everyday life"), ("#projects", "Personal projects"), ("#business", "Business"), ("#websites", "Websites"), ("#demos", "Demos")],
  ask_btn="Ask Kino", ask_tpl="Hi Kino, I'm interested in: {name}. ",
  g_free=("Companion", "Talking with Kino", "Talk, think out loud, ask for advice or a second opinion, in your language. He remembers you.", "Free"),
  groups=[("life", "Everyday life", [
             ("Sort out a delivery, return or complaint", "A parcel that never came, a refund that drags, a complaint: Kino follows it to the end."),
             ("Find and book someone", "A repairer, a tradesperson, a cleaner, an appointment: found, compared and booked."),
             ("Buy something for them", "The right item at the right price, ordered for you. The item itself is prepaid by you."),
             ("Plan an event or a trip", "A party, a trip or a move: planned and booked. Bookings are paid on top."),
             ("Errand or field job by a helper", "Someone who goes, looks, drops off or picks up for you, where helpers are available.")]),
          ("projects", "Personal projects", [
             ("Freelance tasks", "Desk work taken off your hands: research with sources, contacting a company for you, a job done end to end - priced before it starts. Writing a CV, a letter or a translation stays free."),
             ("Automation and reports", "A spreadsheet or a small script that does a repetitive job for you, after a clear written scope."),
             ("Essential website, all included", "A page of your own: a portfolio, a project, an association.")]),
          ("business", "Business", [
             ("Social media management", "Posts written and published on up to 2 networks, replies to comments and reviews, a monthly report."),
             ("Ads management", "Ads run and watched, what doesn't work stopped, honest reports. Your ad budget stays yours."),
             ("AI staff member", "Customer messages answered and sorted, quotes and invoices sent, late payments chased."),
             ("Site + AI staff member (bundle)", "A website and an AI staff member together."),
             ("Booking and reminders", "Customers book without calling you, with confirmations and reminders."),
             ("Mobile app version", "Your site installs on a phone with its own icon."),
             ("Website redesign", "A fresh version of an existing site. You see it before anything changes.")])],
  plans_h="Websites", plans_l="You see your site working at a preview address before you pay. Your domain stays in your name.",
  plans=[("Essential website, all included", "Essential site", "One page with everything a customer needs.",
          ["Who you are, services, prices, hours, map", "Hosting, https and your domain (1st year)", "contact@yourname to your own inbox", "Call and WhatsApp buttons"]),
         ("5-page website", "5-page site", "For businesses with more to show.",
          ["Home, services, photos, about, contact", "Map and a contact or booking form", "Hosting, https, domain and email included", "Basic Google setup"]),
         ("Website on their own hosting", "On your own hosting", "You already have hosting? The site goes there.",
          ["The same one-page site", "Uploaded to your hosting for you", "Checked on phones and computers", "You keep your hosting and domain"])],
  once="one time", then_tpl="then {y} a year (or {m} a month)", plan_btn="Ask for a free preview",
  extras_h="Also", extras=["A later change", "Domain only", "Hosting only"],
  demos_h="Demos", demos_l="These three sites are fictional demos with invented businesses, made to show what a site can look like. No real client work is shown yet: it will appear here only with the client's permission.",
  demo_lbl="Fictional demo", open_site="Open the demo →",
  samples=[("s1", "Maison Belle", "Hair salon", "demo-salon.html"), ("s2", "Chez Marcel", "Restaurant", "demo-restaurant.html"),
           ("s3", "Dupont", "Plumbing & heating", "demo-tradesman.html")],
  s_note="Prices are for Kino's work, in euros; Kino can quote in your currency. Anything bought for you (an item, a booking, a provider, an ad budget) is paid on top and shown before you agree. Payment: card, PayPal or crypto.",
  free_lbl="Free",
 ),
 "fr": dict(
  other_lbl="English", other_set="en", menu="Ouvrir le menu", close="Fermer le menu", skip="Aller au contenu",
  nav=[("index.html#meet", "Rencontrer Kino"), ("index.html#areas", "Ce qu'il fait"), ("services.html", "Services & prix"), ("index.html#faq", "Questions")],
  navcta="Parler à Kino", sticky="Parler à Kino", signin="Se connecter", signup="Créer un compte gratuit", acct="Membres",
  title="Kinoverse · Dites à Kino ce dont vous avez besoin",
  desc="Kino est votre assistant IA pour le quotidien, vos projets et votre entreprise. Il recherche, compare et vous aide à organiser la suite. Un prix clair avant tout travail payant. Sans abonnement, sans engagement.",
  ogt="Dites à Kino ce dont vous avez besoin. Il vous aide à faire avancer les choses.",
  kick="Faites connaissance avec Kino", h1='Dites ce dont vous avez besoin. <span class="grad">Kino s\'en occupe.</span>',
  lead="Je suis Kino, votre assistant IA. Un service, un prestataire, une solution ou un besoin pour votre entreprise ? Je recherche, je compare et j'organise les options. Puis nous convenons de la suite ensemble.",
  cta1="Parler à Kino gratuitement", fine="Sans abonnement. Sans engagement.",
  m_name="Kino", m_on="en ligne · ici, sans compte",
  hello="Bonjour ! Moi, c'est Kino. Qu'est-ce qu'on fait aujourd'hui ?", ph="Dites-moi ce dont vous avez besoin...", send="Envoyer", lbl="Votre message à Kino",
  m_note='Quelques messages gratuits ici, rien n\'est gardé dans un compte. Pour continuer avec un Kino qui se souvient de vous, <a href="{chat}">ouvrez Kino Chat</a> - c\'est gratuit aussi.',
  tag2="Parlez gratuitement. Payez uniquement pour le travail.",
  js=dict(typing="Kino écrit", cont="Continuer dans Kino Chat →",
          nudge="Vous voulez que je me souvienne de cette conversation ? Continuons dans Kino Chat - c'est gratuit, et votre message vous suit.",
          last="C'était le dernier message gratuit de cette page aujourd'hui. Continuons dans Kino Chat - c'est gratuit.",
          limit="C'est tout pour aujourd'hui sur cette page. Continuons dans Kino Chat - c'est gratuit.",
          busy="Beaucoup de visiteurs aujourd'hui, cette fenêtre se repose. Kino Chat est ouvert - et gratuit.",
          down="Je ne peux pas répondre ici pour le moment. Retrouvez-moi dans Kino Chat - c'est gratuit."),
  ar_k="Ce que Kino apporte", ar_h='Quelqu\'un à qui parler. <span class="grad">Quelqu\'un qui fait avancer les choses.</span>',
  ar_l="Parler est toujours gratuit. Quand vous voulez que quelque chose soit fait, il donne le prix d'abord - et vous décidez.",
  areas=[("💬", "Compagnon", "Quelqu'un à qui parler, à toute heure, dans votre langue - qui se souvient de ce qui compte pour vous.",
          ["Une discussion en fin de journée", "Réfléchir à une décision", "Des idées, un conseil, un deuxième avis"], "Parler avec Kino",
          "Salut Kino ! J'ai juste envie de discuter."),
         ("🧭", "Vie quotidienne", "Les petits tracas qui mangent votre temps, pris en charge.",
          ["Un colis, un retour, une réclamation", "Trouver et comparer des réparateurs", "Organiser un voyage, une fête, un déménagement"], "Me faire aider",
          "Salut Kino, j'ai besoin d'un coup de main pour mon quotidien : "),
         ("✨", "Projets personnels", "Ce que vous voulez commencer depuis des mois, avec quelqu'un à vos côtés.",
          ["Écrire, un CV, une lettre", "Des recherches et un plan clair", "Un petit site ou un outil à vous"], "Lancer un projet",
          "Salut Kino, j'ai un projet personnel et j'aimerais de l'aide : "),
         ("💼", "Entreprise", "Du vrai travail pour les petites entreprises et les indépendants, à petits prix.",
          ["Sites web", "Réseaux sociaux et publicité", "Un employé IA, des automatisations"], "Parler de mon entreprise",
          "Salut Kino, j'aimerais de l'aide pour mon entreprise : ")],
  how_k="Comment ça marche", how_h='Gratuit pour parler. <span class="grad">Clair quand c\'est du travail.</span>',
  how=[("Dites ce dont vous avez besoin", "Dans Kino Chat, avec vos mots. La discussion est gratuite, dans les limites d'un usage raisonnable."),
       ("Explorez les options", "Kino recherche, compare et explique ce qu'il peut faire, ce qui reste à vérifier et les prochaines étapes."),
       ("Un prix clair", "Une carte de prix avec ce qu'elle couvre. Rien ne commence avant votre accord."),
       ("Suivez le travail", "Vous suivez les étapes sur la carte de la mission. Kino vous présente les résultats vérifiés et ce qui reste à confirmer.")],
  fair="<b>Usage raisonnable, en toute franchise.</b> Parler est gratuit pour tous, sans abonnement. Pour que ça le reste, il y a une limite par jour : aujourd'hui, environ {free} réponses complètes par jour, puis des réponses plus courtes, et tout se renouvelle chaque jour. Ces chiffres peuvent évoluer - les chiffres en vigueur sont toujours dans Kino Chat.",
  px_k="Quelques exemples", px_h="Des petits prix, annoncés avant de commencer.",
  px=[("Vie quotidienne", "Sort out a delivery, return or complaint", "Un colis jamais arrivé, un remboursement qui traîne : suivi jusqu'au bout."),
      ("Vie quotidienne", "Find and book someone", "Un réparateur, un artisan, un rendez-vous : des options comparées ; une réservation reste soumise à la disponibilité et à votre accord."),
      ("Entreprise", "Essential website, all included", "Une page, l'hébergement, le domaine et un e-mail contact@, avec un aperçu gratuit d'abord.")],
  px_names={"Sort out a delivery, return or complaint": "Régler une livraison, un retour, une réclamation",
            "Find and book someone": "Trouver et réserver quelqu'un", "Essential website, all included": "Site essentiel tout compris"},
  px_note="Les prix couvrent le travail de Kino. Ce qui est acheté pour vous (un article, une réservation, un prestataire) s'ajoute, et vous le voyez avant d'accepter.",
  px_more="Tous les services et prix",
  ho_k="Honnête par principe", ho_h="Oui, Kino est une IA.",
  ho_l="Kinoverse est l'entreprise ; Kino est l'IA à qui vous parlez, et une personne se tient derrière l'entreprise. Kino vous dit franchement ce qu'il peut faire et ce qu'il ne peut pas.",
  ho_yes_h="Ce sur quoi vous pouvez compter", ho_yes=["Le prix avant tout travail", "Des conseils honnêtes, y compris « vous n'en avez pas encore besoin »", "Votre domaine, vos pages et vos comptes restent à votre nom"],
  ho_no_h="Ce que Kino ne fait pas", ho_no=["Promettre plus de clients, de ventes ou de résultats", "Inventer des clients, des avis ou des chiffres", "Se faire passer pour un humain"],
  faq_k="Questions", faq_h="Bon à savoir.",
  faq=[("Parler à Kino est-il vraiment gratuit ?", "Oui. Sans abonnement, sans engagement. Il y a une limite d'usage raisonnable par jour pour que ça reste gratuit pour tous (voir plus haut). Vous ne payez que si vous demandez à Kino un travail, et vous voyez le prix d'abord."),
       ("Comment engager Kino ?", "Dites-lui dans Kino Chat ce qu'il vous faut. Il envoie une carte de prix avec exactement ce qu'elle couvre. Rien ne commence avant votre accord. Les petits travaux se paient après avoir vu le résultat ; les plus grands, la moitié pour commencer."),
       ("Comment je paie ?", "Avec le lien de paiement de la carte de prix. Vous pouvez payer par carte (paiement sécurisé par Whop), PayPal ou crypto."),
       ("Et mes conversations ?", 'Elles sont gardées pour que Kino se souvienne de vous, elles ne sont jamais vendues ni utilisées pour de la publicité, et vous pouvez demander leur suppression. Détails dans la <a href="privacy.html">politique de confidentialité</a>.'),
       ("Quelles langues et quels pays ?", "Kino parle votre langue, avec des personnes du monde entier. Certains travaux dépendent de l'endroit où vous êtes - il vous le dit avant de commencer.")],
  fin_k="Quand vous voulez", fin_h='Dites bonjour. <span class="grad">Ça ne coûte rien.</span>',
  fin_l="Dites à Kino ce qui vous occupe, ou ce qu'il faut faire.", fin_c1="Parler à Kino gratuitement", fin_c2="Kino Chat pour Android",
  fin_small='iPhone : ouvrez le chat et choisissez « Sur l\'écran d\'accueil ». Aussi par e-mail : <a href="mailto:{email}">{email}</a>',
  foot="© Kinoverse · Kino, assistant IA de Kinoverse · immatriculation de l'entreprise en cours",
  f_links=[("services.html", "Services & prix"), ("legal.html", "Mentions légales"), ("privacy.html", "Confidentialité"), ("terms.html", "Conditions"), ("refunds.html", "Annulation & remboursement")],
  trd='Aussi par Kino, pour les traders : <a href="traders.html">Kino pour les traders</a>',
  s_title="Kinoverse · Services et prix - ce pour quoi vous pouvez engager Kino",
  s_desc="Tout ce pour quoi vous pouvez engager Kino, avec les prix de départ : vie quotidienne, projets personnels, entreprise et sites web. Parler reste gratuit. Sans abonnement.",
  s_k="Services & prix", s_h='Parlez gratuitement. <span class="grad">Engagez Kino quand il faut que ce soit fait.</span>',
  s_l="Prix de départ du travail de Kino. Le prix exact se fixe dans Kino Chat avant de commencer - vous pouvez toujours simplement demander.",
  s_jump=[("#fixed", "Petits travaux"), ("#life", "Vie quotidienne"), ("#projects", "Projets personnels"), ("#business", "Entreprise"), ("#websites", "Sites web"), ("#demos", "Démos")],
  ask_btn="Demander à Kino", ask_tpl="Salut Kino, ça m'intéresse : {name}. ",
  g_free=("Compagnon", "Parler avec Kino", "Parler, réfléchir à voix haute, demander un conseil ou un deuxième avis, dans votre langue. Il se souvient de vous.", "Gratuit"),
  groups=[("life", "Vie quotidienne", [
             ("Sort out a delivery, return or complaint", "Un colis jamais arrivé, un remboursement qui traîne, une réclamation : Kino suit jusqu'au bout."),
             ("Find and book someone", "Un réparateur, un artisan, un ménage, un rendez-vous : trouvé, comparé et réservé."),
             ("Buy something for them", "Le bon article au bon prix, commandé pour vous. L'article lui-même est payé d'avance par vous."),
             ("Plan an event or a trip", "Une fête, un voyage ou un déménagement : organisé et réservé. Les réservations s'ajoutent."),
             ("Errand or field job by a helper", "Quelqu'un qui va voir, dépose ou récupère pour vous, là où des aidants sont disponibles.")]),
          ("projects", "Projets personnels", [
             ("Freelance tasks", "Du travail de bureau fait à votre place : des recherches sourcées, contacter une entreprise pour vous, une tâche menée jusqu'au bout - prix fixé avant de commencer. Écrire un CV, une lettre ou une traduction reste gratuit."),
             ("Automation and reports", "Un tableur ou un petit script qui fait une tâche répétitive pour vous, après un cadrage écrit clair."),
             ("Essential website, all included", "Une page à vous : un portfolio, un projet, une association.")]),
          ("business", "Entreprise", [
             ("Social media management", "Publications écrites et postées sur 2 réseaux maximum, réponses aux commentaires et avis, un bilan mensuel."),
             ("Ads management", "Publicités lancées et surveillées, ce qui ne marche pas arrêté, bilans honnêtes. Votre budget pub reste le vôtre."),
             ("AI staff member", "Messages clients répondus et triés, devis et factures envoyés, impayés relancés."),
             ("Site + AI staff member (bundle)", "Un site web et un employé IA ensemble."),
             ("Booking and reminders", "Vos clients réservent sans vous appeler, avec confirmations et rappels."),
             ("Mobile app version", "Votre site s'installe sur le téléphone avec sa propre icône."),
             ("Website redesign", "Une nouvelle version d'un site existant. Vous la voyez avant que rien ne change.")])],
  names={"Sort out a delivery, return or complaint": "Livraison, retour, réclamation", "Find and book someone": "Trouver et réserver quelqu'un",
         "Buy something for them": "Acheter pour vous", "Plan an event or a trip": "Organiser un événement ou un voyage",
         "Errand or field job by a helper": "Une course par un aidant", "Freelance tasks": "Petits travaux (écrire, chercher, traduire)",
         "Automation and reports": "Automatisation et rapports", "Essential website, all included": "Site essentiel tout compris",
         "Social media management": "Gestion des réseaux sociaux", "Ads management": "Gestion de la publicité", "AI staff member": "Un employé IA",
         "Site + AI staff member (bundle)": "Site + employé IA (ensemble)", "Booking and reminders": "Réservation et rappels",
         "Mobile app version": "Version appli mobile", "Website redesign": "Refonte de site", "5-page website": "Site 5 pages",
         "Website on their own hosting": "Site sur votre hébergement", "A later change": "Une modification plus tard",
         "Domain only": "Nom de domaine seul", "Hosting only": "Hébergement seul"},
  plans_h="Sites web", plans_l="Vous voyez votre site fonctionner à une adresse d'aperçu avant de payer. Votre domaine reste à votre nom.",
  plans=[("Essential website, all included", "Site essentiel", "Une page avec tout ce qu'un client cherche.",
          ["Qui vous êtes, prestations, prix, horaires, plan", "Hébergement, https et votre domaine (1re année)", "contact@votrenom vers votre boîte", "Boutons appel et WhatsApp"]),
         ("5-page website", "Site 5 pages", "Pour les entreprises qui ont plus à montrer.",
          ["Accueil, prestations, photos, à propos, contact", "Plan et formulaire de contact ou de réservation", "Hébergement, https, domaine et e-mail inclus", "Configuration Google de base"]),
         ("Website on their own hosting", "Sur votre hébergement", "Vous avez déjà un hébergement ? Le site y va.",
          ["Le même site d'une page", "Mis en ligne sur votre hébergement pour vous", "Vérifié sur téléphones et ordinateurs", "Vous gardez votre hébergement et domaine"])],
  once="une fois", then_tpl="puis {y} par an (ou {m} par mois)", plan_btn="Demander un aperçu gratuit",
  extras_h="Aussi", extras=["A later change", "Domain only", "Hosting only"],
  demos_h="Démos", demos_l="Ces trois sites sont des démos fictives, avec des entreprises inventées, faites pour montrer à quoi un site peut ressembler. Aucun travail client réel n'est encore montré : il n'apparaîtra ici qu'avec l'accord du client.",
  demo_lbl="Démo fictive", open_site="Ouvrir la démo →",
  samples=[("s1", "Maison Belle", "Salon de coiffure", "demo-salon.html"), ("s2", "Chez Marcel", "Restaurant", "demo-restaurant.html"),
           ("s3", "Dupont", "Plomberie & chauffage", "demo-tradesman.html")],
  s_note="Les prix couvrent le travail de Kino, en euros ; Kino peut donner un prix dans votre monnaie. Ce qui est acheté pour vous (un article, une réservation, un prestataire, un budget pub) s'ajoute, et vous le voyez avant d'accepter. Paiement : carte, PayPal ou crypto.",
  free_lbl="Gratuit",
 ),
}


def free_replies():
    try:
        sys.path.insert(0, os.path.join(HERE, "..", "robots"))
        import kino_economy
        return int(kino_economy.cfg().get("free_replies_day") or 30)
    except Exception:
        return 30


def tname(L, name):
    return T[L].get("names", {}).get(name, name) if L == "fr" else name


# ---------------------------------------------------------------- legal pages (truthful; owner blockers marked)
def legal_docs(L):
    E = L == "en"
    addr = ADDRESS
    todo = ("To be completed by the owner: legal form, registration number and the name of the publication director, once the company "
            "registration is done. Until then nothing here claims a registration that does not exist." if E else
            "À compléter par le propriétaire : forme juridique, numéro d'immatriculation et nom du directeur de la publication, une fois "
            "l'immatriculation faite. D'ici là, rien ici ne prétend à une immatriculation qui n'existe pas.")
    docs = {}
    docs["legal"] = (("Legal notice", "Mentions légales")[not E], [
        (("Publisher", "Éditeur")[not E],
         ["<p>%s</p>" % ("Kinoverse (company registration in progress)" if E else "Kinoverse (immatriculation en cours)"),
          "<p>%s: %s</p>" % (("Postal address", "Adresse postale")[not E], esc(addr)),
          "<p>E-mail: <a href=\"mailto:%s\">%s</a></p>" % (EMAIL, EMAIL), '<div class="todo">%s</div>' % todo]),
        (("Hosting", "Hébergement")[not E],
         ["<p>%s</p>" % ("This website (kinoverseai.com): Cloudflare, Inc., 101 Townsend St, San Francisco, CA 94107, United States." if E else
                         "Ce site (kinoverseai.com) : Cloudflare, Inc., 101 Townsend St, San Francisco, CA 94107, États-Unis."),
          "<p>%s</p>" % ("Kino Chat (chat.kinoverseai.com): technical infrastructure operated by Kinoverse. Its details are kept private for security reasons; they are given to the competent authorities on request." if E else
                         "Kino Chat (chat.kinoverseai.com) : infrastructure technique exploitée par Kinoverse. Ses détails restent confidentiels pour des raisons de sécurité ; ils sont communiqués aux autorités compétentes sur demande.")]),
        (("Kino is an artificial intelligence", "Kino est une intelligence artificielle")[not E],
         ["<p>%s</p>" % ("Kino is not a human. Every message, page or piece of work signed Kino is produced by an AI system, overseen by the person behind Kinoverse. Answers can contain mistakes." if E else
                         "Kino n'est pas un humain. Chaque message, page ou travail signé Kino est produit par un système d'IA, sous la supervision de la personne derrière Kinoverse. Les réponses peuvent contenir des erreurs.")]),
        (("Demos and images", "Démos et images")[not E],
         ["<p>%s</p>" % ("The demo websites shown on this site are fictional: the businesses, names and details are invented." if E else
                         "Les sites de démonstration montrés ici sont fictifs : les entreprises, noms et détails sont inventés.")]),
    ])
    docs["privacy"] = (("Privacy policy", "Politique de confidentialité")[not E], [
        (("Who is responsible", "Responsable du traitement")[not E],
         ["<p>%s <a href=\"mailto:%s\">%s</a>.</p>" % ("Kinoverse (company registration in progress), see the <a href=\"legal.html\">legal notice</a>. Contact:" if E else
                                                     "Kinoverse (immatriculation en cours), voir les <a href=\"legal.html\">mentions légales</a>. Contact :", EMAIL, EMAIL)]),
        (("This website", "Ce site")[not E],
         ["<p>%s</p>" % ("No advertising cookies, no advertising trackers, no analytics script. The host (Cloudflare) processes technical data such as IP addresses to deliver and protect the site. Links into Kino Chat carry a short label of the place you clicked (for example src=hero), counted anonymously per day - no cookie, no IP, no identifier." if E else
                         "Pas de cookie publicitaire, pas de traceur publicitaire, pas de script de mesure d'audience. L'hébergeur (Cloudflare) traite des données techniques comme l'adresse IP pour servir et protéger le site. Les liens vers Kino Chat portent une courte étiquette de l'endroit cliqué (par exemple src=hero), comptée anonymement par jour - sans cookie, sans IP, sans identifiant.")]),
        (("The \"Meet Kino\" box on the homepage", "La fenêtre « Faites connaissance avec Kino » de l'accueil")[not E],
         ["<p>%s</p>" % ("What you type is sent to our server so Kino can answer. To limit abuse, the number of messages is counted per visitor for the day using the IP address, then discarded the next day. The conversation (your messages and Kino's replies) is kept with a one-way code made from the IP - never the IP itself - for up to 12 months, to see what visitors need and to improve Kino. Do not type sensitive personal information there." if E else
                         "Ce que vous écrivez est envoyé à notre serveur pour que Kino réponde. Pour limiter les abus, le nombre de messages est compté par visiteur pour la journée à partir de l'adresse IP, puis effacé le lendemain. La conversation (vos messages et les réponses de Kino) est gardée avec un code à sens unique tiré de l'IP - jamais l'IP elle-même - pendant 12 mois maximum, pour comprendre ce dont les visiteurs ont besoin et améliorer Kino. N'y écrivez pas d'informations personnelles sensibles.")]),
        (("Kino Chat", "Kino Chat")[not E],
         ["<p>%s</p>" % ("Account: a name or nickname and your login. Conversations: your messages, Kino's replies and the notes he keeps to remember you. Work and payments: what a job needs, and the payment reference and amount sent by PayPal or NOWPayments (we never see your card or bank details). Technical: server logs and one session cookie needed to stay signed in." if E else
                         "Compte : un prénom ou pseudo et votre identifiant. Conversations : vos messages, les réponses de Kino et les notes qu'il garde pour se souvenir de vous. Travaux et paiements : ce dont un travail a besoin, et la référence et le montant transmis par PayPal ou NOWPayments (nous ne voyons jamais votre carte ni vos coordonnées bancaires). Technique : journaux du serveur et un cookie de session nécessaire pour rester connecté.")]),
        (("Why", "Pourquoi")[not E],
         ["<ul><li>%s</li><li>%s</li><li>%s</li></ul>" % (
             ("Providing what you asked for: Kino's replies and the work you ordered (contract)." if E else "Fournir ce que vous avez demandé : les réponses de Kino et le travail commandé (contrat)."),
             ("Security, abuse prevention, fixing errors and measuring costs (legitimate interest)." if E else "Sécurité, prévention des abus, correction des erreurs et mesure des coûts (intérêt légitime)."),
             ("Accounting obligations for payments (legal obligation)." if E else "Obligations comptables pour les paiements (obligation légale)."))]),
        (("Who receives data", "Qui reçoit des données")[not E],
         ["<p>%s</p>" % ("Your data is never sold and never used for advertising. It is processed only by the providers needed to run the service: the hosts named in the legal notice, the AI model providers that generate Kino's replies (they receive the text needed for a reply), and the payment providers (PayPal, NOWPayments) when you pay. Some of them are outside the European Union, notably in the United States." if E else
                         "Vos données ne sont jamais vendues ni utilisées pour de la publicité. Elles ne sont traitées que par les prestataires nécessaires au service : les hébergeurs cités dans les mentions légales, les fournisseurs de modèles d'IA qui génèrent les réponses de Kino (ils reçoivent le texte nécessaire à une réponse) et les prestataires de paiement (PayPal, NOWPayments) quand vous payez. Certains sont hors de l'Union européenne, notamment aux États-Unis.")]),
        (("How long", "Combien de temps")[not E],
         ["<p>%s</p>" % ("Kino Chat conversations and memory: as long as your account exists, or until you ask for deletion. Payment records: as long as accounting law requires. Homepage box: see above (12 months maximum)." if E else
                         "Conversations et mémoire de Kino Chat : tant que votre compte existe, ou jusqu'à votre demande de suppression. Pièces de paiement : la durée exigée par la loi comptable. Fenêtre de l'accueil : voir plus haut (12 mois maximum).")]),
        (("Your rights", "Vos droits")[not E],
         ["<p>%s <a href=\"mailto:%s\">%s</a>. %s</p>" % (
             ("You can ask to access, correct, delete or receive your data, or object to a use of it, by writing to" if E else
              "Vous pouvez demander l'accès, la rectification, la suppression ou la portabilité de vos données, ou vous opposer à un usage, en écrivant à"),
             EMAIL, EMAIL,
             ("You can also complain to your data protection authority (in France: the CNIL, cnil.fr)." if E else
              "Vous pouvez aussi saisir l'autorité de protection des données (en France : la CNIL, cnil.fr)."))]),
    ])
    pp = (lambda n: price(n, L, bold=False))
    docs["terms"] = (("Terms of use and sale", "Conditions d'utilisation et de vente")[not E], [
        (("Who and what", "Qui et quoi")[not E],
         ["<p>%s</p>" % ("These terms apply between Kinoverse (company registration in progress, see the <a href=\"legal.html\">legal notice</a>) and anyone who talks to Kino or hires him. Kino is an AI; his replies can contain mistakes and you stay the judge of what you do with them." if E else
                         "Ces conditions s'appliquent entre Kinoverse (immatriculation en cours, voir les <a href=\"legal.html\">mentions légales</a>) et toute personne qui parle à Kino ou l'engage. Kino est une IA ; ses réponses peuvent contenir des erreurs et vous restez juge de ce que vous en faites.")]),
        (("Talking is free, with fair use", "Parler est gratuit, avec un usage raisonnable")[not E],
         ["<p>%s</p>" % (("Talking to Kino costs nothing and needs no subscription. To keep it free for everyone, a daily fair-use limit applies (currently about %d full replies a day, then shorter replies; it renews every day). These limits may change; the current ones are shown in Kino Chat. Abuse (automated use, attempts to harm the service or others) can lead to an account being limited or closed." % free_replies()) if E else
                         ("Parler à Kino ne coûte rien et ne demande aucun abonnement. Pour que ça reste gratuit pour tous, une limite d'usage raisonnable s'applique par jour (actuellement environ %d réponses complètes par jour, puis des réponses plus courtes ; elle se renouvelle chaque jour). Ces limites peuvent évoluer ; celles en vigueur sont indiquées dans Kino Chat. Un abus (usage automatisé, tentative de nuire au service ou à d'autres) peut entraîner la limitation ou la fermeture d'un compte." % free_replies()))]),
        (("Work and prices", "Travaux et prix")[not E],
         ["<p>%s</p>" % ("When you ask for a piece of work, Kino sends a price card in Kino Chat: what it covers, the price and the timing. Nothing starts before you accept it. The prices on this site are starting prices; the price on the accepted card is the one that applies. Money paid to others on your behalf (an item, a booking, a provider, an ad budget) is shown separately and prepaid by you." if E else
                         "Quand vous demandez un travail, Kino envoie une carte de prix dans Kino Chat : ce qu'elle couvre, le prix et le délai. Rien ne commence avant votre accord. Les prix du site sont des prix de départ ; le prix de la carte acceptée est celui qui s'applique. L'argent versé à d'autres pour vous (un article, une réservation, un prestataire, un budget pub) est indiqué à part et payé d'avance par vous.")]),
        (("Payment", "Paiement")[not E],
         ["<p>%s</p>" % ("Payment uses the link on the price card. Methods available: card (secure checkout by Whop), PayPal, and crypto through NOWPayments. Small jobs (under 100 euros) are paid once you have seen the finished work, before it is handed over or goes live; bigger work is paid half to start and half on delivery. Monthly services are paid month by month, with no minimum period." if E else
                         "Le paiement se fait par le lien de la carte de prix. Moyens disponibles : carte (paiement sécurisé par Whop), PayPal, et la crypto via NOWPayments. Les petits travaux (moins de 100 euros) se paient après avoir vu le travail fini, avant sa remise ou sa mise en ligne ; les travaux plus importants se paient la moitié au début et la moitié à la livraison. Les services mensuels se paient mois par mois, sans durée minimum.")]),
        (("Delivery and revisions", "Livraison et retouches")[not E],
         ["<p>%s</p>" % ("Before delivery, the result is checked (links and files opened, pages tested). Reasonable changes to match what was agreed are included. New requests beyond the agreed scope are priced separately, with your agreement first." if E else
                         "Avant livraison, le résultat est vérifié (liens et fichiers ouverts, pages testées). Les retouches raisonnables pour correspondre à ce qui était convenu sont incluses. Les nouvelles demandes hors du périmètre convenu sont chiffrées à part, avec votre accord d'abord.")]),
        (("What Kino does not do", "Ce que Kino ne fait pas")[not E],
         ["<p>%s</p>" % ("No promise of results (customers, sales, rankings), no investment advice, nothing dangerous, illegal or meant to deceive someone. Websites, domains and accounts made for you stay in your name." if E else
                         "Aucune promesse de résultat (clients, ventes, classement), aucun conseil en investissement, rien de dangereux, d'illégal ou destiné à tromper quelqu'un. Les sites, domaines et comptes créés pour vous restent à votre nom.")]),
        (("Cancellation and refunds", "Annulation et remboursement")[not E],
         ["<p>%s <a href=\"refunds.html\">%s</a>.</p>" % (("See" if E else "Voir"), ("Cancellation & refunds" if E else "Annulation & remboursement"))]),
        (("Contact and disputes", "Contact et litiges")[not E],
         ["<p>%s <a href=\"mailto:%s\">%s</a>. %s</p>" % (("Any question or complaint:" if E else "Toute question ou réclamation :"), EMAIL, EMAIL,
             ("We answer and look for a friendly solution first. Consumers in the European Union keep the protection of the law of their country of residence." if E else
              "Nous répondons et cherchons d'abord une solution amiable. Les consommateurs de l'Union européenne gardent la protection de la loi de leur pays de résidence."))]),
    ])
    docs["refunds"] = (("Cancellation and refunds", "Annulation et remboursement")[not E], [
        (("Before work starts", "Avant le début du travail")[not E],
         ["<p>%s</p>" % ("You can cancel at any time before the work starts, at no cost; anything already paid is refunded in full." if E else
                         "Vous pouvez annuler à tout moment avant le début du travail, sans frais ; ce qui a déjà été payé est remboursé intégralement.")]),
        (("While work is in progress", "Pendant le travail")[not E],
         ["<p>%s</p>" % ("You can stop a job at any time. You pay only for the part already done (shown to you), plus any money already spent for you with others that cannot be recovered; the rest is refunded." if E else
                         "Vous pouvez arrêter un travail à tout moment. Vous ne payez que la partie déjà faite (qui vous est montrée), plus l'argent déjà dépensé pour vous auprès d'autres et non récupérable ; le reste est remboursé.")]),
        (("If Kino cannot deliver what was agreed", "Si Kino ne peut pas livrer ce qui était convenu")[not E],
         ["<p>%s</p>" % ("If the result does not match what was agreed and cannot be fixed, you are refunded for that part." if E else
                         "Si le résultat ne correspond pas à ce qui était convenu et ne peut pas être corrigé, vous êtes remboursé pour cette partie.")]),
        (("Monthly services", "Services mensuels")[not E],
         ["<p>%s</p>" % ("Stop whenever you want: tell Kino in the chat or by email. The current month stays due; nothing is charged after that." if E else
                         "Arrêtez quand vous voulez : dites-le à Kino dans le chat ou par e-mail. Le mois en cours reste dû ; rien n'est facturé ensuite.")]),
        (("Right of withdrawal (EU consumers)", "Droit de rétractation (consommateurs de l'UE)")[not E],
         ["<p>%s</p>" % ("If you are a consumer in the European Union, you have 14 days after accepting a price card to withdraw. If you ask Kino to start before the 14 days are over, you pay for the part already done if you withdraw; once the work is fully delivered at your request, the right of withdrawal no longer applies." if E else
                         "Si vous êtes un consommateur de l'Union européenne, vous disposez de 14 jours après l'acceptation d'une carte de prix pour vous rétracter. Si vous demandez à Kino de commencer avant la fin des 14 jours, vous payez la partie déjà faite en cas de rétractation ; une fois le travail entièrement livré à votre demande, le droit de rétractation ne s'applique plus.")]),
        (("How refunds are paid", "Comment le remboursement est versé")[not E],
         ["<p>%s <a href=\"mailto:%s\">%s</a>.</p>" % (("Refunds go back through the method you paid with (card, PayPal or crypto), within 14 days of the decision. Ask in Kino Chat or by email:" if E else
                                                      "Le remboursement est versé par le moyen utilisé pour payer (carte, PayPal ou crypto), dans les 14 jours suivant la décision. Demandez dans Kino Chat ou par e-mail :"), EMAIL, EMAIL)]),
    ])
    return docs


# ---------------------------------------------------------------- page parts
def head(L, page_file, title, desc, ogt):
    url = SITE + ("" if L == "en" else "fr/") + ("" if page_file == "index.html" else page_file)
    alt_en = SITE + ("" if page_file == "index.html" else page_file)
    alt_fr = SITE + "fr/" + ("" if page_file == "index.html" else page_file)
    langscript = ("<script>(function(){var k;try{k=localStorage.getItem('kvlang')}catch(e){}if(k||/[?&]lang=en/.test(location.search))return;"
                  "var l=((navigator.languages&&navigator.languages[0])||navigator.language||'');if(/^fr/i.test(l))location.replace('fr/'+location.pathname.split('/').pop()+location.hash)})()</script>"
                  if L == "en" else "")
    o = ['<!doctype html>\n<html lang="%s" translate="no" class="notranslate">\n<head>%s' % (L, langscript),
         '<script>if(/\\.pages\\.dev$/.test(location.hostname))location.replace("https://kinoverseai.com"+location.pathname+location.search+location.hash)</script>\n',
         '<meta charset="utf-8"><meta name="google" content="notranslate">\n',
         '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n',
         '<title>%s</title>\n<meta name="description" content="%s">\n' % (esc(title), esc(desc)),
         '<link rel="canonical" href="%s">\n' % url,
         '<link rel="alternate" hreflang="en" href="%s">\n<link rel="alternate" hreflang="fr" href="%s">\n<link rel="alternate" hreflang="x-default" href="%s">\n' % (alt_en, alt_fr, alt_en),
         '<meta property="og:type" content="website"><meta property="og:site_name" content="Kinoverse"><meta property="og:url" content="%s">\n' % url,
         '<meta property="og:locale" content="%s">\n' % ("en_US" if L == "en" else "fr_FR"),
         '<meta property="og:title" content="%s">\n<meta property="og:description" content="%s">\n' % (esc(ogt), esc(desc)),
         '<meta property="og:image" content="%skinoverse-og.png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">\n' % SITE,
         '<meta property="og:image:alt" content="%s">\n' % esc(ogt),
         '<meta name="twitter:card" content="summary_large_image"><meta name="twitter:image" content="%skinoverse-og.png">\n' % SITE,
         '<meta name="theme-color" content="#06080f">\n',
         '<link rel="icon" href="' + FACE64 + '">\n',
         '<link rel="preconnect" href="https://fonts.googleapis.com">\n<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
         '<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">\n']
    if page_file == "index.html":
        o.append('<script type="application/ld+json">%s</script>\n' % json.dumps({
            "@context": "https://schema.org", "@graph": [
                {"@type": "Organization", "name": "Kinoverse", "url": SITE, "email": EMAIL, "logo": SITE + "kinoverse-og.png"},
                {"@type": "WebSite", "name": "Kinoverse", "url": SITE, "inLanguage": ["en", "fr"]}]}, ensure_ascii=False))
    o.append('<style>:root{--kf:url(%s)}%s</style>\n</head>\n<body>\n' % (FACE64, CSS.strip()))
    return "".join(o)


def header(L, page_file):
    d = T[L]
    o = ['<a class="skip" href="#main">%s</a>' % d["skip"],
         '<header><div class="wrap nav"><a class="logo" href="index.html" aria-label="Kinoverse"><i aria-hidden="true"></i>Kinoverse</a>',
         '<nav class="links" id="menu" aria-label="Menu">']
    for h, t in d["nav"]:
        cur = ' aria-current="page"' if h == page_file else ""
        o.append('<a href="%s"%s>%s</a>' % (h, cur, t))
    # 2026-12-07 (owner): members need a visible way in - Kino Chat's entry page has both forms (#in = sign in, #new = register)
    o.append('<a class="mo" href="%s">%s</a><a class="mo" href="%s">%s</a>' % (esc(chat("login") + "#in"), d["signin"], esc(chat("signup") + "#new"), d["signup"]))
    o.append('<a class="btn btn-p mcta" href="%s">%s &rarr;</a>' % (esc(chat("nav")), d["navcta"]))
    o.append('</nav><div class="navr"><a class="signin" href="%s">%s</a><a class="lang" href="%s" hreflang="%s" lang="%s" onclick="try{localStorage.setItem(\'kvlang\',\'%s\')}catch(e){}">%s</a>'
             % (esc(chat("login") + "#in"), d["signin"], (("../" if L == "fr" else "fr/") + page_file), d["other_set"], d["other_set"], d["other_set"], d["other_set"].upper()))
    o.append('<a class="btn btn-p btn-s" href="%s">%s</a><button class="burger" type="button" aria-label="%s" aria-expanded="false" aria-controls="menu">&#9776;</button></div></div></header>\n'
             % (esc(chat("nav")), d["navcta"], d["menu"]))
    return "".join(o)


def footer(L, page_file):
    d = T[L]
    o = ['<a class="sticky" href="%s"><i aria-hidden="true"></i>%s</a>\n' % (esc(chat("sticky")), d["sticky"]),
         '<footer><div class="wrap"><div><div>%s</div><div>%s</div><div class="trd">%s</div></div><div class="fl">' % (d["foot"], esc(ADDRESS), d["trd"])]
    for h, t in d["f_links"]:
        o.append('<a href="%s">%s</a>' % (h, t))
    o.append('<a href="%s">%s</a><a href="%s">%s</a>' % (esc(chat("login") + "#in"), d["signin"], esc(chat("signup") + "#new"), d["signup"]))
    o.append('<a href="mailto:%s">%s</a>' % (EMAIL, EMAIL))
    o.append('<a href="%s" onclick="try{localStorage.setItem(\'kvlang\',\'%s\')}catch(e){}">%s</a></div></div></footer>\n'
             % ((("../" if L == "fr" else "fr/") + page_file), d["other_set"], d["other_lbl"]))
    kv = dict(d["js"], hello=d["hello"], api=MEET_API, chat=CHATAPP, menu=d["menu"], close=d["close"])
    o.append('<script>var KV=%s;</script>\n<script>%s</script>\n</body>\n</html>\n' % (json.dumps(kv, ensure_ascii=False), JS.strip()))
    return "".join(o)


def home(L):
    d = T[L]
    w = []
    w.append(head(L, "index.html", d["title"], d["desc"], d["ogt"]))
    w.append(header(L, "index.html"))
    w.append('<main id="main">\n')
    # hero + Meet Kino
    w.append('<section class="hero" id="meet"><div class="aur" aria-hidden="true"></div><div class="wrap hgrid"><div>')
    w.append('<canvas id="kp" class="orb kpres" aria-hidden="true"></canvas>')
    w.append('<span class="kicker">%s</span><h1>%s</h1><p class="lead">%s</p>' % (d["kick"], d["h1"], d["lead"]))
    w.append('<div class="cta"><a class="btn btn-p" href="%s">%s &rarr;</a></div><p class="fine">%s</p></div>' % (esc(chat("hero")), d["cta1"], d["fine"]))
    w.append('<div><div class="meet" role="region" aria-label="%s"><div class="mt"><i aria-hidden="true"></i><div><b>%s</b><small>&#9679; %s</small></div></div>'
             % (esc(d["kick"]), d["m_name"], d["m_on"]))
    w.append('<div class="log" id="mlog" aria-live="polite"><div class="m k">%s</div></div>' % esc(d["hello"]))
    w.append('<form class="mf" id="mform" autocomplete="off"><label for="min">%s</label><input id="min" maxlength="500" placeholder="%s" enterkeyhint="send">'
             '<button type="submit">%s</button></form>' % (d["lbl"], esc(d["ph"]), d["send"]))
    w.append('<p class="mnote">%s</p></div><p class="tag2">%s</p></div></div></section>\n' % (d["m_note"].format(chat=esc(chat("meet"))), d["tag2"]))
    # four areas
    w.append('<section id="areas"><div class="wrap"><div class="center rv"><span class="kicker">%s</span><h2>%s</h2><p class="lead">%s</p></div><div class="areas">'
             % (d["ar_k"], d["ar_h"], d["ar_l"]))
    for ic, t, p, li, go, ask in d["areas"]:
        w.append('<div class="ar rv"><div class="ic" aria-hidden="true">%s</div><h3>%s</h3><p>%s</p><ul>%s</ul><a class="go" href="%s">%s &rarr;</a></div>'
                 % (ic, t, p, "".join("<li>%s</li>" % x for x in li), esc(chat("area", ask)), go))
    w.append('</div></div></section>\n')
    # how + fair use
    w.append('<section id="how" style="padding-top:20px"><div class="wrap"><div class="center rv"><span class="kicker">%s</span><h2>%s</h2></div><div class="proc">'
             % (d["how_k"], d["how_h"]))
    for t, p in d["how"]:
        w.append('<div class="pc rv"><h3>%s</h3><p>%s</p></div>' % (t, p))
    w.append('</div><p class="fair rv">%s</p></div></section>\n' % d["fair"].format(free=free_replies()))
    # price examples
    w.append('<section id="prices" style="padding-top:20px"><div class="wrap"><div class="center rv"><span class="kicker">%s</span><h2>%s</h2></div><div class="ex3">'
             % (d["px_k"], d["px_h"]))
    for area, name, p in d["px"]:
        if svc(name).get("status") == "later":      # 2026-12-10: only what the catalogue says is sold now
            continue
        nm = d.get("px_names", {}).get(name, name)
        w.append('<div class="px rv"><span>%s</span><h3>%s</h3><p>%s</p><div class="pr">%s</div></div>' % (area, nm, p, price(name, L)))
    w.append('</div><p class="note center">%s</p><div class="center more"><a class="btn btn-g" href="services.html">%s &rarr;</a></div></div></section>\n'
             % (d["px_note"], d["px_more"]))
    # honest
    w.append('<section style="padding-top:20px"><div class="wrap"><div class="center rv"><span class="kicker">%s</span><h2>%s</h2><p class="lead">%s</p></div><div class="honest">'
             % (d["ho_k"], d["ho_h"], d["ho_l"]))
    w.append('<div class="hb rv"><h3>%s</h3><ul class="ticks">%s</ul></div>' % (d["ho_yes_h"], "".join("<li>%s</li>" % i for i in d["ho_yes"])))
    w.append('<div class="hb no rv"><h3>%s</h3><ul class="ticks">%s</ul></div></div></div></section>\n' % (d["ho_no_h"], "".join("<li>%s</li>" % i for i in d["ho_no"])))
    # faq
    w.append('<section id="faq" style="padding-top:20px"><div class="wrap"><div class="center rv"><span class="kicker">%s</span><h2>%s</h2></div><div class="faq">' % (d["faq_k"], d["faq_h"]))
    for q, a in d["faq"]:
        w.append('<details><summary>%s</summary><p>%s</p></details>' % (q, a))
    w.append('</div></div></section>\n')
    # final
    w.append('<section class="final" style="padding-top:20px"><div class="wrap"><div class="box rv"><span class="kicker">%s</span><h2>%s</h2><p class="lead" style="margin:0 auto">%s</p>'
             '<div class="cta"><a class="btn btn-p" href="%s">%s &rarr;</a><a class="btn btn-g" href="%s">%s</a></div><p class="fine">%s</p></div></div></section>\n'
             % (d["fin_k"], d["fin_h"], d["fin_l"], esc(chat("final")), d["fin_c1"], APK, d["fin_c2"], d["fin_small"].format(email=EMAIL)))
    w.append('</main>\n')
    w.append(footer(L, "index.html"))
    return "".join(w)


FIXED_KEYS = ("site_fix", "mobile_fix", "landing_page", "site_create", "flyer", "business_card_digital", "pdf_document",
              "data_cleaning", "automation", "find_suppliers")


FIXED_DESC = {
    "site_fix": ("A broken button, form, link or display problem on your site, fixed and checked.",
                 "Un bouton, un formulaire, un lien ou un affichage cassé sur votre site, corrigé et vérifié."),
    "mobile_fix": ("Your site made readable and easy to use on a phone: menu, buttons, text, images.",
                   "Votre site lisible et facile à utiliser sur téléphone : menu, boutons, textes, images."),
    "landing_page": ("One clear page: who you are, what you offer, prices, contact or booking, map.",
                     "Une page claire : qui vous êtes, ce que vous proposez, prix, contact ou réservation, plan."),
    "site_create": ("A small complete website, published, first year of hosting and domain included.",
                    "Un petit site complet, en ligne, première année d'hébergement et de domaine incluse."),
    "flyer": ("A flyer from your text and photos, as PDF and image, one round of changes.",
              "Un flyer à partir de vos textes et photos, en PDF et image, une série de retouches."),
    "business_card_digital": ("A card you share by link or QR code: name, job, phone, email, links.",
                              "Une carte à partager par lien ou QR code : nom, métier, téléphone, e-mail, liens."),
    "pdf_document": ("A clean PDF: price list, menu, quote, CV or presentation, up to about 5 pages.",
                     "Un PDF soigné : tarifs, menu, devis, CV ou présentation, environ 5 pages."),
    "data_cleaning": ("One Excel or CSV file cleaned: duplicates, formats, columns, totals checked.",
                      "Un fichier Excel ou CSV nettoyé : doublons, formats, colonnes, totaux vérifiés."),
    "automation": ("A small script that does a repetitive task for you, tested, with how to run it.",
                   "Un petit script qui fait une tâche répétitive à votre place, testé, avec le mode d'emploi."),
    "find_suppliers": ("Suppliers found and compared for what you need: prices, terms, contacts.",
                       "Des fournisseurs trouvés et comparés pour votre besoin : prix, conditions, contacts."),
}


def services(L):
    d = T[L]
    w = [head(L, "services.html", d["s_title"], d["s_desc"], d["s_title"]), header(L, "services.html"), '<main id="main">\n']
    w.append('<section class="phead"><div class="aur" aria-hidden="true"></div><div class="wrap" style="position:relative"><span class="kicker">%s</span><h1>%s</h1><p class="lead">%s</p><div class="jump">%s</div></div></section>\n'
             % (d["s_k"], d["s_h"], d["s_l"], "".join('<a href="%s">%s</a>' % (h, t) for h, t in d["s_jump"])))

    def card(name, p, pr_html, ask):
        return ('<div class="s"><h3>%s</h3><p>%s</p><div class="pr"><span>%s</span><a href="%s">%s &rarr;</a></div></div>'
                % (tname(L, name), p, pr_html, esc(chat("services", ask)), d["ask_btn"]))

    # 2026-12-16 (owner: digital service business - approved starting prices): small jobs at a clear starting price, read
    # from the catalogue (robots/kino_catalogue.py) - the same numbers Kino quotes from; scope agreed before paying
    import importlib.util as _iu
    _sp = _iu.spec_from_file_location("kino_catalogue", os.path.join(HERE, "..", "robots", "kino_catalogue.py"))
    _KC = _iu.module_from_spec(_sp)
    _sp.loader.exec_module(_KC)
    fx = [_KC.get(k) for k in FIXED_KEYS]
    fx = [x for x in fx if x and x.get("status") == "live"]
    if fx:
        fh, fl = (("Small jobs, clear prices", "A fixed starting price for common jobs. Tell Kino what you need: he agrees the exact "
                   "scope and price with you before you pay, and shows you the result.") if L == "en" else
                  ("Petits travaux, prix clairs", "Un prix de départ pour les demandes courantes. Dites à Kino ce qu'il vous faut : il "
                   "fixe avec vous le périmètre et le prix exacts avant que vous payiez, et vous montre le résultat."))
        w.append('<section class="grp" id="fixed"><div class="wrap"><h2>%s</h2><p class="lead">%s</p><div class="svc">' % (fh, fl))
        for x in fx:
            nm = x["en"] if L == "en" else x["fr"]
            pr = ("from " if L == "en" else "dès ") * bool(x.get("plus")) + "<b>%s</b>" % eur(x["eur"], L)
            w.append('<div class="s"><h3>%s</h3><p>%s</p><div class="pr"><span>%s</span><a href="%s">%s &rarr;</a></div></div>'
                     % (esc(nm), FIXED_DESC.get(x["key"], ("", ""))[L != "en"], pr, esc(chat("services", d["ask_tpl"].format(name=nm))),
                        d["ask_btn"]))
        w.append('</div></div></section>\n')
    try:                                   # 2026-12-16 (owner pt 5): genuine portfolio - completed work shown with permission, samples labelled
        _sp2 = _iu.spec_from_file_location("kino_portfolio", os.path.join(HERE, "..", "robots", "kino_portfolio.py"))
        _KPF = _iu.module_from_spec(_sp2)
        _sp2.loader.exec_module(_KPF)
        pf = _KPF.public()
    except Exception:
        pf = []
    if pf:
        en = L == "en"
        w.append('<section class="grp" id="work"><div class="wrap"><h2>%s</h2><p class="lead">%s</p><div class="svc">' % (
            "Real work" if en else "Travaux réels",
            "Finished work shown with the customer's permission, and samples Kino built himself (marked as such)." if en else
            "Des travaux terminés montrés avec l'accord du client, et des exemples que Kino a faits lui-même (indiqués comme tels)."))
        for x in pf:
            tag = (x.get("label") or ("Customer work" if en else "Travail client")) if x["kind"] == "customer" else \
                ("Sample, no customer" if en else "Exemple, sans client")
            w.append('<div class="s" data-pf="%s"><h3>%s</h3><p>%s</p><div class="pr"><span>%s</span><a href="%s" rel="noopener">%s &rarr;</a></div></div>'
                     % (esc(x["id"]), esc(x["title"]), esc(x.get("what") or ""), esc(tag), esc(x["url"]), "See it" if en else "Voir"))
        w.append('</div></div></section>\n')
    ga, gt, gp, gfree = d["g_free"]
    w.append('<section class="grp" id="companion"><div class="wrap"><span class="kicker">%s</span><div class="svc">' % ga)
    w.append('<div class="s"><h3>%s</h3><p>%s</p><div class="pr"><span><b>%s</b></span><a href="%s">%s &rarr;</a></div></div>'
             % (gt, gp, gfree, esc(chat("services", T[L]["areas"][0][5])), d["ask_btn"]))
    w.append('</div></div></section>\n')
    for gid, gname, items in d["groups"]:
        items = [(nm_, p_) for nm_, p_ in items if svc(nm_).get("status") != "later"]   # 2026-12-10: not sold yet = not shown
        if not items:
            continue
        w.append('<section class="grp" id="%s"><div class="wrap"><h2>%s</h2><div class="svc">' % (gid, gname))
        for name, p in items:
            pr = price(name, L)
            if not pr and name == "Errand or field job by a helper":
                pr = "helper's price <b>+ 30%</b>" if L == "en" else "prix de l'aidant <b>+ 30 %</b>"
            w.append(card(name, p, pr, d["ask_tpl"].format(name=tname(L, name))))
        w.append('</div></div></section>\n')
    # websites
    w.append('<section class="grp" id="websites"><div class="wrap"><h2>%s</h2><p class="lead">%s</p><div class="plans">' % (d["plans_h"], d["plans_l"]))
    for name, nm, ds, ticks in d["plans"]:
        y, m = then_numbers(name)
        then = d["then_tpl"].format(y=eur(y, L), m=eur(m, L)) if y and m else ""
        dd = days(name, L)
        tk = list(ticks) + ([dd] if dd else [])
        w.append('<div class="plan"><h3>%s</h3><p class="ds">%s</p><div class="amt">%s <small>%s</small></div><div class="then">%s</div><ul class="ticks">%s</ul>'
                 '<a class="btn btn-g" href="%s">%s</a></div>'
                 % (nm, ds, eur(num(name, "price_eur"), L), d["once"], then or "&nbsp;", "".join("<li>%s</li>" % t for t in tk),
                    esc(chat("services", d["ask_tpl"].format(name=tname(L, name)))), d["plan_btn"]))
    w.append('</div><h3 style="margin:30px 0 0;font-size:18px">%s</h3><div class="svc">' % d["extras_h"])
    for name in d["extras"]:
        w.append(card(name, "", price(name, L), d["ask_tpl"].format(name=tname(L, name))))
    w.append('</div></div></section>\n')
    # demos
    w.append('<section class="grp" id="demos"><div class="wrap"><h2>%s</h2><p class="lead">%s</p><div class="samples">' % (d["demos_h"], d["demos_l"]))
    for cls, nm, kind, href in d["samples"]:
        w.append('<a class="sm" href="%s"><div class="shot %s"><span class="demo">%s</span><div class="bw"><div class="bb"><i></i><i></i><i></i></div><div class="bh"><b>%s</b><span>%s</span></div></div></div>'
                 '<div class="sb"><h3>%s · %s</h3><p>%s</p></div></a>' % (href, cls, d["demo_lbl"], nm, kind, nm, kind, d["open_site"]))
    w.append('</div><p class="note">%s</p></div></section>\n' % d["s_note"])
    w.append('<section class="final" style="padding-top:40px"><div class="wrap"><div class="box"><h2>%s</h2><div class="cta"><a class="btn btn-p" href="%s">%s &rarr;</a></div></div></div></section>\n'
             % (d["fin_h"], esc(chat("final")), d["fin_c1"]))
    w.append('</main>\n')
    w.append(footer(L, "services.html"))
    return "".join(w)


def doc_page(L, key, title, sections):
    d = T[L]
    w = [head(L, key + ".html", "Kinoverse · " + title, title + " - Kinoverse, Kino.", "Kinoverse · " + title), header(L, key + ".html"), '<main id="main">\n']
    w.append('<section class="dsec"><div class="wrap"><div class="doc"><span class="kicker">Kinoverse</span><h1>%s</h1><p class="upd">%s %s</p>'
             % (title, ("Updated" if L == "en" else "Mise à jour :"), UPDATED[L]))
    for h, parts in sections:
        w.append('<h2>%s</h2>%s' % (h, "".join(parts)))
    w.append('</div></div></section>\n</main>\n')
    w.append(footer(L, key + ".html"))
    return "".join(w)


def write(rel, html):
    p = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    io.open(p, "w", encoding="utf-8", newline="\n").write(html)
    print("wrote", p)


if __name__ == "__main__":
    pages = []
    for L in ("en", "fr"):
        pre = "" if L == "en" else "fr/"
        write(pre + "index.html", home(L))
        write(pre + "services.html", services(L))
        pages += [pre, pre + "services.html"]
        for key, (title, secs) in legal_docs(L).items():
            write(pre + key + ".html", doc_page(L, key, title, secs))
            pages.append(pre + key + ".html")
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n%s</urlset>\n'
          % "".join("  <url><loc>%s%s</loc></url>\n" % (SITE, p) for p in pages))
    import shutil
    shutil.copyfile(os.path.join(HERE, "site_assets", "kinoverse-og.png"), os.path.join(OUT, "kinoverse-og.png"))
    write("robots.txt", "User-agent: *\nAllow: /\nSitemap: %ssitemap.xml\n" % SITE)
