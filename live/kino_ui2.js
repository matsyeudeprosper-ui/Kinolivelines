// kino_ui2.js - 2026-12-08 (owner: the approved interface). Placed INSIDE the page's own script by the server, so it uses
// the page's functions as they are (payments, calls, memory, groups, notifications...): nothing is rebuilt, nothing is lost.
// The conversation stays the one screen; everything else slides in over it and slides away.
// RULE: a panel shows only what the server or the conversation really holds. No number, mood or task is made up here;
// where the app has nothing yet, the panel says so.
(function(){
var H=document.documentElement;H.classList.add('ui2');
function I(d,c){return '<svg class="k'+(c?' '+c:'')+'" viewBox="0 0 24 24" aria-hidden="true">'+d+'</svg>'}
var IC={chat:'<path d="M21 12a8.5 8.5 0 0 1-12.6 7.4L3 21l1.6-5A8.5 8.5 0 1 1 21 12z"/>',
 pulse:'<path d="M2 12h4l2.5-7 4.5 14 3-9 1.5 2H22"/>',
 work:'<rect x="3" y="7" width="18" height="13" rx="2.5"/><path d="M9 7V5.5A1.5 1.5 0 0 1 10.5 4h3A1.5 1.5 0 0 1 15 5.5V7M3 12.5h18"/>',
 cap:'<path d="M12 4 2 9l10 5 10-5-10-5z"/><path d="M6 11.5V16c0 1.4 2.7 3 6 3s6-1.6 6-3v-4.5M22 9v5"/>',
 db:'<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
 bulb:'<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.6 10.8c.7.6 1.1 1.3 1.1 2.2h5c0-.9.4-1.6 1.1-2.2A6 6 0 0 0 12 3z"/>',
 layers:'<path d="m12 3 9 5-9 5-9-5 9-5z"/><path d="m3 12.5 9 5 9-5M3 17l9 5 9-5"/>',
 gear:'<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.9.3h0a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.9v0a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
 heart:'<path d="M20.8 5.6a5 5 0 0 0-7.1 0L12 7.3l-1.7-1.7a5 5 0 0 0-7.1 7.1L12 21.5l8.8-8.8a5 5 0 0 0 0-7.1z"/>',
 user:'<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
 bell:'<path d="M18 9a6 6 0 1 0-12 0c0 6-2.5 7.5-2.5 7.5h17S18 15 18 9zM10 20a2.2 2.2 0 0 0 4 0"/>',
 shield:'<path d="M12 3 4.5 6v5.5c0 4.6 3.1 8.3 7.5 9.5 4.4-1.2 7.5-4.9 7.5-9.5V6L12 3z"/><path d="m9.5 12 2 2 3.2-3.6"/>',
 phone:'<path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.8.7 2.7a2 2 0 0 1-.5 2.1L8.1 9.8a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.7.7a2 2 0 0 1 1.8 2z"/>',
 moon:'<path d="M20.5 14.2A8.5 8.5 0 1 1 9.8 3.5a7 7 0 0 0 10.7 10.7z"/>',
 x:'<path d="M6 6l12 12M18 6 6 18"/>',chev:'<path d="m9 5 7 7-7 7"/>',check:'<path d="m5 12.5 4.5 4.5L19 7.5"/>',
 ring:'<circle cx="12" cy="12" r="9"/><path d="m8 12.5 2.8 2.8L16 9.5"/>',
 moments:'<path d="M12 20.5 4.2 12.7a4.6 4.6 0 0 1 6.5-6.5L12 7.5l1.3-1.3a4.6 4.6 0 0 1 6.5 6.5L12 20.5z"/>',
 nodes:'<circle cx="6" cy="6" r="2.2"/><circle cx="18" cy="6" r="2.2"/><circle cx="6" cy="18" r="2.2"/><circle cx="18" cy="18" r="2.2"/><circle cx="12" cy="12" r="2.2"/><path d="m7.6 7.6 2.8 2.8M16.4 7.6l-2.8 2.8M7.6 16.4l2.8-2.8M16.4 16.4l-2.8-2.8"/>',
 note:'<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8 9h8M8 13h8M8 17h4"/>',
 star:'<path d="m12 3 2.7 5.6 6.1.8-4.5 4.3 1.1 6.1L12 16.9l-5.4 2.9 1.1-6.1L3.2 9.4l6.1-.8L12 3z"/>',
 cam:'<path d="M4 8.500A2.500 2.500 0 0 1 6.500 6h1.300l1.400-2h5.600l1.400 2h1.300A2.500 2.500 0 0 1 20 8.500v8A2.500 2.500 0 0 1 17.500 19h-11A2.500 2.500 0 0 1 4 16.500z"/><circle cx="12" cy="12.500" r="3.400"/>',image:'<rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="8.5" cy="9.5" r="1.6"/><path d="m4 17 5-4.5 4 3.5 3-2.5 4 3.5"/>',
 file:'<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
 link:'<path d="M10 14a4.5 4.5 0 0 0 6.4 0l3-3a4.5 4.5 0 0 0-6.4-6.4l-1 1M14 10a4.5 4.5 0 0 0-6.4 0l-3 3a4.5 4.5 0 0 0 6.4 6.4l1-1"/>',
 globe:'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.300 6.4-3.8 9c-2.500-2.600-3.800-5.600-3.800-9S9.500 5.600 12 3z"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.2 2"/>',users:'<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.500 6.500 0 0 1 13 0M16 4.800a3.500 3.500 0 0 1 0 6.400M18 14.500a6.500 6.500 0 0 1 3.500 5.500"/>',
 gift:'<rect x="3" y="9" width="18" height="12" rx="2"/><path d="M12 9v12M3 13h18M12 9s-4.500 0-4.500-3A2.200 2.200 0 0 1 12 5a2.200 2.200 0 0 1 4.500 1C16.500 9 12 9 12 9z"/>',
 card:'<rect x="2.500" y="5" width="19" height="14" rx="2.500"/><path d="M2.500 10h19M6.500 15h4"/>',out:'<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h9"/>',
 trash:'<path d="M4 7h16M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2M6.500 7l.8 12a1.500 1.500 0 0 0 1.500 1.500h6.400a1.500 1.500 0 0 0 1.500-1.500l.8-12"/>',
 spark:'<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.500 2.500M15.500 15.500 18 18M18 6l-2.500 2.500M8.500 15.500 6 18"/>',search:'<circle cx="11" cy="11" r="7"/><path d="m20 20-3.600-3.600"/>',
 type:'<path d="M5 6h14M12 6v13M8.500 19h7"/>'};
function ic(n,c){return I(IC[n]||'',c)}
var ORB='<span class="orb" data-s="avail" aria-hidden="true"><i></i></span>';

// ---- the head and the composer take the approved shapes; the buttons keep their own handlers
var av=document.querySelector('header>.av');[av,document.querySelector('#call .av'),document.querySelector('#mvh .av')].forEach(function(x){if(x&&!x.querySelector('i'))x.appendChild(document.createElement('i'))});av.setAttribute('data-s','avail');av.setAttribute('role','button');av.setAttribute('tabindex','0');
av.setAttribute('aria-label',T('Kino, en ce moment','Kino, right now'));
$('back').innerHTML='<svg viewBox="0 0 24 24"><path d="M19 12H5M11 6l-6 6 6 6"/></svg>';$('menub').innerHTML='<svg viewBox="0 0 24 24"><circle cx="5.500" cy="12" r="1.700"/><circle cx="12" cy="12" r="1.700"/><circle cx="18.500" cy="12" r="1.700"/></svg>';
var a2=document.createElement('button');a2.id='att2';a2.type='button';a2.setAttribute('aria-label',T('Joindre','Attach'));a2.innerHTML='<svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>';
var ft=document.querySelector('footer');ft.insertBefore(a2,ft.firstChild);a2.onclick=function(e){e.stopPropagation();$('att').click()};
// writing: the pill opens into a card while he is in the field or has text (class kw on the footer); the field grows with the text
(function(){var bt=null;function vh(){return window.visualViewport?visualViewport.height:innerHeight}
 function grow(){if(!ft.classList.contains('kw'))return;tx.style.height='auto';tx.style.height=Math.min(Math.round(vh()*.4),Math.max(62,tx.scrollHeight))+'px'}
 function set(){var on=document.activeElement===tx||!!tx.value.trim();if(on!==ft.classList.contains('kw')){ft.classList.toggle('kw',on);if(!on){try{auto0()}catch(e){}}}grow()}
 var auto0=auto;auto=function(){auto0();set()};
 tx.addEventListener('input',set);tx.addEventListener('focus',set);tx.addEventListener('blur',function(){clearTimeout(bt);bt=setTimeout(set,260)});
 try{new ResizeObserver(function(){document.documentElement.style.setProperty('--fh',ft.offsetHeight+'px')}).observe(ft)}catch(e){}
 set()})();
// the three ways to send something: quiet line drawings on glass tiles, in the sphere's colours (no emoji discs)
(function(){var m=$('atm');if(!m)return;var S={fimg:['image',T('Galerie','Gallery')],fcam:['cam',T('Appareil photo','Camera')],fdoc:['file',T('Document','Document')]};[].forEach.call(m.querySelectorAll('[data-f]'),function(b){var s=S[b.dataset.f];if(!s)return;b.className='katm k'+b.dataset.f;b.innerHTML='<i>'+ic(s[0])+'</i><span>'+s[1]+'</span>'})})();
// header taps: the sphere opens "right now", the three dots open the menu, the arrow goes to the list of conversations
document.querySelector('header').addEventListener('click',function(e){
 if(e.target.closest('#menub')){e.stopPropagation();e.preventDefault();open('nav');return}
 if(e.target.closest('header>.av')||e.target.closest('header>.who')){if(GID)return;e.stopPropagation();e.preventDefault();open('now');return}
 if(e.target.closest('#back')&&!GID){e.stopPropagation();e.preventDefault();groups()}
},true);
av.addEventListener('keydown',function(e){if(e.key==='Enter'||e.key===' '){e.preventDefault();open('now')}});

// ---- panels: one veil, a stack, the same slide for all
var veil=document.createElement('div');veil.id='kpv';document.body.appendChild(veil);veil.onclick=function(){closeTop()};
var STACK=[],NOW=null,NOWT=0,JOBS=null,LEARN=null,TAB='run',LASTF=null;
var TITLES={nav:['',''],now:['pulse',T('En ce moment','Right now')],jobs:['work',T('Missions','Jobs')],learn:['cap',T('Apprentissage','Learning')],
 mem:['db',T('Mémoire','Memory')],threads:['nodes',T('Sujets','Topics')],make:['bulb',T('Créativité','Creative work')],res:['layers',T('Ressources','Resources')],set:['gear',T('Réglages','Settings')]};
function el(n){var p=$('kp-'+n);if(p)return p;p=document.createElement('section');p.className='kp';p.id='kp-'+n;p.setAttribute('role','dialog');p.setAttribute('aria-modal','true');
 p.setAttribute('aria-label',n==='nav'?'Menu':TITLES[n][1]);
 p.innerHTML='<div class="kpc"><div class="kph">'+(n==='nav'?ORB+'<h2>Kino<i>✦</i><small>'+T('Toujours là pour toi','Always here for you')+'</small></h2>':
  '<span class="ki">'+ic(TITLES[n][0])+'</span><h2>'+TITLES[n][1]+'</h2>')+'<button class="kpx" aria-label="'+T('Fermer','Close')+'">'+ic('x')+'</button></div><div class="kpb"></div></div>';
 document.body.appendChild(p);p.querySelector('.kpx').onclick=function(){closeTop()};drag(p);return p}
function body(n){return el(n).querySelector('.kpb')}
function open(n){if(n==='learn'&&!ADMIN)return;if(STACK[STACK.length-1]===n)return;if(!STACK.length)LASTF=document.activeElement;
 var i=STACK.indexOf(n);if(i>=0)STACK.splice(i,1);
 var p=el(n);p.style.zIndex=60+STACK.length;STACK.push(n);R[n]();
 requestAnimationFrame(function(){p.classList.add('on');veil.classList.add('on');H.classList.add('kp-open')});
 try{guard()}catch(e){}setTimeout(function(){var x=p.querySelector('.kpx');if(x&&STACK[STACK.length-1]===n)try{x.focus({preventScroll:true})}catch(e){}},340)}
function closeTop(){var n=STACK.pop();if(!n)return false;var p=$('kp-'+n);if(p){p.classList.remove('on');p.style.transform=''}
 if(!STACK.length){veil.classList.remove('on');H.classList.remove('kp-open');if(LASTF&&LASTF.focus&&LASTF!==document.body)try{LASTF.focus({preventScroll:true})}catch(e){}}return true}
function closeAll(){while(STACK.length)closeTop()}
// a finger pulls a panel away to the right; a pull from the right edge of the conversation brings the menu
function drag(p){var x0=0,y0=0,dx=0,on=false,lock=0;
 p.addEventListener('touchstart',function(e){if(e.touches.length!==1)return;x0=e.touches[0].clientX;y0=e.touches[0].clientY;dx=0;on=true;lock=0},{passive:true});
 p.addEventListener('touchmove',function(e){if(!on)return;var x=e.touches[0].clientX-x0,y=e.touches[0].clientY-y0;
  if(!lock){if(Math.abs(x)<8&&Math.abs(y)<8)return;lock=Math.abs(x)>Math.abs(y)*1.300&&x>0?1:2}
  if(lock!==1)return;dx=Math.max(0,x);p.classList.add('drag');p.style.transform='translateX('+dx+'px)'},{passive:true});
 function end(){if(!on)return;on=false;p.classList.remove('drag');if(lock===1&&dx>Math.min(110,p.offsetWidth*.28)){p.style.transform='';closeTop()}else p.style.transform=''}
 p.addEventListener('touchend',end);p.addEventListener('touchcancel',end)}
(function(){var x0=0,y0=0,ok=false;var m=$('chat');
 m.addEventListener('touchstart',function(e){var t=e.touches[0];ok=e.touches.length===1&&t.clientX>innerWidth-22;x0=t.clientX;y0=t.clientY},{passive:true});
 m.addEventListener('touchend',function(e){if(!ok)return;ok=false;var t=e.changedTouches[0];if(x0-t.clientX>60&&Math.abs(t.clientY-y0)<50)open('nav')},{passive:true})})();
document.addEventListener('keydown',function(e){if(e.key==='Escape'&&STACK.length&&!$('sh').classList.contains('on')){e.preventDefault();closeTop()}});
// the phone's back key: what is on top closes first (the page's own sheets, then the panels, then the rest)
var _ut=uiTop;uiTop=function(){if($('mv').classList.contains('on')||$('rdv').classList.contains('on')||$('lpm')||$('sh').classList.contains('on'))return _ut();
 if(STACK.length){closeTop();return true}return _ut()};

// ---- what is true right now (asked when a panel opens, then kept a short while)
var ADMIN=0;   // set by the server (ui_panels): how he learns is shown on the admin's pages only
function ask(want){return post('ui_panels',{id:CID||'',want:want}).then(function(j){if(!j||!j.ok)throw 0;
 if(j.admin&&!ADMIN){ADMIN=1;if(STACK.indexOf('nav')>=0)R.nav()}if(j.now){NOW=j.now;NOWT=Date.now()}if(j.learn&&j.learn.ok)LEARN=j.learn;if(j.jobs&&j.jobs_ok)JOBS=j.jobs;return j})}
function sk(n){var h='';for(var i=0;i<(n||3);i++)h+='<div class="ksk"></div>';return h}
function err(n){return '<div class="kerr">'+T('Impossible de charger pour le moment.','Could not load right now.')+'<br><button class="kbtn g" data-retry="'+n+'">'+T('Réessayer','Try again')+'</button></div>'}
function empty(i,t){return '<div class="kempty">'+ic(i)+'<div>'+t+'</div></div>'}
function row(i,l,v,a,s){return '<'+(a?'button':'div')+' class="krow"'+(a?' data-a="'+a+'"':'')+'>'+ic(i)+'<span class="kl">'+l+(s?'<small>'+s+'</small>':'')+'</span>'+(v!=null&&v!==''?'<span class="kv">'+v+'</span>':'')+(a?ic('chev','kch'):'')+'</'+(a?'button':'div')+'>'}
// his state, from what the conversation and the server hold - the same answer drives the sphere and the words
function state(){var th=!GID&&C&&C.status==='thinking',rec=$('go').classList.contains('rec'),call=$('call').classList.contains('on');
 var fresh=NOW&&Date.now()-NOWT<90000,dg=!GID&&C&&C.doing&&C.doing.text?C.doing:null;
 if(call)return SPK?'speak':'listen';if(rec)return 'listen';if(th)return 'think';
 if(dg||(fresh&&(NOW.act==='work_you'||NOW.act==='work')))return 'work';if(fresh&&NOW.act==='study')return 'study';
 if(C&&C.km==='sleepy')return 'rest';return 'avail'}
var SPK=false,SPT=null;
function orbs(){var s=state(),L=document.querySelectorAll('.orb,header>.av');for(var i=0;i<L.length;i++)if(L[i].getAttribute('data-s')!==s)L[i].setAttribute('data-s',s);face()}
// his face: what the server read of his real state (kino_face.read -> C.kf) becomes light and pace. No reading = his own colours, nothing made up
var TINT={warm:'#ffcf4d',curious:'#a06bff',uneasy:'#ff5a2e'},KF=null;
function tone(){var f=C&&C.kf||KF;return f&&f.ti>=.25?f.tone:''}
function face(){if(C&&C.kf)KF=C.kf;var f=KF,t=tone(),L=document.querySelectorAll('.orb,header>.av,#call .av,#mvh .av');for(var i=0;i<L.length;i++){var o=L[i],s=o.style;if(!o.querySelector('b'))o.appendChild(document.createElement('b'));
  s.setProperty('--tint',TINT[t]||'transparent');s.setProperty('--ti',TINT[t]?Math.min(.8,.2+f.ti*.6).toFixed(2):'0');s.setProperty('--pace',f?Math.max(.6,1.7-f.e).toFixed(2):'1');
  var sat=t==='low'?1-f.ti*.5:1,lum=f?1+f.v*.12:1,fl=!f||o.getAttribute('data-s')==='rest'||(Math.abs(sat-1)<.03&&Math.abs(lum-1)<.03)?'':'saturate('+sat.toFixed(2)+') brightness('+lum.toFixed(2)+')';if(s.filter!==fl)s.filter=fl}}
function faceWords(){var f=KF;if(!f)return null;var t=tone(),W={'':T('mes couleurs à moi','my own colours'),warm:T('dorée : content','golden: glad'),curious:T('violette : intrigué','violet: intrigued'),uneasy:T('rouge orangé : préoccupé','orange-red: something on my mind'),low:T('voilée : un peu bas','veiled: a bit low')}[t];
  return [W,f.e<.45?T('elle tourne lentement, je suis fatigué','it turns slowly, I am tired'):f.e>.8?T('elle tourne vivement, j’ai de l’énergie','it turns lively, I have energy'):T('elle tourne à un rythme calme','it turns at a calm pace')]}
var _pt=paint;paint=function(f){var r=_pt(f);try{orbs();lead();var m0=mood();if(!GID&&m0&&!(C&&C.status==='thinking')&&$('st').textContent===T('en ligne','online'))$('st').textContent=m0.charAt(0).toLowerCase()+m0.slice(1);if(STACK.length){var n=STACK[STACK.length-1];if(n==='now')R.now(1);else if(n==='jobs')R.jobs(1);else if(n==='nav')R.nav()}}catch(e){}return r};
// during a call: is his voice sounding? (a light listen on the sound he sends, five times a second, only while on the line)
setInterval(function(){try{if(typeof LV==='undefined'||!LV||!LV.t0||!LV.au||!LV.au.srcObject){if(SPT){SPT.ctx.close();SPT=null}if(SPK){SPK=false;orbs()}return}
 if(!SPT){var ctx=new (window.AudioContext||window.webkitAudioContext)(),an=ctx.createAnalyser();an.fftSize=256;ctx.createMediaStreamSource(LV.au.srcObject).connect(an);SPT={ctx:ctx,an:an,b:new Uint8Array(128)}}
 SPT.an.getByteTimeDomainData(SPT.b);var m=0;for(var i=0;i<128;i++)m=Math.max(m,Math.abs(SPT.b[i]-128));var s=m>6;if(s!==SPK){SPK=s;orbs()}}catch(e){}},200);
new MutationObserver(orbs).observe($('go'),{attributes:true,attributeFilter:['class']});
new MutationObserver(orbs).observe($('call'),{attributes:true,attributeFilter:['class']});

function mood(){var t=tone(),F={warm:T('Content','Glad'),curious:T('Intrigué','Intrigued'),uneasy:T('Un peu soucieux','A bit worried'),low:T('Un peu bas','A bit low')};if(F[t])return F[t];   // 2026-12-08 (owner): the word and the sphere's colour never disagree - one reading (kino_face)
 var k=C&&C.km,M={happy:T('De bonne humeur','In a good mood'),focus:T('Concentré','Focused'),worried:T('Un peu soucieux','A bit worried'),sleepy:T('Somnolent','Half asleep'),
 curious:T('Curieux','Curious'),proud:T('Fier','Proud'),calm:T('Calme','Calm')};return M[k]||''}
function openJobs(){return (C&&C.jobs||[]).filter(function(j){return j.status!=='done'}).length}
var R={};
R.nav=function(){var n=!GID?openJobs():0,cur=STACK.length>1?STACK[STACK.length-2]:'chat';
 var L=[['chat','chat',T('Discussion','Conversation')],['now','pulse',TITLES.now[1]],['jobs','work',TITLES.jobs[1]],['learn','cap',TITLES.learn[1]],['mem','db',TITLES.mem[1]],['threads','nodes',TITLES.threads[1]],
  ['make','bulb',TITLES.make[1]],['res','layers',TITLES.res[1]]];if(!ADMIN)L=L.filter(function(x){return x[0]!=='learn'});
 body('nav').innerHTML='<nav class="knav">'+L.map(function(x){return '<button data-go="'+x[0]+'"'+(x[0]===cur?' class="on" aria-current="page"':'')+'>'+ic(x[1])+'<span>'+x[2]+'</span>'+(x[0]==='jobs'&&n?'<em>'+n+'</em>':'')+'</button>'}).join('')+
  '<hr><button data-go="set">'+ic('gear')+'<span>'+TITLES.set[1]+'</span></button></nav>'};
R.now=function(soft){var b=body('now');if(!soft&&(!NOW||Date.now()-NOWT>20000)){ask(['now','learn']).then(function(){orbs();if(STACK.indexOf('now')>=0)R.now(1)}).catch(function(){if(STACK.indexOf('now')>=0)R.now(1)})}
 var s=state(),dg=C&&C.doing&&C.doing.text?C.doing:null,W={
  speak:[T('Je te parle','I am talking with you'),T('On est en ligne.','We are on the line.')],
  listen:[T('Je t’écoute','I am listening'),''],
  think:[T('Je suis avec toi','I am with you'),T('Je te réponds.','I am answering you.')],
  work:dg||(NOW&&NOW.act==='work_you')?[T('Je travaille sur ta mission','I am working on your job'),esc((dg&&dg.text)||(NOW&&NOW.text)||'')]:[T('Je travaille sur une mission','I am working on a job'),T('Je reste joignable ici.','You can still reach me here.')],
  study:[T('J’étudie de nouvelles situations','I am studying new situations'),T('et je garde un œil sur notre discussion.','and I keep an eye on our conversation.')],
  rest:[T('Je me repose','I am resting'),T('Écris-moi, je me réveille.','Write to me and I wake up.')],
  avail:[T('Je suis disponible','I am available'),T('Rien en cours de mon côté. Écris-moi quand tu veux.','Nothing running on my side. Write whenever you like.')]}[s];
 var n=openJobs(),m=mood(),h='<div class="know">'+ORB.replace('avail',s)+'<b>'+W[0]+'</b>'+(W[1]?'<span>'+W[1]+'</span>':'')+'</div>';
 if(LEARN)h+='<button class="krow" data-a="learn">'+ic('cap')+'<span class="kl">'+T('Éducation','Education')+'<div class="kbar"><i style="width:'+Math.min(100,100*LEARN.lived/LEARN.goal)+'%"></i></div></span><span class="kv">'+LEARN.lived+' / '+LEARN.goal+'</span></button>';
 else if(!soft&&ADMIN)h+=sk(1);
 h+=row('work',T('Tes missions','Your jobs'),n?n+' '+T(n>1?'actives':'active','active'):T('aucune en cours','none running'),'jobs');
 h+=row('heart',T('État','Mood'),m||T('pas encore connu','not known yet'),null,'');
 var fw=faceWords();if(fw)h+=row('spark',T('Ma sphère','My sphere'),fw[0],null,fw[1]);
 if(b._h!==h){b.innerHTML=b._h=h}face()};
function pct(j){return j.plan&&j.plan.length?Math.round(100*Math.min(j.step||0,j.plan.length)/j.plan.length):null}
function when(t){try{return jobHM(t)}catch(e){return hm(t)}}
R.jobs=function(soft){var b=body('jobs');if(!soft)ask(['jobs','now']).then(function(){if(STACK.indexOf('jobs')>=0)R.jobs(1)}).catch(function(){b._e=1;if(STACK.indexOf('jobs')>=0)R.jobs(1)});
 var now=Date.now()/1000,J=(JOBS||[]).slice(),O=(typeof ordList==='function'?ordList():[])||[],pays={};
 ((C&&C.msgs)||[]).forEach(function(m){if(m.role==='pay'&&m.pay&&m.pay.ref)pays[m.pay.ref]=m.pay});
 var seg='<div class="kseg" role="tablist">'+[['run',T('En cours','In progress')],['next',T('À venir','Coming')],['done',T('Terminées','Finished')]].map(function(x){return '<button role="tab" data-tab="'+x[0]+'" aria-selected="'+(TAB===x[0])+'"'+(TAB===x[0]?' class="on"':'')+'>'+x[1]+'</button>'}).join('')+'</div>';
 if(JOBS===null){b.innerHTML=b._h=seg+(b._e?err('jobs'):sk(3));return}
 var run=J.filter(function(j){return (j.status==='waiting'||j.status==='open'||j.status==='working')&&j.started}),
     nxt=J.filter(function(j){return (j.status==='waiting'||j.status==='open'||j.status==='working')&&!j.started}),
     don=J.filter(function(j){return j.status==='done'}),quo=O.filter(function(o){return o.status==='waiting'});
 var dg=C&&C.doing&&C.doing.text?C.doing:null,files=((C&&C.msgs)||[]).filter(function(m){return m.role==='file'});
 function card(j){var p=pct(j),live=dg&&dg.mid===j.id,done=j.status==='done',P=j.plan||[],st=done?P.length:j.step;
  var meta=[];if(live)meta.push('<span class="ktag ok">● '+T('en direct','live')+'</span>');
  if(!done&&j.eta>now+120)meta.push('<span>'+ic('clock','')+(j.new||j.started===false?T('Je commence vers ','I start around '):T('Prochain point vers ','Next update around '))+when(j.eta)+'</span>');
  if(j.watch&&!done)meta.push('<span>'+T('Je veille dessus','I keep watch on it')+'</span>');
  if(j.eur>0)meta.push('<span class="ktag '+(j.paid?'ok':'warn')+'">'+String(j.eur).replace('.',EN?'.':',')+' € · '+(j.paid?T('payé','paid'):T('à régler','to pay'))+'</span>');
  else meta.push('<span class="ktag">'+T('offert','free')+'</span>');
  if(done&&j.end)meta.push('<span>'+T('Terminée ','Finished ')+String(dayOf(j.end)).toLowerCase()+'</span>');
  return '<div class="kcard kjob"><div class="jt">'+ic(done?'ring':'work')+'<b>'+esc(j.title||j.what||T('Ta demande','Your request'))+'</b><span class="ktag'+(done?' ok':'')+'">'+(done?T('Terminée','Finished'):(p!==null?p+' %':''))+'</span></div>'+
   (p!==null&&!done?'<div class="kbar"><i style="width:'+p+'%"></i></div>':'')+
   (j.pending?'<div class="js">'+T('En attente : je te confirme bientôt quand je peux la faire.','Waiting: I will confirm soon when I can do it.')+'</div>':(j.stage?'<div class="js">'+esc(j.stage)+'</div>':''))+
   (P.length&&!done?'<div class="jc">'+P.map(function(x,i){var k=i<st?'d':(i===st?'n':'w');return '<div class="'+k+'"><i>'+(k==='d'?'✓':(k==='n'?'●':'○'))+'</i><span>'+esc(x)+'</span></div>'}).join('')+'</div>':'')+
   (!P.length&&!done&&!j.pending?'<div class="js">'+T('Pas encore de plan écrit pour cette mission : pas de pourcentage tant qu’il n’y a pas d’étapes réelles.','No written plan for this job yet: no percentage until there are real steps.')+'</div>':'')+
   '<div class="jm">'+meta.join('')+'</div></div>'}
 var h=seg;
 if(TAB==='run')h+=run.length?run.map(card).join(''):empty('work',T('Aucune mission en cours. Demande-moi simplement dans la discussion.','No job in progress. Just ask me in the conversation.'));
 else if(TAB==='next'){h+=quo.map(function(o){return '<button class="kcard kjob" data-a="orders"><div class="jt">'+ic('card')+'<b>'+esc(o.what||'')+'</b><span class="ktag warn">'+T('à régler','to pay')+'</span></div><div class="js">'+T('Je commence dès que c’est réglé. Touche pour voir.','I start once it is paid. Tap to see.')+'</div></button>'}).join('')+nxt.map(card).join('');
  if(!quo.length&&!nxt.length)h+=empty('clock',T('Rien de prévu pour l’instant.','Nothing planned for now.'))}
 else{h+=don.length?don.map(card).join(''):empty('ring',T('Aucune mission terminée pour l’instant.','No finished job yet.'));
  if(files.length)h+='<div class="kh">'+T('Ce que je t’ai remis','What I handed you')+'</div>'+files.slice(-12).reverse().map(function(f){return '<a class="krow" href="'+fileUrl(f.file)+'" target="_blank" rel="noopener">'+ic('file')+'<span class="kl">'+esc(f.name||'document')+'<small>'+dayOf(f.t)+'</small></span>'+ic('chev','kch')+'</a>'}).join('')}
 if(b._h!==h){b.innerHTML=b._h=h}};
var AREA={'professional competence':T('Compétence professionnelle','Professional competence'),'emotional intelligence':T('Intelligence émotionnelle','Emotional intelligence'),'wisdom':T('Sagesse','Wisdom'),
 'creativity':T('Créativité','Creativity'),'understanding':T('Compréhension','Understanding'),'adaptability':T('Adaptabilité','Adaptability'),'metacognition':T('Regard sur sa propre pensée','Thinking about his own thinking')};
R.learn=function(soft){var b=body('learn');if(!soft)ask(['learn']).then(function(){if(STACK.indexOf('learn')>=0)R.learn(1)}).catch(function(){b._e=1;if(STACK.indexOf('learn')>=0)R.learn(1)});
 if(!LEARN){b.innerHTML=b._e?err('learn'):sk(4);return}var g=LEARN,c=2*Math.PI*21,f=Math.min(1,g.lived/g.goal);
 var h='<div class="kcard kuni"><div class="uh"><svg class="ring" viewBox="0 0 54 54" aria-hidden="true"><circle cx="27" cy="27" r="21" fill="none" stroke="var(--k-line)" stroke-width="4"/><circle cx="27" cy="27" r="21" fill="none" stroke="var(--k-acc)" stroke-width="4" stroke-linecap="round" stroke-dasharray="'+(c*f).toFixed(1)+' '+c.toFixed(1)+'" transform="rotate(-90 27 27)"/></svg>'+
  '<span><b>'+T('Mon Université de la Vie','My University of Life')+'</b><small>'+T('Je vis des situations d’entraînement, j’en tire des leçons, et un regard indépendant les vérifie avant que je les garde.','I live practice situations, draw lessons from them, and an independent eye checks them before I keep them.')+'</small></span></div>'+
  '<div class="kstats"><div><b>'+g.lived+'</b><small>'+T('Expériences vécues','Experiences lived')+'</small></div><div><b>'+g.proposed+'</b><small>'+T('Leçons proposées','Lessons proposed')+'</small></div><div><b>'+g.validated+'</b><small>'+T('Leçons validées','Lessons validated')+'</small></div></div></div>';
 h+='<div class="kh">'+T('Où en sont les leçons','Where the lessons stand')+'</div><div class="kgrp">'+
  row('note',T('En cours de validation','Being validated'),Math.max(0,g.proposed-g.validated),null,T('proposées, pas encore vérifiées','proposed, not checked yet'))+
  row('ring',T('Savoir validé','Validated knowledge'),g.validated,null,T('vérifié par un regard indépendant','checked by an independent eye'))+
  row('db',T('Gardé en mémoire','Kept in memory'),g.integrated)+
  row('spark',T('Appliqué dans une situation nouvelle','Applied in a new situation'),g.applied)+
  row('check',T('Confirmé par la vraie vie','Confirmed by real life'),g.confirmed)+'</div>';
 h+='<div class="kh">'+T('Étape','Milestone')+'</div><div class="kcard"><b style="font-weight:600">'+g.lived+' / '+g.goal+' '+T('expériences','experiences')+'</b><div class="kbar"><i style="width:'+(100*f)+'%"></i></div><p class="kn" style="margin:10px 0 0">'+T('À 100, ce que j’ai vraiment appris est mesuré avant d’aller plus vite.','At 100, what I truly learned is measured before going faster.')+'</p></div>';
 var A=g.areas||{},ks=Object.keys(A),mx=1;ks.forEach(function(k){mx=Math.max(mx,A[k])});
 if(ks.length)h+='<div class="kh">'+T('Ce que je travaille','What I am working on')+'</div><div class="kcard">'+ks.map(function(k){return '<div class="karea"><span>'+esc(AREA[k]||k)+'</span><div class="kbar"><i style="width:'+(100*A[k]/mx)+'%"></i></div><em>'+A[k]+'</em></div>'}).join('')+
  (g.thin?'<p class="kn" style="margin:12px 0 0">'+T('Le moins travaillé pour l’instant : ','Least worked so far: ')+esc((AREA[g.thin]||g.thin).toLowerCase())+'.</p>':'')+'</div>';
 h+='<p class="kn">'+T('Ces situations sont des exercices, pas des clients réels. Rien de ce que tu me confies n’y apparaît.','These situations are exercises, not real clients. Nothing you confide in me appears in them.')+'</p>';
 b.innerHTML=h};
var MEM=null,MEMK=null;
var MK={moment:['moments',T('Nos moments','Our moments'),false],note:['note',T('Ce que je retiens de toi','What I remember about you'),true],decision:['ring',T('Nos décisions','Our decisions'),true],
 standing:['star',T('Ce que tu m’as demandé de toujours faire','What you asked me to always do'),true],joke:['spark',T('Nos blagues','Our jokes'),false]};
function memL(k){if(!MEM)return [];var A=MEM.memory_all||{};return (k==='note'?MEM.notes:A[{moment:'moments',decision:'decisions',standing:'standing',joke:'jokes'}[k]])||[]}
R.mem=function(soft){var b=body('mem');if(!soft){MEMK=null;getJ('kino_data').then(function(D){MEM=D||{};b._e=0;if(STACK.indexOf('mem')>=0)R.mem(1)}).catch(function(){b._e=1;if(STACK.indexOf('mem')>=0)R.mem(1)})}
 if(!MEM){b.innerHTML=b._e?err('mem'):sk(5);return}var h;
 if(MEMK){var L=memL(MEMK),fx=MK[MEMK][2];h='<button class="krow" data-mk="">'+I('<path d="m15 5-7 7 7 7"/>')+'<span class="kl">'+MK[MEMK][1]+'</span><span class="kv">'+L.length+'</span></button>'+
  (L.length?'<div class="kgrp">'+L.map(function(t,i){return '<div class="kmem"><span>'+esc(typeof t==='string'?t:(t.text||t.what||''))+'</span>'+(fx?'<button data-kf="'+MEMK+'" data-ki="'+i+'" aria-label="'+T('Corriger','Correct')+'">✎</button>':'')+'<button data-kd="'+MEMK+'" data-ki="'+i+'" aria-label="'+T('Oublier','Forget')+'">✕</button></div>'}).join('')+'</div>':empty('db',T('Rien ici pour l’instant.','Nothing here yet.')))+
  '<p class="kn">'+T('✎ pour me corriger, ✕ pour que j’oublie.','✎ to correct me, ✕ to make me forget.')+'</p>'}
 else{var tot=0;h='<div class="kgrp">'+Object.keys(MK).map(function(k){var n=memL(k).length;tot+=n;return row(MK[k][0],MK[k][1],n,'mk:'+k)}).join('')+'</div>'+
  '<div class="kgrp">'+row('star',T('Messages importants','Starred messages'),(typeof starGet==='function'?starGet().length:''),'star')+'</div>'+
  (tot?'':'<p class="kn">'+T('J’apprends en parlant avec toi. Ce que je retiens apparaîtra ici.','I learn as we talk. What I keep will appear here.')+'</p>')+
  '<p class="kn">'+T('C’est ma mémoire de toi, et de toi seulement. Elle reste entre nous : personne d’autre ne la voit, et tu peux tout corriger ou effacer.','This is my memory of you, and only you. It stays between us: nobody else sees it, and you can correct or erase anything.')+'</p>'}
 b.innerHTML=h};
// ---- 2026-12-09 Universal Thread Intelligence (T4): the subjects that evolve between Kino and you, any field. Chat stays first;
// this panel lists them, opens one (what it holds, its history, its missions), and lets you continue it with Kino or change it.
var TH=null,THQ='',THF='active',THD=null,THC=null,THT=0,THM=0,THX=0;
function thLoad(){return post('kino_threads',{act:'list',q:THQ,status:''}).then(function(j){if(!j||!j.ok)throw 0;TH=j;return j})}
function thSt(s){return {active:T('En cours','Ongoing'),recurring:T('Revient souvent','Comes back'),dormant:T('En pause','Resting'),resolved:T('Réglé','Settled'),archived:T('Archivé','Archived')}[s]||s}
function thGrp(s){return s==='recurring'?'active':s}
function thAgo(t){var d=Math.floor((Date.now()/1000-(+t||0))/86400);if(d<1)return T('aujourd’hui','today');if(d<2)return T('hier','yesterday');if(d<7)return d+T(' j',' d');if(d<60)return Math.round(d/7)+T(' sem.',' wk');return Math.round(d/30)+T(' mois',' mo')}
function thIn(t){var d=Math.round(((+t||0)-Date.now()/1000)/86400);return d<1?T('aujourd’hui','today'):d<2?T('demain','tomorrow'):T('dans ','in ')+d+T(' j',' d')}
function thSince(t){var d=Math.floor((Date.now()/1000-(+t||0))/86400);return d<7?T('depuis quelques jours','for a few days'):d<60?T('depuis ','for ')+Math.round(d/7)+T(' semaines',' weeks'):T('depuis ','for ')+Math.round(d/30)+T(' mois',' months')}
function thHue(s){var h=0;s=String(s||'');for(var i=0;i<s.length;i++)h=(h*31+s.charCodeAt(i))%360;return h}
var TH_LOCK='<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',TH_CAL='<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4"/>';
function thTile(x){var h=thHue(x.nature||x.title),st='background:hsl('+h+' 45% 18%);color:hsl('+h+' 85% 72%)';
 return '<span class="tst" style="'+st+'">'+(x.sensitive?I(TH_LOCK):x.kind==='event'?I(TH_CAL):esc(String(x.title||'?').trim().charAt(0).toUpperCase()))+'</span>'}
function thBar(p,lab){if(!p||!p.of)return '';var w=Math.max(4,Math.min(100,Math.round(100*p.done/p.of)));return '<div class="tsbar"><i><b style="width:'+w+'%"></b></i>'+(lab?'<span>'+p.done+T(' sur ',' of ')+p.of+'</span>':'')+'</div>'}
function thCard(x){var foc=TH&&x.sid===TH.focus;
 return '<button class="tscard'+(foc?' on':'')+'" data-th="open" data-sid="'+esc(x.sid)+'"><div class="tshd">'+thTile(x)+'<span class="tsti"><b>'+esc(x.title)+'</b><small>'+
  esc(x.sensitive?T('Privé · Kino n’en parle que si tu commences','Private · Kino only talks about it if you start'):((x.nature?x.nature+' · ':'')+thSince(x.t0)))+'</small></span><span class="tsag">'+thAgo(x.t)+'</span></div>'+
  (!x.sensitive&&x.last&&x.last_kind!=='new'?'<p>'+esc(x.last.slice(0,140))+'</p>':'')+thBar(x.progress,1)+'</button>'}
R.threads=function(soft){var b=body('threads');
 if(THV==='projects'){return pjRender(b,soft)}
 if(THD){return thDetail(b,soft)}
 if(!soft&&!PJ)pjLoad().then(function(){var z=b.querySelector('.pjseg');if(z&&THV==='topics')z.outerHTML=pjSeg()}).catch(function(){});
 if(!soft){clearTimeout(THT);thLoad().then(function(){b._e=0;if(STACK.indexOf('threads')>=0)R.threads(1)}).catch(function(){b._e=1;if(STACK.indexOf('threads')>=0)R.threads(1)})}
 var h='',now=Date.now()/1000,N={active:0,dormant:0,resolved:0,archived:0},chips;
 if(!TH){h=b._e?err('threads'):sk(4)}
 else{var A=TH.threads||[],soon=[];
  A.forEach(function(x){if(x.due&&x.due>now-43200&&x.due<now+21*86400&&(x.status==='active'||x.status==='recurring'))soon.push(x);N[thGrp(x.status)]=(N[thGrp(x.status)]||0)+1});
  soon.sort(function(a,c){return a.due-c.due});soon=soon.slice(0,3);var sn={};soon.forEach(function(x){sn[x.sid]=1});
  if(soon.length&&!THQ&&THF==='active')h+='<div class="tssoon"><div class="tsk">'+I(TH_CAL)+T('Bientôt','Coming up')+'</div>'+soon.map(function(x){
   return '<button class="tssr" data-th="open" data-sid="'+esc(x.sid)+'"><span><b>'+esc(x.title)+'</b><small>'+T('Kino te demandera comment ça s’est passé','Kino will ask you how it went')+'</small></span><em>'+thIn(x.due)+'</em></button>'}).join('')+'</div>';
  var L=A.filter(function(x){return (THQ||thGrp(x.status)===THF)&&!(sn[x.sid]&&!THQ)});
  h+=L.map(thCard).join('');
  if(!L.length&&!soon.length)h+=empty('nodes',THQ?T('Rien ne correspond.','Nothing matches.'):THF==='active'?T('Rien en cours. Les sujets qu’on suit ensemble (tes études, un projet, un débat, ce que tu vis) apparaîtront ici tout seuls.','Nothing ongoing. The subjects we follow together (your studies, a project, a debate, what you are living) will appear here on their own.'):T('Rien ici pour l’instant.','Nothing here yet.'));
  if(THF==='active'&&!THQ)h+='<button class="tsadd" data-th="new">'+I('<path d="M12 5v14M5 12h14"/>')+T('Ajouter un sujet que Kino doit suivre','Add a subject Kino should follow')+'</button>';
  var K=TH.kino||[];if(K.length&&!THQ&&THF==='active')h+='<div class="tsh">'+T('Ce que Kino t’a confié','What Kino shared with you')+'</div><div class="tskg">'+K.slice(0,6).map(function(x){
   return '<button class="tsk2" data-th="kopen" data-sid="'+esc(x.sid)+'"><b>'+esc(x.title)+'</b><small>'+esc(x.nature||'')+'</small></button>'}).join('')+'</div>';
  h+='<p class="kn">'+T('Tes sujets restent entre nous. Tu peux tout corriger, archiver ou effacer.','Your subjects stay between us. You can correct, archive or erase anything.')+(A.length?' <button class="tslink" data-th="exportall">'+T('Tout exporter','Export everything')+'</button>':'')+'</p>'}
 chips='<div class="tschips">'+['active','dormant','resolved','archived'].map(function(s){return '<button class="tschip'+(THF===s&&!THQ?' on':'')+'" data-th="filter" data-f="'+s+'">'+thSt(s)+(TH&&N[s]?' · '+N[s]:'')+'</button>'}).join('')+'</div>';
 if(soft){var z=b.querySelector('.kres'),cz=b.querySelector('.tschips');if(z){z.innerHTML=h;if(cz)cz.outerHTML=chips;return}}
 b.innerHTML=pjSeg()+'<p class="tsintro">'+T('Les sujets de ta vie que Kino suit avec toi. Rien à réexpliquer.','The subjects of your life Kino follows with you. Nothing to explain twice.')+'</p>'+
  '<label class="tssearch">'+ic('search')+'<input type="search" autocomplete="off" aria-label="'+T('Chercher','Search')+'" placeholder="'+T('Chercher : « mon déménagement », « maman »…','Search: “my move”, “mum”…')+'" value="'+esc(THQ)+'"></label>'+chips+'<div class="kres">'+h+'</div>';
 b.querySelector('.tssearch input').oninput=function(){THQ=this.value.trim();clearTimeout(THT);THT=setTimeout(function(){thLoad().then(function(){R.threads(1)}).catch(function(){})},350)}};
// ---- 2026-12-10 Projects (owner: "Automatic Project Organisation and Management"): the objectives Kino recognised and
// organises on his own, inside the Topics panel. One record per project (his board); jobs and payments are read live.
// Chat stays first: "Continue with Kino" goes back to the chat with the project first in his mind.
var THV='topics',PJ=null,PJF='active',PJO='',PJS='';
function pjLoad(){return post('kino_projects',{act:'list'}).then(function(j){if(!j||!j.ok)throw 0;PJ=j;return j})}
function pjSeg(){var n=PJ?(PJ.projects||[]).filter(function(p){return p.state==='active'||p.state==='suggested'}).length:0;
 return '<div class="kseg pjseg"><button data-pj="view" data-v="topics"'+(THV==='topics'?' class="on"':'')+'>'+T('Sujets','Topics')+'</button><button data-pj="view" data-v="projects"'+(THV==='projects'?' class="on"':'')+'>'+T('Projets','Projects')+(n?' · '+n:'')+'</button></div>'}
var PJ_IC={suggested:T('Idée de Kino','Kino’s idea'),todo:T('Pas commencé','Not started'),progress:T('En cours','In progress'),
 awaiting:T('En attente','Waiting'),blocked:T('Bloqué','Blocked'),done:T('Fait','Done'),cancelled:T('Plus nécessaire','No longer needed')};
// 2026-12-10 (owner, from a mock-up he liked): drawn marks - green tick, blue turning ring, grey dot, orange "!", amber clock
var PJ_MK={done:'<circle cx="12" cy="12" r="10" class="f"/><path d="m7.5 12.3 3 3 6-6.3" class="w"/>',
 progress:'<circle cx="12" cy="12" r="8.5" class="tr"/><circle cx="12" cy="12" r="8.5" class="arc"/>',
 todo:'<circle cx="12" cy="12" r="9" class="f"/>',
 awaiting:'<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
 blocked:'<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v5.5"/><circle cx="12" cy="16.3" r=".6" class="dot"/>',
 suggested:'<circle cx="12" cy="12" r="8.5" class="dash"/><path d="M12 8.5v7M8.5 12h7"/>',
 cancelled:'<circle cx="12" cy="12" r="8.5"/><path d="m6.5 17.5 11-11"/>'};
function pjMark(u){return '<svg class="pjmk pjmk-'+u+'" viewBox="0 0 24 24" role="img" aria-label="'+(PJ_IC[u]||'')+'">'+(PJ_MK[u]||PJ_MK.todo)+'</svg>'}
var PJ_AR={business:['<rect x="3" y="7" width="18" height="13" rx="2.5"/><path d="M8.5 7V5.5A1.5 1.5 0 0 1 10 4h4a1.5 1.5 0 0 1 1.5 1.5V7M3 13h18"/>',T('Activité','Business')],
 work:['<rect x="3" y="7" width="18" height="13" rx="2.5"/><path d="M8.5 7V5.5A1.5 1.5 0 0 1 10 4h4a1.5 1.5 0 0 1 1.5 1.5V7"/>',T('Travail','Work')],
 home:['<path d="M3.5 11 12 4l8.5 7"/><path d="M5.5 9.5V20h13V9.5"/><path d="M10 20v-5.5h4V20"/>',T('Maison','Home')],
 family:['<circle cx="9" cy="8" r="3"/><path d="M3.5 20a5.5 5.5 0 0 1 11 0"/><circle cx="17" cy="9.5" r="2.3"/><path d="M15.5 14.3A4.5 4.5 0 0 1 21 19"/>',T('Famille','Family')],
 personal:['<circle cx="12" cy="8" r="3.8"/><path d="M4.5 20.5a7.5 7.5 0 0 1 15 0"/>',T('Personnel','Personal')],
 education:['<path d="m2.5 9.5 9.5-5 9.5 5-9.5 5z"/><path d="M6.5 11.7V16c0 1.4 2.5 3 5.5 3s5.5-1.6 5.5-3v-4.3"/>',T('Études','Education')],
 health:['<path d="M12 20s-7.5-4.6-7.5-10.2A4.2 4.2 0 0 1 12 7.3a4.2 4.2 0 0 1 7.5 2.5C19.5 15.4 12 20 12 20z"/>',T('Santé','Health')],
 money:['<rect x="2.5" y="6" width="19" height="12" rx="2.5"/><circle cx="12" cy="12" r="2.8"/>',T('Argent','Money')],
 creative:['<path d="m12 3.5 2.5 5.2 5.7.8-4.1 4 1 5.7-5.1-2.7-5.1 2.7 1-5.7-4.1-4 5.7-.8z"/>',T('Créatif','Creative')],
 travel:['<path d="M12 21s-6.5-5.8-6.5-10.5a6.5 6.5 0 0 1 13 0C18.5 15.2 12 21 12 21z"/><circle cx="12" cy="10.5" r="2.3"/>',T('Voyage','Travel')],
 other:['<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="3.2"/>','']};
function pjBar(pg){if(!pg||!pg.of)return '';var v=Math.round(100*pg.done/pg.of);return '<div class="pjbar"><i><b style="width:'+Math.max(v?3:0,v)+'%"></b></i><span>'+v+' %</span></div>'}
function pjGrp(s){return s==='suggested'?'active':s==='cancelled'?'archived':s}
function pjSt(s){return {active:T('En cours','Active'),paused:T('En pause','Paused'),completed:T('Terminés','Completed'),archived:T('Archivés','Archived'),
 suggested:T('Idée de Kino','Kino’s idea'),cancelled:T('Annulé','Cancelled')}[s]||s}
function pjEur(v){return (Math.round(v*100)/100).toString().replace('.',EN?'.':',')+' €'}
function pjDate(t){try{return new Date(t*1000).toLocaleDateString(EN?'en-GB':'fr-FR',{day:'numeric',month:'short'})}catch(e){return ''}}
function pjBy(s){return s.by==='them'?T('par toi','by you'):s.by==='provider'?T('par un prestataire','by a provider'):T('par Kino','by Kino')}
function pjStep(p,s){var sub=[],lead='',k=s.sid||s.n,open=PJS===p.id+'.'+k;
 if(s.ui==='progress')lead=PJ_IC.progress;
 else if(s.ui==='awaiting')lead=s.status==='needs_yes'?(s.cost?T('Attend ton accord et le paiement','Waiting for your yes and payment'):T('Attend ton accord','Waiting for your yes')):(s.why||T('Attend une réponse','Waiting for an answer'));
 else if(s.ui==='blocked')lead=s.why||T('Pas encore possible','Not possible yet');
 else if(s.ui==='suggested')lead=T('Idée de Kino · pas encore convenu','Kino’s idea · not agreed yet');
 if(s.by==='them'&&s.ui!=='done'&&s.ui!=='cancelled')sub.push(T('à toi de jouer','your part'));
 else if(s.by==='provider'&&s.ui!=='done'&&s.ui!=='cancelled')sub.push(T('avec un prestataire','with a provider'));
 if(s.why&&s.ui!=='done'&&s.ui!=='blocked'&&s.ui!=='awaiting'&&s.ui!=='cancelled')sub.push(s.why);
 if(s.job)sub.push(T('travail ','job ')+(s.job.paid?T('payé ','paid ')+pjEur(s.job.eur):s.job.eur?pjEur(s.job.eur):T('gratuit','free'))+' · '+(s.job.status||''));
 else if(s.cost&&s.ui!=='done'&&s.ui!=='cancelled')sub.push(pjEur(s.cost.eur)+T(' · facultatif, rien n’est acheté',' · optional, nothing is bought'));
 if(s.due)sub.push((s.late?'⚠️ ':'')+T('pour le ','by ')+pjDate(s.due));
 if(s.ui==='done'&&s.ev)sub.push('✓ '+s.ev);
 var acts='';if(open){var A=[];
  if(s.ui==='suggested')A.push(['step_accept',T('D’accord','Yes, do it')]);
  if(s.ui!=='done'&&s.ui!=='cancelled')A.push(['step_done',T('C’est fait','It’s done')]);
  if(s.ui!=='cancelled'&&s.ui!=='done')A.push(['step_cancel',T('Pas nécessaire','Not needed')]);
  if(s.ui==='done'||s.ui==='cancelled')A.push(['step_reopen',T('Rouvrir','Reopen')]);
  A.push(['step_edit',T('Modifier','Edit')]);
  acts='<div class="pjsa">'+A.map(function(a){return '<button data-pj="'+a[0]+'" data-id="'+p.id+'" data-n="'+s.n+'" data-s="'+esc(s.sid||'')+'">'+a[1]+'</button>'}).join('')+'</div>'}
 return '<div class="pjst pj-'+s.ui+'"><button class="pjsr" data-pj="stepmenu" data-id="'+p.id+'" data-n="'+s.n+'" data-s="'+esc(s.sid||'')+'" aria-expanded="'+(open?'true':'false')+'"><span class="pjic">'+pjMark(s.ui)+'</span><span class="pjtx"><b>'+esc(s.step)+'</b>'+(lead?'<em>'+esc(lead)+'</em>':'')+(sub.length?'<small>'+sub.map(esc).join(' · ')+'</small>':'')+'</span></button>'+acts+'</div>'}
// 2026-12-10 (owner: "Kino's word must mean something"): what Kino promised, from the promise ledger - owed, running,
// waiting, blocked (and why), kept (with what proves it); nothing here is a button: his word is his to keep
var PJ_WM={kept:'done',progress:'progress',owed:'todo',awaiting:'awaiting',blocked:'blocked',failed:'cancelled',released:'cancelled'};
function pjWord(w){var sub=[],lead='';
 if(w.ui==='kept')lead=T('Tenu','Kept')+(w.proof?' · '+w.proof:'');
 else if(w.ui==='blocked')lead=w.free_back?T('En attente : mon aide gratuite reprend vers ','Waiting: my free help is back around ')+new Date(w.free_back*1000).toLocaleTimeString(EN?'en-GB':'fr-FR',{weekday:'short',hour:'2-digit',minute:'2-digit'}):(w.why||T('Pas encore possible · Kino cherche une autre voie','Not possible yet · Kino is finding another way'));
 else if(w.ui==='awaiting')lead=w.stage==='needs_yes'?T('Attend ton accord','Waiting for your yes'):T('Attend une réponse','Waiting for an answer');
 else if(w.ui==='progress')lead=T('Kino y travaille','Kino is on it');
 else if(w.ui==='failed')lead=T('Pas possible','Not possible')+(w.why?' · '+w.why:'');
 else if(w.ui==='released')lead=T('Plus nécessaire','No longer needed');
 else lead=T('Promis','Promised');
 if(w.due&&w.ui!=='kept'&&w.ui!=='failed'&&w.ui!=='released')sub.push((w.late?'⚠️ ':'')+T('pour le ','by ')+pjDate(w.due));
 sub.push(T('dit le ','said ')+pjDate(w.t));
 var u=PJ_WM[w.ui]||'todo';
 return '<div class="pjst pjw pj-'+u+'"><div class="pjsr"><span class="pjic">'+pjMark(u)+'</span><span class="pjtx"><b>'+esc(w.what)+'</b><em>'+esc(lead)+'</em><small>'+sub.map(esc).join(' · ')+'</small></span></div></div>'}
function pjWords(W,t){W=W||[];if(!W.length)return '';return '<div class="tsh">'+t+'</div><div class="pjlist pjwords">'+W.map(pjWord).join('')+'</div>'}
function pjCard(p){var o=PJO===p.id,pg=p.progress,sub=[],ar=PJ_AR[p.area]||PJ_AR.other,line=[];
 if(ar[1])line.push(ar[1]);if(pg&&pg.of)line.push(pg.done+T(' sur ',' of ')+pg.of+T(' faites',' completed'));else line.push(T('Kino prépare le plan','Kino is working out the plan'));
 if(p.state!=='active')sub.push(pjSt(p.state));
 if(p.due)sub.push((p.late?'⚠️ ':'')+T('échéance ','deadline ')+pjDate(p.due));
 if(p.money.agreed_eur)sub.push(pjEur(p.money.agreed_eur)+T(' payés',' paid'));
 var h='<div class="pjcard'+(o?' open':'')+(p.focus?' on':'')+'"><button class="pjhd" data-pj="toggle" data-id="'+p.id+'" aria-expanded="'+(o?'true':'false')+'">'+
  '<div class="pjtop"><span class="pjtile">'+I(ar[0])+'</span><span class="pjti"><b>'+esc(p.name)+'</b><small>'+esc(line.join(' · '))+'</small></span><span class="pjchev">'+I('<path d="m6 9 6 6 6-6"/>')+'</span></div>'+
  pjBar(pg)+
  (!o&&p.now&&p.now.length?'<p class="pjnow"><span>'+pjMark('progress')+'</span>'+esc(T('En ce moment : ','Now: ')+p.now[0])+'</p>':'')+
  (!o&&p.next?'<p class="pjnext"><span>→</span>'+esc(T('Ensuite : ','Next: ')+p.next.step)+' <em>'+esc(pjBy(p.next))+'</em></p>':'')+
  (sub.length?'<div class="pjmeta">'+sub.map(function(x){return '<span>'+esc(x)+'</span>'}).join('')+'</div>':'')+'</button>';
 if(o){h+='<div class="pjbody">';
  if(p.goal)h+='<div class="tsbox"><div class="tsk">'+T('L’objectif','The objective')+'</div><p>'+esc(p.goal)+'</p></div>';
  if(p.state==='suggested')h+='<div class="pjsug"><p>'+T('C’est une idée de Kino : rien ne démarre sans ton accord.','This is Kino’s idea: nothing starts without your yes.')+'</p><button class="tsb2" data-pj="accept" data-id="'+p.id+'">'+T('D’accord, on y va','Yes, let’s do it')+'</button></div>';
  var S=p.steps||[],live=S.filter(function(s){return s.ui!=='cancelled'}),gone=S.filter(function(s){return s.ui==='cancelled'});
  h+='<div class="tsh">'+T('Les étapes','The steps')+'</div><div class="pjlist">'+(live.length?live.map(function(s){return pjStep(p,s)}).join(''):'<p class="kn">'+T('Pas encore d’étapes.','No steps yet.')+'</p>')+'</div>';
  h+=pjWords(p.words,T('Ce que Kino a promis ici','What Kino promised here'));
  if(gone.length)h+='<details class="pjgone"><summary>'+T('Plus nécessaires','No longer needed')+' · '+gone.length+'</summary>'+gone.map(function(s){return pjStep(p,s)}).join('')+'</details>';
  h+='<button class="tslink" data-pj="add" data-id="'+p.id+'">+ '+T('Ajouter une étape','Add a step')+'</button>';
  if(p.ahead&&p.ahead.length)h+='<div class="tsh">'+T('Ce que Kino voit venir','What Kino sees coming')+'</div><div class="kgrp">'+p.ahead.map(function(a){return '<div class="kmem"><span>'+esc(a)+'</span></div>'}).join('')+'</div>';
  if(p.money.agreed_eur||p.money.suggested_eur)h+='<div class="tsh">'+T('L’argent','Money')+'</div><div class="pjmoney"><div><b>'+pjEur(p.money.agreed_eur)+'</b><small>'+T('convenu et payé','agreed and paid')+'</small></div><div><b>'+pjEur(p.money.suggested_eur)+'</b><small>'+T('possible plus tard · rien n’est acheté','possible later · nothing is bought')+'</small></div></div>';
  if(p.jobs&&p.jobs.length)h+='<div class="tsh">'+T('Travaux liés','Linked jobs')+'</div><div class="kgrp">'+p.jobs.map(function(m){return row('work',esc(m.title||m.id),esc((m.paid?T('payé · ','paid · '):'')+(m.status||'')),'jobs')}).join('')+'</div>';
  if(p.last_done)h+='<p class="kn">'+T('Dernier pas prouvé : ','Last proven step: ')+esc(p.last_done.step)+(p.last_done.t?' · '+dayOf(p.last_done.t).toLowerCase():'')+'</p>';
  if(p.state!=='archived'&&p.state!=='cancelled')h+='<button class="pjgo" data-pj="resume" data-id="'+p.id+'">'+T('Continuer avec Kino','Continue with Kino')+I('<path d="M5 12h14M13 6l6 6-6 6"/>')+'</button>';
  h+='<div class="tssw"><span><b>'+T('Kino peut relancer','Kino may follow up')+'</b><small>'+(p.follow?T('Il te dira quand quelque chose change','He tells you when something changes'):T('Seulement quand tu en parles','Only when you bring it up'))+'</small></span><button role="switch" aria-checked="'+(p.follow?'true':'false')+'" aria-label="'+T('Kino peut relancer','Kino may follow up')+'" data-pj="'+(p.follow?'follow_off':'follow_on')+'" data-id="'+p.id+'"><i></i></button></div>';
  h+='<div class="pjctl">'+
   (p.state==='paused'?'<button data-pj="resume_p" data-id="'+p.id+'">'+T('Reprendre','Resume')+'</button>':p.state==='active'||p.state==='suggested'?'<button data-pj="pause" data-id="'+p.id+'">'+T('Mettre en pause','Pause')+'</button>':'')+
   '<button data-pj="rename" data-id="'+p.id+'">'+T('Renommer','Rename')+'</button>'+
   (p.state==='archived'?'<button data-pj="unarchive" data-id="'+p.id+'">'+T('Désarchiver','Unarchive')+'</button>':'<button data-pj="archive" data-id="'+p.id+'">'+T('Archiver','Archive')+'</button>')+
   (p.state==='cancelled'?'<button data-pj="restore" data-id="'+p.id+'">'+T('Rétablir','Restore')+'</button>':'<button data-pj="cancel" data-id="'+p.id+'">'+T('Annuler le projet','Cancel project')+'</button>')+
   '<button data-pj="not_project" data-id="'+p.id+'">'+T('Ce n’est pas un projet','Not a project')+'</button></div>';
  h+='</div>'}
 return h+'</div>'}
function pjRender(b,soft){
 if(!soft){pjLoad().then(function(){b._e=0;if(STACK.indexOf('threads')>=0&&THV==='projects')pjRender(b,1)}).catch(function(){b._e=1;if(STACK.indexOf('threads')>=0&&THV==='projects')pjRender(b,1)})}
 var h='',N={active:0,paused:0,completed:0,archived:0};
 if(!PJ){h=b._e?err('threads'):sk(3)}
 else{var A=PJ.projects||[];A.forEach(function(p){N[pjGrp(p.state)]=(N[pjGrp(p.state)]||0)+1});
  var L=A.filter(function(p){return pjGrp(p.state)===PJF}),act=A.filter(function(p){return pjGrp(p.state)==='active'}),sd=0,sp=0;
  act.forEach(function(p){(p.steps||[]).forEach(function(s){if(s.ui==='done')sd++;else if(s.ui==='progress')sp++})});
  if(act.length&&PJF==='active')h+='<div class="pjsum"><div><b>'+act.length+'</b><small>'+(act.length>1?T('Projets','Projects'):T('Projet','Project'))+'</small></div><div><b>'+sd+'</b><small>'+T('Étapes faites','Steps done')+'</small></div><div><b>'+sp+'</b><small>'+T('En cours','In progress')+'</small></div></div>';
  if(PJF==='active'){var Wo=(PJ.words||[]).filter(function(w){return w.ui!=='released'&&!(w.exec&&(w.exec.type==='step'||(A.some(function(p){return (p.jobs||[]).some(function(j){return j.id===w.exec.id})}))))});
   h+=pjWords(Wo,T('Ce que Kino t’a promis','What Kino promised you'))}
  h+=L.map(pjCard).join('');
  if(!L.length)h+=empty('nodes',PJF==='active'?T('Aucun projet en cours. Quand tu me parles d’un vrai objectif (ouvrir un salon, déménager, un diplôme, lancer un produit…), je le reconnais et je l’organise ici tout seul. Tu n’as rien à gérer.','No project yet. When you tell me about a real objective (opening a salon, moving, a degree, launching a product…), I recognise it and organise it here on my own. Nothing for you to manage.'):T('Rien ici pour l’instant.','Nothing here yet.'));
  h+='<p class="kn">'+T('Une étape n’est cochée que quand c’est prouvé. Un prix affiché n’est jamais un achat : rien n’est payé sans ton accord.','A step is ticked only when it is proven. A price shown is never a purchase: nothing is paid without your yes.')+'</p>'}
 var chips='<div class="tschips">'+['active','paused','completed','archived'].map(function(s){return '<button class="tschip'+(PJF===s?' on':'')+'" data-pj="filter" data-f="'+s+'">'+pjSt(s)+(PJ&&N[s]?' · '+N[s]:'')+'</button>'}).join('')+'</div>';
 var y=b.scrollTop;
 b.innerHTML=pjSeg()+'<p class="tsintro">'+T('Ce que tu construis, et où ça en est. Kino organise, tu décides.','What you are building, and where it stands. Kino organises, you decide.')+'</p>'+chips+'<div class="kres">'+h+'</div>';
 if(soft)b.scrollTop=y}
function pjDo(b2,then){return post('kino_projects',b2).then(function(j){if(!j||!j.ok)throw 0;return then?then(j):pjLoad().then(function(){pjRender(body('threads'),1)})}).catch(function(){alert(T('Ça n’a pas marché, réessaie.','That did not work, try again.'))})}
function pjAct(x){var a=x.dataset.pj,id=x.dataset.id||'',n=+(x.dataset.n||0),sid=x.dataset.s||'',v,p=PJ&&(PJ.projects||[]).filter(function(q){return q.id===id})[0];
 if(a==='view'){THV=x.dataset.v;THD=null;R.threads();return}
 if(a==='filter'){PJF=x.dataset.f||'active';PJO='';pjRender(body('threads'),1);return}
 if(a==='toggle'){PJO=PJO===id?'':id;PJS='';pjRender(body('threads'),1);return}
 if(a==='stepmenu'){var sk_=id+'.'+(sid||n);PJS=PJS===sk_?'':sk_;pjRender(body('threads'),1);return}
 if(a==='resume'){pjDo({act:'focus',id:id},function(){closeAll();if(typeof tx!=='undefined'&&typeof send==='function'&&p){tx.value=T('On reprend le projet : ','Let us pick up the project: ')+p.name;send()}});return}
 if(a==='resume_p'){pjDo({act:'resume',id:id});return}
 if(a==='rename'){v=prompt(T('Nouveau nom :','New name:'),p&&p.name||'');if(v&&v.trim())pjDo({act:'rename',id:id,text:v.trim()});return}
 if(a==='add'){v=prompt(T('Quelle étape ajouter ?','Which step should be added?'));if(v&&v.trim())pjDo({act:'add',id:id,text:v.trim()});return}
 if(a==='step_edit'){var s=p&&(p.steps||[]).filter(function(q){return sid?q.sid===sid:q.n===n})[0];v=prompt(T('L’étape :','The step:'),s&&s.step||'');if(v&&v.trim())pjDo({act:'step_edit',id:id,n:n,sid:sid,text:v.trim()});return}
 if(a==='cancel'){if(!confirm(T('Annuler ce projet ? Kino arrête d’y travailler. Tu pourras le rétablir.','Cancel this project? Kino stops working on it. You can restore it.')))return}
 if(a==='not_project'){if(!confirm(T('Ce n’est pas un projet ? Il quitte cette liste, Kino s’en souvient comme d’un simple besoin.','Not a project? It leaves this list; Kino keeps it as a simple need.')))return;PJO=''}
 if(['pause','archive','unarchive','cancel','restore','follow_on','follow_off','accept','not_project','step_accept','step_done','step_cancel','step_reopen'].indexOf(a)>=0){PJS='';pjDo({act:a,id:id,n:n,sid:sid});return}}
function thSec(t,L,f){L=(L||[]).filter(Boolean);if(!L.length)return '';return '<div class="tsh">'+t+'</div><div class="kgrp">'+L.map(function(x){return '<div class="kmem"><span>'+(f?f(x):esc(x.text))+'</span></div>'}).join('')+'</div>'}
function thWho(x){return esc((x.who==='kino'?'Kino : ':x.who==='them'?T('Toi : ','You: '):'')+x.text)}
function thKinds(){return {news:['#6CB4FF',T('Nouvelle','News')],development:['#6CB4FF',T('Étape','Step')],milestone:['#3DDC97',T('Étape franchie','Milestone')],decision:['#3DDC97',T('Décision','Decision')],
 revised:['#F2A65A',T('Changement d’avis','Change of mind')],position:['#C79BFF',T('Avis','View')],question:['#C79BFF',T('Question','Question')],idea:['#F2D25A',T('Idée','Idea')],
 fact:['#9AA7B4',T('Fait','Fact')],next:['#3DDC97',T('À faire','Next')],stop:['#9AA7B4',T('Où on s’est arrêtés','Where we stopped')],discovery:['#F2D25A',T('Découverte','Discovery')],'new':['#9AA7B4',T('Début','Start')]}}
function thDetail(b,soft){if(!soft){THC=null;THM=0;THX=0;post('kino_threads',{act:'get',sid:THD.sid,kino:THD.kino?1:0}).then(function(j){THC=j&&j.ok?j:{bad:1};if(STACK.indexOf('threads')>=0)R.threads(1)}).catch(function(){THC={bad:1};if(STACK.indexOf('threads')>=0)R.threads(1)})}
 var k=THD.kino,top='<div class="tstop"><button class="tsic" data-th="back" aria-label="'+T('Retour','Back')+'">'+I('<path d="m15 6-6 6 6 6"/>')+'</button>'+(k?'':'<button class="tsic" data-th="menu" aria-label="'+T('Plus d’actions','More actions')+'" aria-expanded="'+(THM?'true':'false')+'">'+I('<circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/>')+'</button>')+'</div>';
 if(!THC){b.innerHTML=top+sk(5);return}if(THC.bad){b.innerHTML=top+err('threads');return}
 var C=THC.card||{},st=C.status,Hs=(THC.history||[]).filter(function(x){return x.kind!=='raised'&&x.kind!=='status'&&x.kind!=='forgotten'}).reverse(),h=top;
 if(THM&&!k)h+='<div class="tsmenu kgrp">'+
  '<button class="krow" data-th="rename">'+ic('type')+'<span class="kl">'+T('Renommer','Rename')+'</span></button>'+
  (st==='archived'?'<button class="krow" data-th="unarchive">'+ic('layers')+'<span class="kl">'+T('Désarchiver','Unarchive')+'</span></button>':'<button class="krow" data-th="archive">'+ic('layers')+'<span class="kl">'+T('Archiver','Archive')+'</span></button>')+
  '<button class="krow" data-th="merge">'+ic('nodes')+'<span class="kl">'+T('Fusionner avec un autre sujet','Merge with another subject')+'</span></button>'+
  '<button class="krow" data-th="split">'+ic('nodes')+'<span class="kl">'+T('Séparer en deux sujets','Split into two subjects')+'</span></button>'+
  '<button class="krow" data-th="export">'+ic('file')+'<span class="kl">'+T('Exporter','Export')+'</span></button>'+
  '<button class="krow" data-th="delete">'+ic('trash')+'<span class="kl">'+T('Effacer ce sujet','Erase this subject')+'</span></button></div>';
 h+='<div class="tsdh"><span class="tspill">'+esc((C.nature?C.nature+' · ':'')+thSt(st))+'</span><h3>'+esc(C.title||C.what||'')+'</h3><small>'+T('Commencé ','Started ')+String(dayOf(C.t0)).toLowerCase()+(Hs.length?' · '+Hs.length+T(' moments',' moments'):'')+'</small></div>';
 var sum=(C.stop&&C.stop.text)||C.what||'';
 h+='<div class="tsbox"><div class="tsk">'+T('Où ça en est','Where it stands')+'</div><p>'+esc(sum)+'</p>'+thBar(C.progress,1)+'</div>';
 if(!k)h+='<button class="tsgo" data-th="resume">'+ic('chat')+T('Continuer avec Kino','Continue with Kino')+'</button>';
 h+=thSec(T('Prochaines étapes','Next steps'),C.next)+thSec(T('Questions ouvertes','Open questions'),C.open,thWho);
 if(Hs.length){var sh=THX?Hs.slice(0,60):Hs.slice(0,4);h+='<div class="tsh">'+T('L’histoire','The story')+'</div><div class="tstl">'+sh.map(function(x){var m=thKinds()[x.kind]||['#9AA7B4',''];
   return '<div class="tsev"><i style="background:'+m[0]+'"></i><div><small style="color:'+m[0]+'">'+esc(dayOf(x.t)+(m[1]?' · '+m[1]:''))+'</small><span>'+thWho(x)+'</span></div>'+(k||!x.n?'':'<button data-th="efix" data-n="'+x.n+'" aria-label="'+T('Corriger','Correct')+'">✎</button><button data-th="edel" data-n="'+x.n+'" aria-label="'+T('Effacer','Erase')+'">✕</button>')+'</div>'}).join('')+'</div>'+
   (Hs.length>4&&!THX?'<button class="tslink" data-th="more">'+(Hs.length-4>1?T('Voir les '+(Hs.length-4)+' moments plus anciens','See the '+(Hs.length-4)+' older moments'):T('Voir le moment plus ancien','See the older moment'))+'</button>':'')}
 var deep=thSec(T('Ce qui est établi','What is established'),C.facts)+thSec(T('Positions','Positions'),C.positions,thWho)+thSec(T('Changements d’avis','Changes of mind'),C.revised,thWho)+thSec(T('Hypothèses (non établies)','Hypotheses (not established)'),C.hypotheses,thWho)+
  thSec(T('Non vérifié','Not verified'),C.unverified)+thSec(T('Contradictions','Contradictions'),C.contradictions)+thSec(T('Décisions','Decisions'),C.decisions,thWho)+thSec(T('Idées','Ideas'),C.ideas,thWho)+
  thSec(T('Découvertes','Discoveries'),C.discoveries)+thSec(T('Maîtrisé (tu l’as montré)','Mastered (you showed it)'),C.demonstrated)+thSec(T('Vu ensemble','Covered together'),C.discussed)+thSec(T('Erreurs à retenir','Mistakes to remember'),C.mistakes)+thSec(T('Sources','Sources'),C.sources);
 var M=C.missions||[];if(M.length)deep+='<div class="tsh">'+T('Travaux liés','Linked jobs')+'</div><div class="kgrp">'+M.map(function(m){return row('work',esc(m.title||m.id),esc(m.status||''),'jobs')}).join('')+'</div>';
 var Lk=THC.links||[];if(Lk.length)deep+='<div class="tsh">'+T('Sujets liés','Linked subjects')+'</div><div class="kgrp">'+Lk.map(function(l){return '<button class="krow" data-th="open" data-sid="'+esc(l.to)+'">'+ic('link')+'<span class="kl">'+esc(l.title||l.to)+'</span>'+ic('chev','kch')+'</button>'}).join('')+'</div>';
 if(deep)h+='<details class="tsdeep"><summary>'+T('Tout ce que Kino en sait','Everything Kino knows about it')+'</summary>'+deep+'</details>';
 if(!k){h+='<div class="tssw"><span><b>'+T('Kino peut en reparler','Kino may bring it up')+'</b><small>'+(C.proactive?T('Il prendra des nouvelles au bon moment','He will check in at the right moment'):T('Seulement quand tu en parles','Only when you bring it up'))+'</small></span><button role="switch" aria-checked="'+(C.proactive?'true':'false')+'" aria-label="'+T('Kino peut en reparler','Kino may bring it up')+'" data-th="pro"><i></i></button></div>'+
  '<div class="tsrow2"><button class="tsb2" data-th="correct">'+T('Corriger','Correct')+'</button>'+(st==='resolved'?'<button class="tsb2" data-th="reopen">'+T('Rouvrir','Reopen')+'</button>':'<button class="tsb2" data-th="resolve">'+T('C’est réglé','It’s settled')+'</button>')+'</div>'}
 else h+='<p class="kn">'+T('Tu vois ici seulement ce que Kino t’a dit à toi.','You only see here what Kino told you.')+'</p>';
 b.innerHTML=h}
function thDl(o,name){try{var a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(o,null,1)],{type:'application/json'}));a.download=name;document.body.appendChild(a);a.click();setTimeout(function(){a.remove()},500)}catch(e){}}
function thDo(b2,then){b2.sid=b2.sid||(THD&&THD.sid);return post('kino_threads',b2).then(function(j){if(!j||!j.ok)throw 0;return then?then(j):R.threads()}).catch(function(){alert(T('Ça n’a pas marché, réessaie.','That did not work, try again.'))})}
function thAct(x){var a=x.dataset.th,v;
 if(a==='filter'){THF=x.dataset.f||'active';if(THQ){THQ='';var si=document.querySelector('.tssearch input');if(si)si.value='';thLoad().then(function(){R.threads(1)}).catch(function(){});return}R.threads(1);return}
 if(a==='menu'){THM=!THM;R.threads(1);return}
 if(a==='more'){THX=1;R.threads(1);return}
 if(a==='open'||a==='kopen'){THD={sid:x.dataset.sid,kino:a==='kopen'};R.threads();return}
 if(a==='back'){THD=null;THC=null;R.threads();return}
 if(a==='new'){v=prompt(T('De quel sujet Kino doit-il suivre ?','What subject should Kino follow?'));if(v&&v.trim())thDo({act:'create',text:v.trim()},function(j){THD={sid:j.sid};R.threads()});return}
 if(a==='exportall'){thDo({act:'export',sid:''},function(j){thDl(j.export,'kino-threads.json')});return}
 if(a==='resume'){var C=THC&&THC.card||{};thDo({act:'focus'},function(){closeAll();THD=null;if(typeof tx!=='undefined'&&typeof send==='function'){tx.value=T('On reprend : ','Let us pick up: ')+(C.title||C.what||'');send()}});return}
 if(a==='rename'){v=prompt(T('Nouveau nom :','New name:'),THC&&THC.card&&THC.card.title||'');if(v&&v.trim())thDo({act:'rename',text:v.trim()});return}
 if(a==='correct'){v=prompt(T('De quoi s’agit-il vraiment ?','What is it really about?'),THC&&THC.card&&THC.card.what||'');if(v&&v.trim())thDo({act:'correct',text:v.trim()});return}
 if(a==='pro'){thDo({act:'proactive',on:!(THC&&THC.card&&THC.card.proactive)});return}
 if(['archive','unarchive','resolve','reopen'].indexOf(a)>=0){thDo({act:a});return}
 if(a==='export'){thDo({act:'export'},function(j){thDl(j.export,'kino-thread.json')});return}
 if(a==='delete'){if(!confirm(T('Kino oubliera tout ce sujet, son histoire comprise. Sûr ?','Kino will forget this whole subject, history included. Sure?')))return;thDo({act:'delete'},function(){THD=null;THC=null;TH=null;R.threads()});return}
 if(a==='efix'){v=prompt(T('Ce qui est vrai :','What is true:'));if(v&&v.trim())thDo({act:'fix_entry',n:+x.dataset.n,text:v.trim()});return}
 if(a==='edel'){if(confirm(T('Effacer cette ligne ?','Erase this line?')))thDo({act:'del_entry',n:+x.dataset.n});return}
 if(a==='merge'){var O=(TH&&TH.threads||[]).filter(function(t){return t.sid!==THD.sid});if(!O.length){alert(T('Aucun autre sujet.','No other subject.'));return}
  v=prompt(T('Fusionner avec lequel ? Tape son numéro :\n','Merge with which one? Type its number:\n')+O.map(function(t,i){return (i+1)+'. '+t.title}).join('\n'));var o=O[(+v||0)-1];
  if(o&&confirm(T('« '+o.title+' » rejoint ce sujet. Sûr ?','"'+o.title+'" joins this subject. Sure?')))thDo({act:'merge',other:o.sid});return}
 if(a==='split'){var Hs=(THC&&THC.history||[]).filter(function(h){return h.n&&h.kind!=='new'});if(!Hs.length)return;
  v=prompt(T('Quelles lignes partent dans un nouveau sujet ? Numéros séparés par des virgules :\n','Which lines go to a new subject? Numbers separated by commas:\n')+Hs.map(function(h,i){return (i+1)+'. '+h.text.slice(0,60)}).join('\n'));if(!v)return;
  var ns=v.split(/[^0-9]+/).map(function(s){return Hs[(+s||0)-1]}).filter(Boolean).map(function(h){return h.n});if(!ns.length)return;
  var nm=prompt(T('Nom du nouveau sujet :','Name of the new subject:'));if(nm&&nm.trim())thDo({act:'split',text:nm.trim(),entries:ns},function(j){THD={sid:j.sid};R.threads()});return}}
function kinoMade(){var M=(C&&C.msgs)||[];return {files:M.filter(function(m){return m.role==='file'}),imgs:M.filter(function(m){return m.role==='image'&&m.file}),docs:M.filter(function(m){return m.role==='doc'})}}
function imgUrl(m){return B+'chat_img?id='+encodeURIComponent(CID)+'&f='+encodeURIComponent(m.file)}
R.make=function(){var K=kinoMade(),h='';
 if(K.files.length)h+='<div class="kh">'+T('Ce que j’ai créé pour toi','What I made for you')+'</div>'+K.files.slice().reverse().map(function(f){return '<a class="krow" href="'+fileUrl(f.file)+'" target="_blank" rel="noopener">'+ic('file')+'<span class="kl">'+esc(f.name||'document')+'<small>Kino · '+dayOf(f.t)+'</small></span>'+ic('chev','kch')+'</a>'}).join('');
 else h+=empty('bulb',T('Rien encore. Un CV, une lettre, une affiche, un site : ce que je crée pour toi se range ici.','Nothing yet. A CV, a letter, a poster, a site: what I make for you is kept here.'));
 h+='<div class="kh">'+T('De son côté','On his side')+'</div><div class="kgrp">'+row('moments',T('Moments de Kino','Kino’s moments'),'','moments',T('ce que j’ai partagé cette semaine','what I shared this week'))+'</div>';
 body('make').innerHTML=h};
var RQ='';
R.res=function(soft){var K=kinoMade(),b=body('res'),q=RQ.toLowerCase(),ok=function(s){return !q||String(s||'').toLowerCase().indexOf(q)>=0};
 var links=[],seen={};((C&&C.msgs)||[]).forEach(function(m){if(m.role!=='ai'&&m.role!=='user')return;var r=String(m.text||'').match(/https?:\/\/[^\s<>"')]+/g);if(r)r.forEach(function(u){u=u.replace(/[.,;:!?]+$/,'');if(!seen[u]){seen[u]=1;links.push({u:u,t:m.t})}})});
 var F=K.files.filter(function(f){return ok(f.name)}),D=K.docs.filter(function(f){return ok(f.name)}),Lk=links.filter(function(l){return ok(l.u)}).slice(-30).reverse(),Im=q?[]:K.imgs;
 var h='';
 if(Im.length)h+='<div class="kh">'+T('Photos','Photos')+'</div><div class="kgrid">'+Im.slice(-18).reverse().map(function(m){var u=imgUrl(m);return '<a href="'+u+'" target="_blank" rel="noopener"><img src="'+u+'" loading="lazy" alt=""></a>'}).join('')+'</div>';
 if(F.length)h+='<div class="kh">'+T('Remis par Kino','Handed over by Kino')+'</div>'+F.slice().reverse().map(function(f){return '<a class="krow" href="'+fileUrl(f.file)+'" target="_blank" rel="noopener">'+ic('file')+'<span class="kl">'+esc(f.name||'document')+'<small>'+dayOf(f.t)+'</small></span>'+ic('chev','kch')+'</a>'}).join('');
 if(D.length)h+='<div class="kh">'+T('Tes documents','Your documents')+'</div>'+D.slice().reverse().map(function(f){return '<div class="krow">'+ic('file')+'<span class="kl">'+esc(f.name||'document')+'<small>'+dayOf(f.t)+'</small></span></div>'}).join('');
 if(Lk.length)h+='<div class="kh">'+T('Liens de votre discussion','Links from your conversation')+'</div>'+Lk.map(function(l){var d=l.u.replace(/^https?:\/\/(www\.)?/,'');return '<a class="krow" href="'+esc(l.u)+'" target="_blank" rel="noopener">'+ic('link')+'<span class="kl">'+esc(d.split('/')[0])+'<small>'+esc(d.slice(0,70))+'</small></span>'+ic('chev','kch')+'</a>'}).join('');
 if(!h)h=empty('layers',q?T('Rien ne correspond.','Nothing matches.'):T('Rien encore. Les photos, documents, livrables et liens de votre discussion se rangent ici.','Nothing yet. Photos, documents, deliverables and links from your conversation are kept here.'));
 if(soft){var z=b.querySelector('.kres');if(z){z.innerHTML=h;return}}
 b.innerHTML='<input class="ksearch" type="search" autocomplete="off" aria-label="'+T('Chercher','Search')+'" placeholder="'+T('Chercher un document ou un lien','Search a document or a link')+'" value="'+esc(RQ)+'"><div class="kres">'+h+'</div>';
 b.querySelector('.ksearch').oninput=function(){RQ=this.value.trim();R.res(1)}};
R.set=function(){var fs={'14px':T('Petit','Small'),'16px':T('Normal','Normal'),'18px':T('Grand','Large'),'20px':T('Très grand','Very large')}[lsg('kcFs','16px')]||'';
 body('set').innerHTML='<div class="kgrp">'+row('user',T('Kino et toi','Kino and you'),'','you')+row('bell','Notifications','','notif')+row('shield',T('Confidentialité','Privacy'),'','priv')+
  row('phone',T('Voix et appels','Voice and calls'),'','voice')+row('moon',T('Apparence','Appearance'),fs,'look')+'</div>'+
  '<div class="kgrp">'+row('globe',T('Langue','Language'),EN?'English':'Français','lang')+'</div>'+
  '<div class="kgrp">'+row('users',T('Groupes','Groups'),'','groups')+row('card',T('Mes commandes','My orders'),'','orders')+row('gift',T('Inviter un ami','Invite a friend'),'','invite')+(IOSI?row('phone',T('Installer sur l’iPhone','Install on iPhone'),'','ios'):'')+row('spark',T('Ce que Kino sait faire','What Kino can do'),'','tour')+'</div>'+
  (function(){var K=[media,groups,missions,gigSh,knowSh,starSh,lookSh,notifSh,momOpen,invite,clearChat],E=['💳','✨','🚪'],h='';
   MENU.forEach(function(m,i){if(K.indexOf(m[2])<0&&E.indexOf(m[0])<0)h+=row(m[0]==='🔍'?'search':'spark',esc(m[1]),'','x:'+i)});return h?'<div class="kgrp">'+h+'</div>':''})()+
  '<div class="kgrp">'+row('out',T('Me déconnecter','Sign out'),'','out')+'</div>'};
function sheet(h){shOpen(h);$('shc').onclick=null}
var ACT={learn:function(){open('learn')},jobs:function(){open('jobs')},star:function(){starSh()},moments:function(){momOpen()},orders:function(){ordOpen()},notif:function(){notifSh()},look:function(){lookSh()},
 groups:function(){closeAll();groups()},invite:function(){invite()},tour:function(){tourGo()},out:function(){try{localStorage.removeItem('kcLink')}catch(e){}location.href='/kinochat?out=1'},
 you:function(){sheet('<h3>'+T('Kino et toi','Kino and you')+'</h3><div class="kgrp">'+row('db',T('Ce que Kino sait de moi','What Kino knows about me'),'','mem')+row('work',T('Mes missions','My jobs'),'','jobs')+row('gift',T('Petites missions payées','Small paid tasks'),'','gigs')+'</div>');bind()},
 mem:function(){shClose();open('mem')},gigs:function(){gigSh()},
 priv:function(){sheet('<h3>'+T('Confidentialité','Privacy')+'</h3><p>'+T('Ce que tu me dis reste entre nous. Ma mémoire de toi n’est jamais montrée à quelqu’un d’autre, et ce que j’apprends de façon générale ne porte aucun nom.','What you tell me stays between us. My memory of you is never shown to anyone else, and what I learn in general carries no name.')+'</p><div class="kgrp">'+
  row('db',T('Voir, corriger ou effacer sa mémoire de moi','See, correct or erase his memory of me'),'','mem')+row('trash',T('Vider la discussion','Clear the conversation'),'','clear')+'</div>');bind()},
 clear:function(){shClose();clearChat()},
 voice:function(){sheet('<h3>'+T('Voix et appels','Voice and calls')+'</h3><div class="kgrp">'+row('phone',T('Appeler Kino','Call Kino'),'','call')+
  row('bell',T('Sons de l’appli','App sounds'),lsg('kcSnd','1')==='1'?T('activés','on'):T('coupés','off'),'snd')+'</div><p>'+T('Garde le doigt sur le micro pour un message vocal. Pour écouter une réponse : garde le doigt sur le message, puis « Écouter ».','Hold the microphone for a voice message. To hear a reply: hold the message, then “Listen”.')+'</p>');bind()},
 call:function(){shClose();closeAll();$('callb').click()},snd:function(){lss('kcSnd',lsg('kcSnd','1')==='1'?'0':'1');look();ACT.voice()},
 lang:function(){sheet('<h3>'+T('Langue','Language')+'</h3><div class="kseg"><button data-lg="fr"'+(EN?'':' class="on"')+'>Français</button><button data-lg="en"'+(EN?' class="on"':'')+'>English</button></div><p>'+
  T('Langue de l’appli. Moi, je te réponds dans la langue dans laquelle tu m’écris.','Language of the app. I answer in the language you write to me in.')+'</p>');
  $('shc').onclick=function(e){var x=e.target.closest('[data-lg]');if(!x)return;try{localStorage.setItem('owlLang',x.dataset.lg)}catch(_){}location.reload()}}};
function bind(){$('shc').onclick=function(e){var a=e.target.closest('[data-a]');if(a&&ACT[a.dataset.a])ACT[a.dataset.a]()}}
document.addEventListener('click',function(e){var p=e.target.closest('.kp');if(!p)return;var t=e.target,x;
 if((x=t.closest('[data-go]'))){var g=x.dataset.go;closeTop();if(g==='chat')closeAll();else open(g);return}
 if((x=t.closest('[data-tab]'))){TAB=x.dataset.tab;R.jobs(1);return}
 if((x=t.closest('[data-retry]'))){body(x.dataset.retry)._e=0;R[x.dataset.retry]();return}
 if((x=t.closest('[data-pj]'))){pjAct(x);return}
 if((x=t.closest('[data-th]'))){thAct(x);return}
 if((x=t.closest('[data-mk]'))){MEMK=x.dataset.mk||null;R.mem(1);return}
 if((x=t.closest('[data-kd]'))){if(!confirm(T('Kino oubliera cette information. Sûr ?','Kino will forget this. Sure?')))return;var k=MEMK;post('kino_mem',{kind:x.dataset.kd,i:+x.dataset.ki,act:'del'}).then(function(){return getJ('kino_data')}).then(function(D){MEM=D;MEMK=k;R.mem(1)}).catch(function(){toast(T('Hors ligne.','Offline.'))});return}
 if((x=t.closest('[data-kf]'))){var v=prompt(T('Ce qui est vrai :','What is true:'));if(!v||!v.trim())return;var k2=MEMK;post('kino_mem',{kind:x.dataset.kf,i:+x.dataset.ki,act:'fix',text:v.trim()}).then(function(){return getJ('kino_data')}).then(function(D){MEM=D;MEMK=k2;R.mem(1)}).catch(function(){toast(T('Hors ligne.','Offline.'))});return}
 if((x=t.closest('[data-a]'))){var a=x.dataset.a;if(a.indexOf('mk:')===0){MEMK=a.slice(3);R.mem(1)}else if(a.indexOf('x:')===0){var mi=MENU[+a.slice(2)];closeAll();if(mi)mi[2]()}else if(ACT[a])ACT[a]()}});
// his real activity also moves the small sphere: asked when the page is looked at, never more than once a minute
function beat(){if(document.visibilityState!=='visible'||GID||!CID)return;ask(['now']).then(orbs).catch(function(){})}
setTimeout(beat,2500);setInterval(beat,60000);orbs();
// he opens a part of the screen himself (#ecran -> m.ui on his message, ids = kino_face.SCREEN): once, only for his newest
// message, only while it is fresh - a reload or an old conversation never throws a panel at the person
function show(t){if(t==='chat'){closeAll();return true}if(t==='att'){closeAll();if(!$('atm').classList.contains('on'))$('att').click();return true}
 if(t==='learn'&&!ADMIN)return false;if(t==='nav'||TITLES[t]){open(t);return true}return false}
function lead(){if(GID||!C||!C.msgs||!C.msgs.length||C.status==='thinking')return;var m=C.msgs[C.msgs.length-1];if(!m||m.role!=='ai'||!m.ui)return;
 var t=+m.t||0,ts=t>1e12?t/1000:t;if(String(t)===lsg('kcUiT','')||Date.now()/1000-ts>180)return;try{localStorage.setItem('kcUiT',String(t))}catch(e){}
 setTimeout(function(){try{show(m.ui)}catch(e){}},1100)}
// 2026-12-08 (owner's picture: "redesign that same card to look like this"): the job sheet card, new look. Every line is a
// real field of the job: the title (or what they asked), a state pill, when it starts / the next point, a ring only when
// there is something true to count (a written plan, or not started = 0), the next planned step, live words while he works.
function jhm(t){var d=new Date(t*1000);return ('0'+d.getHours()).slice(-2)+':'+('0'+d.getMinutes()).slice(-2)}
function jday(t){var d=new Date(t*1000),n=new Date(),m=new Date(n.getFullYear(),n.getMonth(),n.getDate()+1);
 return d.toDateString()===n.toDateString()?T('aujourd’hui','today'):(d.toDateString()===m.toDateString()?T('demain','tomorrow'):d.toLocaleDateString(EN?'en-GB':'fr-FR',{weekday:'long'}))}
function ring(p){var r=26,c=2*Math.PI*r;return '<div class="jring"><svg viewBox="0 0 64 64"><circle cx="32" cy="32" r="'+r+'"/>'+(p>0?'<circle class="v" cx="32" cy="32" r="'+r+'" stroke-dasharray="'+(c*p/100).toFixed(1)+' '+c.toFixed(1)+'"/>':'')+'</svg><b>'+p+' %</b></div>'}
var _jobCards=jobCards;
// 2026-12-16 (owner: "more professional, modern, premium - line crossing on done items and green ticks, some moving light
// along the current task, such that the user is fully informed and doesn't even need to ask Kino"): every line is still a
// real field of the job - the steps he wrote (done = ticked and crossed, the current one lit), what he is doing this minute,
// the last thing he told them about it (words already in their chat), when he began, the time he promised, the next point.
function jdur(s){s=Math.max(0,s|0);var h=Math.floor(s/3600),m=Math.floor(s%3600/60);return h?(h+' h'+(m?' '+('0'+m).slice(-2):'')):(Math.max(1,m)+' min')}
function jwhen(t){return jday(t)+' · '+jhm(t)}
jobCards=function(){try{
 var dg=C.doing&&C.doing.text?C.doing:null,out='',now=Date.now()/1000;
 var J=(C.jobs||[]).slice().sort(function(a,b){var ra=(a.status==='done'?2:0)-(dg&&dg.mid===a.id?1:0),rb=(b.status==='done'?2:0)-(dg&&dg.mid===b.id?1:0);return ra-rb||b.t-a.t});
 if(dg&&!J.some(function(j){return j.id===dg.mid}))J=[{id:dg.mid,title:dg.title||'',what:dg.what||'',plan:dg.plan||[],step:dg.jstep||0,stage:'',eta:0,t:dg.since||dg.t}].concat(J);   // 12-18 (owner: "which request?"): the server names it
 J=J.filter(function(j){return j.status!=='done'||now-(j.end||j.t||0)<86400});   // 2026-12-17 (owner tapped a live search and got Sunday's finished job): the live work comes first, finished jobs older than a day leave the panel
 J.forEach(function(j){
  var live=dg&&dg.mid===j.id,done=j.status==='done',wait=!done&&!live&&j.status==='waiting',fresh=!live&&!done&&!wait&&(j.new||j.started===false),soon=j.eta&&j.eta>now+120;
  var P=j.plan||[],st=done?P.length:Math.min(j.step||0,P.length),title=j.title||j.what||T('Ta demande','Your request');
  var pill=done?['ok',ic('check'),T('Terminée','Finished')]:live?['live','<i class="dot"></i>',T('En direct','Live')]:
   wait?['wt',ic('chat'),T('J’attends ta réponse','Waiting for you')]:
   j.watch?['',ic('bell'),T('Je veille','Keeping watch')]:fresh&&soon?['',ic('clock'),T('Planifiée','Planned')]:['',ic('pulse'),T('En cours','In progress')];
  var h='<div class="dg kjc'+(live?' on':'')+(done?' dn':'')+(wait?' wt':'')+'"><div class="jh"><span class="jt2">'+ic(done?'check':(live?'spark':(wait?'chat':'work')))+'</span><div class="jhx"><b>'+esc(title)+'</b>'+
   '<span class="jp '+pill[0]+'">'+pill[1]+pill[2]+'</span></div></div>';
  // the facts line: when it began, how long, the time he promised, the next point
  var F=[];
  if(done&&j.end){F.push([ic('check'),T('Terminée ','Finished ')+jwhen(j.end)]);if(j.start&&j.end>j.start)F.push([ic('clock'),T('en ','in ')+jdur(j.end-j.start)])}
  else{
   if(live){var mn=Math.max(0,Math.floor((now-(dg.since||dg.t))/60));F.push([ic('pulse'),T('Je travaille dessus','Working on it')+(mn?' · '+mn+' min':'')])}
   else if(soon)F.push([ic('clock'),(fresh?T('Débute ','Starts '):T('Prochain point ','Next update '))+jwhen(j.eta)]);
   if(j.start)F.push([ic('spark'),T('Commencée ','Started ')+jwhen(j.start)]);
   if(j.by&&j.by>now-86400)F.push([ic('bell'),(j.by<now?T('Promis pour ','Promised for '):T('Promis pour ','Promised by '))+jwhen(j.by),j.by<now?'late':'']);
  }
  if(F.length)h+='<div class="jw">'+F.map(function(f){return '<span class="jf2'+(f[2]?' '+f[2]:'')+'">'+f[0]+'<span>'+f[1]+'</span></span>'}).join('')+'</div>';
  if(!done){
   var pct=P.length?Math.round(100*st/P.length):(fresh?0:null),run=!wait&&!fresh;
   // 12-18 (owner: "in progress - we don't even know how far"): while he works, the label is the step he is on, never a stale stage
   var stg=(live&&P[st])?P[st]:j.stage||(fresh?T('Pas encore commencée','Not started yet'):(wait?T('En pause, j’attends ta réponse','Paused, waiting for your answer'):T('En cours','In progress')));
   h+='<div class="jg">'+(pct!==null?ring(pct):'')+'<div class="jgx"><span class="jst">'+esc(stg)+'</span>'+
    (P.length?'<span class="jsn">'+T('Étape ','Step ')+Math.min(st+1,P.length)+T(' sur ',' of ')+P.length+'</span>':'')+
    (pct!==null?'<div class="jb'+(run?' run':'')+'"><s style="width:'+Math.max(pct,run?6:0)+'%"></s></div>':'')+'</div></div>';   // no plan = no bar: a full bar that measures nothing said 'almost done'
  }
  // the steps: done = green tick + crossed out, the current one lit with a moving light, the rest waiting
  if(P.length>1||(done&&P.length)){
   h+='<ol class="jtl">'+P.map(function(p,i){var k=i<st?'d':(i===st&&!done?'n':'w');
    return '<li class="'+k+(k==='n'&&run?' run':'')+'"><i class="jnd">'+(k==='d'?'<svg viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>':'')+'</i><div class="jtx"><span>'+esc(p)+'</span>'+
     (k==='n'&&live&&dg.text?'<em><b>'+esc(dg.icon||'✨')+'</b>'+esc(dg.text)+'<i class="cur"></i></em>':'')+'</div></li>'}).join('')+'</ol>';
  }
  // no written plan: the minute's work in its own lit line
  if(!done&&P.length<=1&&live)h+='<div class="jn run">'+ic('spark')+'<div class="jnx"><b>'+T('En ce moment','Right now')+'</b><span>'+esc(dg.text)+'</span></div></div>';
  else if(!done&&!live&&!wait&&P[st]&&P.length<=1)h+='<div class="jn">'+ic('pulse')+'<div class="jnx"><b>'+T('Prochaine étape','Next step')+'</b><span>'+esc(P[st])+'</span></div></div>';
  // 12-18 (owner: "nothing named in progress, crossed done"): what he has already done on it this sitting, ticked and crossed
  if(live&&(dg.trail||[]).length)h+='<div class="jnx" style="margin:10px 0 4px"><b>'+T('Déjà fait','Already done')+'</b></div><ol class="jtl">'+dg.trail.slice().reverse().map(function(t){return '<li class="d"><i class="jnd"><svg viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></i><div class="jtx"><span>'+esc(t)+'</span></div></li>'}).join('')+'</ol>';
  // the last thing he told them about this job, word for word, with its time
  if(j.news&&j.news.text)h+='<div class="jnews'+(wait?' wt':'')+'"><div class="jnh">'+ic('chat')+'<b>'+(wait?T('Ma question','My question'):T('Mon dernier mot','My last update'))+'</b><span>'+jwhen(j.news.t)+'</span></div><p>'+esc(j.news.text)+'</p></div>';
  out+=h+jobOrder(j)+'</div>'});
 var _on={};J.forEach(function(j){if(j.order)_on[j.order.ref]=1});
 (C.orders||[]).forEach(function(o){if(o.status!=='waiting'||_on[o.ref])return;out+='<div class="dg kjc"><div class="jh"><div class="jhx"><b>'+esc(o.what||'')+'</b></div></div>'+jobOrder({order:o})+'</div>'});
 return out}catch(e){return _jobCards()}};
var _jobOpen=jobOpen;
jobOpen=function(){_jobOpen();try{var h=document.querySelector('#shc h3');if(h&&!h.nextElementSibling.classList.contains('jsub')){var dg0=C.doing&&C.doing.text?C.doing:null,n=(C.jobs||[]).filter(function(j){return j.status!=='done'}).length+(dg0&&!(C.jobs||[]).some(function(j){return j.id===dg0.mid})?1:0);
 h.insertAdjacentHTML('afterend','<div class="jsub">'+(n>1?T('Détail de tes '+n+' missions en cours','Your '+n+' jobs in progress'):n===1?T('Détail de ta mission en cours','Your job in progress'):T('Terminé récemment','Finished recently'))+'</div>')}}catch(e){}};
// 2026-12-09 (owner: "a version for iPhones... download, install, boom"): Apple allows no install file outside the store, so
// the honest path is Safari's "Add to Home Screen". The guide shows only on an iPhone/iPad that has not done it yet. The home
// screen app keeps its own storage apart from Safari, so its icon must open this person's own chat link, not the sign-in page.
var IOS=/iPhone|iPad|iPod/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
var IOSI=!!window.KC&&IOS&&!(navigator.standalone===true||matchMedia('(display-mode: standalone)').matches);
if(IOSI&&/^\/[A-Za-z0-9_-]+\/kinochat$/.test(location.pathname)){try{var _mf=document.querySelector('link[rel=manifest]');if(_mf)_mf.href='/kinochat.webmanifest?s='+encodeURIComponent(location.pathname)}catch(e){}}
function iosSh(){var sf=!/CriOS|FxiOS|EdgiOS/.test(navigator.userAgent),sv=function(d){return '<svg class="k" viewBox="0 0 24 24"><path d="'+d+'"/></svg>'};
 sheet('<h3>'+T('Kino sur ton iPhone','Kino on your iPhone')+'</h3><p>'+T('Une icône sur ton écran d’accueil, comme une appli : Kino s’ouvre en plein écran, sans barre de navigateur.','An icon on your home screen, like an app: Kino opens full screen, with no browser bar.')+'</p>'+
 '<ol class="kios"><li><span>'+sv('M4 12v7a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7M16 6l-4-4-4 4M12 2v14')+'</span><div>'+(sf?T('Dans Safari, touche le bouton <b>Partager</b> (en bas de l’écran ; sur les iPhone récents, il est dans le menu <b>•••</b>)','In Safari, tap the <b>Share</b> button (bottom of the screen; on recent iPhones it sits in the <b>•••</b> menu)'):T('Touche le bouton <b>Partager</b> de ton navigateur','Tap your browser’s <b>Share</b> button'))+'</div></li>'+
 '<li><span>'+sv('M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM12 8v8M8 12h8')+'</span><div>'+T('Choisis <b>Sur l’écran d’accueil</b> (fais défiler la liste si besoin)','Choose <b>Add to Home Screen</b> (scroll the list if needed)')+'</div></li>'+
 '<li><span>'+ic('check')+'</span><div>'+T('Touche <b>Ajouter</b>. C’est fait : ouvre Kino depuis son icône.','Tap <b>Add</b>. Done: open Kino from his icon.')+'</div></li></ol>'+
 '<p class="kiosn">'+T('Pour recevoir ses messages en notification : iPhone à jour (iOS 16.4 ou plus), puis ouvre Kino depuis l’icône et accepte les notifications.','To get his messages as notifications: an up-to-date iPhone (iOS 16.4 or later), then open Kino from the icon and allow notifications.')+'</p>')}
if(IOSI){ACT.ios=iosSh;
 try{var _n=+(localStorage.getItem('kcIosN')||0)+1;localStorage.setItem('kcIosN',_n);
  if(_n>=2&&!localStorage.getItem('kcIosTip'))setTimeout(function tip(){var sh=$('sh'),t=document.activeElement;
   if((sh&&sh.classList.contains('on'))||(t&&/TEXTAREA|INPUT/.test(t.tagName))||STACK.length){setTimeout(tip,30000);return}
   localStorage.setItem('kcIosTip','1');iosSh()},25000)}catch(e){}}
window.KUI={open:open,close:closeAll,state:state,show:show};
})();
