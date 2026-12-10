// customer_e2e_shots.mjs (2026-12-10): screenshots of the REAL Kino Chat page for one account (no stub): chat, Missions, Projects.
//   node customer_e2e_shots.mjs <outdir> <url> <prefix>
import { spawn } from "node:child_process"; import { writeFileSync, rmSync } from "node:fs";
const EDGE="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",PORT=9377;const [OUT,URL_,PRE]=process.argv.slice(2,5);
const prof=`${OUT}/../e2eprof_${Date.now()}`;
const edge=spawn(EDGE,["--headless=new","--disable-gpu","--no-first-run",`--remote-debugging-port=${PORT}`,`--user-data-dir=${prof}`,"about:blank"],{stdio:"ignore"});
const sleep=(ms)=>new Promise(r=>setTimeout(r,ms));
let u=null;for(let i=0;i<40&&!u;i++){try{u=(await (await fetch(`http://127.0.0.1:${PORT}/json/version`)).json()).webSocketDebuggerUrl}catch{await sleep(250)}}
const ws=new WebSocket(u);await new Promise(r=>ws.onopen=r);let id=0;const pending=new Map(),events=[];
ws.onmessage=(m)=>{const d=JSON.parse(m.data);if(d.id&&pending.has(d.id)){pending.get(d.id)(d);pending.delete(d.id)}else if(d.method)events.push(d)};
const send=(method,params={},sessionId)=>new Promise(res=>{const i=++id;pending.set(i,res);ws.send(JSON.stringify({id:i,method,params,sessionId}))});
const {result:{targetId}}=await send("Target.createTarget",{url:"about:blank"});
const {result:{sessionId:S}}=await send("Target.attachToTarget",{targetId,flatten:true});
await send("Page.enable",{},S);await send("Runtime.enable",{},S);
await send("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:2,mobile:true},S);
const ev=async(e)=>(await send("Runtime.evaluate",{expression:e,returnByValue:true,awaitPromise:true},S)).result?.result?.value;
await send("Page.addScriptToEvaluateOnNewDocument",{source:"try{localStorage.setItem('kcTour','1')}catch(e){}"},S);
const shot=async(n,full)=>{let clip;if(full){const h=await ev("Math.max(document.documentElement.scrollHeight,(document.querySelector('#log,.klog,main')||{}).scrollHeight||0)");clip={x:0,y:0,width:390,height:Math.min(h,12000),scale:1}}
 const s=await send("Page.captureScreenshot",full?{format:"png",captureBeyondViewport:true,clip}:{format:"png"},S);writeFileSync(`${OUT}/${PRE}_${n}.png`,Buffer.from(s.result.data,"base64"));console.log("shot",n)};
const click=async(sel)=>console.log(sel,await ev(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e)return 'MISSING';e.click();return 'ok'})()`));
const go=async()=>{await send("Page.navigate",{url:URL_},S);await sleep(8000)};
await go();await shot("1_chat_bottom");
if(process.argv[5]==="paysheet"){console.log("paysheet",await ev("(()=>{const L=[...document.querySelectorAll('[data-paysh]')];if(!L.length)return 'MISSING';L[L.length-1].click();return 'ok'})()"));await sleep(1500);await shot("1b_pay_sheet")}
// whole conversation: scroll the message list to the top and capture page by page
const n=await ev("(()=>{const L=[...document.querySelectorAll('*')].filter(e=>e.scrollHeight>e.clientHeight+50&&getComputedStyle(e).overflowY!='visible');L.sort((a,b)=>b.scrollHeight-a.scrollHeight);window.__L=L[0];return L[0]?Math.ceil(L[0].scrollHeight/L[0].clientHeight):0})()");
for(let i=0;i<Math.min(n||0,40);i++){await ev(`(()=>{const L=window.__L;L.scrollTop=${i}*L.clientHeight*0.92})()`);await sleep(500);await shot("chat_p"+String(i+1).padStart(2,"0"))}
await go();await click('#menub');await sleep(1200);await click('[data-go="jobs"]');await sleep(2500);await shot("2_missions");
await go();await click('#menub');await sleep(1200);await click('[data-go="threads"]');await sleep(2500);await shot("3_topics");
await click('[data-pj="view"][data-v="projects"]');await sleep(1500);await shot("4_projects");
await click('[data-pj="toggle"][data-id="b1"]');await sleep(1000);await shot("5_project_open");
const errs=events.filter(e=>e.method==="Runtime.exceptionThrown").map(e=>(e.params.exceptionDetails.exception||{}).description||e.params.exceptionDetails.text);
console.log(errs.length?"JS ERRORS: "+errs.join(" | "):"no JS errors");
ws.close();edge.kill();await sleep(800);try{rmSync(prof,{recursive:true,force:true})}catch{};process.exit(0);
