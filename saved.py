"""A saved preview refers to the exact report, inventory and plan used to create it."""
import json,re,hashlib
from .roster import save
from .inventory import check
from .solver import coords,compatible
from collections import Counter

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def legacy_name(data):
    from .preferences import defaults
    profiles=data.get('profiles',[])
    names={p['name'] for p in profiles if 'pos' in p and 'crit' in p}
    guides=defaults()
    unknown=names-guides.keys()
    if len(unknown)==1 and guides.keys()-names=={'主角'}:
        return next(iter(unknown))

def read(path):
    data=json.loads(path.read_text(encoding='utf8'))
    # In v3 the player name was also a character ID. Only migrate the old
    # complete roster or a preview containing the protagonist guide.
    if isinstance(data,dict):
        alias=legacy_name(data) if 'profiles' in data else None
        meta=data.get('retry',{}).get('meta',data)
        if not alias:
            alias=next((n for n,g in meta.get('prefs',{}).items()
                        if n!='主角' and g.get('url','').endswith('/characters/zero/')),None)
        if alias:
            if 'order' in meta:meta['legacy_hero']=alias
            def convert(names):return ['主角' if n==alias else n for n in names]
            for p in data.get('profiles',[]):
                if p['name']==alias:p['name']='主角'
            for a in data.get('items',[]):
                if a.get('owner')==alias:a['owner']='主角'
            if 'order' in meta:meta['order']=convert(meta['order'])
            if alias in meta.get('prefs',{}):meta['prefs']['主角']=meta['prefs'].pop(alias)
            if 'retry' in data:data['retry']['done']=convert(data['retry']['done'])
    return data

def read_plan(path,meta):
    plans=read(path/'plan.json')
    if meta.get('legacy_hero'):
        for p in plans:
            if p['name']==meta['legacy_hero']:p['name']='主角'
    return plans

def publish(root,folder,order,borrow,strip,prefs,*,full=False):
    save(root/'preview.json',dict(folder=folder.name,full=full,order=order,borrow=borrow,strip=strip,
        inventory=digest(root/'latest.json'),plan=digest(folder/'plan.json'),
        report=digest(folder/'库存与拼图.html'),prefs={n:prefs[n] for n in order}))

def load(root,order,borrow,strip,retry=False,*,full=False):
    pointer=root/'preview.json'
    snap=root/'latest.json'
    check(snap.is_file(),'请先进行背包建档')
    data=read(snap)
    if retry:
        check(data.get('retry'),'没有未完成的装配，请先预览')
        meta=data['retry']['meta']
    else:
        check(pointer.is_file(),'暂无可用预览，中断后请选择「从失败角色重试」，或重新预览')
        meta=read(pointer)
    check(meta.get('full',False)==full and meta['order']==order and meta['borrow']==borrow and meta['strip']==strip,
          '角色顺序、借用或名单外选项已变化，请重新预览')
    check(re.fullmatch(r'\d{8}-\d{6}-\d{6}',meta['folder']),'预览目录无效')
    path=root/meta['folder']
    check(retry or digest(snap)==meta['inventory'],'库存已更新，请重新预览')
    for name,key in [('plan.json','plan'),('库存与拼图.html','report')]:
        f=path/name
        check(f.is_file() and digest(f)==meta[key],'预览文件已变化，请重新预览')
    plans=read_plan(path,meta)
    check([p['name'] for p in plans]==order and order,'预览与角色名单不符')
    items={a['id']:a for a in data['items']}
    elements={p['name']:p['element'] for p in data['profiles']}
    used=set()
    for p in plans:
        card=items[p['card']]
        if not retry or p['name'] not in data['retry']['done']:
            check(compatible(card['name'],elements[p['name']]),p['name']+' 套装属性不符，请重新预览')
        check(card['kind']=='卡带' and p['required']==card['required'],'卡带要求不符')
        ids=[p['card']]+[v['id'] for v in p['layout']]
        check(len(set(ids))==len(ids) and not used.intersection(ids),'重复装备')
        used.update(ids)
        for i in ids:
            a=items[i]
            check(not a.get('discarded'),'方案包含已弃置装备，请重新预览')
            if a['equipped'] and not retry and not full:
                check((strip and (borrow or a.get('owner'))) or a.get('owner') in order,'涉及名单外装备')
                if not borrow and a['owner'] in order:
                    check(order.index(a['owner'])<=order.index(p['name']),'未允许借用低优先级装备')
        cells=[]
        for v in p['layout']:
            a=items[v['id']]
            check(a['kind']=='驱动块' and a['shape']==v['shape'],'形状不符')
            for dx,dy in coords(v['shape']):
                x,y=dx+v['x'],dy+v['y']
                check(0<=x<5 and 0<=y<5,'拼图越界')
                cells.append(y*5+x)
        check(sorted(cells)==meta['prefs'][p['name']]['cells'] and
              not Counter(p['required'])-Counter(v['shape'] for v in p['layout']),'拼图校验失败')
    return meta,data,plans

