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

def retry(fn,n=5):
    for k in range(n):
        try: return fn()
        except requests.RequestException as e:
            if k==n-1: raise
            time.sleep(6*(k+1))
def items(x):
    L=re.findall(r'<(?:item|product)>(.*?)</(?:item|product)>',x,re.S|re.I); g=lambda m,t:(re.search(rf'<{t}>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</{t}>',m,re.S|re.I) or [0,''])[1].strip()
    return {'count':len(L),'milk':[(g(m,'itemcode'),g(m,'itemname') or g(m,'itemnm'),g(m,'itemprice'),g(m,'priceupdatedate') or g(m,'priceupdatetime')) for m in L if 'חלב' in m and '3%' in m][:4],'first':L[0][:900] if L else ''}
def shuf2(r):
    S=requests.Session(); S.headers.update(UA)
    for st in (300,205):
        h=retry(lambda:S.get(f'https://prices.shufersal.co.il/FileObject/UpdateCategory?catID=2&storeId={st}',timeout=40)); l=[html.unescape(u) for u in re.findall(r'href="(https://[^"]+?\.gz[^"]*)"',h.text)]
        r[str(st)]={'files':[u.split('?')[0].split('/')[-1] for u in l][:2],**(items(unpack(S.get(l[0],timeout=90).content)) if l else {})}
def cerb2(user,ids):
    def f(r):
        S=requests.Session(); S.headers.update(UA); B='https://url.publishedprices.co.il'; tok=lambda t:(re.search(r'name="csrftoken" content="([^"]+)"',t) or [0,''])[1]
        a=retry(lambda:S.get(B+'/login',timeout=40)); b=retry(lambda:S.post(B+'/login/user',data={'username':user,'password':'','Submit':'Sign in','csrftoken':tok(a.text)},timeout=40)); r['login']=b.url
        d=retry(lambda:S.post(B+'/file/json/dir',data={'sEcho':'1','iDisplayLength':'100000','iDisplayStart':'0','cd':'/','sSearch':'','csrftoken':tok(b.text)},timeout=60)).json(); n=sorted(x.get('fname') or x.get('name') for x in d['aaData']); r['files']=len(n)
        sf=[x for x in n if x.lower().startswith('stores')]; r['storeFiles']=sf[-2:]; s=stores(unpack(retry(lambda:S.get(B+'/file/d/'+sf[-1],timeout=60)).content)); r['all']=[' | '.join((x['id'],x['name'],x['addr'],x['city'])) for x in s]
        for i in ids or [x['id'] for x in near(s)][:2]:
            p=[x for x in n if x.lower().startswith('pricefull') and f'-{i}-' in x]; r['store '+i]={'files':p[-2:],**(items(unpack(retry(lambda:S.get(B+'/file/d/'+p[-1],timeout=90)).content)) if p else {})}
    return f
def city2(r):
    S=requests.Session(); S.headers.update(UA); B='https://www.citymarket-shops.co.il'; a=retry(lambda:S.get(B+'/',timeout=40))
    r['selects']=[(m[0],re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*יהוד[^<]*)',m[1])) for m in re.findall(r'<select[^>]*name="([^"]*)"[^>]*>(.*?)</select>',a.text,re.S)]
    for nm,op in r['selects']:
        for v,t in op:
            h=S.get(B+'/',params={'p':1,'s':'','f':'','t':'','d':'',nm:v},timeout=40).text; r['rows '+t]=[re.sub(r'\s+',' ',re.sub('<[^>]+>',' ',x))[:160] for x in re.findall(r'<tr.*?</tr>',h,re.S)][:6]
    h=S.get(B+'/',params={'p':1,'s':'','f':'','t':'','d':''},timeout=40).text
    for q in ({'t':'Stores'},{'f':'Stores'}):
        h=S.get(B+'/',params={'p':1,'s':'','f':'','t':'','d':'',**q},timeout=40).text; k=re.search(r'Stores\w*?7290\d+[^<]*.*?/downloadFile/([\w-]+)',h,re.S)
        if k: x=unpack(S.get(B+'/downloadFile/'+k[1],timeout=60).content); r['storesNear']=near(stores(x)); r['shamir']=[z for z in stores(x) if 'שמיר' in str(z)]; r['n']=len(stores(x)); break
def bina2(host):
    def f(r):
        a=retry(lambda:requests.get(f'https://{host}.binaprojects.com/Main.aspx',headers=UA,timeout=40)); r['status']=a.status_code; r['or']=[html.unescape(x).strip() for x in re.findall(r'<option[^>]*>([^<]+)',a.text)]
    return f

def osh(r):
    S=requests.Session(); S.headers.update(UA); B='https://url.publishedprices.co.il'; tok=lambda t:(re.search(r'name="csrftoken" content="([^"]+)"',t) or [0,''])[1]
    a=retry(lambda:S.get(B+'/login',timeout=40)); b=retry(lambda:S.post(B+'/login/user',data={'username':'osherad','password':'','Submit':'Sign in','csrftoken':tok(a.text)},timeout=40))
    d=retry(lambda:S.post(B+'/file/json/dir',data={'sEcho':'1','iDisplayLength':'100000','iDisplayStart':'0','cd':'/','sSearch':'','csrftoken':tok(b.text)},timeout=60)).json(); n=sorted(x.get('fname') or x.get('name') for x in d['aaData'])
    r['kinds']=sorted({re.match(r'[A-Za-z]+',x)[0] for x in n if re.match(r'[A-Za-z]+',x)}); r['odd']=[x for x in n if not re.match(r'(Price|Promo)',x)][:10]; r['full']=[x for x in n if x.startswith('PriceFull')]
    p=r['full'][-1] if r['full'] else None
    if p: x=unpack(S.get(B+'/file/d/'+p,timeout=90).content); r['head']=x[:500]; r.update(items(x))
def city3(r):
    S=requests.Session(); S.headers.update(UA); B='https://www.citymarket-shops.co.il'; a=retry(lambda:S.get(B+'/',timeout=40)).text
    r['form']=[re.sub(r'\s+',' ',x)[:260] for x in re.findall(r'<(?:select|input|form)[^>]*>',a)]; r['opt']=re.findall(r'<option[^>]*>[^<]*(?:יהוד|חנויות כללי)[^<]*',a)
    vals=[v for v in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>[^<]*(?:אור יהודה|מונסון יהוד|חנויות כללי)',a)]
    for v in vals:
        h=retry(lambda:S.get(B+'/',params={'p':1,'s':html.unescape(v),'f':'','t':'','d':''},timeout=40)).text; rows=re.findall(r'<tr.*?</tr>',h,re.S); r['s='+v]=[re.sub(r'\s+',' ',re.sub('<[^>]+>',' ',x))[:170] for x in rows][:5]
        k=re.search(r'Stores\w*7290000000003.*?/downloadFile/([\w-]+)',h,re.S)
        if k and 'n' not in r:
            x=unpack(S.get(B+'/downloadFile/'+k[1],timeout=60).content); t=stores(x); r['n']=len(t); r['near']=near(t); r['shamir']=[z for z in t if 'שמיר' in str(z)]; r['raw']=x[:700]
def bstores(host):
    def f(r):
        u=f'https://{host}.binaprojects.com/'; d=retry(lambda:requests.get(u+'MainIO_Hok.aspx',params={'_':int(time.time()*1000),'WStore':0,'WDate':'','WFileType':1},headers=UA,timeout=40)).json(); r['files']=[x['FileNm'] for x in d][:3]
        for x in d[:1]:
            j=requests.get(u+'Download.aspx',params={'FileNm':x['FileNm']},headers=UA,timeout=40).json(); y=unpack(requests.get(j[0]['SPath'],headers=UA,timeout=60).content); t=stores(y); r['n']=len(t); r['near']=near(t); r['shamir']=[z for z in t if 'שמיר' in str(z)]
    return f
run('osherad',osh); run('city3',city3)
for h in ('citymarketkiryatgat','citymarketgivatayim'): run(h,bstores(h))
json.dump(R,open('probe/result.json','w'),ensure_ascii=False,indent=1)
