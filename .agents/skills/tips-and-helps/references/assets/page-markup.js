/* Markup and Hungarian copy of every storefront page in this look.
   Reference only: the shop keeps its own data, routing, cart and checkout logic.
   Reproduce the element structure, class names and visible text.
   The emblem `mark`, counterArt, door, paperTie, shopSign and the scenery come from scenery.js. */
'use strict';
const products = JSON.parse(document.getElementById('catalogue').textContent);
const main = document.getElementById('main');
const popup = document.getElementById('popup');
const esc = value => String(value ?? '').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = value => new Intl.NumberFormat('hu-HU').format(value)+' Ft';
const uniq = values => [...new Set(values)];
const arr = (p,key) => p.getAll(key);
const key = 'mibolt.karacsonyi-korzo.v1';
function readStore(storage, item, fallback) {try{return JSON.parse(storage.getItem(item)) ?? fallback}catch{return fallback}}
let cart = readStore(localStorage,key+'.cart',{}), draft = readStore(sessionStorage,key+'.checkout',{}), order=readStore(sessionStorage,key+'.receipt',null);
const byVariant = new Map(products.flatMap(p=>p.variants.map(v=>[v.id,{p,v}])));
let route='', query=new URLSearchParams(), activeProduct, activeVariant, buyQty=1, filtersOpen=false, menu='', timer, motionPaused=false;
const selectedCards = new Map();
const icons = {bag:'<path d="M5 7h14l1 14H4zM8 8V6a4 4 0 0 1 8 0v2"/>',user:'<circle cx="12" cy="8" r="4"/><path d="M4 21c0-8 16-8 16 0"/>',search:'<circle cx="10" cy="10" r="6.5"/><path d="m15 15 5 5"/>',menu:'<path d="M3 6h18M3 12h18M3 18h18"/>',filter:'<path d="M3 7h10m4 0h4M3 17h4m4 0h10"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',pause:'<path d="M8 5v14M16 5v14"/>',play:'<path d="m7 4 13 8-13 8z"/>'};
const icon = id=>`<svg aria-hidden="true" class="icon" viewBox="0 0 24 24">${icons[id]}</svg>`;
const logo = `<a class="brand" href="#/" aria-label="MiBolt főoldal">${mark}MiBolt</a>`;
const saleRoute='/telefonok?activePromotion=true';
const arrow='<span aria-hidden="true" class="arrow">→</span>';
function buttonLink(path,label,kind=''){return `<a class="btn ${kind}" href="#${path}">${label} ${arrow}</a>`;}
const pathFor=(p,v)=>'/telefonok/'+p.slug+'?variant='+encodeURIComponent(v.id);
const sale = v => !!v.offer;
const priceOf = v => v.priceHuf-(sale(v)?20000:0);
const colorOf=(p,v)=>p.colors.find(c=>c.code===v.colorCode);
const photo=(p,v)=>colorOf(p,v).image;
function price(v){return `<span class="price"><b>${money(priceOf(v))}</b>${sale(v)?`<del aria-label="Korábbi ár">${money(v.priceHuf)}</del>`:''}</span>`;}
function saleLabel(v){return sale(v)?'<span class="sale-note">−20 000 Ft</span>':'';}
const cartRows=()=>Object.entries(cart).filter(([id,n])=>byVariant.has(id)&&n>0).map(([id,n])=>({...byVariant.get(id),n}));
const count=()=>cartRows().reduce((s,r)=>s+r.n,0);
const subtotal=()=>cartRows().reduce((s,r)=>s+r.n*priceOf(r.v),0);
function fee(shipping){return subtotal()>=30000?0:shipping==='pickup_point'?990:1490;}
function writeCart(){localStorage.setItem(key+'.cart',JSON.stringify(cart));}
function saveDraft(){sessionStorage.setItem(key+'.checkout',JSON.stringify(draft));}
function notify(message){document.getElementById('notice').textContent=message;clearTimeout(timer);timer=setTimeout(()=>document.getElementById('notice').textContent='',2800);}
function navigate(path){if(location.hash.slice(1)===path) render();else location.hash=path;}
function header(){
  const head=document.getElementById('header'), foot=document.getElementById('footer');
  head.hidden=route==='/belepes';
  head.innerHTML=`<div class="wrap top">${logo}<nav aria-label="Fő navigáció"><a href="#/telefonok">Telefonok</a><a href="#${saleRoute}">Karácsonyi ajánlatok</a></nav>
  <div class="top-actions"><button type="button" aria-label="Keresés" aria-expanded="${menu==='search'}" data-action="search">${icon('search')}</button>
  <a class="signlink" href="#/belepes">${icon('user')}Belépés</a><a href="#/kosar" aria-label="Kosár, ${count()} tétel">${icon('bag')}<span class="action-label">Kosár</span><span class="basket-number">${count()}</span></a>
  <button class="menu-btn" type="button" aria-label="Menü" aria-expanded="${menu==='nav'}" data-action="menu">${icon('menu')}</button></div></div>
  ${menu==='nav'?`<nav class="drop" aria-label="Mobil navigáció"><a href="#/">Főoldal</a><a href="#/telefonok">Telefonok</a><a href="#${saleRoute}">Karácsonyi ajánlatok</a><a href="#/belepes">Belépés</a></nav>`:menu==='search'?`<div class="drop"><form id="searchform"><input name="q" type="search" aria-label="Telefon keresése" placeholder="Melyik telefont keresed?" value="${esc(query.get('q'))}"><button class="btn gold">Keresés</button></form></div>`:''}`;
  foot.innerHTML=`<div class="wrap">${logo}<small>Demóáruház · A rendelés és a fizetés szimulált.</small><button class="textlink" data-action="motion" aria-pressed="${motionPaused}">${icon(motionPaused?'play':'pause')} ${motionPaused?'Mozgás indítása':'Mozgás szüneteltetése'}</button></div>`;
}
function crumb(items){return `<nav aria-label="Morzsanavigáció" class="crumb"><a href="#/">Főoldal</a>${items.map(([label,path])=>`<span aria-hidden="true">/</span>${path?`<a href="#${path}">${esc(label)}</a>`:`<span>${esc(label)}</span>`}`).join('')}</nav>`;}
function displayWindow(p,v,index,product=false){
  const content=`${roomArt(index)}<img class="device" src="${photo(p,v)}" alt="${esc(p.name+' '+colorOf(p,v).name)}"><span class="glass"></span>`;
  return product?`<button type="button" class="window product-figure" aria-label="Termékfotó nagyítása" data-action="zoom">${content}</button>`:`<a class="window" href="#${pathFor(p,v)}" aria-label="${esc(p.name+' '+v.storageGb+' GB, részletek')}">${content}</a>`;
}
function productCard(p,choices,index){
  const cardKey=p.slug+choices[0].storageGb;
  const v=choices.find(a=>a.id===selectedCards.get(cardKey)) || choices.find(sale) || choices[0];
  return `<article class="card" data-key="${cardKey}">${displayWindow(p,v,index)}
  <div class="plaque"><span>${esc(p.brand)} · ${v.storageGb} GB</span>${saleLabel(v)}</div>
  <h3><a href="#${pathFor(p,v)}">${esc(p.name)}</a></h3>${price(v)}
  <div class="card-bottom"><div class="swatches" aria-label="Színválasztás">${choices.map(other=>{const c=colorOf(p,other);return `<button type="button" class="swatch" style="--sw:${c.swatchHex}" data-card-variant="${other.id}" aria-label="${esc(p.name+', '+c.name)}" aria-pressed="${v===other}" title="${esc(c.name)}"><i></i></button>`;}).join('')}</div><a class="textlink" href="#${pathFor(p,v)}">Részletek ↗</a></div></article>`;
}
function home(){
  return `<section class="hero"><div class="wrap hero-copy"><div class="eyebrow">Budapest · Adventi kirakatok</div><h1>Karácsonyi<span>korzó.</span></h1><p>Húszezer forint kedvezmény a kivilágított kirakatok három ajánlatára.</p>${buttonLink(saleRoute,'Megnézem az ajánlatokat','gold')}</div><svg class="hero-corner" viewBox="0 0 185 300" preserveAspectRatio="xMinYMax slice" aria-hidden="true">${prop('tree',-9,303,1.65)}${prop('parcel',38,279,.95,4)}${prop('parcel',70,296,.75,-5)}</svg>${streetScene()}${starLantern()}${canopy()}<span class="hero-meta">Budapest &nbsp; / &nbsp; decemberi fények</span></section><div class="ruler" aria-hidden="true"></div>
  <div class="wrap"><div class="section-title"><div><h2>Karácsonyi kirakatok</h2><p>Három készülék, egyenként 20 000 Ft kedvezménnyel.</p></div><a class="textlink" href="#/telefonok">Összes telefon ↗</a></div>
  <section class="gallery home-gallery" aria-label="Karácsonyi ajánlatok">${products.filter(p=>p.variants.some(sale)).map((p,i)=>productCard(p,p.variants.filter(sale),i)).join('')}</section>
  <svg class="aisle-crest" viewBox="0 0 480 42" aria-hidden="true"><path d="M0 19h196m88 0h196" stroke="#bb965d"/>${prop('bough',188,18,.65,-8)}<g transform="translate(292 18) scale(-1 1)">${prop('bough',0,0,.65,-8)}</g>${prop('bow',240,10,.52)}</svg>
  <div class="section-title"><h2>Kiemelt telefonok</h2>${buttonLink('/telefonok?featured=true','Mindet mutasd','ghost small')}</div><section class="gallery" aria-label="Kiemelt termékek">${products.filter(p=>p.featured).slice(0,6).map((p,i)=>productCard(p,p.variants.filter(v=>v.storageGb===p.variants[0].storageGb),i)).join('')}</section>
  <section class="guide"><h2>Hogyan működik a demó?</h2><ol><li>Válassz egy készüléket.</li><li>Tedd a kosárba.</li><li>Próbáld ki a demórendelést.</li></ol></section></div>`;
}
const sorts={recommended:'Ajánlott',newest:'Legújabb',oldest:'Legrégebbi',popularity:'Népszerűség',price_asc:'Ár szerint növekvő',price_desc:'Ár szerint csökkenő',name_asc:'Név szerint A–Z',name_desc:'Név szerint Z–A'};
function matches(p){
  const q=(query.get('q')||'').trim().toLocaleLowerCase('hu');
  const brands=arr(query,'brand').map(s=>s.toLowerCase());
  if(q&&![p.brand,p.name,...p.highlights,p.description].join(' ').toLocaleLowerCase('hu').normalize('NFC').includes(q.normalize('NFC')) || brands.length&&!brands.includes(p.brand.toLowerCase()) || query.get('is5g')==='true'&&!p.is5g || query.get('featured')==='true'&&!p.featured)return [];
  const colors=arr(query,'color'), storage=arr(query,'storageGb');
  return p.variants.filter(v=>(!colors.length||colors.includes(v.colorCode))&&(!storage.length||storage.includes(String(v.storageGb)))&&(!query.get('minPrice')||priceOf(v)>=Number(query.get('minPrice')))&&(!query.get('maxPrice')||priceOf(v)<=Number(query.get('maxPrice')))&&(query.get('inStock')!=='true'||v.stock>0)&&(query.get('activePromotion')!=='true'||sale(v)));
}
const options=(entries,selected)=>entries.map(([value,title])=>`<option value="${esc(value)}" ${String(value)===String(selected)?'selected':''}>${esc(title)}</option>`).join('');
function filterForm(){
  const pick=(name,label,list)=>`<fieldset class="facet"><legend>${label}</legend><details><summary>${arr(query,name).length?'Kiválasztva: '+arr(query,name).length:'Választás'}</summary><div class="facet-list">${list.map(([value,title])=>`<label class="check"><input name="${esc(name)}" type="checkbox" value="${esc(value)}" ${arr(query,name).includes(String(value))?'checked':''}>${esc(title)}</label>`).join('')}</div></details></fieldset>`;
  const sets=[...new Map(products.flatMap(p=>p.colors).map(c=>[c.code,c.name])).entries()].sort((a,b)=>a[1].localeCompare(b[1],'hu'));
  return `<form class="filters" id="filters" ${filtersOpen?'':'hidden'}><div class="filter-grid"><label class="field">Keresés<input type="search" name="q" value="${esc(query.get('q'))}"></label>${pick('brand','Gyártó',uniq(products.map(p=>p.brand)).sort().map(x=>[x,x]))}${pick('color','Szín',sets)}${pick('storageGb','Tárhely',[128,256,512].map(n=>[n,n+' GB']))}
  <label class="field">Min. ár (Ft)<input name="minPrice" type="number" min="0" value="${esc(query.get('minPrice'))}"></label><label class="field">Max. ár (Ft)<input name="maxPrice" type="number" min="0" value="${esc(query.get('maxPrice'))}"></label></div>
  <div class="checks">${[['activePromotion','Karácsonyi ajánlatok'],['inStock','Csak raktáron'],['is5g','Csak 5G'],['featured','Kiemelt']].map(([k,n])=>`<label class="check"><input type="checkbox" name="${k}" value="true" ${query.get(k)==='true'?'checked':''}>${n}</label>`).join('')}</div><div class="actions"><button class="btn small">Szűrés alkalmazása</button><a class="textlink" href="#/telefonok">Szűrők törlése</a></div></form>`;
}
function catalog(){
  let entries=[];
  for(const p of products){const vs=matches(p);for(const n of uniq(vs.map(v=>v.storageGb)).sort((a,b)=>a-b)) entries.push({p,vs:vs.filter(v=>v.storageGb===n)});}
  const sort=query.get('sort')||'recommended';
  const cheapest=row=>Math.min(...row.vs.map(priceOf));
  const comparators={price_asc:(a,b)=>cheapest(a)-cheapest(b),price_desc:(a,b)=>cheapest(b)-cheapest(a),name_asc:(a,b)=>a.p.name.localeCompare(b.p.name,'hu'),name_desc:(a,b)=>b.p.name.localeCompare(a.p.name,'hu'),oldest:(a,b)=>a.p.releasedAt.localeCompare(b.p.releasedAt),newest:(a,b)=>b.p.releasedAt.localeCompare(a.p.releasedAt),popularity:(a,b)=>b.p.popularityScore-a.p.popularityScore};
  if(comparators[sort]) entries.sort(comparators[sort]);
  const size=query.get('pageSize')==='24'?24:12,pages=Math.ceil(entries.length/size),page=Math.max(1,Math.min(Number(query.get('page'))||1,pages));
  const chips=[...query].filter(([k])=>!['page','pageSize','sort'].includes(k));
  const labels={activePromotion:'Karácsonyi ajánlatok',is5g:'Csak 5G',inStock:'Csak raktáron',featured:'Kiemelt'};
  return `<div class="wrap">${crumb([['Mobiltelefonok']])}<div class="catalog-head"><h1 class="page-title">Mobiltelefonok</h1><a class="light-sign" href="#${saleRoute}"><i></i> Karácsonyi kirakat ↗</a></div>
  <div class="section-bar"><button type="button" class="btn small ghost" data-action="filters" aria-expanded="${filtersOpen}">${icon('filter')} Szűrők</button><strong aria-live="polite">${entries.length} találat</strong>${chips.map(([k,v])=>`<button type="button" class="chip" data-drop="${esc(k)}" data-value="${esc(v)}" aria-label="${esc(labels[k]||v)} szűrő törlése">${esc(labels[k]||(k==='storageGb'?v+' GB':v))} ×</button>`).join('')}
  <label class="push">Rendezés <select name="sort" data-query="sort">${options(Object.entries(sorts),sort)}</select></label><label>Oldalméret <select name="pageSize" data-query="pageSize">${options([[12,'12 / oldal'],[24,'24 / oldal']],size)}</select></label></div>${filterForm()}
  <section class="gallery" aria-label="Találatok">${entries.slice((page-1)*size,page*size).map(({p,vs},i)=>productCard(p,vs,i)).join('')}</section>
  ${!entries.length?`<div class="empty"><h2>Nincs találat</h2>${buttonLink('/telefonok','Szűrők törlése')}</div>`:''}
  ${pages>1?`<nav class="pager" aria-label="Lapozás">${series(pages,i=>`<button type="button" class="choice ${i+1===page?'current':''}" data-page="${i+1}" aria-label="${i+1}. oldal">${i+1}</button>`)}</nav>`:''}</div>`;
}
function productPage(p){
  const v=p.variants.find(o=>o.id===query.get('variant')||o.slug===query.get('variant'))||p.variants.find(sale)||p.variants[0];
  activeProduct=p;activeVariant=v;
  const related=products.filter(other=>other!==p&&other.brand===p.brand).slice(0,3);
  return `<div class="wrap">${crumb([['Mobiltelefonok','/telefonok'],[p.name]])}<section class="product">${displayWindow(p,v,p.rank-1,true)}<div><div class="eyebrow">${esc(p.brand)} · ${v.storageGb} GB</div><h1 class="page-title">${esc(p.name)}</h1>${price(v)}${saleLabel(v)}
  <ul>${p.highlights.map(h=>`<li>${esc(h)}</li>`).join('')}</ul><fieldset><legend>Szín · ${esc(colorOf(p,v).name)}</legend><div class="choices">${p.colors.map(c=>{const target=p.variants.find(o=>o.colorCode===c.code&&o.storageGb===v.storageGb)||p.variants.find(o=>o.colorCode===c.code);return `<button type="button" data-variant="${target.id}" class="choice color-chip" style="--sw:${c.swatchHex}" aria-pressed="${v.colorCode===c.code}"><i></i>${esc(c.name)}</button>`;}).join('')}</div></fieldset>
  <fieldset><legend>Tárhely</legend><div class="choices">${uniq(p.variants.map(o=>o.storageGb)).sort((a,b)=>a-b).map(n=>{const target=p.variants.find(o=>o.colorCode===v.colorCode&&o.storageGb===n);return `<button type="button" class="choice" data-variant="${target?.id||''}" ${target?'':'disabled'} aria-pressed="${n===v.storageGb}">${n} GB</button>`;}).join('')}</div></fieldset>
  <span class="stock">${v.stock?'Raktáron · '+v.stock+' db':'Elfogyott'}</span><div class="buy">${quantity(buyQty,v.stock,'buy')}<button type="button" class="btn" data-action="add" ${(cart[v.id]||0)+buyQty>v.stock?'disabled':''}>${icon('bag')} Kosárba teszem</button></div></div></section>
  <aside class="mobile-buy" aria-label="Kosárba helyezés"><div><small>Készülékár</small>${price(v)}</div><button class="btn gold small" type="button" data-action="add-mobile" ${(cart[v.id]||0)+buyQty>v.stock?'disabled':''}>Kosárba teszem</button></aside>
  <section class="extra"><h2>Leírás</h2><p>${esc(p.description)}</p><h2>Műszaki adatok</h2>${p.specGroups.map(g=>`<details><summary>${esc(g.label)}</summary>${g.rows.map(r=>`<div class="spec"><b>${esc(r.label)}</b><span>${esc(r.value)}</span></div>`).join('')}</details>`).join('')}</section>
  ${related.length?`<div class="section-title"><h2>Hasonló készülékek</h2></div><section class="gallery">${related.map((r,i)=>productCard(r,r.variants.filter(a=>a.storageGb===r.variants[0].storageGb),i)).join('')}</section>`:''}</div>`;
}
function quantity(n,max,context){return `<span class="qty"><button type="button" aria-label="Mennyiség csökkentése" data-qty="-1" data-context="${context}" ${n<=1?'disabled':''}>−</button><output aria-label="Mennyiség">${n}</output><button type="button" aria-label="Mennyiség növelése" data-qty="1" data-context="${context}" ${n>=max?'disabled':''}>+</button></span>`;}
function lineRow(label,val,cls=''){return `<div class="sum ${cls}"><span>${label}</span><b>${val}</b></div>`;}
function receipt(cartPage=false){
  const shipping=draft.shipping?fee(draft.shipping):0,payment=draft.payment==='cash_on_delivery'?490:0;
  return `<aside class="receipt">${counterArt(cartPage?1:2)}<h2>Rendelés összesítése</h2>${lineRow('Termékek ('+count()+' db)',money(subtotal()))}${lineRow('Szállítás',cartPage||!draft.shipping?'A pénztárban':money(shipping))}${!cartPage&&draft.payment?lineRow('Fizetési díj',money(payment)):''}${lineRow('Összesen',money(subtotal()+(cartPage?0:shipping+payment)),'total')}${cartPage?buttonLink('/penztar/adatok','Tovább a pénztárhoz','gold'):''}</aside>`;
}
function emptyCart(){return `<section class="empty"><svg class="empty-display" viewBox="0 0 200 120" aria-hidden="true"><ellipse cx="98" cy="108" rx="88" ry="5" fill="#d6c4a2"/>${prop('tree',146,105,.47)}${prop('guard',43,60,.65)}${prop('parcel',79,83,.95)}${prop('parcel',108,96,.53,5)}</svg><div><h2>A kosarad üres</h2>${buttonLink('/telefonok','Vissza a telefonokhoz')}</div></section>`;}
function cartPage(){
  return `<div class="wrap">${crumb([['Kosár']])}<h1 class="page-title">A kosarad</h1>${!count()?emptyCart():`<div class="section-bar">${count()} termék a kosárban</div><div class="checkout-layout"><div>${cartRows().map(({p,v,n})=>`<article class="cart-line"><a href="#${pathFor(p,v)}"><img src="${photo(p,v)}" alt="${esc(p.name)}"></a><div><h2><a href="#${pathFor(p,v)}">${esc(p.name)}</a></h2><p class="minor">${colorOf(p,v).name} · ${v.storageGb} GB</p>${saleLabel(v)} <small>${money(priceOf(v))} / db</small><div class="actions">${quantity(n,v.stock,v.id)}<button type="button" class="remove" data-remove="${v.id}">Eltávolítás</button></div></div><span class="price"><b>${money(priceOf(v)*n)}</b></span></article>`).join('')}<p style="margin-top:18px"><a class="textlink" href="#/telefonok">← Vásárlás folytatása</a></p></div>${receipt(true)}</div>`}</div>`;
}
const steps=[['adatok','Adatok'],['szallitas','Szállítás'],['ellenorzes','Ellenőrzés'],['siker','Siker']];
const stepsNav=step=>`<ol class="stepper" aria-label="Pénztár lépései">${steps.map(([r,title],i)=>`<li ${i===step?'aria-current="step"':''}>${door(i)}${i<step&&step<3?`<a class="textlink" href="#/penztar/${r}">${i+1}. ${title}</a>`:`<span>${i+1}. ${title}</span>`}</li>`).join('')}</ol>`;
function field(label,name,type='text',placeholder='',extra=''){
  return `<label class="field">${label}<input type="${type}" name="${name}" value="${esc(draft[name])}" placeholder="${esc(placeholder)}" ${extra}></label>`;
}
function contactForm(){return `<form id="contact" class="form-pane">${paperTie}<h2>Kapcsolattartási adatok</h2>
  ${field('Teljes név','fullName','text','Teszt Elek','required minlength="2" autocomplete="name"')}${field('E-mail cím','email','email','teszt@example.test','required autocomplete="email"')}
  ${field('Telefonszám','phone','tel','+36 30 123 4567','required minlength="8" autocomplete="tel"')}<div class="actions"><button class="btn">Tovább a szállításhoz ${arrow}</button><a href="#/kosar" class="textlink">Vissza a kosárhoz</a></div></form>`;}
const deliveryNames={home_delivery:'Házhoz szállítás',pickup_point:'Átvételi pont'},paymentNames={card:'Bankkártya',cash_on_delivery:'Utánvét'};
function addressFields(prefix){
  return `<div class="cols">${field('Irányítószám',prefix+'Zip','text','1051','required inputmode="numeric" pattern="[0-9]{4}"')}${field('Város',prefix+'City','text','Budapest','required')}</div>${field('Cím (utca, házszám)',prefix+'Street','text','','required')}${field('Emelet, ajtó (opcionális)',prefix+'Extra')}`;
}
function deliveryForm(){
  return `<form id="delivery" class="form-pane">${paperTie}<fieldset><legend>Átvételi mód</legend>${Object.entries(deliveryNames).map(([id,n])=>`<label class="check"><input type="radio" name="shipping" value="${id}" required ${draft.shipping===id?'checked':''}>${n} · ${id==='home_delivery'?'1–2':'2–3'} munkanap · ${money(fee(id))}</label>`).join('')}</fieldset>
  ${draft.shipping==='home_delivery'?`<fieldset><legend>Szállítási cím</legend>${addressFields('ship')}</fieldset>`:draft.shipping==='pickup_point'?'<p>A demóban az átvételi pontot automatikusan választjuk ki.</p>':''}
  <fieldset><legend>Fizetési mód</legend>${Object.entries(paymentNames).map(([id,n])=>{const unavailable=id==='cash_on_delivery'&&subtotal()>300000;return `<label class="check"><input type="radio" name="payment" value="${id}" required ${unavailable?'disabled':''} ${draft.payment===id&&!unavailable?'checked':''}>${n} · ${id==='card'?'díjmentes':unavailable?'300 000 Ft felett nem elérhető':'+490 Ft'}</label>`;}).join('')}</fieldset>
  <fieldset><legend>Számlázási adatok</legend>${field('Számlázási név','billingName','text','','required')}
  ${draft.shipping==='home_delivery'?`<label class="check"><input name="same" type="checkbox" ${draft.same!==false?'checked':''}>A számlázási cím megegyezik a szállítási címmel</label>`:''}
  ${draft.shipping==='pickup_point'||draft.same===false?addressFields('bill'):''}</fieldset><div class="actions"><button class="btn">Tovább az ellenőrzéshez ${arrow}</button><a class="textlink" href="#/penztar/adatok">Vissza az adatokhoz</a></div></form>`;
}
function addressText(prefix){return [draft[prefix+'Zip'],draft[prefix+'City'],draft[prefix+'Street'],draft[prefix+'Extra']].filter(Boolean).map(esc).join(', ');}
function reviewForm(){
  const block=(title,path,content)=>`<div class="sheet-row"><h2>${title}<a class="textlink" href="#/penztar/${path}">Módosítás</a></h2><p>${content}</p></div>`;
  return `<form id="review" class="form-pane">${paperTie}${block('Kapcsolattartás','adatok',[draft.fullName,draft.email,draft.phone].map(esc).join(' · '))}
  ${block('Átvétel és fizetés','szallitas',[deliveryNames[draft.shipping],draft.shipping==='home_delivery'?addressText('ship'):'',paymentNames[draft.payment]].filter(Boolean).join(' · '))}
  ${block('Számlázási adatok','szallitas',esc(draft.billingName)+' · '+addressText(draft.shipping==='home_delivery'&&draft.same!==false?'ship':'bill'))}
  <div class="sheet-row"><h2>Termékek</h2>${cartRows().map(({p,v,n})=>`<p>${esc(p.name)} · ${esc(colorOf(p,v).name)} · ${v.storageGb} GB · ${n} db · ${money(n*priceOf(v))}</p>`).join('')}</div>
  <p class="minor" style="margin:14px 0">Ez egy demórendelés. Valódi fizetés és kiszállítás nem történik.</p>
  <label class="check"><input type="checkbox" name="terms" required>Elfogadom a vásárlási feltételeket.</label><button type="button" class="textlink" data-action="terms">Vásárlási feltételek megnyitása</button>
  <div class="actions" style="margin-top:16px"><button class="btn">Demórendelés véglegesítése ${arrow}</button></div></form>`;
}
function checkout(step){
  if(step===3){return `<div class="wrap"><div class="success">${counterArt(4)}${stepsNav(3)}<h1 class="page-title">${order?'Elkészült a demórendelésed.':'A rendelés nem található'}</h1>
    ${order?`<div class="form-pane">${paperTie}<h2>Rendelés · ${esc(order.id)}</h2>${order.lines.map(l=>`<div class="sheet-row">${esc(l)}</div>`).join('')}<p class="sheet-row"><strong>Végösszeg · ${money(order.total)}</strong></p><p class="minor">Ez a rendelés a demó része.</p></div>`:''}<p style="margin-top:16px">${buttonLink('/telefonok','Vissza a telefonokhoz')}</p></div></div>`;}
  const titles=['Vásárlói adatok','Szállítás és fizetés','Rendelés ellenőrzése'];
  if(!count())return `<div class="wrap">${crumb([['Pénztár']])}<h1 class="page-title">Pénztár</h1>${emptyCart()}</div>`;
  if(step>0&&!draft.fullName){queueMicrotask(()=>navigate('/penztar/adatok'));return '';}
  if(step===2&&(!draft.deliveryComplete||!draft.payment)){queueMicrotask(()=>navigate('/penztar/szallitas'));return '';}
  return `<div class="wrap">${crumb([['Kosár','/kosar'],['Pénztár']])}<h1 class="page-title">${titles[step]}</h1>${stepsNav(step)}<div class="checkout-layout">${[contactForm,deliveryForm,reviewForm][step]()}${receipt()}</div></div>`;
}
function signin(){return `<div class="wrap"><div class="signin">${logo}<div style="margin-top:15px">${counterArt(3)}</div><h1 class="page-title">Belépés a demóba</h1>
  <p class="lede">A MiBolt demó bolt jelszóval érhető el.</p><form id="signin" class="form-pane" style="margin-top:16px">${paperTie}<label class="field">Jelszó<input name="password" type="password" required autocomplete="current-password"></label>
  <p class="error" role="alert" id="login-error"></p><button class="btn">Belépés ${arrow}</button></form></div></div>`;}
