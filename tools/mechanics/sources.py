import hashlib,html,json,re
from html.parser import HTMLParser
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]; OUT=ROOT/'artifacts/mechanics/sources'
class Text(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'): self.skip+=1
    def handle_endtag(self,tag):
        if tag in ('script','style'): self.skip=max(0,self.skip-1)
    def handle_data(self,data):
        if not self.skip and data.strip(): self.parts.append(data.strip())
def plain(value):
    p=Text(); p.feed(value); return '\n'.join(p.parts)
def flight_text(value):
    strings=[]
    # A flight record may span several push calls. Concatenate before parsing.
    payload=''.join(json.loads(literal) for literal in re.findall(
        r'self\.__next_f\.push\(\[1,("(?:\\.|[^"\\])*")\]\)',value))
    for token in re.findall(r'"(?:\\.|[^"\\])*"',payload):
        try:
            item=json.loads(token)
            if len(item)>1 and not item.startswith(('http','/','data:')): strings.append(item)
        except ValueError: pass
    # React text records are length-prefixed UTF-8, not JSON quoted strings.
    raw=payload.encode('utf-8')
    for match in re.finditer(rb'(?:^|\n)[0-9a-f]+:T([0-9a-f]+),',raw):
        length=int(match.group(1),16); chunk=raw[match.end():match.end()+length]
        if len(chunk)!=length:raise ValueError('Truncated flight text record')
        strings.append(plain(chunk.decode('utf-8')))
    return '\n'.join(dict.fromkeys(strings))
urls={'how-to-play':'https://www.kards.com/how-to-play','combat-keywords':'https://www.kards.com/news/homefront-combat-keywords',
      'how-to-play-zh':'https://www.kards.com/zh/how-to-play',
      'salvage-release':'https://decks.kards.com/news/winter-is-here-winter-war-has-arrived-in-kards',
      'vocabulary':'https://decks.kards.com/vocabulary','allegiance-decks':'https://decks.kards.com/fr/kards-allegiance',
      'convert':'https://www.kards.com/news/naval-warfare-convert-mechanic',
      'september-2026':'https://www.kards.com/news/kards-update-september-2026',
      'morale':'https://www.kards.com/news/homefront-spoiler-season-kicks-off',
      'allegiance-mechanics':'https://www.kards.com/news/kards-allegiance-new-game-mechanics-explained',
      'bond':'https://www.kards.com/news/homefront-bond-mechanic','covert':'https://www.kards.com/news/covert-operations-is-live',
      'salvage':'https://www.kards.com/news/kards-winter-war-kickoff-23',
      'weather':'https://www.kards.com/news/oceania-storm-overview-and-patch-notes',
      'timing':'https://www.kards.com/news/august-2025-update-patch-notes',
      'brothers':'https://www.kards.com/news/expansion_brothers_in_arms',
      'allegiance':'https://www.kards.com/fr/kards-allegiance'}
urls.update({'shock-detail':'https://www.kards.com/news/blood-iron-shock',
             'veteran-introduction':'https://www.kards.com/news/brothers-in-arms-kick-off',
             'january-2026':'https://www.kards.com/news/january-2026-update-patch-notes'})
# Non-official evidence already archived in this repository: the user-supplied rule
# document and the user-supplied client encyclopedia transcription. They are bound to
# their own files and hash so catalog entries can cite them without being promoted to
# official_public_document_snapshot or merged into the official source count.
DOCS={'user-rule-document-2026-10-04':{'title':'游戏词条规则文档（用户提供，版本未知）',
        'url':'local:data/mechanics/用户游戏词条规则-2026-10-04.md','text_file':'data/mechanics/用户游戏词条规则-2026-10-04.md',
        'authority':'user_supplied_rule_document','version_218_sync_verified':False,'updated_at':None},
      'client-encyclopedia-2026-10-04':{'title':'游戏百科截图转录（用户提供，客户端版本未知）',
        'url':'local:artifacts/mechanics/client-encyclopedia-2026-10-04/manifest.json',
        'text_file':'artifacts/mechanics/client-encyclopedia-2026-10-04/manifest.json',
        'authority':'user_supplied_client_encyclopedia','version_218_sync_verified':False,'updated_at':None}}
def archival_notes():
    """Compiled verbatim clauses from already-archived official pages (no new fetch)."""
    path=OUT/'archival-notes.txt'
    if not path.exists(): return {}
    return {'archival-notes':{'title':'归档官方补丁条文摘录（反制相关）','url':'local:artifacts/mechanics/sources/archival-notes.txt',
        'text':path.read_text(encoding='utf-8'),'source_file':str(path.relative_to(ROOT)).replace('\\','/'),
        'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'updated_at':None,'availability':'captured',
        'authority':'archived_official_text_compilation','version_218_sync_verified':False}}
def online_pool_documents():
    """Official card pools captured from the public GraphQL API (client/deck-builder backend)."""
    documents = {}
    specs = {
        'online-cards-f9b56861c741': ('官方在线卡池（英文，1646 张）', 'artifacts/client/online-cards/online-cards-f9b56861c741.json'),
        'online-cards-zh-fd767652a82e': ('官方在线卡池（中文，1646 张）', 'artifacts/client/online-cards/online-cards-zh-fd767652a82e.json'),
        'online-pool-anchors': ('官方在线卡池锚点摘录', 'artifacts/client/online-cards/online-pool-anchors.txt'),
    }
    for key, (title, rel) in specs.items():
        path = ROOT / rel
        if not path.exists():
            continue
        documents[key] = {'title': title, 'url': 'https://herokuapi.kards.com/graphql', 'text': path.read_text(encoding='utf-8'),
            'source_file': rel, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'updated_at': None,
            'availability': 'captured', 'authority': 'official_online_api_pool', 'version_218_sync_verified': True}
    return documents

def local_documents():
    """Archived non-official evidence, quoted only through its own file hash."""
    documents={}
    for key,spec in DOCS.items():
        path=ROOT/spec['text_file']
        if not path.exists(): continue
        if path.suffix=='.json':
            data=json.loads(path.read_text(encoding='utf-8'))
            text='\n'.join(e['name']+'：'+e['text'] for e in data['entries'])
        else:
            text=path.read_text(encoding='utf-8')
        documents[key]={'title':spec['title'],'url':spec['url'],'text':text,'source_file':spec['text_file'],
            'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'updated_at':spec['updated_at'],
            'availability':'captured','authority':spec['authority'],
            'version_218_sync_verified':spec['version_218_sync_verified']}
    return documents
def extract():
    documents={}
    probe=OUT.parent/'source-supplement-probe.json'
    captures={entry['source']:entry for entry in json.loads(probe.read_text(encoding='utf-8'))} if probe.exists() else {}
    # Canonical help-center set (round 1 + round 2 merge). The round-1 capture stays on
    # disk as history; round 2 was captured 2026-10-04 through the OS HTTP stack after
    # web_fetch could not reach support.kards.com.
    api=OUT/'support-articles-v2.json'; data=json.loads(api.read_text(encoding='utf-8'))
    assert data.get('next_page') is None
    for a in data['articles']:
        key='support-'+str(a['id']); documents[key]={'title':a['title'],'url':a['html_url'],
            'text':plain(a.get('body') or ''),'source_file':api.name,
            'sha256':hashlib.sha256(api.read_bytes()).hexdigest(),'updated_at':a['updated_at']}
    for name,url in urls.items():
        path=OUT/(name+'.html')
        if path.exists(): documents[name]={'title':name,'url':url,'text':plain(path.read_text(encoding='utf-8'))+'\n'+flight_text(path.read_text(encoding='utf-8')),
            'source_file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'updated_at':None}
        if name in documents and name in captures:
            capture=captures[name]
            assert capture['sha256']==documents[name]['sha256']
            documents[name].update(captured_at=capture['captured_at'],http_status=capture['http_status'],
                final_url=capture['final_url'],version_218_sync_verified=False)
    documents.update(local_documents())
    documents.update(archival_notes())
    documents.update(online_pool_documents())
    for key,d in documents.items():
        # Shared flight 404 fallback is not the response's HTTP status.
        d['availability']='captured'
        d['authority']=d.get('authority','official_public_document_snapshot')
        (OUT/(key+'.txt')).write_text(d['text'],encoding='utf-8')
    (OUT/'documents.json').write_text(json.dumps(documents,ensure_ascii=False,indent=2),encoding='utf-8')
    print('source documents',len(documents))
    return documents
if __name__=='__main__':extract()
