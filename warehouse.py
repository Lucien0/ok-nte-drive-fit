"""Inventory is the source of item attributes. Resolve wearers at the point of use."""
import numpy as np
from . import inventory,reader,delta,saved,preferences
from .inventory import check
from .manual import clean,matches,read_block,board,wearer
from .database import read_card

def identity(a):
    return (a['kind'],a['grade'],a['name'],a['level'],a['shape'],tuple(a['main'].items()),tuple(a['subs']))

def profiles(items):
    guides=preferences.defaults()
    rows={n:dict(name=n,element=g['element'],trait=g['trait'],
                 ids=[],card=None,board=[],pieces=[],unresolved=[],card_owner='')
          for n,g in guides.items()}
    for a in items:
        n=a.get('owner')
        if not n:continue
        if a['kind']=='卡带':rows[n]['card']=a['id']
        else:rows[n]['ids'].append(a['id'])
    return list(rows.values())

def snapshot(items,scan):
    return dict(items=items,profiles=profiles(items),scan=scan,warehouse=True)

def scan(t,root,folder,incremental):
    from . import discard
    rules=discard.options(t)
    order=list(t.config.get('角色优先级',[]))
    old=saved.read(root/'latest.json') if (root/'latest.json').exists() else {}
    cache={}
    previous=delta.load_index(root,old) if incremental and old else None
    features=[]
    batch=reader.BatchReader(t)
    if previous is not None:
        n=inventory.capture(t,folder,wanted=set(),features=features)
        cache=delta.reuse(old['items'],previous,np.asarray(features))
        if rules.intersection(discard.RULES):
            cache={j:v for j,v in cache.items() if 'locked' in v}
        t.info_set('增量更新',f'沿用 {len(cache)} 件，读取 {n-len(cache)} 件')
        need=set(range(n))-cache.keys()
        if need:check(inventory.capture(t,folder,wanted=need,on_detail=batch.add,expected=n)==n,'背包数量变化，请重试')
    else:
        if incremental:t.info_set('状态','暂无可比对的背包，首次完整读取')
        n=inventory.capture(t,folder,features=features,on_detail=batch.add)
    if not rules.intersection(discard.RULES):
        t.back()
        t.ensure_main()
    for v in cache.values():
        v.pop('reason',None)
        v.pop('skipped',None)
    batch.flush()
    cache.update(batch.items)
    check(len(cache)==n and len(features)==n,'背包记录不完整')
    items=[cache[i] for i in range(n)]
    bad=[a['id'] for a in items if a['issues']]
    check(n and len(items)==n and not bad,'请复核库存 '+str(bad[:12]))
    # A bag detail says equipped, never who. Only reuse unique, previously
    # witnessed associations. At application the real owner always wins.
    known={}
    from collections import Counter
    counts=Counter(identity(a) for a in items)
    for a in old.get('items',[]):
        if a.get('owner'):known.setdefault(identity(a),[]).append(a['owner'])
    for j,a in enumerate(items):
        if j not in batch.items or not a['equipped']:continue
        names=known.get(identity(a),[])
        if len(names)==1 and counts[identity(a)]==1:a['owner']=names.pop()
    if rules.intersection(discard.RULES):
        discard.process(t,root,folder,items,rules,order)
        t.back()
        t.ensure_main()
    reader.export(folder,items)
    delta.save_index(root,folder.name,features)
    return snapshot(items,folder.name)

def set_owner(item,name):
    if name:item['owner']=name
    else:item.pop('owner',None)
    item['equipped']=bool(name)

def inspect(t,n,a,byid,protected):
    """Read only the current character. Do not build a roster by walking other pages."""
    area=len(board(a))
    worn=set()
    def take(candidates):
        ids=[i for i in candidates if i not in worn and byid[i].get('owner') not in protected]
        check(ids,n+' 当前穿戴未匹配库存，请更新背包')
        i=min(ids,key=lambda j:(byid[j].get('owner')!=n,bool(byid[j].get('owner')),not byid[j]['equipped'],j))
        worn.add(i)
        return i
    for j in range(12):
        if not area:break
        rec=read_block(t,47+63*(j%4),161+70*(j//4))
        check(rec[0] and rec[2]==n,n+' 当前位置的驱动块未核实')
        i=take(i for i,v in byid.items() if v['kind']=='驱动块' and matches(rec,v))
        area-=byid[i]['shape'].count('1')
    check(area==0,n+' 已穿戴格数不符')
    image=t.tap(87,115,.65)
    got=wearer(t)
    if got==n:
        title,main,val,*subs=read_card(t.executor.ocr_lib('default'),image)
        take(i for i,v in byid.items() if v['kind']=='卡带' and v['name'] in title
             and title.endswith('+'+str(v['level'])) and val in v['main'].values()
             and main in [clean(k) for k in v['main']] and subs==[clean(k) for k in v['subs']])
    else:check('卸下' not in t.txt(664,476,796,520),f'{n} 卡带归属未核实，识别到 {got or "空白"}')
    for i,v in byid.items():
        if v.get('owner')==n and i not in worn:set_owner(v,'')
    for i in worn:set_owner(byid[i],n)
    return worn,t.tap(207,115,.65)

