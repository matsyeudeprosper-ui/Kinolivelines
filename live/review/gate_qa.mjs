// gate_qa.mjs (2026-12-07): the Kino Chat sign-in / create-account page, in a real browser: tabs (click, #hash, arrows),
// password eye, no overflow at 320-1440, no JS errors, and both failure paths (wrong password -> sign-in tab, taken
// username -> create tab). Uses test identities only (kctest...). Never prints a token.
//   node live/review/gate_qa.mjs <outdir>
import { spawn } from "node:child_process"; import { writeFileSync, mkdirSync, rmSync } from "node:fs";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", PORT = 9362, URL0 = "https://chat.kinoverseai.com/kinochat";
const [OUT] = process.argv.slice(2); mkdirSync(OUT, { recursive: true });
const prof = `${OUT}/prof_${Date.now()}`;
const edge = spawn(EDGE, ["--headless=new", "--disable-gpu", "--no-first-run", "--lang=en-US", `--remote-debugging-port=${PORT}`, `--user-data-dir=${prof}`, "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
let u = null; for (let i = 0; i < 60 && !u; i++) { try { u = (await (await fetch(`http://127.0.0.1:${PORT}/json/version`)).json()).webSocketDebuggerUrl; } catch { await sleep(250); } }
const ws = new WebSocket(u); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); let events = [];
const send = (method, params = {}, sessionId) => new Promise(res => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params, sessionId })); });
ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); return; } if (d.method) events.push(d); };
const { result: { targetId } } = await send("Target.createTarget", { url: "about:blank" });
const { result: { sessionId: S } } = await send("Target.attachToTarget", { targetId, flatten: true });
await send("Page.enable", {}, S); await send("Runtime.enable", {}, S); await send("Log.enable", {}, S);
const ev = async (e) => (await send("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true }, S)).result?.result?.value;
const errs = () => events.filter(e => e.method === "Runtime.exceptionThrown" || (e.method === "Log.entryAdded" && e.params.entry.level === "error")).map(e => JSON.stringify(e.params).slice(0, 200));
const shot = async (n) => { const r = await send("Page.captureScreenshot", { format: "png" }, S); writeFileSync(`${OUT}/${n}.png`, Buffer.from(r.result.data, "base64")); };
async function load(url, w) { events = []; await send("Emulation.setDeviceMetricsOverride", { width: w, height: w < 700 ? 800 : 900, deviceScaleFactor: 1, mobile: w < 700 }, S); await send("Page.navigate", { url }, S); await sleep(1800); }
const R = []; const ok = (name, cond, info = "") => { R.push({ name, ok: !!cond, info }); console.log((cond ? "OK   " : "FAIL ") + name + (info ? "  " + info : "")); };
const state = `(()=>({tab:[...document.querySelectorAll('.tabs [role=tab]')].find(b=>b.getAttribute('aria-selected')==='true')?.id,
  newHidden:document.getElementById('new').hidden,inHidden:document.getElementById('in').hidden,focus:document.activeElement?.id||'',
  msg:document.querySelector('.msg')?.textContent||'',over:[...document.querySelectorAll('body *')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&(r.right>innerWidth+.5||r.left<-.5)}).length,
  sw:document.documentElement.scrollWidth,w:innerWidth}))()`;
for (const w of [320, 360, 390, 430, 768, 1440]) {
  await load(URL0 + "?qa=1", w); const s = await ev(state);
  ok(`default @${w}`, s.tab === "tb-new" && !s.newHidden && s.inHidden && s.over === 0 && s.sw <= s.w && errs().length === 0, JSON.stringify(s));
}
await load(URL0 + "?qa=2#in", 390); let s = await ev(state);
ok("#in opens sign-in + focus", s.tab === "tb-in" && s.newHidden && !s.inHidden && s.focus === "l-id", JSON.stringify(s));
await load(URL0 + "?qa=3#new", 390); s = await ev(state); ok("#new opens create + focus", s.tab === "tb-new" && s.focus === "f-name", JSON.stringify(s));
await ev("document.getElementById('tb-in').click()"); s = await ev(state); ok("click tab -> sign in", s.tab === "tb-in" && s.focus === "l-id", JSON.stringify(s));
await ev("document.getElementById('tb-in').focus();document.querySelector('.tabs').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}))");
s = await ev(state); ok("arrow key switches tab", s.tab === "tb-new" && s.focus === "tb-new", JSON.stringify(s));
const eye = await ev(`(()=>{const i=document.getElementById('f-pw');i.value='secret12';const b=i.parentNode.querySelector('.eye');const a=[i.type,b.getAttribute('aria-pressed'),b.getAttribute('aria-label')];b.click();const c=[i.type,b.getAttribute('aria-pressed'),b.getAttribute('aria-label')];b.click();return {a,c,d:[i.type,b.getAttribute('aria-pressed')]};})()`);
ok("eye shows then hides password", eye.a[0] === "password" && eye.c[0] === "text" && eye.c[1] === "true" && eye.d[0] === "password" && eye.c[2] !== eye.a[2], JSON.stringify(eye));
await ev("(()=>{const i=document.getElementById('f-pw');i.parentNode.querySelector('.eye').click()})()"); await shot("eye_on_390");
// failure 1: wrong password (test identity) -> back on the sign-in tab with the message
await load(URL0 + "?qa=4#in", 390);
await ev("document.getElementById('l-id').value='kctest997';document.getElementById('l-pw').value='wrong-pass-qa';document.querySelector('#in form').submit()"); await sleep(2500);
s = await ev(state); ok("wrong password -> sign-in tab + message", s.tab === "tb-in" && /wrong|incorrect/i.test(s.msg) && errs().length === 0, JSON.stringify(s)); await shot("error_signin_390");
// failure 2: taken username -> create tab with the message
await load(URL0 + "?qa=5#new", 390);
await ev("document.getElementById('f-name').value='QA';document.getElementById('f-id').value='kctest997';document.getElementById('f-pw').value='qa-pass-1234';document.querySelector('#new form').submit()"); await sleep(2500);
s = await ev(state); ok("taken username -> create tab + message", s.tab === "tb-new" && /taken|pris/i.test(s.msg), JSON.stringify(s));
await load(URL0 + "?qa=6", 1440); await shot("desktop_1440");
await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 800, deviceScaleFactor: 1, mobile: true }, S);
await send("Network.enable", {}, S); await send("Network.setExtraHTTPHeaders", { headers: { "Accept-Language": "fr-FR" } }, S);
await load(URL0 + "?qa=7#in", 390); s = await ev(state); ok("French page", (await ev("document.documentElement.lang")) === "fr" && s.tab === "tb-in", ""); await shot("fr_signin_390");
writeFileSync(`${OUT}/results.json`, JSON.stringify({ when: new Date().toISOString(), checks: R.length, failed: R.filter(r => !r.ok).length, results: R }, null, 1));
console.log(`${R.length} checks, ${R.filter(r => !r.ok).length} failed`);
ws.close(); edge.kill(); await sleep(800); try { rmSync(prof, { recursive: true, force: true }); } catch { }
process.exit(0);
