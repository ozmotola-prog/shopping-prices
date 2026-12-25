// אוסף פעם ביום את קובצי המחירים שהרשתות מפרסמות לפי חוק, ובונה קובץ אחד לאפליקציה.
import fs from 'node:fs'; import zlib from 'node:zlib'; import vm from 'node:vm'; import {execFileSync} from 'node:child_process';
const STORES=JSON.parse(fs.readFileSync('stores.json','utf8'));
const UA={'User-Agent':'Mozilla/5.0 (price-transparency reader)'},sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function get(u,o={},n=5){for(let k=1;;k++){try{const r=await fetch(u,{redirect:'manual',signal:AbortSignal.timeout(90000),...o,headers:{...UA,...o.headers}});if(r.status>=500)throw new Error('http '+r.status);return r;}catch(e){if(k>=n)throw e;await sleep(6000*k);}}}
function unpack(b){
  if(b[0]===0x1f&&b[1]===0x8b)b=zlib.gunzipSync(b);
  else if(b[0]===0x50&&b[1]===0x4b){fs.writeFileSync('/tmp/z.zip',b);b=execFileSync('unzip',['-p','/tmp/z.zip'],{maxBuffer:3e8});}
  if(b[0]===0xff&&b[1]===0xfe)return new TextDecoder('utf-16le').decode(b);
  const t=new TextDecoder('utf-8').decode(b);return t.slice(0,2000).includes('\ufffd')?new TextDecoder('windows-1255').decode(b):t;
}
const ent=s=>s.replace(/<!\[CDATA\[|\]\]>/g,'').replace(/&quot;/g,'"').replace(/&apos;|&#39;/g,"'").replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&amp;/g,'&').replace(/\s+/g,' ').trim();
const tag=(m,t)=>{const r=new RegExp('<'+t+'>([\\s\\S]*?)</'+t+'>','i').exec(m);return r?ent(r[1]):'';};
function parse(x){
  const out=[];for(const [,m] of x.matchAll(/<(?:Item|Product)>([\s\S]*?)<\/(?:Item|Product)>/gi))
    out.push({c:tag(m,'ItemCode'),n:tag(m,'ItemName')||tag(m,'ItemNm'),p:Number(tag(m,'ItemPrice')),w:tag(m,'bIsWeighted')==='1'?1:0,q:tag(m,'Quantity'),u:tag(m,'UnitQty'),m:tag(m,'ManufactureName')||tag(m,'ManufacturerName'),sold:tag(m,'LastSaleDateTime')});
  return out;
}
async function shufersal(id){
  const h=await (await get('https://prices.shufersal.co.il/FileObject/UpdateCategory?catID=2&storeId='+id)).text();
  const l=[...h.matchAll(/href="(https:\/\/[^"]+?\.gz[^"]*)"/g)].map(m=>ent(m[1])).filter(u=>new RegExp('-0*'+id+'-').test(u)).sort((a,b)=>fileTime(a)<fileTime(b)?1:-1);
  if(!l.length)throw new Error('no file');
  return {file:l[0].split('?')[0].split('/').pop(),xml:unpack(Buffer.from(await (await get(l[0])).arrayBuffer()))};
}
const fileTime=f=>{const m=/-(20\d{6})-?(\d{4,6})/.exec(f.split('?')[0].split('/').pop());return m?m[1]+m[2].padEnd(6,'0'):'';};
const sessions={};
async function cerberus(user){
  if(sessions[user])return sessions[user];
  const B='https://url.publishedprices.co.il',jar=new Map();
  const go=async(p,o={})=>{let u=B+p;for(let i=0;i<6;i++){const r=await get(u,{...o,headers:{Cookie:[...jar].map(([k,v])=>k+'='+v).join('; '),...o.headers}});for(const c of r.headers.getSetCookie()){const [k,...v]=c.split(';')[0].split('=');jar.set(k.trim(),v.join('='));}if(r.status>=300&&r.status<400){u=new URL(r.headers.get('location'),u).href;if(!u.startsWith(B+'/'))throw new Error('redirect');o={};continue;}return r;}throw new Error('redirects');};
  const tok=t=>(/name="csrftoken" content="([^"]+)"/.exec(t)||[])[1]||'',form=o=>({method:'POST',body:new URLSearchParams(o).toString(),headers:{'Content-Type':'application/x-www-form-urlencoded'}});
  const a=await (await go('/login')).text(),b=await (await go('/login/user',form({username:user,password:'',Submit:'Sign in',csrftoken:tok(a)}))).text();
  const d=await (await go('/file/json/dir',form({sEcho:'1',iDisplayLength:'100000',iDisplayStart:'0',cd:'/',sSearch:'',csrftoken:tok(b)}))).json();
  return sessions[user]={names:d.aaData.map(x=>x.fname||x.name),file:async f=>unpack(Buffer.from(await (await go('/file/d/'+f)).arrayBuffer()))};
}
async function publishedPrices(user,id){
  const s=await cerberus(user),l=s.names.filter(f=>/^PriceFull/i.test(f)&&f.split('-')[f.split('-').length>4?2:1]===id).sort((a,b)=>fileTime(a)<fileTime(b)?1:-1);
  if(!l.length)throw new Error('no file');return {file:l[0],xml:await s.file(l[0])};
}
const ctx=vm.createContext({});vm.runInContext(fs.readFileSync('cats.js','utf8')+';globalThis.guess=guess;globalThis.CAT_NAMES=CAT_NAMES;',ctx);

let prev=null;try{prev=JSON.parse(zlib.gunzipSync(fs.readFileSync('prev/prices.json.gz')));}catch{}
const old=new Map();if(prev)prev.stores.forEach((s,i)=>{const m=new Map();for(const l of prev.items.split('\n')){const f=l.split('\t');if(f[4+i])m.set(f[0],{c:f[0],n:f[1],w:+f[3],p:+f[4+i]});}old.set(s.id,{s,m});});
const now=Date.now(),log=[],got=[];
for(const st of STORES){
  const e={id:st.id,name:st.name};let m=null,date='';
  try{
    const r=st.chain==='shufersal'?await shufersal(st.branch):await publishedPrices(st.chain,st.branch),all=parse(r.xml);
    const sid=tag(r.xml.slice(0,3000),'StoreID')||tag(r.xml.slice(0,3000),'StoreId');if(sid&&Number(sid)!==Number(st.branch))throw new Error('wrong store '+sid);
    m=new Map();for(const x of all){if(!/^\d{3,14}$/.test(x.c)||!x.n||!(x.p>0&&x.p<3000))continue;
      const sold=Date.parse(x.sold);if(sold&&now-sold>75*864e5)continue;m.set(x.c.replace(/^0+/,''),x);}
    const t=fileTime(r.file);date=t.slice(0,4)+'-'+t.slice(4,6)+'-'+t.slice(6,8);Object.assign(e,{file:r.file,raw:all.length,kept:m.size});
    const o=old.get(st.id);if(m.size<500||(o&&m.size<o.m.size*.5)){e.rejected='too few';m=null;}
  }catch(x){e.error=String(x.message||x);m=null;}
  if(!m){const o=old.get(st.id);if(o){m=o.m;date=o.s.date;e.kept='previous '+date;}else m=new Map();}
  got.push({st,m,date});log.push(e);console.log(JSON.stringify(e));
}
if(!got.some(g=>g.m.size))throw new Error('nothing collected');
const codes=new Set(got.flatMap(g=>[...g.m.keys()])),lines=[];
for(const c of codes){const f=got.map(g=>g.m.get(c)),x=f.filter(Boolean).sort((a,b)=>b.n.length-a.n.length)[0];
  lines.push([c,x.n.replace(/\t/g,' ').slice(0,70),ctx.CAT_NAMES.indexOf(ctx.guess(x.n).cat),f.some(y=>y&&y.w)?1:0,...f.map(y=>y?y.p:'')].join('\t'));}
const generic=fs.existsSync('generic.mjs')?(await import('./generic.mjs')).default(got):{};
fs.mkdirSync('out',{recursive:true});
fs.writeFileSync('out/prices.json.gz',zlib.gzipSync(JSON.stringify({v:1,at:new Date().toISOString(),stores:got.map(g=>({id:g.st.id,name:g.st.name,addr:g.st.addr,date:g.date,n:g.m.size})),generic,items:lines.join('\n')}),{level:9}));
fs.writeFileSync('out/log.json',JSON.stringify(log,null,1));
if(process.env.RAW){fs.writeFileSync('out/raw.json.gz',zlib.gzipSync(JSON.stringify(got.map(g=>[...g.m.values()]))));for(const u of ['osherad'])try{const s=await cerberus(u);fs.writeFileSync('out/names-'+u+'.txt',s.names.sort().join('\n'));}catch{}}
console.log(lines.length,'products');
