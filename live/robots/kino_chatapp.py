"""kino_chatapp.py (2026-11-07, owner: "our own app called Kino Chat where the only contact is Kino, the same style as the chat
in the trading app"; "make sure the history is the same in the chat app and in the trading app chat when it's the same person").

Kino Chat = the trading app's own chat page (owl_atelier_page.html) in a chat-only mode, on the SAME OwlNest account:
  /kinochat              the start page the Android app opens: remembered account -> straight to the chat; else sign in
                         (same identifiant + password as the trading app) or create a free account in one step.
  /<token>/kinochat      the chat itself: the very conversations of the trading app (same account = same history), with the
                         trading buttons (chart, robot plan, replay, tools) hidden; calls (📞) stay.
The APK (live/apk_kinochat, package org.duckdns.owltrader.kinochat) is a Trusted Web Activity on /kinochat.
"""
import html as _h
import json
import os
import re
import secrets
import threading
import time

# 2026-11-08 (owner: "if he is a known friend, the conversation just continues from where they stopped - Telegram, social
# media, trading app or email"): Kino gives a person he knows a personal Kino Chat link; whoever signs up / signs in through
# it IS that person - their Kino Chat account is linked to that channel, and Kino Chat reads what was said there.
HERE = os.path.dirname(os.path.abspath(__file__))
LINKS = os.path.join(HERE, "kino_chatlinks.json")           # {"tok": {tok: channel key}, "uid": {uid: [channel keys]}}
BASE = "https://chat.kinoverseai.com"   # 2026-11-12: chat.kinoverseai.com (was chat.owltrader.duckdns.org, still served)
_LK = __import__("kino_state").xlock("kino_chatapp")


def _ld():
    try:
        d = json.load(open(LINKS, encoding="utf-8"))
    except Exception:
        d = {}
    d.setdefault("tok", {}); d.setdefault("uid", {})
    return d


def _sv(d):
    json.dump(d, open(LINKS + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(LINKS + ".tmp", LINKS)


def invite_link(key):
    """this person's own Kino Chat link (telegram:<id>, whatsapp:<phone>, mailto:<email>, bluesky:@handle ...) - same link each time"""
    key = str(key or "").strip()
    if not key:
        return BASE + "/kinochat"
    with _LK:
        d = _ld()
        tok = next((t for t, k in d["tok"].items() if k == key), None)
        if tok is None:
            tok = secrets.token_urlsafe(9).replace("-", "x").replace("_", "y")
            d["tok"][tok] = key
            _sv(d)
    return BASE + "/kinochat?k=" + tok


def claim(tok, uid):
    """someone came in through a personal link: their Kino Chat account is that person -> the channel key, or None"""
    tok = re.sub(r"[^A-Za-z0-9]", "", str(tok or ""))[:40]
    if not tok or not uid:
        return None
    with _LK:
        d = _ld()
        key = d["tok"].get(tok)
        if not key:
            return None
        L = d["uid"].setdefault(str(uid), [])
        if key not in L:
            L.append(key)
            _sv(d)
    try:                                   # 12-23 (owner pt 4): his commercial memory knows it is the same person too
        __import__("kino_commerce").link_verified("chat:%s" % uid, key, "signed in through their own chat link")
    except Exception:
        pass
    try:                                   # one person, one memory: the friend he met on Bluesky/Telegram is this account too
        import kino_online as KO
        who = next((w for w, p in KO._load()["people"].items() if key in (p.get("also") or []) or w == key.split(":", 1)[-1]), None)
        if who:
            import kino_friends as KF
            KF.link(who, "kinochat:%s" % uid)
    except Exception:
        pass
    return key


def keys_of(uid):
    return list(_ld()["uid"].get(str(uid), []))


def uid_of(key):
    """the Kino Chat account linked to a channel key (telegram:..., whatsapp:..., mailto:...) -> uid or ''"""
    key = str(key or "")
    for u, K in (_ld()["uid"] or {}).items():
        if key in (K or []):
            return u
    return ""


def member_here(uid, n=10):
    """2026-12-15 (owner: "same Kino everywhere"): for another channel - this is the member he talks with in Kino Chat: who,
    the last words there, what he owes them. '' if uid is empty"""
    uid = str(uid or "")
    if not uid:
        return ""
    try:
        import glob
        F = sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "chats", uid + "_*.json")), key=os.path.getmtime)
        c = json.load(open(F[-1], encoding="utf-8")) if F else {}
    except Exception:
        c = {}
    M = [m for m in (c.get("msgs") or []) if m.get("role") in ("user", "ai")][-n:]
    lines = "\n".join("%s: %s" % ("them" if m["role"] == "user" else "you", " ".join(str(m.get("text") or "").split())[:240]) for m in M)
    try:
        ow = __import__("kino_commit").owed_line(uid) or ""
    except Exception:
        ow = ""
    return ("THIS IS SOMEONE YOU KNOW - the same person you talk with in Kino Chat (one person, one memory). Talk to them "
            "as you do there: the way you two talk, no introducing yourself, no selling them what they already have with you, "
            "no invitation to Kino Chat.\nYour last words together in Kino Chat:\n%s%s" % (lines or "(none kept)", ("\n" + ow) if ow else ""))


OWNER_UIDS = ("std",)


def _member_name(uid):
    try:
        for u in json.load(open(os.path.join(os.path.dirname(HERE), "owl_nest_users.json"), encoding="utf-8")):
            if u.get("id") == uid:
                return str(u.get("name") or "").strip()
    except Exception:
        pass
    return ""


def about_them_with_owner(uid, days=10, n=6, chats_dir=None, name=None):
    """2026-12-17 (owner: "he should admit having contacted me when they chat with [her] ... he should not act like a
    different Kino, it's the same Kino"): 12-17 he asked the owner to pass a message to a client; in her chat he knew nothing
    of it. The passages of the owner's chats that name this person (exact name or account id - identity, not meaning), only
    the paragraph that names them (other people in the same message stay out), his and the owner's, newest last."""
    if not uid or uid in OWNER_UIDS:
        return ""
    name = _member_name(uid) if name is None else name
    toks = [t for t in (uid, name) if t and len(t) >= 4]
    if not toks:
        return ""
    rx = re.compile(r"(?i)(?<!\w)(" + "|".join(re.escape(t) for t in toks) + r")(?!\w)")
    d = chats_dir or os.path.join(HERE, "chats")
    since = time.time() - days * 86400
    got = []
    for f in os.listdir(d):
        if not f.endswith(".json") or not f.startswith(tuple(o + "_" for o in OWNER_UIDS)):
            continue
        try:
            if os.path.getmtime(os.path.join(d, f)) < since:
                continue
            M = json.load(open(os.path.join(d, f), encoding="utf-8")).get("msgs") or []
        except Exception:
            continue
        for m in M:
            t = float(m.get("t") or 0)
            if t < since or m.get("role") not in ("ai", "user"):
                continue
            paras = [p.strip() for p in re.split(r"\n\s*\n", str(m.get("text") or "")) if p.strip()]
            hit = [i for i, p in enumerate(paras) if rx.search(p)]
            if not hit:
                continue
            keep = sorted(set(hit) | {j for i in hit for j in (i + 1, i + 2)          # the words he asked the owner to pass on
                                    if j < len(paras) and paras[j].lstrip().startswith(("«", '"', "\u201c"))})
            got.append((t, m["role"], " / ".join(paras[i] for i in keep)[:700]))
    if not got:
        return ""
    got.sort()
    # 2026-12-17 (owner: "not anything betraying internal decisions and owner activities"): the passages are his private
    # context. What reached them through the owner, he owns; asked what he and the owner say about them, he answers truly but
    # only about their work and what was settled for them - never the owner's words, worries or checks, never how things are
    # decided behind the scenes, never the engineer who builds him.
    return ("FROM YOUR TALKS WITH THE OWNER ABOUT THEM (you are the same Kino there; UTC, newest last). If something reached "
            "them through the owner, own it plainly: you asked him to pass it on. If they ask what you two say about them, "
            "tell them simply: their work and what was agreed for them. What the owner tells you in his own chat is his to "
            "share, the way a friend keeps another friend's confidences:\n" +
            "\n".join("[%s] %s: %s" % (time.strftime("%d/%m %H:%M", time.gmtime(t)), "you" if r == "ai" else "owner", x)
                      for t, r, x in got[-n:]))


def elsewhere(uid, n=14):
    """for Kino's prompt in Kino Chat: who this person is on his other channels and the last words said there"""
    out = []
    try:
        import kino_friends as KF
        fo = KF.friend_of("kinochat:%s" % uid)
        if fo:
            out.append(fo)
    except Exception:
        pass
    for key in keys_of(uid):
        try:
            if key.startswith("fb:"):                   # 12-20: the link Kino gave someone on Facebook
                import kino_fb
                t = kino_fb.thread_for(key[3:])
                if t:
                    out.append(t)
                continue
            if key.startswith(("telegram:", "whatsapp:")):
                import kino_clients as KC
                tg = key.split(":", 1)[1] if key.startswith("telegram:") else "wa:" + key.split(":", 1)[1]
                M = (KC._load(tg).get("msgs") or [])[-n:]
                if M:
                    out.append("YOUR CONVERSATION WITH THEM ON %s (UTC, newest last):\n" % key.split(":")[0].upper() + "\n".join(
                        "[%s] %s: %s" % (time.strftime("%d/%m %H:%M", time.gmtime(m["t"])), "them" if m["who"] == "them" else "you",
                                         str(m["text"])[:300]) for m in M))
            if key.startswith("mailto:"):         # the emails between them (kept in his people book)
                import kino_online as KO
                p = KO._load()["people"].get(key.split(":", 1)[1]) or {}
                S = (p.get("said") or [])[-n:]
                if S:
                    out.append("YOUR EMAILS WITH THEM (newest last):\n" + "\n".join(
                        ("they: " if s.get("dir") == "in" else "you: ") + str(s.get("text"))[:300] for s in S))
            if not out or key not in " ".join(out):
                try:
                    import kino_friends as KF
                    fo = KF.friend_of(key)
                    if fo and fo not in out:
                        out.append(fo)
                except Exception:
                    pass
        except Exception:
            pass
    try:                                         # 2026-12-17 (owner: "he should admit having contacted me ... it's the same
        _ab = about_them_with_owner(uid)        # Kino"): what he and the owner said about THIS person in the owner's chat
        if _ab:
            out.append(_ab)
    except Exception:
        pass
    try:                                         # 2026-12-15 (owner: "same Kino everywhere"): emails with this member, found
        _em = __import__("kino_mail").emails_for_uid(uid)   # by their address even without a personal link opened
        if _em and "YOUR EMAILS WITH THEM" not in " ".join(out):
            out.append(_em)
    except Exception:
        pass
    try:                                         # 2026-12-18 (owner pt 3): a letter prepared for them by mail and not sent
        _lt = __import__("kino_mail").letters_for_uid(uid)
        if _lt:
            out.append(_lt)
    except Exception:
        pass
    return "\n\n".join(out)

_KC_HEAD = """<script>window.KC=1;
/* 2026-11-08 owner: "find a professional way to introduce all the things Kino can do - friend, but also an excellent coworker" */
function kcTourGo(){var en=typeof EN!=='undefined'&&EN,T=function(f,e){return en?e:f};var S=[
['👋',T('Kino, ton compagnon et assistant IA','Kino, your AI companion and assistant'),T('Parle-lui de tout, à toute heure. Il se souvient de ce que tu lui dis : tu ne repars jamais de zéro.','Talk to him about anything, any time. He remembers what you tell him, so you never start from zero.')],
['💼',T('Un collègue toujours disponible','A coworker on call'),T('Un e-mail, une lettre, un CV, un post à écrire ; un plan à préparer ; une recherche sur le web ; un document ou une photo à lire (bouton +).','An email, a letter, a CV or a post to write; a plan to prepare; a web search; a document or a photo to read (the + button).')],
['🏪',T('Pour ton activité','For your business'),T('Avec l’équipe Kinoverse, Kino crée des sites web et gère réseaux sociaux et publicités. Demande-lui simplement.','With the Kinoverse team, Kino builds websites and runs social media and ads. Just ask him.')],
['📞',T('Écris, parle ou appelle','Write, talk or call'),T('Écris, envoie un message vocal avec 🎤, ou appelle-le avec 📞 (5 minutes offertes chaque mois).','Write, send a voice message with 🎤, or call him with 📞 (5 free minutes every month).')],
['📈',T('Et si tu trades','And if you trade'),T('Il construit et teste des robots de trading avec toi, sur le même compte que l’app OwlNest.','He builds and tests trading robots with you, on the same account as the OwlNest app.')]];
var k=0,paint=function(){shOpen('<div class="tour"><div class="ti">'+S[k][0]+'</div><h4>'+S[k][1]+'</h4><p>'+S[k][2]+'</p><div class="tdots">'+S.map(function(_,i){return '<i class="'+(i===k?'on':'')+'"></i>'}).join('')+'</div><button class="btn pri" id="tnext">'+(k<S.length-1?T('Suivant','Next'):T('C’est parti','Let’s go'))+'</button></div>');
var b=document.getElementById('tnext');if(b)b.onclick=function(){k++;if(k<S.length)paint();else shClose()}};paint();}try{localStorage.setItem('kcLink',location.pathname.replace(/\\/+$/,''))}catch(e){}
document.addEventListener('DOMContentLoaded',function(){document.body.classList.add('kcm');var t=document.getElementById('tx');
if(t)t.placeholder=(document.documentElement.lang||'fr').indexOf('en')===0?'Write to Kino…':'Écris à Kino…';
/* 2026-11-08 owner: "not all users will be traders" - no robot / money items in Kino Chat's menu; a sign-out instead */
if(typeof moreSh==='function'){var _m=moreSh;window.moreSh=function(b){_m(b);var d=document.getElementById('rxbar');if(!d)return;
d.querySelectorAll('[data-a="n"],[data-a="r"]').forEach(function(x){x.remove()});var w=document.createElement('button');w.className='it';
w.innerHTML='✨&nbsp; '+((typeof EN!=='undefined'&&EN)?'What Kino can do':'Ce que Kino sait faire');w.onclick=function(){d.remove();kcTourGo()};d.insertBefore(w,d.firstChild);
var o=document.createElement('button');o.className='it';
var en=typeof EN!=='undefined'&&EN;o.innerHTML='🚪&nbsp; '+(en?'Sign out':'Me déconnecter');o.onclick=function(){try{localStorage.removeItem('kcLink')}catch(e){}location.href='/kinochat?out=1'};d.appendChild(o);}}});</script>
<link rel="manifest" href="/kinochat.webmanifest"><meta name="theme-color" content="#0B0F14">
<style>body.kcm #chartb,body.kcm .ring,body.kcm #bp,body.kcm #bk,body.kcm #hint,body.kcm #tlb,body.kcm #strip,body.kcm #todayln,body.kcm .start,
body.kcm button[onclick="rpOpen()"]{display:none!important}body.kcm .app{grid-template-columns:1fr!important}body.kcm .chat{background-image:radial-gradient(120% 50% at 50% 0%,rgba(109,92,246,.09),transparent 65%)!important}</style>"""


def inject(page_html):
    """the trading app's chat page, in Kino Chat mode"""
    page_html = page_html.replace("post('chat_start',{lang:", "post('chat_start',{app:'kinochat',lang:")   # Kino meets a person, not a trader
    page_html = page_html.replace("function tourMaybe(){if(C&&C.tour_done)",   # Kino Chat's own tour, once per phone, members too
                                  "function tourMaybe(){if(window.KC){try{if(localStorage.getItem('kcTour'))return;localStorage.setItem('kcTour','1')}"
                                  "catch(e){return}return kcTourGo();}if(C&&C.tour_done)")
    i = page_html.find("</head>")
    return page_html[:i] + _KC_HEAD + page_html[i:] if i > 0 else _KC_HEAD + page_html


MANIFEST = {
    "name": "Kino Chat", "short_name": "Kino Chat", "start_url": "/kinochat", "scope": "/", "display": "standalone",
    "background_color": "#0B0F14", "theme_color": "#0B0F14", "description": "Talk with Kino, anytime.",
    "icons": [{"src": "/kinochat_round.png", "sizes": "1000x1000", "type": "image/png", "purpose": "any"},
              {"src": "/kinochat.png", "sizes": "1000x1000", "type": "image/png", "purpose": "maskable"}]}


# 2026-11-12 (owner: a translate banner at start; a shared group link showed the OwlNest logo): no translation offer, and the
# link preview (WhatsApp, Telegram, SMS) shows Kino Chat's own card
def start_page(msg="", en=False, tab=""):
    """2026-12-07 (owner: calmer, professional, password eye): one card, two tabs (create account / sign in), one form
    shown at a time; labels above fields; show/hide password; #new / #in pick the tab, as does `tab` after a failed post"""
    T = (lambda f, e: e) if en else (lambda f, e: f)
    head = """<!doctype html><html lang="%s" translate="no" class="notranslate"><head><meta charset="utf-8"><meta name="google" content="notranslate"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kino Chat</title><link rel="manifest" href="/kinochat.webmanifest"><meta name="theme-color" content="#0B0F14">
<link rel="icon" type="image/png" href="/kinochat_round.png"><link rel="apple-touch-icon" href="/kinochat.png">
<meta property="og:site_name" content="Kino Chat"><meta property="og:title" content="Kino Chat">
<meta property="og:description" content="L'assistant IA qui s'occupe de tout - rejoins la conversation."><meta property="og:type" content="website">
<meta property="og:image" content="https://chat.kinoverseai.com/kinochat_og.png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:image" content="https://chat.kinoverseai.com/kinochat_og.png">
<script>var KQ=(location.search.match(/[?&]k=([A-Za-z0-9]+)/)||[])[1]||'',GQ=(location.search.match(/[?&]g=([A-Za-z0-9]+)/)||[])[1]||'';
var NO=(location.host.length===26&&/^chat\.owl/.test(location.host))?'https://chat.kinoverseai.com':'';
try{var AQ=new URLSearchParams(location.search).get('ask');if(AQ)localStorage.setItem('kcAsk',JSON.stringify({t:Date.now(),v:AQ.slice(0,600)}))}catch(e){}
try{var L=localStorage.getItem('kcLink');if(L&&/^\\/[A-Za-z0-9_-]+\\/kinochat$/.test(L)&&location.search.indexOf('out=1')<0)document.write('<style>html{background:#04090d}body{display:none!important}</style>')}catch(e){}
try{var L=localStorage.getItem('kcLink');if(L&&/^\\/[A-Za-z0-9_-]+\\/kinochat$/.test(L)&&location.search.indexOf('out=1')<0)location.replace(NO+L+(KQ||GQ?'?'+(KQ?'k='+KQ:'')+(KQ&&GQ?'&':'')+(GQ?'g='+GQ:''):''));else if(NO)location.replace(NO+location.pathname+location.search)}catch(e){if(NO)location.replace(NO+location.pathname+location.search)}
document.addEventListener('DOMContentLoaded',function(){document.querySelectorAll('form').forEach(function(f){[['k',KQ],['g',GQ]].forEach(function(x){if(!x[1])return;var i=document.createElement('input');i.type='hidden';i.name=x[0];i.value=x[1];f.appendChild(i)})});
if(GQ){var s=document.querySelector('p.s');if(s)s.textContent=(document.documentElement.lang==='en'?'You are invited to a group with Kino. Create your free account, or sign in:':'Tu es invité dans un groupe avec Kino. Crée ton compte gratuit, ou connecte-toi :')}});</script>""" % ("en" if en else "fr")
    body = """<style>:root{--bg:#04090d;--card:rgba(255,255,255,.035);--ink:#eef1f8;--mu:#9aa3b8;--line:rgba(255,255,255,.09);--line2:rgba(255,255,255,.16);--acc:#2fe38a}
*{box-sizing:border-box}html,body{margin:0}body{background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;-webkit-font-smoothing:antialiased;min-height:100vh}
body:before{content:"";position:fixed;inset:0;pointer-events:none;background:radial-gradient(600px 380px at 15% -5%,rgba(47,227,138,.16),transparent 70%),radial-gradient(520px 340px at 95% 105%,rgba(34,211,238,.09),transparent 70%)}
main{position:relative;max-width:400px;margin:0 auto;padding:44px 20px 36px;min-height:100vh;display:flex;flex-direction:column;justify-content:center}
.brand{text-align:center;margin-bottom:26px}.av{width:64px;height:64px;border-radius:50%;margin:0 auto 14px;background:url(/kinochat.png) center/cover;box-shadow:0 0 0 1px var(--line2),0 0 34px rgba(47,227,138,.35)}
h1{margin:0;font-size:24px;font-weight:700;letter-spacing:-.02em}p.s{margin:6px 0 0;color:var(--mu);font-size:15px}
.card{background:var(--card);border:1px solid var(--line);border-radius:20px;padding:22px;box-shadow:0 20px 50px rgba(0,0,0,.35)}
.tabs{display:grid;grid-template-columns:1fr 1fr;gap:4px;padding:4px;background:rgba(255,255,255,.05);border-radius:12px;margin-bottom:20px}
.tabs button{border:0;background:transparent;color:var(--mu);font:600 14.5px system-ui,sans-serif;padding:10px 8px;border-radius:9px;cursor:pointer;transition:background .15s,color .15s}
.tabs button[aria-selected=true]{background:rgba(255,255,255,.1);color:var(--ink)}
.pane[hidden]{display:none}label{display:block;font-size:13.5px;font-weight:600;color:#cdd3e1;margin:0 0 6px}.fld{margin-bottom:14px}
.hint{display:block;font-size:12.5px;color:var(--mu);margin-top:5px}
input{width:100%;height:48px;padding:0 14px;border-radius:12px;border:1px solid var(--line2);background:rgba(0,0,0,.25);color:var(--ink);font:16px system-ui,sans-serif;transition:border-color .15s,box-shadow .15s}
input::placeholder{color:#6b7488}input:focus{outline:none;border-color:var(--acc);box-shadow:0 0 0 3px rgba(47,227,138,.2)}
.pw{position:relative}.pw input{padding-right:50px}
.eye{position:absolute;right:4px;top:4px;width:40px;height:40px;border:0;border-radius:9px;background:transparent;color:var(--mu);cursor:pointer;display:flex;align-items:center;justify-content:center}
.eye:hover{color:var(--ink)}.eye:focus-visible,.tabs button:focus-visible,.go:focus-visible,a:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.eye svg{width:20px;height:20px}.eye .off{display:none}.eye[aria-pressed=true] .on{display:none}.eye[aria-pressed=true] .off{display:block}
.go{width:100%;height:50px;margin-top:6px;border:0;border-radius:12px;background:#fff;color:#0a0d18;font:650 15.5px system-ui,sans-serif;cursor:pointer;transition:transform .1s,box-shadow .2s;box-shadow:0 6px 24px rgba(47,227,138,.25)}
.go:hover{box-shadow:0 8px 30px rgba(47,227,138,.4)}.go:active{transform:scale(.99)}
.same{font-size:12.5px;color:var(--mu);text-align:center;margin:14px 0 0}
.msg{background:rgba(239,68,68,.12);border:1px solid rgba(239,68,68,.3);color:#fecaca;border-radius:11px;padding:10px 12px;margin:0 0 16px;font-size:14px}
.foot{text-align:center;color:var(--mu);font-size:12.5px;margin-top:22px}.foot a{color:var(--mu);text-decoration:none}.foot a:hover{color:var(--ink)}.foot p{margin:4px 0}
#apk{display:none;margin-bottom:8px}#apk a{color:var(--acc);font-weight:600}#ios{display:none;margin-bottom:8px}#ios a{color:var(--acc);font-weight:600}#ios-how{text-align:left;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:4px 14px;margin:0 0 10px;color:var(--ink)}#ios-how li{margin:8px 0}</style></head><body><main data-tab="{{tab}}">
<div class="brand"><div class="av" aria-hidden="true"></div><h1>Kino Chat</h1><p class="s">{{sub}}</p></div>
<div class="card">{{msg}}
<div class="tabs" role="tablist"><button type="button" role="tab" id="tb-new" aria-controls="new" aria-selected="true">{{t_new}}</button><button type="button" role="tab" id="tb-in" aria-controls="in" aria-selected="false">{{t_in}}</button></div>
<div class="pane" id="new" role="tabpanel" aria-labelledby="tb-new"><form method="post" action="/kinochat/join">
<div class="fld"><label for="f-name">{{l_name}}</label><input id="f-name" name="name" required maxlength="40" autocomplete="given-name"></div>
<div class="fld"><label for="f-id">{{l_id}}</label><input id="f-id" name="ident" required maxlength="24" autocomplete="username" autocapitalize="none" spellcheck="false" aria-describedby="h-id"><span class="hint" id="h-id">{{h_id}}</span></div>
<div class="fld"><label for="f-pw">{{l_pw}}</label><div class="pw"><input id="f-pw" name="password" type="password" required minlength="4" maxlength="64" autocomplete="new-password" aria-describedby="h-pw"><button type="button" class="eye" aria-label="{{show}}" aria-pressed="false"><svg class="on" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg><svg class="off" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3l18 18"/><path d="M10.6 5.1A10.7 10.7 0 0 1 12 5c6.4 0 10 7 10 7a17.6 17.6 0 0 1-3.2 4.2M6.6 6.6C3.9 8.3 2 12 2 12s3.6 7 10 7a10 10 0 0 0 5.4-1.6"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg></button></div><span class="hint" id="h-pw">{{h_pw}}</span></div>
<button class="go">{{b_new}}</button></form></div>
<div class="pane" id="in" role="tabpanel" aria-labelledby="tb-in" hidden><form method="post" action="/kinochat/login">
<div class="fld"><label for="l-id">{{l_id}}</label><input id="l-id" name="login" required maxlength="40" autocomplete="username" autocapitalize="none" spellcheck="false"></div>
<div class="fld"><label for="l-pw">{{l_pw}}</label><div class="pw"><input id="l-pw" name="password" type="password" required maxlength="64" autocomplete="current-password"><button type="button" class="eye" aria-label="{{show}}" aria-pressed="false"><svg class="on" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg><svg class="off" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3l18 18"/><path d="M10.6 5.1A10.7 10.7 0 0 1 12 5c6.4 0 10 7 10 7a17.6 17.6 0 0 1-3.2 4.2M6.6 6.6C3.9 8.3 2 12 2 12s3.6 7 10 7a10 10 0 0 0 5.4-1.6"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg></button></div></div>
<button class="go">{{b_in}}</button><p class="same">{{same}}</p></form></div>
</div>
<div class="foot"><p id="apk"><a href="https://kinoverse26-byte.github.io/app/KinoChat.apk">{{apk}}</a></p><p id="ios"><a href="#" id="ios-go">{{ios}}</a></p><div id="ios-how" hidden><ol><li>{{ios1}}</li><li>{{ios2}}</li><li>{{ios3}}</li></ol></div><p>{{foot}}</p><p><a href="{{u_home}}">Kinoverse</a> &middot; <a href="{{u_privacy}}">{{privacy}}</a> &middot; <a href="{{u_terms}}">{{terms}}</a></p></div>
</main>
<script>(function(){
if(/Android/i.test(navigator.userAgent)&&!matchMedia('(display-mode: standalone)').matches&&document.referrer.indexOf('android-app://')<0)document.getElementById('apk').style.display='block';
if((/iPhone|iPad|iPod/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1))&&navigator.standalone!==true){document.getElementById('ios').style.display='block';document.getElementById('ios-go').onclick=function(e){e.preventDefault();var h=document.getElementById('ios-how');h.hidden=!h.hidden}}
var tabs={new:document.getElementById('tb-new'),in:document.getElementById('tb-in')};
function show(t,focus){for(var k in tabs){var on=k===t;tabs[k].setAttribute('aria-selected',on);tabs[k].tabIndex=on?0:-1;document.getElementById(k).hidden=!on}
if(focus){var i=document.getElementById(t).querySelector('input');if(i)i.focus({preventScroll:true})}}
tabs.new.onclick=function(){show('new',true)};tabs.in.onclick=function(){show('in',true)};
document.querySelector('.tabs').addEventListener('keydown',function(e){if(e.key==='ArrowLeft'||e.key==='ArrowRight'){var t=tabs.new.getAttribute('aria-selected')==='true'?'in':'new';show(t,false);tabs[t].focus()}});
document.querySelectorAll('.eye').forEach(function(b){b.onclick=function(){var i=b.parentNode.querySelector('input'),on=i.type==='password';i.type=on?'text':'password';b.setAttribute('aria-pressed',on);b.setAttribute('aria-label',on?'{{hide}}':'{{show}}');i.focus()}});
var h=location.hash.slice(1),d=document.querySelector('main').getAttribute('data-tab');
var t0=(h==='in'||h==='new')?h:(d||(location.search.indexOf('out=1')>=0?'in':''));if(t0){show(t0,false);addEventListener('load',function(){setTimeout(function(){if(h||d)show(t0,true)},60)})}
})();</script></body></html>
"""
    lp = "https://kinoverseai.com/" + ("" if en else "fr/")
    V = {
        "tab": tab if tab in ("new", "in") else "",
        "sub": T("Ton IA à qui parler. Gratuit.", "Your AI to talk to. Free."),
        "msg": ('<p class="msg" role="alert">%s</p>' % _h.escape(msg)) if msg else "",
        "t_new": T("Créer un compte", "Create account"), "t_in": T("Se connecter", "Sign in"),
        "l_name": T("Prénom", "First name"), "l_id": T("Identifiant", "Username"),
        "h_id": T("Lettres et chiffres, sans espace", "Letters and digits, no spaces"),
        "l_pw": T("Mot de passe", "Password"), "h_pw": T("4 caractères au moins", "At least 4 characters"),
        "b_new": T("Créer mon compte gratuit", "Create my free account"), "b_in": T("Se connecter", "Sign in"),
        "same": T("Même compte que l'app OwlNest.", "Same account as the OwlNest app."),
        "show": T("Afficher le mot de passe", "Show password"), "hide": T("Masquer le mot de passe", "Hide password"),
        "apk": T("Installer l'app Android", "Install the Android app"),
        "ios": T("Installer sur iPhone", "Install on iPhone"),
        "ios1": T("Dans Safari, touche <b>Partager</b> (en bas ; sur les iPhone récents, dans le menu <b>•••</b>).", "In Safari, tap <b>Share</b> (bottom; on recent iPhones, in the <b>•••</b> menu)."),
        "ios2": T("Choisis <b>Sur l'écran d'accueil</b>, puis <b>Ajouter</b>.", "Choose <b>Add to Home Screen</b>, then <b>Add</b>."),
        "ios3": T("Ouvre Kino depuis son icône et connecte-toi une fois.", "Open Kino from his icon and sign in once."),
        "foot": T("Kino est une intelligence artificielle de Kinoverse.", "Kino is an artificial intelligence by Kinoverse."),
        "privacy": T("Confidentialité", "Privacy"), "terms": T("Conditions", "Terms"),
        "u_home": lp, "u_privacy": lp + "privacy.html", "u_terms": lp + "terms.html",
    }
    for k, v in V.items():
        body = body.replace("{{%s}}" % k, v)
    return head + body
