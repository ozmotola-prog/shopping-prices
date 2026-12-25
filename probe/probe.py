"""Which published price portals answer from here, and which branches they list. Reads public files only."""
import re,io,gzip,zipfile,json,time,html,ftplib,traceback,urllib.parse
import requests
R={}
UA={'User-Agent':'Mozilla/5.0 (price-transparency reader)'}
WANT=re.compile('אור יהודה|אור-יהודה|יהוד|בארות יצחק|סביון|קרי?ית אונו|רמת גן|אזור|חולון|בני ברק|פתח תק')
def unpack(b):
    if b[:2]==b'\x1f\x8b': b=gzip.decompress(b)
    elif b[:2]==b'PK': z=zipfile.ZipFile(io.BytesIO(b)); b=z.read(z.namelist()[0])
    for e in ('utf-8-sig','utf-16','cp1255'):
        try:
            t=b.decode(e)
            if '<' in t[:50]: return t
        except Exception: pass
    return b.decode('utf-8','replace')
def stores(x):
    out=[]
    for m in re.finditer(r'<store>(.*?)</store>',x,re.S|re.I):
        g=lambda t:(re.search(rf'<{t}>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</{t}>',m[1],re.S|re.I) or [0,''])[1].strip()
        out.append({k:html.unescape(g(t)) for k,t in (('id','storeid'),('name','storename'),('addr','address'),('city','city'),('sub','subchainid'))})
    return out
def near(s): return [x for x in s if WANT.search(' '.join(x.values()))]
def run(name,f):
    t=time.time(); r={}
    try: f(r); r['ok']=True
    except Exception as e: r['ok']=False; r['error']=(type(e).__name__+': '+str(e))[:400]
    r['sec']=round(time.time()-t,1); R[name]=r; print(name,json.dumps(r,ensure_ascii=False)[:1500],flush=True)
def shuf(r):
    S=requests.Session(); S.headers.update(UA)
    def links(cat,store):
        h=S.get(f'https://prices.shufersal.co.il/FileObject/UpdateCategory?catID={cat}&storeId={store}',timeout=40); h.raise_for_status()
        return [html.unescape(u) for u in re.findall(r'href="(https://[^"]+?\.gz[^"]*)"',h.text)]
    l=links(5,0); r['storeFiles']=[u.split('?')[0].split('/')[-1] for u in l][:3]
    x=unpack(S.get(l[0],timeout=60).content); s=stores(x); r['stores']=len(s); r['near']=near(s); r['store59']=[a for a in s if a['id'].lstrip('0')=='59']
    p=links(2,59); r['price59']=[u.split('?')[0].split('/')[-1] for u in p][:3]
    if p:
        x=unpack(S.get(p[0],timeout=60).content); r['items59']=len(re.findall(r'<ItemCode>',x,re.I)); i=x.lower().find('<item'); r['sample']=x[i:i+1100]
def cerb(user):
    def f(r):
        S=requests.Session(); S.headers.update(UA); B='https://url.publishedprices.co.il'
        tok=lambda t:(re.search(r'name="csrftoken" content="([^"]+)"',t) or [0,''])[1]
        a=S.get(B+'/login',timeout=40); a.raise_for_status()
        b=S.post(B+'/login/user',data={'username':user,'password':'','Submit':'Sign in','csrftoken':tok(a.text)},timeout=40); r['login']=b.url
        d=S.post(B+'/file/json/dir',data={'sEcho':'1','iDisplayLength':'100000','iDisplayStart':'0','cd':'/','sSearch':'','csrftoken':tok(b.text)},timeout=60).json()
        n=sorted(x.get('fname') or x.get('name') for x in d['aaData']); r['files']=len(n); sf=[x for x in n if x.lower().startswith('stores')]; r['storeFiles']=sf[-2:]
        x=unpack(S.get(B+'/file/d/'+sf[-1],timeout=60).content); s=stores(x); r['stores']=len(s); r['near']=near(s)
        r['pricefull']=[x for x in n if x.lower().startswith('pricefull')][-3:]
    return f
def ftp(user):
    def f(r):
        c=ftplib.FTP_TLS('url.retail.publishedprices.co.il',timeout=30); c.login(user,''); c.prot_p(); n=c.nlst(); r['files']=len(n); r['last']=sorted(n)[-2:]
    return f
def city(r):
    S=requests.Session(); S.headers.update(UA); a=S.get('https://www.citymarket-shops.co.il/',timeout=40); r['status']=a.status_code; a.raise_for_status()
    r['options']=[html.unescape(x).strip() for x in re.findall(r'<option[^>]*>([^<]+)',a.text)][:120]; r['links']=[html.unescape(x) for x in re.findall(r'href="([^"]+)"',a.text)][:25]
    r['orYehuda']=[re.sub('<[^>]+>',' ',x)[:200] for x in re.findall(r'<tr.*?</tr>',a.text,re.S) if 'יהודה' in x][:5]
def bina(host):
    def f(r):
        a=requests.get(f'https://{host}.binaprojects.com/MainIO_Hok.aspx',params={'_':int(time.time()*1000),'WStore':0,'WDate':'','WFileType':0},headers=UA,timeout=40); r['status']=a.status_code; d=a.json(); r['files']=len(d); r['stores']=sorted({str(x.get('Store')) for x in d})[:60]
    return f
run('shufersal',shuf); run('osherad web',cerb('osherad')); run('tivtaam web',cerb('TivTaam')); run('osherad ftp',ftp('osherad')); run('tivtaam ftp',ftp('TivTaam'))
run('citymarket',city); run('citymarket kiryat gat',bina('citymarketkiryatgat'))
json.dump(R,open('probe/result.json','w'),ensure_ascii=False,indent=1)
