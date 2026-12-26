import sqlite3,json,cv2,numpy as np,re
from contextlib import closing
from pathlib import Path
from .inventory import check
from .reader import shape
from .manual import clean
from .roster import save

def loadpic(f):
    return cv2.imdecode(np.frombuffer(f.read_bytes(),np.uint8),1)

def card_lines(a):
    return [a[142:190,1330:1722],a[238:280,1390:1720],a[236:280,1716:1854]]+[
        a[y-19:y+19,1393:1738] for y in [363,410,458,505]]

def read_card(ocr,a):
    return [clean(txt.strip()) for txt,_ in ocr.ocr(card_lines(a),det=False,cls=False)[0]]

def needs(a):
    disk=sum(v*v for v in np.ogrid[-17:17,-17:17])<293
    return [shape((a[677:711,x-17:x+17,2]>81)&disk) for x in [179,238,298,357]]

def read_roles(folder,ocr):
    profiles=[]
    for f in sorted((folder/'roles').glob('*/entry.json')):
        p=json.loads(f.read_text(encoding='utf8'))
        if p['card_owner']:
            p['card_text']=read_card(ocr,loadpic(f.parent/'card.png'))
        profiles.append(p)
    check(profiles,'未读取到角色，建档已停止')
    save(folder/'角色档案.json',profiles)
    return profiles

def link(items,profiles,refresh_owners=False):
    for a in items:
        a.pop('owner',None)
    def available(a):
        return (refresh_owners or a['equipped']) and not a.get('owner')
    for p in profiles:
        name=p['name']
        p['ids']=[]
        p['card']=None
        p['unresolved']=[]
        if p['card_owner']:
            lines=p['card_text']
            title,main,value,*subs=lines
            matches=[a for a in items if a['kind']=='卡带' and available(a)
                    and [clean(v) for v in a['subs']]==subs and a['name'] in title
                    and main in [clean(k) for k in a['main']] and value in a['main'].values()
                    and title.endswith('+'+str(a['level']))]
            if len(matches)==1:
                matches[0]['owner']=name
                p['card']=matches[0]['id']
            else:p['unresolved'].append(lines)
        for key,title,subs in p['pieces']:
            matches=[a for a in items if a['kind']=='驱动块' and available(a)
                    and [clean(v) for v in a['subs']]==subs and (not key or a['shape']==key)
                    and title.endswith('+'+str(a['level']))]
            if matches and len({v['shape'] for v in matches})==1:
                a=matches[0]
                a['owner']=name
                p['ids'].append(a['id'])
            else:p['unresolved'].append([key,title,subs])
    if refresh_owners:
        for a in items:a['equipped']=bool(a.get('owner'))
    return profiles

def join(folder,items,ocr):
    return link(items,read_roles(folder,ocr))

def archive(root,folder,items=None,profiles=None):
    """Merge a new scan with the other half of the last local snapshot."""
    latest=root/'latest.json'
    pending=root/'pending.json'
    source=latest if latest.exists() else pending
    roles_only=items is None
    bag_only=profiles is None
    prior=json.loads(source.read_text(encoding='utf8')) if source.exists() and (roles_only or bag_only) else {}
    names=prior.get('names') or [p['name'] for p in prior.get('profiles',[])]
    if roles_only:
        items=prior.get('items',[])
        missing=set(names)-{p['name'] for p in profiles}
        check(not missing,'角色扫描不完整，请重新角色建档：'+'、'.join(sorted(missing)))
    if bag_only:profiles=prior.get('profiles',[])
    save(pending,dict(items=items,profiles=profiles,names=names))
    if latest.exists():latest.replace(folder/'previous.json')
    if not items:return '角色已建档，请继续背包建档'
    if not profiles:return '背包已建档，请继续角色建档'
    link(items,profiles,refresh_owners=roles_only and bool(names))
    try:
        persist(folder,items,profiles)
    except RuntimeError as error:
        hint='角色建档' if bag_only else '背包建档' if roles_only else '全量建档'
        raise RuntimeError(f'{error}，新数据已保留，请重新进行{hint}') from error
    save(latest,dict(items=items,profiles=profiles))
    pending.unlink(missing_ok=True)
    return ''

def persist(folder,items,profiles):
    save(folder/'linked.json',items)
    save(folder/'profiles.json',profiles)
    with closing(sqlite3.connect(folder/'空幕.db')) as db, db:
        db.executescript('''CREATE TABLE IF NOT EXISTS roles(name TEXT PRIMARY KEY,element TEXT,crit TEXT,trait TEXT,board TEXT);
        CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY,kind TEXT,name TEXT,grade TEXT,level INT,shape TEXT,main TEXT,subs TEXT,equipped INT,owner TEXT REFERENCES roles(name),requirements TEXT);
        DELETE FROM items;DELETE FROM roles;''')
        dump=lambda x:json.dumps(x,ensure_ascii=False)
        db.executemany('INSERT INTO roles VALUES(?,?,?,?,?)',[(p['name'],p['element'],p['crit'],p['trait'],dump(p['board'])) for p in profiles])
        db.executemany('INSERT INTO items VALUES(?,?,?,?,?,?,?,?,?,?,?)',[(a['id'],a['kind'],a['name'],a['grade'],a['level'],a['shape'],dump(a['main']),dump(a['subs']),a['equipped'],a.get('owner'),dump(a.get('required',[]))) for a in items])
    missing=[a['id'] for a in items if a['equipped']!=bool(a.get('owner'))]
    errors=[p['name'] for p in profiles if p['unresolved'] or sum(items[i-1]['shape'].count('1') for i in p['ids'])!=len(p['board'])]
    check(not missing and not errors and profiles,'归属待复核 '+str(errors)+' '+str(missing))


