"use strict";
(() => {
  const el=id=>document.getElementById(id);
  let token="", frame=null, nonce="", seq=0, busy=false;
  const random=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");
  async function request(path,body) {
    const headers={Authorization:"Bearer "+token};
    const options={headers,cache:"no-store",credentials:"omit",redirect:"error",signal:AbortSignal.timeout(80000)};
    if(body!==undefined){options.method="POST";headers["Content-Type"]="application/json";options.body=JSON.stringify(body);}
    const res=await fetch(path,options);
    return {status:res.status,value:await res.json()};
  }
  function lock(){
    token="";nonce="";seq=0;if(frame)frame.remove();frame=null;
    el("mount").hidden=true;el("unlock").hidden=false;el("lock").hidden=true;
  }
  el("lock").addEventListener("click",lock);
  el("unlock").addEventListener("submit",async e=>{
    e.preventDefault();if(busy)return;busy=true;token=el("token").value;el("token").value="";
    try {
      const r=await request("/health");
      if(r.status!==200||r.value.mode!=="lab_dialogue"||r.value.production_actions!==false)throw Error();
      nonce=random();seq=0;
      frame=document.createElement("iframe");frame.title="Kino production chat in isolated Lab";
      frame.setAttribute("sandbox","allow-scripts");
      let loads=0;frame.addEventListener("load",()=>{if(++loads!==1){lock();return;}frame.contentWindow.postMessage({type:"lab-init",nonce},"*");});
      frame.src="/kinochat?view=production";
      el("mount").append(frame);el("mount").hidden=false;el("unlock").hidden=true;el("lock").hidden=false;
    } catch {lock();el("status").textContent="Connection failed. Check your private Lab token.";}
    finally {busy=false;}
  });
  window.addEventListener("message",async e=>{
    const d=e.data;
    if(!frame||e.source!==frame.contentWindow||e.origin!=="null"||!d||d.type!=="lab-rpc"||d.nonce!==nonce||
       !Number.isSafeInteger(d.id)||d.id<=seq||!d.body||!["list","get","open","send"].includes(d.body.op))return;
    seq=d.id;
    const target=frame.contentWindow, session=nonce;
    let r;
    try{r=await request("/api/chat",d.body);}
    catch{r={status:503,value:{ok:false,err:"lab_unconfirmed"}};}
    if(frame&&frame.contentWindow===target&&nonce===session)target.postMessage({type:"lab-result",nonce:session,id:d.id,...r},"*");
  });
})();