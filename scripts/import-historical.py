import io, json, posixpath, re, time, urllib.request, urllib.parse, zipfile
from pathlib import Path
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

BOOKS = {
'enoch': ('livro-de-enoque-1-enoque',108),
'jubilees': ('livro-dos-jubileus',50),
'thomas': ('evangelho-de-tome',1),
'peter': ('apocalipse-de-pedro',2),
'adam': ('primeiro-livro-de-adao-e-eva',79),
'adam2': ('segundo-livro-de-adao-e-eva',1),
'didache': ('didaque',16),
}
def get(url):
    assert urllib.parse.urlsplit(url).hostname == 'unesacra.com', url
    for i in range(3):
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'Verbo/1.6 (noncommercial licensed edition import)'})
            with urllib.request.urlopen(req,timeout=35) as f:
                assert urllib.parse.urlsplit(f.geturl()).hostname == 'unesacra.com'
                return f.read(20*1024*1024)
        except Exception:
            if i==2: raise
            time.sleep(2)
class Links(HTMLParser):
    def __init__(self): super().__init__(); self.epubs=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a':
            href=dict(attrs).get('href','')
            if urllib.parse.urlsplit(href).path.lower().endswith('.epub'): self.epubs.append(href)
def tag(e): return e.tag.rsplit('}',1)[-1]
def plain(e): return re.sub(r'\s+',' ',' '.join(''.join(e.itertext()).split())).strip()
def blocks(node):
    for e in node:
        t=tag(e)
        if t in {'h1','h2','h3','h4','p','li','blockquote','pre'}:
            v=plain(e)
            if v: yield {'kind':'heading' if t.startswith('h') else 'p','text':v}
        elif t not in {'script','style','nav','svg','img'}:
            yield from blocks(e)
def read_epub(blob):
    z=zipfile.ZipFile(io.BytesIO(blob))
    container=ET.fromstring(z.read('META-INF/container.xml'))
    opfpath=next(e.attrib['full-path'] for e in container.iter() if tag(e)=='rootfile')
    opf=ET.fromstring(z.read(opfpath))
    manifest={e.attrib['id']:e.attrib['href'] for e in opf.iter() if tag(e)=='item'}
    spine=[e.attrib['idref'] for e in opf.iter() if tag(e)=='itemref' and e.get('linear')!='no']
    result=[]
    for ref in spine:
        filename=posixpath.normpath(posixpath.join(posixpath.dirname(opfpath),urllib.parse.unquote(manifest[ref].split('#')[0])))
        root=ET.fromstring(z.read(filename))
        body=next((e for e in root.iter() if tag(e)=='body'),None)
        if body is None: continue
        content=list(blocks(body))
        if not content: continue
        title=next((x['text'] for x in content if x['kind']=='heading'), 'Leitura '+str(len(result)+1))
        result.append({'title':title,'blocks':content})
    return result
out=Path('historical');out.mkdir(exist_ok=True)
for ident,(slug,expected) in BOOKS.items():
    url='https://unesacra.com/pt/ler/apocrifos/'+slug+'/'
    raw=get(url).decode('utf-8')
    if 'CC BY-NC-SA 4.0' not in raw and 'creativecommons.org/licenses/by-nc-sa/4.0' not in raw:
        raise ValueError('License not detected: '+ident)
    links=Links();links.feed(raw)
    if not links.epubs: raise ValueError('No EPUB found: '+ident)
    epub=urllib.parse.urljoin(url,links.epubs[0])
    blob=get(epub)
    sections=read_epub(blob)
    paragraphs=sum(1 for s in sections for b in s['blocks'] if b['kind']=='p')
    chars=sum(len(b['text']) for s in sections for b in s['blocks'])
    if not sections or paragraphs<10 or chars<2500:
        raise ValueError(f'Incomplete extraction: {ident}, {paragraphs}, {chars}')
    # Preserve the original EPUB in addition to the readable, text-only rendition.
    (out/(ident+'.epub')).write_bytes(blob)
    (out/(ident+'.json')).write_text(json.dumps({'source':url,'epub':epub,'credit':'Une Sacra (unesacra.com)','license':'CC BY-NC-SA 4.0','sections':sections},ensure_ascii=False),encoding='utf-8')
    print(ident,len(sections),paragraphs,chars,flush=True)
