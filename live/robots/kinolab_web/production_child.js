"use strict";
(() => {
  const origin=new URL(location.href).origin;
  let nonce="",seq=0;
  let readyResolve;
  const ready=new Promise(r=>{readyResolve=r;});
  const pending=new Map();
  const response=(value,status=200)=>new Response(JSON.stringify(value),{status,headers:{"Content-Type":"application/json"}});
  const denied=()=>response({ok:false,err:"lab_not_available"},403);
  const random=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");
  addEventListener("message",e=>{
    if(e.source!==parent||e.origin!==origin||!e.data)return;
    const d=e.data;
    if(d.type==="lab-init"&&!nonce&&typeof d.nonce==="string"){nonce=d.nonce;readyResolve();}
    if(d.type==="lab-result"&&d.nonce===nonce&&pending.has(d.id)){
      const p=pending.get(d.id);pending.delete(d.id);p(response(d.value,d.status));
    }
  });
  window.fetch=async (url,options={})=>{
    try {
      const u=new URL(String(url),location.href),m=options.method||"GET";
      if(u.origin!==origin)return denied();
      let body;
      if(m==="GET"&&u.pathname==="/chat_list")body={op:"list"};
      else if(m==="GET"&&u.pathname==="/chat_get")body={op:"get",id:u.searchParams.get("id")};
      else if(m==="POST"&&u.pathname==="/chat_open"){
        const b=JSON.parse(options.body);body={op:"open",id:b.id};
      }else if(m==="POST"&&u.pathname==="/chat_send"){
        const b=JSON.parse(options.body);
        if(!b||Object.keys(b).some(k=>!["id","text"].includes(k)))return denied();
        body={op:"send",id:b.id,text:b.text,request_id:random()};
      }else return denied();
      await ready;
      const id=++seq;
      return await new Promise(resolve=>{
        const timer=setTimeout(()=>{pending.delete(id);resolve(response({ok:false,err:"lab_unconfirmed"},503));},85000);
        pending.set(id,r=>{clearTimeout(timer);resolve(r);});
        parent.postMessage({type:"lab-rpc",nonce,id,body},origin);
      });
    }catch{return response({ok:false,err:"lab_unconfirmed"},503);}
  };
  window.open=()=>null;
  // Only local text interaction is enabled in this first parity release.
  for(const id of ["callb","att","cam","menub","back","rds","rdsh"]){
    const b=document.getElementById(id);if(b){b.disabled=true;b.title="Unavailable in isolated Lab";b.style.opacity=".45";}
  }
  document.addEventListener("click",e=>{
    if(e.target.closest("a")){e.preventDefault();e.stopImmediatePropagation();}
  },true);
  document.addEventListener("pointerdown",e=>{
    if(e.target.closest("#go")&&!document.getElementById("tx").value.trim()){e.preventDefault();e.stopImmediatePropagation();}
  },true);
})();