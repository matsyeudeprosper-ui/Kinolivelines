// site_qa.mjs (2026-12-07, owner site review point 15): opens every kinoverseai.com page like a visitor, at
// 320 / 360 / 390 / 430 / 768 / 1440 px, and checks: no element sticks out sideways (overflow), no JS error,
// the menu opens / closes (button, Esc, aria-expanded), the phone "Talk to Kino" pill appears after the hero,
// every link into Kino Chat carries ?src=, the language switch points to the twin page, the Meet Kino box shows
// a reply (mocked unless --live-meet). Saves screenshots + results.json in <outdir>.
//   node live/review/site_qa.mjs <base-url-or-folder> <outdir> [--live-meet]
import { execSync as __tk } from "node:child_process";
import { spawn } from "node:child_process"; import { writeFileSync, rmSync, mkdirSync, existsSync } from "node:fs";
import { pathToFileURL } from "node:url";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", PORT = 9361;
const [BASE0, OUT] = process.argv.slice(2); const LIVE_MEET = process.argv.includes("--live-meet");
mkdirSync(OUT, { recursive: true });
const BASE = /^https?:/.test(BASE0) ? BASE0.replace(/\/?$/, "/") : pathToFileURL(BASE0).href.replace(/\/?$/, "/");
const WIDTHS = [320, 360, 390, 430, 768, 1440];
const PAGES = ["index.html", "services.html", "legal.html", "privacy.html", "terms.html", "refunds.html"];
const SHOTS = { "index.html": [320, 390, 768, 1440], "services.html": [390, 1440] };
const prof = `${OUT}/qaprof_${Date.now()}`;
const edge = spawn(EDGE, ["--headless=new", "--disable-gpu", "--no-first-run", "--lang=en-US", `--remote-debugging-port=${PORT}`, `--user-data-dir=${prof}`, "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
let u = null; for (let i = 0; i < 60 && !u; i++) { try { u = (await (await fetch(`http://127.0.0.1:${PORT}/json/version`)).json()).webSocketDebuggerUrl; } catch { await sleep(250); } }
const ws = new WebSocket(u); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); let events = [];
const send = (method, params = {}, sessionId) => new Promise(res => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params, sessionId })); });
let S = null;
ws.onmessage = async (m) => {
  const d = JSON.parse(m.data);
  if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); return; }
  if (!d.method) return;
  if (d.method === "Fetch.requestPaused") {   // the mocked Meet Kino server (never calls the real one unless --live-meet)
    const body = JSON.stringify({ ok: true, reply: "Hello! (QA mock reply) Tell me what you need.", left: 5 });
    send("Fetch.fulfillRequest", { requestId: d.params.requestId, responseCode: 200, responseHeaders: [{ name: "Content-Type", value: "application/json" }, { name: "Access-Control-Allow-Origin", value: "*" }], body: Buffer.from(body).toString("base64") }, d.sessionId);
    return;
  }
  events.push(d);
};
const { result: { targetId } } = await send("Target.createTarget", { url: "about:blank" });
({ result: { sessionId: S } } = await send("Target.attachToTarget", { targetId, flatten: true }));
await send("Page.enable", {}, S); await send("Runtime.enable", {}, S); await send("Log.enable", {}, S);
if (!LIVE_MEET) await send("Fetch.enable", { patterns: [{ urlPattern: "*meet_chat*" }] }, S);
const ev = async (e) => { const r = await send("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true }, S); return r.result?.result?.value; };

const OVERFLOW = `(()=>{const W=innerWidth,out=[];
 const clipped=(el)=>{for(let p=el.parentElement;p&&p!==document.body&&p!==document.documentElement;p=p.parentElement){const s=getComputedStyle(p);if(s.overflowX!=='visible'||s.overflow!=='visible')return true;}return false;};
 for(const el of document.querySelectorAll('body *')){const s=getComputedStyle(el);if(s.display==='none'||s.visibility==='hidden'||+s.opacity===0&&s.position==='fixed')continue;
  const r=el.getBoundingClientRect();if(!r.width||!r.height)continue;if(r.left<-5000)continue;   // skip link / visually hidden label
  if((r.right>W+0.5||r.left<-0.5)&&!clipped(el))out.push((el.tagName.toLowerCase()+(el.id?'#'+el.id:'')+(el.className&&typeof el.className==='string'?'.'+el.className.trim().split(/\\s+/).join('.'):''))+' ['+Math.round(r.left)+'..'+Math.round(r.right)+' of '+W+']');}
 return {scrollW:document.documentElement.scrollWidth,bodyW:document.body.scrollWidth,W,out:out.slice(0,12),n:out.length};})()`;

const results = []; const problems = [];
async function load(url, width) {
  events = [];
  await send("Emulation.setDeviceMetricsOverride", { width, height: width < 700 ? 800 : 900, deviceScaleFactor: 1, mobile: width < 700 }, S);
  await send("Page.navigate", { url }, S); await sleep(1800);
  await ev("(async()=>{for(let y=0;y<document.documentElement.scrollHeight;y+=500){scrollTo(0,y);await new Promise(r=>setTimeout(r,60))}scrollTo(0,0)})()");
  await sleep(400);
}
const jsErrors = () => events.filter(e => e.method === "Runtime.exceptionThrown").map(e => (e.params.exceptionDetails.exception || {}).description || e.params.exceptionDetails.text)
  .concat(events.filter(e => e.method === "Log.entryAdded" && e.params.entry.level === "error" && !/fonts\.g/.test(e.params.entry.url || "")).map(e => "console: " + e.params.entry.text));

for (const L of ["", "fr/"]) for (const pg of PAGES) for (const w of WIDTHS) {
  const url = BASE + L + pg + (L ? "" : "?lang=en");
  await load(url, w);
  const r = { page: L + pg, width: w };
  r.final_url = await ev("location.href");
  r.overflow = await ev(OVERFLOW);
  r.js_errors = jsErrors();
  r.chat_links_without_src = await ev("[...document.querySelectorAll('a[href*=\"chat.kinoverseai.com\"]')].map(a=>a.href).filter(h=>!/[?&]src=/.test(h))");
  r.lang_link = await ev("(document.querySelector('a.lang')||{}).getAttribute&&document.querySelector('a.lang').getAttribute('href')");
  r.lang_ok = r.lang_link === (L ? "../" + pg : "fr/" + pg);
  r.h1 = await ev("(document.querySelector('h1')||{}).textContent");
  if (w < 700) {
    r.sticky_before = await ev("!!document.querySelector('.sticky.on')");
    await ev("scrollTo(0,(document.querySelector('.hero,.phead')||{offsetHeight:200}).offsetHeight+300)"); await sleep(700);
    r.sticky_after_hero = await ev("!!document.querySelector('.sticky.on')");
    await ev("scrollTo(0,0)"); await sleep(300);
  }
  if (w <= 768) {   // burger: open, overlay covers the screen, Esc closes, focus returns
    r.menu = await ev(`(async()=>{const b=document.querySelector('.burger');if(!b||getComputedStyle(b).display==='none')return {shown:false};
      b.click();await new Promise(r=>setTimeout(r,250));const m=document.getElementById('menu'),rc=m.getBoundingClientRect();
      const o={shown:true,open:m.classList.contains('open'),aria:b.getAttribute('aria-expanded'),covers:rc.width>=innerWidth-1&&rc.bottom>=innerHeight-1,focusIn:m.contains(document.activeElement),links:m.querySelectorAll('a').length};
      return o;})()`);
    if (r.menu.shown) {
      r.menu.overflow_open = (await ev(OVERFLOW)).n;
      if (pg === "index.html" && w === 390) { const sh = await send("Page.captureScreenshot", { format: "png" }, S); writeFileSync(`${OUT}/${(L || "en/").replace("/", "")}_menu_390.png`, Buffer.from(sh.result.data, "base64")); }
      await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 }, S);
      await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 }, S); await sleep(200);
      r.menu.closed_by_esc = await ev("!document.getElementById('menu').classList.contains('open')&&document.querySelector('.burger').getAttribute('aria-expanded')==='false'");
      r.menu.focus_back = await ev("document.activeElement===document.querySelector('.burger')");
    }
  }
  if (pg === "index.html" && (w === 390 || w === 1440)) {   // Meet Kino: type, send, see a reply
    r.meet = await ev(`(async()=>{const i=document.getElementById('min'),f=document.getElementById('mform');if(!i)return {box:false};
      i.value=${JSON.stringify(L ? "Bonjour Kino, que sais-tu faire ?" : "Hi Kino, what can you do?")};f.requestSubmit();
      for(let k=0;k<120;k++){await new Promise(r=>setTimeout(r,250));if(document.querySelectorAll('#mlog .m.k').length>1||document.querySelector('#mlog .m.n'))break;}
      const ks=[...document.querySelectorAll('#mlog .m.k')].map(x=>x.textContent);const n=document.querySelector('#mlog .m.n');
      return {box:true,replies:ks.length-1,last:ks[ks.length-1].slice(0,200),note:n?n.textContent.slice(0,160):null,cont:n&&n.querySelector('a')?n.querySelector('a').href:null};})()`);
    r.overflow_after_meet = (await ev(OVERFLOW)).n;
  }
  for (const sw of (SHOTS[pg] || [])) if (sw === w) {
    await ev("document.querySelectorAll('.rv').forEach(e=>e.classList.add('in'))"); await sleep(900);
    const h = await ev("document.documentElement.scrollHeight");
    const sh = await send("Page.captureScreenshot", { format: "jpeg", quality: 72, captureBeyondViewport: true, clip: { x: 0, y: 0, width: w, height: Math.min(h, 12000), scale: 1 } }, S);
    writeFileSync(`${OUT}/${(L || "en/").replace("/", "")}_${pg.replace(".html", "")}_${w}.jpg`, Buffer.from(sh.result.data, "base64"));
    const top = await send("Page.captureScreenshot", { format: "png", clip: { x: 0, y: 0, width: w, height: w < 700 ? 800 : 900, scale: 1 } }, S);
    writeFileSync(`${OUT}/${(L || "en/").replace("/", "")}_${pg.replace(".html", "")}_${w}_first_screen.png`, Buffer.from(top.result.data, "base64"));
  }
  const bad = [];
  if (r.overflow.n) bad.push("overflow: " + r.overflow.out.join(", "));
  if (r.js_errors.length) bad.push("js: " + r.js_errors.join(" | "));
  if (r.chat_links_without_src.length) bad.push("chat links without src: " + r.chat_links_without_src.length);
  if (!r.lang_ok) bad.push("language link " + r.lang_link);
  if (w < 700 && ((r.sticky_before && /index|services/.test(pg)) || !r.sticky_after_hero)) bad.push("sticky pill before=" + r.sticky_before + " after=" + r.sticky_after_hero);
  if (r.menu && r.menu.shown && !(r.menu.open && r.menu.aria === "true" && r.menu.covers && r.menu.focusIn && r.menu.closed_by_esc && r.menu.focus_back && !r.menu.overflow_open)) bad.push("menu " + JSON.stringify(r.menu));
  if (r.meet && !(r.meet.replies >= 1)) bad.push("meet box " + JSON.stringify(r.meet));
  if (r.overflow_after_meet) bad.push("overflow after meet reply");
  r.ok = !bad.length; results.push(r);
  if (bad.length) problems.push(`${L}${pg} @${w}: ${bad.join(" ; ")}`);
  console.log((r.ok ? "OK  " : "BAD ") + L + pg + " @" + w + (bad.length ? "  " + bad.join(" ; ") : ""));
}
writeFileSync(`${OUT}/results.json`, JSON.stringify({ base: BASE0, when: new Date().toISOString(), live_meet: LIVE_MEET, checks: results.length, problems, results }, null, 1));
console.log(`\n${results.length} checks, ${problems.length} with problems`);
try { edge.kill(); __tk("powershell -NoProfile -ExecutionPolicy Bypass -File C:/Projects/KinoliveLines/live/review/kill_temp_edge.ps1", { stdio: "ignore" }); } catch { }
await sleep(800); try { rmSync(prof, { recursive: true, force: true }); } catch { }
process.exit(0);
