(function(){var now=Date.now()/1000,D=86400;
function st(n,step,ui,o){return Object.assign({n:n,step:step,ui:ui,by:'kino',status:ui==='awaiting'?'needs_yes':ui},o||{})}
var P=[{id:'b1',area:'business',name:'Ouvrir le salon de coiffure',goal:'Ouvrir un petit salon à Lyon avant l’été',state:'active',follow:true,focus:false,
 progress:{done:2,of:6},now:['Kino compare trois locaux proposés'],next:{step:'Créer le site vitrine',by:'kino'},due:now+40*D,due_src:'they said',late:false,
 ahead:['Le bail commercial demande souvent 3 mois de dépôt : prévoir la trésorerie','Les salons voisins ferment le lundi : une ouverture le lundi peut attirer du monde'],
 money:{agreed_eur:0,suggested_eur:78.99},jobs:[],last_done:{step:'Choisir le nom du salon',t:now-2*D},
 steps:[st(1,'Choisir le nom du salon','done',{by:'them',ev:'tu as dit que c’est fait'}),st(2,'Faire le budget de départ','done',{ev:'tableau partagé dans la conversation'}),
  st(3,'Comparer les locaux disponibles','progress'),st(4,'Créer le site vitrine','awaiting',{cost:{eur:59}}),st(5,'Réserver le nom de domaine','awaiting',{cost:{eur:19.99}}),
  st(6,'Préparer le dossier de la banque','suggested'),st(7,'Imprimer des flyers','cancelled',{why:'no longer needed'})]},
 {id:'b2',area:'home',name:'Déménager à Bordeaux',goal:'Être installé à Bordeaux fin janvier',state:'active',follow:false,progress:{done:1,of:4},now:[],
 next:{step:'Attendre la réponse du propriétaire',by:'them'},due:now-1*D,late:true,ahead:[],money:{agreed_eur:0,suggested_eur:0},jobs:[],
 steps:[st(1,'Trier les affaires','done',{by:'them'}),st(2,'Attendre la réponse du propriétaire','awaiting',{status:'waiting',why:'le propriétaire doit répondre',by:'them'}),
  st(3,'Réserver le camion','blocked',{why:'pas de réservation possible par Kino : autre chemin = te donner trois loueurs'}),st(4,'Changer l’adresse partout','todo',{by:'them'})]},
 {id:'b3',area:'education',name:'Apprendre l’espagnol',goal:'Tenir une conversation simple',state:'paused',follow:true,progress:{done:0,of:3},now:[],next:null,money:{agreed_eur:0,suggested_eur:0},jobs:[],steps:[]}];
var of=window.fetch;window.fetch=function(u,o){if(String(u).indexOf('kino_projects')>=0){
 var b={};try{b=JSON.parse(o.body)}catch(e){};return Promise.resolve(new Response(JSON.stringify({ok:true,projects:P}),{headers:{'Content-Type':'application/json'}}))}return of.apply(this,arguments)}})();
