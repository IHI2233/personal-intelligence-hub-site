import datetime as dt,json,re,urllib.request,urllib.parse,pathlib,sys
now=dt.datetime.now(dt.timezone.utc)
stamp=now.isoformat(timespec='seconds')
path=pathlib.Path('data/discovery.json')
old=json.loads(path.read_text())['channels'] if path.exists() else [{} for _ in range(4)]
channels=[]
def fetch(url):
    req=urllib.request.Request(url,headers={'User-Agent':'IntelHub/0.3 (+https://github.com/ihi2233/personal-intelligence-hub-site)'})
    with urllib.request.urlopen(req,timeout=60) as r:
        return json.loads(r.read(5000000))
def collect(k,name):
    if k<2:
        repo=['openai-agents-python','openai-python'][k]
        for x in fetch(f'https://api.github.com/repos/openai/{repo}/releases?per_page=15'):
            if x.get('draft') or not x.get('published_at'):continue
            url=x['html_url']
            if url.startswith(f'https://github.com/openai/{repo}/releases/'):
                yield url,name+' · '+x['tag_name'],x['published_at'][:10],('预发布' if x.get('prerelease') else '发布记录')+' · GitHub Releases · 请查看原始变更说明'
    else:
        q=['SiC MOSFET','trust human AI'][k-2]
        day=now.date()
        params=urllib.parse.urlencode({'query.title':q,'filter':f'type:journal-article,from-pub-date:{day-dt.timedelta(days=105)},until-pub-date:{day}','rows':10})
        for x in fetch('https://api.crossref.org/works?'+params)['message']['items']:
            title=(x.get('title') or [''])[0].strip()
            s=title.lower()
            if k==2 and not ('sic' in s and 'mosfet' in s and 'gan-on-sic' not in s):continue
            if k==3 and not ('trust' in s and 'human' in s and re.search(r'\bai\b|artificial intelligence',s)):continue
            p=x.get('published',{}).get('date-parts',[[]])[0]
            if not p or not x.get('DOI'):continue
            date='-'.join(f'{n:02}' for n in p)
            yield 'https://doi.org/'+x['DOI'].lower(),title,date,'Crossref 题录 · '+x.get('publisher','')+' · 按标题筛选，未核验全文'
for k,name in enumerate(['OpenAI Agents SDK','OpenAI Python SDK','SiC MOSFET','人机信任']):
    prev=old[k]
    rows={r['sourceUrl'].lower():r for r in prev.get('items',[])}
    status='ok'
    try:
        fresh=list(collect(k,name))
        if not fresh:status='empty'
    except Exception as ex:
        print(name,type(ex).__name__);status='error';fresh=[]
    before=set(rows)
    for url,title,date,desc in fresh:
        key=url.lower()
        rows[key]=dict(title=title[:400],sourceUrl=url,field=name,date=date,summary=desc[:300],verification='待核验',knowledgeStatus='发现',evidence='首次采集 UTC '+rows.get(key,{}).get('evidence','').split('UTC ')[-1] if key in rows else '首次采集 UTC '+stamp)
    items=sorted(rows.values(),key=lambda r:r['date'],reverse=True)[:80]
    added=sum(r['sourceUrl'].lower() not in before for r in items)
    print(name,status,len(fresh),len(items),added)
    channels.append(dict(name=name,status=status,lastSuccess=stamp if fresh else prev.get('lastSuccess',''),added=added,items=items))
path.write_text(json.dumps(dict(generatedAt=stamp,channels=channels),ensure_ascii=False,indent=1)+'\n')
sys.exit(int(any(c['status']=='error' for c in channels)))
