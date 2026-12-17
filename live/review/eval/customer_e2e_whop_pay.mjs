// customer_e2e_whop_pay.mjs (2026-12-10): opens a Whop SANDBOX checkout in headless Edge, screenshots each step, and
// (with "pay") fills the sandbox success test card 4242 4242 4242 4242. Sandbox only: refuses any URL not on sandbox.whop.com.
//   node customer_e2e_whop_pay.mjs <outdir> <sandbox checkout url> <prefix> [look|pay] [email]
import { spawn } from "node:child_process"; import { writeFileSync, rmSync } from "node:fs";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", PORT = 9378;
const [OUT, URL_, PRE, MODE = "look", EMAIL = "theo.test@example.com"] = process.argv.slice(2);
if (!/^https:\/\/sandbox\.whop\.com\//.test(URL_)) { console.log("REFUSED: not a sandbox.whop.com URL"); process.exit(2); }
// 12-12: the throwaway browser profile lives in the system temp folder, never next to the evidence (a leftover one was swept
// into the private archive with the run folder when Edge still held its files at the cleanup)
const prof = `${(await import("node:os")).tmpdir()}/whopprof_${Date.now()}`;
const edge = spawn(EDGE, ["--headless=new", "--disable-gpu", "--no-first-run", `--remote-debugging-port=${PORT}`, `--user-data-dir=${prof}`, "--lang=fr-FR", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
let u = null; for (let i = 0; i < 40 && !u; i++) { try { u = (await (await fetch(`http://127.0.0.1:${PORT}/json/version`)).json()).webSocketDebuggerUrl } catch { await sleep(250) } }
const ws = new WebSocket(u); await new Promise(r => ws.onopen = r); let id = 0; const pending = new Map(), events = [];
ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id) } else if (d.method) events.push(d) };
const send = (method, params = {}, sessionId) => new Promise(res => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params, sessionId })) });
const { result: { targetId } } = await send("Target.createTarget", { url: "about:blank" });
const { result: { sessionId: S } } = await send("Target.attachToTarget", { targetId, flatten: true });
await send("Page.enable", {}, S); await send("Runtime.enable", {}, S);
await send("Target.setAutoAttach", { autoAttach: true, waitForDebuggerOnStart: false, flatten: true }, S);   // 12-17: card frames
await send("Emulation.setDeviceMetricsOverride", { width: 430, height: 1100, deviceScaleFactor: 2, mobile: true }, S);
const ev = async (e) => (await send("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true }, S)).result?.result?.value;
let n = 0; const shot = async (name) => { const s = await send("Page.captureScreenshot", { format: "png" }, S); writeFileSync(`${OUT}/${PRE}_${String(++n).padStart(2, "0")}_${name}.png`, Buffer.from(s.result.data, "base64")); console.log("shot", name) };
const typeText = async (t) => { for (const ch of t) { await send("Input.dispatchKeyEvent", { type: "char", text: ch }, S); await sleep(40) } };
const clickAt = async (x, y) => { for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 }, S) };
await send("Network.setUserAgentOverride", { userAgent: "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36", acceptLanguage: "fr-FR,fr" }, S);
await send("Page.navigate", { url: URL_ }, S);
for (let i = 0; i < 20; i++) { await sleep(3000); const k = await ev("document.querySelectorAll('input,iframe[src]').length"); if (k > 1) break }
await sleep(3000); await shot("checkout");
console.log("TEXT:", (await ev("document.body.innerText.slice(0,1200)") || "").replace(/\s+/g, " "));
const frames = await ev("[...document.querySelectorAll('iframe')].map(f=>{const r=f.getBoundingClientRect();return {src:(f.src||'').slice(0,80),name:f.name,x:r.x,y:r.y,w:r.width,h:r.height}})");
console.log("IFRAMES:", JSON.stringify(frames));
const inputs = await ev("[...document.querySelectorAll('input,button')].filter(e=>e.offsetParent).map(e=>{const r=e.getBoundingClientRect();return {t:e.tagName,type:e.type,name:e.name,ph:e.placeholder,ac:e.autocomplete,txt:(e.innerText||'').slice(0,30),x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)}})");
console.log("INPUTS:", JSON.stringify(inputs));
if (MODE === "pay") {
  const at = async (sel) => ev(`(()=>{const L=[...document.querySelectorAll(${JSON.stringify(sel)})].filter(e=>e.offsetParent);const e=L[0];if(!e)return null;e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return {x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)}})()`);
  const typeIn = async (sel, text) => { const p = await at(sel); if (!p) { console.log("missing", sel); return false } await sleep(300); const q = await at(sel); await clickAt(q.x, q.y); await sleep(300); await typeText(text); return true };
  console.log("email", await typeIn("input[type=email]", EMAIL));
  await sleep(3500); await shot("after_email");
  const skip = async () => { const p = await ev("(()=>{const L=[...document.querySelectorAll('*')].filter(e=>e.offsetParent&&e.children.length===0&&/without signing in|sans vous connecter|sans se connecter/i.test(e.textContent));const e=L[0];if(!e)return null;e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()"); if (!p) return "none"; await clickAt(p.x, p.y); await sleep(2000); return "clicked" };
  for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: "Tab", code: "Tab", windowsVirtualKeyCode: 9 }, S);
  await sleep(3500); console.log("skip sign-in", await skip());
  await sleep(2500);
  const carte = await ev("(()=>{const b=[...document.querySelectorAll('button')].find(e=>e.offsetParent&&/^\s*Carte/.test(e.innerText));if(!b)return 'MISSING';b.click();return 'ok'})()");
  console.log("carte", carte); await sleep(4000); await shot("card_open");
  const fr = await ev("[...document.querySelectorAll('iframe')].map(f=>{const r=f.getBoundingClientRect();return {src:(f.src||'').slice(0,100),title:f.title,name:(f.name||'').slice(0,40),x:Math.round(r.x),y:Math.round(r.y),w:Math.round(r.width),h:Math.round(r.height)}}).filter(f=>f.w>40&&f.h>20)");
  console.log("CARD IFRAMES:", JSON.stringify(fr));
  // 12-17: Whop's card form is three separate secure frames (number, expiry, CVC); each is clicked and filled on its own
  // with real key presses, so the frame's own formatting runs
  const keyType = async (t) => { for (const ch of t) { for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: ch, text: type === "keyDown" ? ch : undefined, code: "Digit" + ch, windowsVirtualKeyCode: 48 + +ch }, S); await sleep(60) } };
  // the secure frames run in their own process: type inside each frame's own debugging session (auto-attached at the start)
  const fs_ = [];   // the frame's url is empty when it attaches: ask each frame where it is now
  for (const e of events.filter(e => e.method === "Target.attachedToTarget")) fs_.push({ s: e.params.sessionId, url: String((await send("Runtime.evaluate", { expression: "location.href", returnByValue: true }, e.params.sessionId)).result?.result?.value || "") });
  const frameSessions = () => fs_;
  for (const [re, val] of [[/card-number/, "4242424242424242"], [/expiration/, "1230"], [/verification-code|cvc/i, "123"]]) {
    const f = frameSessions().filter(x => re.test(x.url)).pop();
    if (!f) { console.log("no frame for", String(re), JSON.stringify(frameSessions().map(x => x.url.slice(40, 110)))); continue }
    await send("Runtime.evaluate", { expression: "(()=>{const i=document.querySelector('input');i&&i.focus();return !!i})()", returnByValue: true }, f.s);
    for (const ch of val) { for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: ch, text: type === "keyDown" ? ch : undefined, code: "Digit" + ch, windowsVirtualKeyCode: 48 + +ch }, f.s); await sleep(50) }
    console.log("typed into", re.source, (await send("Runtime.evaluate", { expression: "document.querySelector('input')?.value?.length", returnByValue: true }, f.s)).result?.result?.value)
  }
  console.log("name", await typeIn("input[name=name]", "Theo Test"));
  const sel = await at("select"); if (sel) { await ev("(()=>{const s=[...document.querySelectorAll('select')].find(e=>e.offsetParent);s.focus();return 1})()"); await sleep(200); await ev("(()=>{const s=[...document.querySelectorAll('select')].find(e=>e.offsetParent);const set=Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set;set.call(s,'FR');s.dispatchEvent(new Event('input',{bubbles:true}));s.dispatchEvent(new Event('change',{bubbles:true}));return s.value})()"); await sleep(800);  /* 12-17: typing 'France' landed on Andorra */ console.log("country", await ev("(()=>{const s=[...document.querySelectorAll('select')].find(e=>e.offsetParent);return s.value})()")) }
  await ev("(()=>{const b=[...document.querySelectorAll('button')].find(e=>e.offsetParent&&/address manually|adresse manuellement/i.test(e.innerText));if(b)b.click();return 1})()"); await sleep(1000);
  console.log("line1", await typeIn("input[name=line1]", "1 rue du Test"));
  for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 }, S);
  await sleep(500);
  console.log("city", await typeIn("input[name=city]", "Nantes"));
  console.log("postal", await typeIn("input[name=postal_code]", "44000"));
  await sleep(500); await shot("filled");
  console.log("PRICE NOW:", await ev("(document.body.innerText.match(/[$€][0-9.,]+|[0-9.,]+ ?€/g)||[]).slice(0,4).join(' ')"));
  console.log("VISIBLE:", JSON.stringify(await ev("[...document.querySelectorAll('input')].filter(e=>e.offsetParent).map(e=>[e.name,e.value.slice(0,20)])")));
  const pay = await at("button[type=submit]") || await ev("(()=>{const b=[...document.querySelectorAll('button')].filter(e=>e.offsetParent&&/^\s*(Pay|Payer)\s*$/i.test(e.innerText));const e=b[b.length-1];if(!e)return null;e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()");
  console.log("skip again", await skip()); await shot("before_pay");
  console.log("pay button", JSON.stringify(pay));
  if (pay && process.argv[7] !== "nosubmit") { await clickAt(pay.x, pay.y); for (let k = 0; k < 10; k++) { await sleep(3000); const h = await ev("location.href"); if (!/checkout\//.test(h) || k === 9) break } await shot("after_pay"); console.log("AFTER:", (await ev("location.href+' | '+document.body.innerText.slice(0,600)") || "").replace(/\s+/g, " ")) }
}
ws.close(); edge.kill(); for (let i = 0; i < 10; i++) { await sleep(800); try { rmSync(prof, { recursive: true, force: true }); break } catch { } }; process.exit(0);
