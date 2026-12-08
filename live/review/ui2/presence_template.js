/* kino_presence.js (2026-12-08, owner: the approved sphere everywhere - green, turquoise, blue energy).
   Written by review/ui2/make_presence.py from presence_template.js: do not edit the copies inside the pages, run it.
   One shared loop draws every <canvas class="kpres"> on the page (sizes from CSS, added at any time). It reacts to what
   Kino is doing:   KinoPresence.set("rest" | "think" | "speak" | "worry")   or   <html data-kstate="...">
   rest = slow turn; think = faster; speak = pulses like a voice; worry = amber and restless.
   Two small painted pictures turn in opposite directions. Paused while the tab is hidden; one still frame when the
   viewer asked for reduced motion. */
(function(){
 if(window.KinoPresence)return;
 var ST={rest:{sp:.24,warm:0},think:{sp:1.05,warm:0},speak:{sp:.7,warm:0,voice:1},worry:{sp:.55,warm:1,jit:1}};
 var want='rest',cur={sp:.24,warm:0,voice:0,jit:0},ang=0,last=0;
 var A=new Image(),B=new Image(),still=false;
 try{still=!!(window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches);}catch(e){}
 A.onload=B.onload=function(){if(still||document.hidden)requestAnimationFrame(frame);};
 A.src='%%ORB_A%%';B.src='%%ORB_B%%';
 function L(a,b,t){return a+(b-a)*t;}
 function state(){var s=document.documentElement.getAttribute('data-kstate');if(ST[s])return s;if(document.querySelector('.m.ai.typing,.m.ai.live,#livebub'))return 'speak';return want;}
 function blend(){var t=ST[state()];cur.sp=L(cur.sp,t.sp,.04);cur.warm=L(cur.warm,t.warm||0,.05);cur.voice=L(cur.voice,t.voice||0,.06);cur.jit=L(cur.jit,t.jit||0,.06);}
 function voice(t){return cur.voice*(.5+.5*Math.abs(Math.sin(t*7.3)*Math.sin(t*3.1+1)*Math.cos(t*11.7)));}
 function ok(i){return i.complete&&i.naturalWidth>0;}
 function draw(x,w,t,a){var c=w/2,v=voice(t),r=w*.445*(1+v*.035)+cur.jit*Math.sin(t*19)*w*.004,g;x.clearRect(0,0,w,w);
  g=x.createRadialGradient(c,c,r*.86,c,c,w/2);g.addColorStop(0,'rgba(30,220,150,'+(.30+v*.3)+')');g.addColorStop(.5,'rgba(30,150,255,.10)');g.addColorStop(1,'rgba(30,150,255,0)');
  x.fillStyle=g;x.fillRect(0,0,w,w);
  x.save();x.beginPath();x.arc(c,c,r,0,7);x.clip();
  g=x.createRadialGradient(c,c+r*.12,0,c,c,r);g.addColorStop(0,'#0b4468');g.addColorStop(.48,'#052036');g.addColorStop(1,'#020b14');x.fillStyle=g;x.fillRect(0,0,w,w);
  if(ok(A)){x.save();x.translate(c,c);x.rotate(a);x.drawImage(A,-r,-r,2*r,2*r);x.restore();}
  if(ok(B)){x.save();x.translate(c,c);x.rotate(-a/.7);x.drawImage(B,-r,-r,2*r,2*r);x.restore();}
  if(cur.warm>.02){x.globalCompositeOperation='hue';x.fillStyle='rgba(240,150,50,'+Math.min(1,cur.warm)+')';x.fillRect(0,0,w,w);x.globalCompositeOperation='source-over';}
  g=x.createRadialGradient(c,c,r*.6,c,c,r);g.addColorStop(0,'rgba(70,255,190,0)');g.addColorStop(.6,'rgba(70,255,190,.24)');g.addColorStop(.93,'rgba(120,230,255,.8)');g.addColorStop(1,'rgba(120,230,255,.2)');
  x.fillStyle=g;x.fillRect(0,0,w,w);
  var sx=c-r*.34,sy=c-r*.56;g=x.createRadialGradient(sx,sy,0,sx,sy,r*.38);g.addColorStop(0,'rgba(255,255,255,.5)');g.addColorStop(1,'rgba(255,255,255,0)');x.fillStyle=g;x.fillRect(0,0,w,w);
  x.restore();}
 function frame(ms){var t=still?2:ms/1000;blend();if(still){ang=.5;}else{var dt=last?Math.min(.1,t-last):0;last=t;ang+=dt*cur.sp;}
  var L2=document.querySelectorAll('canvas.kpres'),dpr=Math.min(2,window.devicePixelRatio||1);
  for(var k=0;k<L2.length;k++){var cv=L2[k],b=cv.getBoundingClientRect(),s=Math.round(Math.min(b.width,b.height));
   if(!s||b.bottom<0||b.top>innerHeight)continue;
   if(cv.width!==Math.round(s*dpr)){cv.width=cv.height=Math.round(s*dpr);}
   var x=cv.getContext('2d');x.setTransform(dpr,0,0,dpr,0,0);draw(x,s,t,ang);}
  if(!still&&!document.hidden)requestAnimationFrame(frame);}
 document.addEventListener('visibilitychange',function(){last=0;if(!document.hidden&&!still)requestAnimationFrame(frame);});
 window.KinoPresence={set:function(s){if(ST[s])want=s;if(still)requestAnimationFrame(frame);},state:function(){return state();},
  still:function(s){var cv=document.createElement('canvas');cv.width=cv.height=s;draw(cv.getContext('2d'),s,2,.5);return cv.toDataURL('image/png');},ready:function(){return ok(A)&&ok(B);}};
 requestAnimationFrame(frame);
 if(still)new MutationObserver(function(){requestAnimationFrame(frame);}).observe(document.documentElement,{childList:true,subtree:true});
})();
