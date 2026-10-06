#!/usr/bin/env node
/** Measure actual computed catalog color contrast; Node24+, no dependencies.
 * node catalog-contrast.mjs --endpoint http://127.0.0.1:PORT --url file:///PATH
 *   --out REPORT.json
 * Owned disposable Chrome only. Exercises HU/EN, grid/list, hover/focus/selected
 * and opened original descriptions. Named visible control targets are observed; absent
 * targets have explicit skips. Modal states require a current verified preview.
 * HTTP headers/body have a total 20s deadline with abort. Bounded stdout; computed
 * color/state evidence in --out. Exit0 color checks pass,1 contrast failures,
 * 2 input/browser errors. This checks colors, not full WCAG conformance.
 * Project targets: normal text 7:1, large text 4.5:1, necessary non-text 3:1.
 * Enhanced text targets; both necessary border adjacencies checked. No rounding.
 * Source-owned media/frame pixels and browser video controls are outside this audit.
 */
import fs from 'node:fs/promises';
import {pathToFileURL,fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {connect} from './catalog-links-browser.mjs';
export function rgba(value) {
 const match=String(value).match(/rgba?\(([^)]+)\)/);if(!match)throw new Error('unsupported computed color: '+value);
 const parts=match[1].split(/[\s,\/]+/).filter(Boolean).map(Number);if(parts.length<3||parts.some(n=>!Number.isFinite(n)))throw new Error('invalid color');return [parts[0],parts[1],parts[2],parts[3]??1];
}
export function blend(foreground,background,alpha=foreground[3]??1){return foreground.slice(0,3).map((value,i)=>value*alpha+background[i]*(1-alpha));}
export function luminance(rgb){return rgb.map(value=>{const n=value/255;return n<=.04045?n/12.92:((n+.055)/1.055)**2.4;}).reduce((sum,value,i)=>sum+value*[.2126,.7152,.0722][i],0);}
export function contrast(a,b){const x=luminance(a),y=luminance(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);}
export function threshold(size,weight,nontext=false){return nontext?3:size>=24||(size>=14*96/72&&weight>=700)?4.5:7;}
export function evaluateColor(foreground,background,size=14,weight=400,nontext=false){const ratio=contrast(foreground,background),required=threshold(size,weight,nontext);return {ratio,required,pass:ratio>=required};}
export function probe(doc){
 const results=[];const win=doc.defaultView;
 function colors(element,color,exterior=false,pseudo=null){const path=[];for(let node=element;node;node=node.parentElement)path.unshift(node);let background=[255,255,255];const layers=[];
  for(const node of path){const style=win.getComputedStyle(node),before=background;if(!exterior||node!==element)background=blend(rgba(style.backgroundColor),background);const opacity=Number(style.opacity);if(opacity<1)layers.push({opacity,before});}
  const pseudoOpacity=pseudo?Number(pseudo.opacity):1;const surface=pseudo?blend(rgba(pseudo.backgroundColor),background):background;
  let foreground=blend(rgba(color),surface);if(pseudo){foreground=blend(foreground,background,pseudoOpacity);background=blend(surface,background,pseudoOpacity);}for(const layer of layers.reverse()){foreground=blend(foreground,layer.before,layer.opacity);background=blend(background,layer.before,layer.opacity);}return {foreground,background};
 }
 function check(element,color,type,nontext=false,exterior=false,pseudo=null){const style=pseudo||win.getComputedStyle(element);const {foreground,background}=colors(element,color,exterior,pseudo);const size=parseFloat(style.fontSize),weight=Number(style.fontWeight)||400;results.push({selector:element.tagName.toLowerCase()+'.'+String(element.className).replace(/\s+/g,'.'),type,foreground,background,font_size:size,font_weight:weight,...evaluateColor(foreground,background,size,weight,nontext)});}
 for(const element of doc.querySelectorAll('body *')){const style=win.getComputedStyle(element);if(!element.getClientRects().length||style.visibility==='hidden'||element.closest('[inert]')||element.closest('script,style,noscript')||element.disabled)continue;
  if([...element.childNodes].some(node=>node.nodeType===3&&node.textContent.trim()))check(element,style.color,'text');
  if(element.matches('input[placeholder]')){const placeholder=win.getComputedStyle(element,'::placeholder');check(element,placeholder.color,'placeholder',false,false,placeholder);}
  if(element.matches('input[type=checkbox]:checked')){const mark=win.getComputedStyle(element,'::after');check(element,mark.borderRightColor,'checkbox-mark',true,false,mark);check(element,style.backgroundColor,'checkbox-fill',true,true);}
  if(element.matches('button,input')&&parseFloat(style.borderTopWidth)>0&&style.borderTopStyle!=='none'){check(element,style.borderTopColor,'control-border-inner',true);check(element,style.borderTopColor,'control-border-outer',true,true);}
  if(parseFloat(style.outlineWidth)>0&&style.outlineStyle!=='none')check(element,style.outlineColor,'focus-outline',true,true);
  if(style.boxShadow!=='none'&&element.matches('.selected,.active')){const match=style.boxShadow.match(/rgba?\([^)]+\)/);if(match)check(element,match[0],'selected-indicator',true);}
 }
 return results;
}
export function coverage(records,revisions) {
 const available=records.filter(r=>r.available),samples=[];
 for(const [name,predicate] of [
  ['implemented-native',r=>r.source_id==='hyperframes'&&r.usage?.some(u=>u.relationship==='adapted')],
  ['inspired-native',r=>r.usage?.length&&!r.usage.some(u=>u.relationship==='adapted')],
  ['related-react',r=>r.source_id==='motion-primitives'],
  ['related-css',r=>r.source_id==='animate-css'],
  ['unverified-preview',r=>!r.visual_links?.some(l=>l.status==='verified'&&l.kind!=='image'&&l.revision===revisions[r.source_id])]
 ]){const record=available.find(predicate);if(record)samples.push({name,query:record.name});}
 const previews=[];
 for(const modality of ['image','video','native','foreign']){
  for(const record of available){
   const fingerprint=createHash('sha256').update(JSON.stringify([record.catalog_url,record.preview_urls])).digest('hex');
   // Indices are relative to the current viewer's verified-link API, not all links.
   const links=(record.visual_links||[]).filter(l=>l.status==='verified');
   const index=links.findIndex(l=>l.revision===revisions[record.source_id]&&l.target_fingerprint===fingerprint&&
    (modality==='image'?l.kind==='image':modality==='video'?l.kind==='video':modality==='native'?record.source_id==='hyperframes'&&l.kind==='demo'&&Boolean(l.browser?.payload):['demo','picker'].includes(l.kind)&&l.embed?.status==='verified'));
   if(index>=0){previews.push({modality,id:record.id,index,url:links[index].url});break;}
  }
 }
 return {samples,category:available.find(r=>r.video_roles?.length)?.video_roles[0]||'all',previews};
}
export async function exercise(evaluate,send,sample) {
 const payload=await evaluate("JSON.parse(document.getElementById('catalog-data').textContent)");const plan=coverage(payload.records,payload.revisions),skipped=[];
 for(const modality of ['image','video','native','foreign'])if(!plan.previews.some(p=>p.modality===modality))skipped.push({state:'modal-'+modality,reason:'No available current verified '+modality+' target.'});
 // Selectors are the actual mount() renderer classes. Representative controls of
 // each semantic kind are bounded independently of the number of matching cards.
 const controls=[['search','.search'],['language-hu','.language[data-language="hu"]'],['language-en','.language[data-language="en"]'],['view-grid','.view-button[data-view="grid"]'],['view-list','.view-button[data-view="list"]'],['reset','.reset-label input'],['navigation','.nav-item'],['navigation-source','.source-tree .nav-item'],['tree-summary','.tree > summary'],['source-summary','.source-tree > summary'],['original-summary','.original > summary'],['preview','.preview-button'],['copy','.copy'],['external-link','.external-link']];
 const interact=async (prefix,name,selector)=>{
  // Opening ancestor details reveals nested summaries without opening any media.
  const box=await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});if(!e)return null;for(let p=e.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;e.scrollIntoView({block:'center'});return e.getBoundingClientRect().toJSON()})()`);
  if(!box||!box.width||!box.height){skipped.push({state:prefix+'-'+name,reason:'No visible '+name+' target in generated selection.',selector});return;}
  await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:0,y:0});
  await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});
  const focus=await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});e.focus();return document.activeElement===e})()`);
  if(!focus)throw new Error('audit focus target not observed: '+name);
  await sample(prefix+'-'+name+'-focus',{selector,focus:true});
  await evaluate('document.activeElement?.blur()');
  const hoverBox=await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});e.scrollIntoView({block:'center'});return e.getBoundingClientRect().toJSON()})()`);
  await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:hoverBox.x+hoverBox.width/2,y:hoverBox.y+hoverBox.height/2});
  const hovered=await evaluate(`document.querySelector(${JSON.stringify(selector)}).matches(':hover')`);
  if(!hovered)throw new Error('audit hover target not observed: '+name);
  await sample(prefix+'-'+name+'-hover',{selector,hover:true});
  await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:0,y:0});
 };
 for(const lang of ['hu','en'])for(const view of ['grid','list']){
  const prefix=lang+'-'+view;
  await evaluate(`catalogViewer.action('reset',false);catalogViewer.action('language',${JSON.stringify(lang)});catalogViewer.action('view',${JSON.stringify(view)});catalogViewer.action('query','');catalogViewer.action('category','all')`);await sample(prefix+'-default');
  for(const row of plan.samples){await evaluate(`catalogViewer.action('category','all');catalogViewer.action('query',${JSON.stringify(row.query)})`);await sample(prefix+'-'+row.name);}
  await evaluate(`catalogViewer.action('query','');catalogViewer.action('category','all')`);
  for(const [name,selector] of controls)await interact(prefix,name,selector);
  const opened=await evaluate("(()=>{const rows=[...document.querySelectorAll('.original')];for(const row of rows)row.open=true;return rows.length})()");
  if(opened)await sample(prefix+'-original-opened',{selector:'.original',opened});else skipped.push({state:prefix+'-original-opened',reason:'No original descriptions in generated selection.'});
  await evaluate(`catalogViewer.action('category',${JSON.stringify(plan.category)});catalogViewer.action('reset',true)`);await sample(prefix+'-selected');
  for(const [name,selector] of [['navigation','.nav-item.selected'],['language','.language.active'],['view','.view-button.active'],['reset','.reset-label input']])await interact(prefix+'-selected',name,selector);
  for(const preview of plan.previews){
   const name=prefix+'-modal-'+preview.modality;
   await evaluate(`catalogViewer.action('reset',false);catalogViewer.action('category','all');catalogViewer.action('query',${JSON.stringify(preview.id.split(':').at(-1))});catalogViewer.openPreview(${JSON.stringify(preview.id)},${preview.index})`);await sample(name+'-opened');
   let observed='loading';for(let n=0;n<80;n++){observed=await evaluate("document.querySelector('dialog')?.dataset.previewState||document.querySelector('.modal-status')?.dataset.state||'loading'");if(observed!=='loading')break;await new Promise(resolve=>setTimeout(resolve,200));}
   await sample(name+'-'+observed);if(!['ready','external'].includes(observed))skipped.push({state:name+'-ready',reason:'Observed '+observed+'; live readiness was not established.',target:preview.url});
   await interact(name,'close','.modal-close');await evaluate("document.querySelector('.modal-close').click()");await sample(name+'-focus-return');
  }
 }
 return skipped;
}
/** One total deadline covers fetch headers AND JSON body, even a stalled adapter.
 * Optional dependencies are for owned deterministic fixtures; CLI has no flags.
 */
export async function fetchJSON(url,{fetchImpl=fetch,timeout=20000,setTimer=setTimeout,clearTimer=clearTimeout}={}){
 const controller=new AbortController();let timer;
 const deadline=new Promise((_,reject)=>{timer=setTimer(()=>{const error=new Error('HTTP JSON timeout: '+url);reject(error);controller.abort(error);},timeout);});
 try{return await Promise.race([deadline,(async()=>{const response=await fetchImpl(url,{signal:controller.signal});if(controller.signal.aborted)throw controller.signal.reason;if(!response.ok)throw new Error('HTTP '+response.status+': '+url);const value=await response.json();if(controller.signal.aborted)throw controller.signal.reason;return value;})()]);}
 finally{clearTimer(timer);if(!controller.signal.aborted)controller.abort();}
}
export async function run(args,{fetchImpl=fetch,connectImpl=connect,httpTimeout=20000}={}){
 const values={};for(let n=0;n<args.length;n+=2){if(!['--endpoint','--url','--out'].includes(args[n])||!args[n+1])throw new Error('invalid arguments');values[args[n].slice(2)]=args[n+1];}for(const k of ['endpoint','url','out'])if(!values[k])throw new Error('missing --'+k);
 const endpoint=new URL(values.endpoint);if(endpoint.protocol!=='http:'||!['127.0.0.1','localhost','[::1]'].includes(endpoint.hostname))throw new Error('local owned Chrome endpoint required');const url=new URL(values.url);if(url.protocol!=='file:')throw new Error('generated file:// catalog required');
 let root,target,client;const states=[];let skipped=[];const getJSON=url=>fetchJSON(url,{fetchImpl,timeout:httpTimeout});
 try {const browser=await getJSON(new URL('/json/version',endpoint));root=await connectImpl(browser.webSocketDebuggerUrl);target=await root.send('Target.createTarget',{url:'about:blank'});const pages=await getJSON(new URL('/json/list',endpoint));const page=pages.find(p=>p.id===target.targetId);if(!page?.webSocketDebuggerUrl)throw new Error('owned audit target missing from /json/list');client=await connectImpl(page.webSocketDebuggerUrl);await client.send('Page.enable');await client.send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});await client.send('Page.navigate',{url:values.url});
 const evaluate=async expression=>{const r=await client.send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw new Error('contrast page evaluation failed');return r.result.value;};for(let n=0;n<50;n++){if(await evaluate('!!window.catalogViewer'))break;await new Promise(resolve=>setTimeout(resolve,100));}
 const code='('+probe.toString()+')(document)';const helper=[rgba,blend,luminance,contrast,threshold,evaluateColor].map(fn=>fn.toString()).join(';');const sample=async (name,observation)=>{await evaluate('document.fonts.ready');states.push({state:name,...(observation?{observation}:{}),results:await evaluate('(()=>{'+helper+';return '+code+'})()')});};
 skipped=await exercise(evaluate,(...args)=>client.send(...args),sample);
 }finally{try{client?.close();}finally{try{if(target&&root)await root.send('Target.closeTarget',{targetId:target.targetId});}finally{root?.close();}}}
 const failures=states.flatMap(s=>s.results.filter(r=>!r.pass).map(r=>({state:s.state,...r})));await fs.writeFile(values.out,JSON.stringify({schema_version:1,scope:'Local UI enhanced text targets 7/4.5 and necessary non-text 3; colors only',targets:{normal_text:7,large_text:4.5,non_text:3},html_sha256:createHash('sha256').update(await fs.readFile(fileURLToPath(url))).digest('hex'),audit_sha256:createHash('sha256').update(await fs.readFile(fileURLToPath(import.meta.url))).digest('hex'),states,skipped,failures},null,2)+'\n');return {schema_version:1,command:'contrast',states:states.length,checks:states.reduce((n,s)=>n+s.results.length,0),failures:failures.length,skipped:skipped.length,details:values.out};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){try{const result=await run(process.argv.slice(2));console.log(JSON.stringify(result));process.exitCode=result.failures?1:0;}catch(error){console.log(JSON.stringify({schema_version:1,error:error.message}));process.exitCode=2;}}
