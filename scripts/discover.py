from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from html import unescape
import xml.etree.ElementTree as ET
import datetime as dt,json,re,urllib.request,urllib.parse,pathlib,sys
now=dt.datetime.now(dt.timezone.utc)
stamp=now.isoformat(timespec='seconds')
path=pathlib.Path('data/discovery.json')
previous=json.loads(path.read_text()) if path.exists() else {}
old={c['name']:c for c in previous.get('channels',[])+previous.get('newsChannels',[])}
channels=[]
news_channels=[]
def fetch(url):
    req=urllib.request.Request(url,headers={'User-Agent':'IntelHub/0.3 (+https://github.com/ihi2233/personal-intelligence-hub-site)'})
    with urllib.request.urlopen(req,timeout=12) as r:
        return json.loads(r.read(5000000))
def collect(k,name):
    if k<2:
        repo=['openai-agents-python','openai-python'][k]
        root=f'https://github.com/openai/{repo}/releases/'
        try:
            releases=fetch(f'https://api.github.com/repos/openai/{repo}/releases?per_page=15')
        except (OSError,ValueError):
            request=urllib.request.Request(root.rstrip('/')+'.atom',headers={'User-Agent':'IntelHub RSS reader'})
            with urllib.request.urlopen(request,timeout=12) as response:
                payload=response.read(2_000_001)
            if len(payload)>2_000_000 or b'<!DOCTYPE' in payload.upper():
                raise ValueError('Oversized or unsupported Atom')
            ns={'a':'http://www.w3.org/2005/Atom'}
            for entry in ET.fromstring(payload).findall('a:entry',ns):
                link=entry.find('a:link[@rel="alternate"]',ns)
                url=link.get('href','') if link is not None else ''
                when=entry.findtext('a:updated','',ns)
                if url.startswith(root+'tag/') and when:
                    yield url,name+' · '+url.split('/')[-1],when[:10],'GitHub 发布订阅 · 日期为记录更新时间，请查看原始变更说明'
            return
        for x in releases:
            if x.get('draft') or not x.get('published_at'):continue
            url=x['html_url']
            if url.startswith(root):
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
NEWS_FEEDS = [
    ('中国要闻', '中国新闻网', 'https://www.chinanews.com.cn/rss/scroll-news.xml'),
    ('国际与外交', '联合国新闻', 'https://news.un.org/feed/subscribe/zh/news/all/rss.xml'),
    ('国际与外交', 'BBC News', 'https://feeds.bbci.co.uk/news/world/rss.xml'),
    ('经济与商业', 'BBC Business', 'https://feeds.bbci.co.uk/news/business/rss.xml'),
    ('科技', 'BBC Technology', 'https://feeds.bbci.co.uk/news/technology/rss.xml'),
    ('科学与环境', 'BBC Science & Environment', 'https://feeds.bbci.co.uk/news/science_and_environment/rss.xml'),
    ('健康', 'BBC Health', 'https://feeds.bbci.co.uk/news/health/rss.xml'),
    ('文化', 'BBC Culture', 'https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml'),
    ('体育', 'BBC Sport', 'https://feeds.bbci.co.uk/sport/rss.xml'),
]
NEWS_FIELDS = list(dict.fromkeys(f[0] for f in NEWS_FEEDS))

def clean(value):
    return ' '.join(unescape(re.sub(r'<[^>]+>', ' ', value or '')).split())

def news(feed):
    field, source, url = feed
    try:
        req=urllib.request.Request(url,headers={'User-Agent':'IntelHub RSS reader (+https://github.com/IHI2233/personal-intelligence-hub-site)'})
        with urllib.request.urlopen(req,timeout=12) as response:
            payload=response.read(2_000_001)
        if len(payload)>2_000_000 or b'<!DOCTYPE' in payload.upper():
            raise ValueError('Oversized or unsupported XML')
        entries=ET.fromstring(payload).findall('./channel/item')
        if not entries:
            raise ValueError('No RSS items in response')
        out=[]
        for item in entries:
            url=item.findtext('link','').strip()
            parts=urllib.parse.urlsplit(url)
            title=clean(item.findtext('title'))
            if not title or parts.scheme not in ('https','http') or not parts.hostname or parts.username or parts.password:
                continue
            try:
                published=parsedate_to_datetime(item.findtext('pubDate',''))
                published=(published if published.tzinfo else published.replace(tzinfo=dt.timezone.utc)).astimezone(dt.timezone.utc)
            except (ValueError, TypeError, OverflowError):
                continue
            if not now-dt.timedelta(days=10) <= published <= now+dt.timedelta(minutes=5):
                continue
            query=[(k,v) for k,v in urllib.parse.parse_qsl(parts.query) if not k.lower().startswith('utm_') and k.lower() not in ('at_medium','at_campaign','ocid')]
            url=urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query),fragment=''))
            out.append(dict(title=title[:400],sourceUrl=url,field=field,date=published.date().isoformat(),
                publishedAt=published.isoformat(timespec='seconds'),sourceName=source,summary='',
                verification='待核验',knowledgeStatus='发现',evidence='公开 RSS · '+source))
        print(field,source,'ok',len(out))
        return feed,out,None
    except Exception as e:
        print(field,source,'error',type(e).__name__)
        return feed,[],type(e).__name__

def append_news():
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(news,NEWS_FEEDS))
    minimum=(now-dt.timedelta(days=10)).date().isoformat()
    for field in NEWS_FIELDS:
        prev=old.get(field,{})
        existing={r['sourceUrl']:r for r in prev.get('items',[]) if r.get('date','')>=minimum}
        before=set(existing)
        feeds=[(f,r,e) for f,r,e in results if f[0]==field]
        for feed, rows, error in feeds:
            for row in rows:
                existing[row['sourceUrl']]=row
        items=sorted(existing.values(),key=lambda x:x.get('publishedAt',x['date']),reverse=True)
        titles=set()
        unique=[]
        for row in items:
            key=''.join(c for c in row['title'].casefold() if c.isalnum())
            if key in titles:
                continue
            titles.add(key)
            unique.append(row)
        successful=sum(e is None for _,_,e in feeds)
        status='ok' if successful==len(feeds) else 'partial' if successful else 'error'
        news_channels.append(dict(name=field,kind='news',status=status,lastSuccess=stamp if successful else prev.get('lastSuccess',''),
            added=sum(r['sourceUrl'] not in before for r in unique[:80]),items=unique[:80],
            sources=[dict(name=f[1],status='error' if e else 'ok') for f,_,e in feeds]))

if '--news-only' in sys.argv:
    channels=previous.get('channels',[])
else:
    for k,name in enumerate(['OpenAI Agents SDK','OpenAI Python SDK','SiC MOSFET','人机信任']):
        prev=old.get(name,{})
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
append_news()
path.write_text(json.dumps(dict(generatedAt=stamp,channels=channels,newsChannels=news_channels),ensure_ascii=False,indent=1)+'\n')
sys.exit(int(any(c['status']=='error' for c in (channels+news_channels))))
