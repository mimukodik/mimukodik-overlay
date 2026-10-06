#!/usr/bin/env node
/** Browser verification for script-created HyperFrames demos; Node.js24+.
 * node catalog-links-browser.mjs --catalog PATH --audit HTTP_REPORT.json
 *   --endpoint http://127.0.0.1:PORT --out BROWSER_REPORT.json [--limit N]
 *   [--status all|unverified] (default all; retry only failed targets when requested)
 * Endpoint MUST be an owned disposable Chrome with remote debugging, never the
 * shared recorder/profile. Creates and closes only its own tabs, no installation.
 * The bounded stdout summary names the detailed report. Python audit reports are
 * augmented in-place at --out; pass that report to catalog-links.py --import-report to
 * save verified findings. Exact item title, player source identity, ready state,
 * positive duration and advancing playback are required. No HTTP200 shortcut. --mode embed --html GENERATED.html tests related demos
 * inside the actual file:// modal/sandbox using nested CDP; exact content and
 * animation time/style progression are required, not iframe load. Provisional
 * audit probe is a separate source-bound modal in a disposable HTML; it never
 * writes a provisional verified marker or bypass into the production viewer.
 * Saved fresh/existing/stale proof is unchanged until a new observation is made.
 */
import fs from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import os from 'node:os';
import path from 'node:path';
export function assessBrowser(record, before, after) {
 const exactTitle=before.title.toLowerCase().includes(record.title.toLowerCase()) || before.title.toLowerCase().includes(record.name.replaceAll('-',' '));
 const identity=before.payload?.includes('/'+record.name+'.json');
 const ready=before.ready && Number.isFinite(before.duration) && before.duration>0 && Number.isFinite(before.time) && Number.isFinite(after.time);
 const advancing=after.time!==before.time && !after.paused;
 return exactTitle && identity && ready && advancing
  ? {status:'verified',evidence:'Browser: exact item title/payload, ready player, positive duration and advancing playback.',browser:{title:before.title,payload:before.payload,duration:before.duration,first_time:before.time,second_time:after.time}}
  : {status:'unverified',evidence:'Browser did not establish matching ready animation playback.',browser:{title:before.title,identity:Boolean(identity),ready:Boolean(ready),advancing:Boolean(advancing)}};
}
export async function connect(webSocketUrl, timeout=20000) {
 const socket=new WebSocket(webSocketUrl);await new Promise((resolve,reject)=>{const timer=setTimeout(()=>{socket.close();reject(new Error('CDP open timeout'));},timeout);socket.addEventListener('open',()=>{clearTimeout(timer);resolve();},{once:true});socket.addEventListener('error',error=>{clearTimeout(timer);reject(error);},{once:true});});
 let index=0;const pending=new Map();socket.addEventListener('message',event=>{const message=JSON.parse(event.data);const item=pending.get(message.id);if(item){pending.delete(message.id);clearTimeout(item.timer);message.error?item.reject(new Error(message.error.message)):item.resolve(message.result);}});
 const send=(method,params={},sessionId)=>new Promise((resolve,reject)=>{const id=++index;const timer=setTimeout(()=>{pending.delete(id);reject(new Error('CDP timeout: '+method));},timeout);pending.set(id,{resolve,reject,timer});socket.send(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})}));});
 return {send,close:()=>{for(const item of pending.values()){clearTimeout(item.timer);item.reject(new Error('CDP connection closed'));}pending.clear();socket.close();}};
}
const observation=`(()=>{const f=[...document.querySelectorAll('iframe')].find(e=>e.getAttribute('srcdoc')?.includes('hyperframes-player'));let p;try{p=f?.contentDocument?.querySelector('hyperframes-player');}catch(_){}return {title:document.title,url:location.href,payload:f?.getAttribute('srcdoc')?.match(/var PAYLOAD = "([^"]+)"/)?.[1]||'',ready:!!p?.ready,duration:p?.duration||0,time:p?.currentTime||0,paused:p?.paused??true}})()`;
export async function inspect(client, record, url) {
 await client.send('Page.enable');await client.send('Page.navigate',{url});
 const read=async()=>{const result=await client.send('Runtime.evaluate',{expression:observation,returnByValue:true});if(result.exceptionDetails)throw new Error('page evaluation failed');return result.result.value;};
 let before;
 for(let n=0;n<50;n++){before=await read();if(before.ready&&before.title&&before.duration>0)break;await new Promise(resolve=>setTimeout(resolve,200));}
 await client.send('Runtime.evaluate',{expression:`(()=>{const f=[...document.querySelectorAll('iframe')].find(e=>e.getAttribute('srcdoc')?.includes('hyperframes-player'));try{f?.contentDocument?.querySelector('hyperframes-player')?.play();}catch(_){}})()`});
 let after=before;for(let n=0;n<20;n++){await new Promise(resolve=>setTimeout(resolve,200));after=await read();if(after.time!==before.time&&!after.paused)break;}return assessBrowser(record,before,after);
}
export function assessEmbed(record,before,after){
 const target=record.catalog_url;const bound=typeof target==='string'&&typeof before.url==='string'&&typeof after.url==='string'&&before.url.split('#')[0]===target.split('#')[0]&&after.url.split('#')[0]===target.split('#')[0];
 const matching=record.source_id==='animate-css'?before.named===record.name:before.heading?.toLowerCase().replaceAll('-',' ').includes(record.name.replaceAll('-',' '));
 const content=record.source_id==='animate-css'?before.named===record.name:before.panels>0;
 const moving=record.source_id==='animate-css'?after.animations?.some(a=>a.name===record.name&&Number.isFinite(a.time)&&before.animations?.some(b=>b.name===a.name&&Number.isFinite(b.time)&&b.time!==a.time)):before.signature!==after.signature||after.animations?.some(a=>Number.isFinite(a.time)&&before.animations?.some(b=>b.name===a.name&&Number.isFinite(b.time)&&b.time!==a.time));
 return {status:bound&&matching&&content&&moving?'verified':'unverified',method:'iframe',evidence:bound&&matching&&content&&moving?'Owned file:// modal: nested exact item content and observed animation after source interaction.':'Nested modal did not establish matching moving example.',proof:{title:before.title,url:before.url,heading:before.heading||'',named:before.named||'',example_panels:before.panels||0,moving:Boolean(moving)}};
}
export const embeddedObservation=record=>`(()=>{const panels=[...document.querySelectorAll('[role="tabpanel"][data-state="active"]')].filter(p=>p.parentElement.querySelector('[role="tab"][data-state="active"]')?.textContent.trim()==='Preview');const named=document.querySelector('[data-animation="'+${JSON.stringify(record.name)}+'"]');return {title:document.title,url:location.href,heading:[...document.querySelectorAll('h1')].map(h=>h.textContent).join(' '),named:named?.getAttribute('data-animation')||'',panels:panels.length,signature:panels.map(p=>[p,...p.querySelectorAll('*')].slice(0,300).map(e=>{const s=getComputedStyle(e);return [e.childElementCount?null:e.textContent,s.transform,s.opacity,s.filter,s.backgroundPosition].join('|')}).join(';')).join('').slice(0,200000),animations:document.getAnimations().map(a=>({name:a.animationName||'',time:a.currentTime}))}})()`;
export async function nestedClient(root,url,parent,attempts=40,delay=200){
 for(let n=0;n<attempts;n++){const owned=new Set();const visit=tree=>{owned.add(tree.frame.id);for(const child of tree.childFrames||[])visit(child);};visit((await parent.send('Page.getFrameTree')).frameTree);const targets=(await root.send('Target.getTargets')).targetInfos;const target=targets.find(t=>(owned.has(t.parentId)||owned.has(t.parentFrameId))&&t.type==='iframe'&&t.url.split('#')[0]===url.split('#')[0]);if(target){const {sessionId}=await root.send('Target.attachToTarget',{targetId:target.targetId,flatten:true});return {send:(method,params)=>root.send(method,params,sessionId),close:()=>root.send('Target.detachFromTarget',{sessionId})};}await new Promise(resolve=>setTimeout(resolve,delay));}throw new Error('No matching nested iframe target; embed not verified');
}
export async function inspectEmbed(parent,root,record,row){
 const opened=await parent.send('Runtime.evaluate',{expression:`catalogAuditProbe.open(${JSON.stringify(record.id)},${JSON.stringify(row.url)})`,awaitPromise:true});if(opened.exceptionDetails)throw new Error('Source-bound audit probe rejected target');let child;
 try{child=await nestedClient(root,row.url,parent);const read=async()=>{const result=await child.send('Runtime.evaluate',{expression:embeddedObservation(record),returnByValue:true});if(result.exceptionDetails)throw new Error('Nested observation failed');return result.result.value;};let before;
 for(let n=0;n<40;n++){before=await read();if(record.source_id==='animate-css'?before.named:before.panels)break;await new Promise(resolve=>setTimeout(resolve,200));}
 await new Promise(resolve=>setTimeout(resolve,1200));await child.send('Runtime.evaluate',{expression:record.source_id==='animate-css'?`document.querySelector('[data-animation="'+${JSON.stringify(record.name)}+'"] .animation-item--title').click()`:`(()=>{const panels=[...document.querySelectorAll('[role="tabpanel"][data-state="active"]')].filter(p=>p.parentElement.querySelector('[role="tab"][data-state="active"]')?.textContent.trim()==='Preview');for(const p of panels){const button=[...p.querySelectorAll('button')].find(b=>b.textContent.trim()&&!b.getAttribute('aria-label'));button?.click();for(const node of [p,...p.querySelectorAll('button,span')].slice(0,30)){node.dispatchEvent(new MouseEvent('mouseover',{bubbles:true,clientX:100,clientY:100}));node.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:100,clientY:100}));}}})()`});
 await new Promise(resolve=>setTimeout(resolve,20));before=await read();await new Promise(resolve=>setTimeout(resolve,180));let after=await read(),finding=assessEmbed(record,before,after);for(let n=0;n<4&&finding.status!=='verified';n++){await new Promise(resolve=>setTimeout(resolve,450));after=await read();finding=assessEmbed(record,before,after);}return {...finding,url:row.url};
 }finally{await child?.close();await parent.send('Runtime.evaluate',{expression:'document.querySelector(".modal-close")?.click()'});}
}
export function auditBindings(catalog,payload,jobs){
 const fingerprint=record=>createHash('sha256').update(JSON.stringify([record.catalog_url??null,record.preview_urls])).digest('hex');
 return jobs.map(row=>{
  const record=catalog.records.find(r=>r.id===row.id),rendered=payload.records.find(r=>r.id===row.id);
  if(!record||!rendered||row.source_id!==record.source_id||row.revision!==catalog.revisions[record.source_id]||row.target_fingerprint!==fingerprint(record)||row.url!==record.catalog_url||rendered.source_id!==record.source_id||rendered.id!==record.source_id+':'+record.kind+':'+record.name||payload.revisions[record.source_id]!==row.revision||fingerprint(rendered)!==row.target_fingerprint)throw new Error('audit does not match generated source/targets');
  const url=new URL(row.url);if(url.protocol!=='https:'||url.username||url.password)throw new Error('audit needs HTTPS target');
  return {id:row.id,source_id:row.source_id,revision:row.revision,target_fingerprint:row.target_fingerprint,url:row.url};
 });
}
// Serialized only into the owned disposable audit document. Not part of CatalogUI.
// The closure's allowed bindings are verified against actual generated data before
// a frame can exist; open callers cannot supply or change a runtime destination.
export function installAuditProbe(doc,bindings){
 const payload=JSON.parse(doc.getElementById('catalog-data').textContent);const shell=doc.getElementById('app');let current=null;
 const close=()=>{current?.remove();current=null;shell.inert=false;};
 const open=async(id,url)=>{
  close();const binding=bindings.find(b=>b.id===id&&b.url===url),record=payload.records.find(r=>r.id===id);
  if(!binding||!record||record.source_id!==binding.source_id||record.id!==record.source_id+':'+record.kind+':'+record.name||payload.revisions[record.source_id]!==binding.revision||record.catalog_url!==binding.url)throw new Error('audit target not bound');
  const bytes=new TextEncoder().encode(JSON.stringify([record.catalog_url??null,record.preview_urls]));const digest=[...new Uint8Array(await globalThis.crypto.subtle.digest('SHA-256',bytes))].map(b=>b.toString(16).padStart(2,'0')).join('');if(digest!==binding.target_fingerprint)throw new Error('audit target fingerprint changed');
  const dialog=doc.createElement('dialog');dialog.className='preview-dialog';const frame=doc.createElement('iframe');frame.className='modal-frame';frame.title=record.title;frame.setAttribute('sandbox','allow-scripts allow-same-origin');const content=doc.createElement('div');content.className='modal-content';const button=doc.createElement('button');button.className='modal-close';button.textContent='Close audit probe';button.addEventListener('click',close);dialog.addEventListener('cancel',e=>{e.preventDefault();close();});dialog.append(button,content);content.append(frame);doc.body.append(dialog);current=dialog;shell.inert=true;dialog.showModal();frame.src=binding.url;
  return {id:binding.id,source_id:binding.source_id,revision:binding.revision,target_fingerprint:binding.target_fingerprint,url:frame.src};
 };
 return {open,close};
}
export async function embedReport(catalog,report,values,root){
 const html=await fs.readFile(values.html,'utf8');const match=html.match(/(<script id="catalog-data" type="application\/json">)([\s\S]*?)(<\/script>)/);if(!match)throw new Error('generated catalog data block missing');
 const payload=JSON.parse(match[2]);const jobs=report.results.filter(r=>['motion-primitives','animate-css'].includes(r.source_id)&&['demo','picker'].includes(r.kind)&&r.status==='verified').slice(0,values.limit||1000);const bindings=auditBindings(catalog,payload,jobs);
 const dir=await fs.mkdtemp(path.join(os.tmpdir(),'catalog-embed-'));const filename=path.join(dir,'index.html');await fs.writeFile(filename,html);let target,client;let checked=0;
 try{target=await root.send('Target.createTarget',{url:'about:blank'});const tabs=await(await fetch(new URL('/json/list',values.endpoint))).json();client=await connect(tabs.find(t=>t.id===target.targetId).webSocketDebuggerUrl);await client.send('Page.enable');await client.send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});await client.send('Page.navigate',{url:pathToFileURL(filename).href});for(let n=0;n<50;n++){const r=await client.send('Runtime.evaluate',{expression:'!!window.catalogViewer',returnByValue:true});if(r.result.value)break;await new Promise(resolve=>setTimeout(resolve,100));}
 const installed=await client.send('Runtime.evaluate',{expression:'window.catalogAuditProbe=('+installAuditProbe.toString()+')(document,'+JSON.stringify(bindings)+')'});if(installed.exceptionDetails)throw new Error('audit probe install failed');
 for(const row of jobs){const record=catalog.records.find(r=>r.id===row.id);try{row.embed=await inspectEmbed(client,root,record,row);}catch(error){row.embed={status:'unverified',method:'iframe',evidence:error.message};}checked++;}
 }finally{client?.close();if(target)await root.send('Target.closeTarget',{targetId:target.targetId});await fs.rm(dir,{recursive:true,force:true});}
 return {checked,verified:jobs.filter(r=>r.embed.status==='verified').length,unverified:jobs.filter(r=>r.embed.status!=='verified').length};
}
export async function run(args) {
 const values={};for(let n=0;n<args.length;n+=2){if(!['--catalog','--audit','--endpoint','--out','--limit','--status','--mode','--html'].includes(args[n])||!args[n+1])throw new Error('invalid arguments');values[args[n].slice(2)]=args[n+1];}
 for(const key of ['catalog','audit','endpoint','out'])if(!values[key])throw new Error('missing --'+key);
 const endpoint=new URL(values.endpoint);if(endpoint.protocol!=='http:'||!['127.0.0.1','localhost','[::1]'].includes(endpoint.hostname))throw new Error('endpoint must be a local owned Chrome');
 const limit=values.limit?Number(values.limit):1000;if(!Number.isInteger(limit)||limit<1||limit>1000)throw new Error('limit must be 1..1000');
 if(values.mode&&!['native','embed'].includes(values.mode))throw new Error('mode must be native|embed');if(values.mode==='embed'&&!values.html)throw new Error('embed mode needs --html');
 const catalog=JSON.parse(await fs.readFile(values.catalog,'utf8'));const report=JSON.parse(await fs.readFile(values.audit,'utf8'));
 if(values.status&&!['all','unverified'].includes(values.status))throw new Error('status must be all|unverified');
 const jobs=report.results.filter(row=>row.source_id==='hyperframes'&&row.kind==='demo'&&row.http_status===200&&(!values.status||values.status==='all'||row.status!=='verified')).slice(0,limit);
 const browser=await (await fetch(new URL('/json/version',endpoint))).json();const root=await connect(browser.webSocketDebuggerUrl);
 if(values.mode==='embed'){let result;try{result=await embedReport(catalog,report,{...values,limit},root);}finally{root.close();}await fs.writeFile(values.out,JSON.stringify(report,null,2)+'\n');return {schema_version:1,command:'audit-links-embed',...result,details:values.out};}
 let cursor=0;
 async function worker(){const target=await root.send('Target.createTarget',{url:'about:blank'});let client;
  try {const tabs=await(await fetch(new URL('/json/list',endpoint))).json();const tab=tabs.find(t=>t.id===target.targetId);client=await connect(tab.webSocketDebuggerUrl);
   while(cursor<jobs.length){const row=jobs[cursor++];const record=catalog.records.find(r=>r.id===row.id);try{Object.assign(row,await inspect(client,record,row.url));}catch(error){row.status='unverified';row.evidence='Browser verification failed: '+error.message;}}
  } finally {client?.close();await root.send('Target.closeTarget',{targetId:target.targetId});}
 }
 try {const outcomes=await Promise.allSettled([worker(),worker()]);const failure=outcomes.find(outcome=>outcome.status==='rejected');if(failure)throw failure.reason;}finally{root.close();}
 await fs.writeFile(values.out,JSON.stringify(report,null,2)+'\n');
 return {schema_version:1,command:'audit-links-browser',checked:jobs.length,verified:jobs.filter(row=>row.status==='verified').length,unverified:jobs.filter(row=>row.status!=='verified').length,details:values.out};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){try{console.log(JSON.stringify(await run(process.argv.slice(2))));}catch(error){console.log(JSON.stringify({schema_version:1,error:error.message}));process.exitCode=2;}}
