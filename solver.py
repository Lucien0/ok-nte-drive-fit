"""按优先级独占库存，固定方向精确覆盖，驱动块和卡带按满级评分。"""
from collections import Counter, defaultdict
from functools import lru_cache
import re
ELEMENTS={'失落光芒':'光','真红：双生蝶':'咒','森林萤火之心':'灵','恶魔之血：诅咒':'魂',
          '恶魔之血：魂伤':'魂','街头拳王':'相','迪亚波罗斯':'暗'}

def compatible(name,element):
    return ELEMENTS.get(name,element)==element

def affix(s):
    m=re.fullmatch(r'(.+?)(?:增加|提升)(\d+(?:\.\d+)?)(%?)',s.replace('倾陷','侵陷'))
    if not m: raise ValueError('未知词条 '+s)
    k=m[1]
    if k in ('攻击力','防御力','生命值'): k+=m[3]
    if k=='伤害':k='伤害增加'
    return k,float(m[2])

# Level 20 by rarity and occupied cells. The game rounds attack per model.
# https://nod.wiki/zh-cn/nte/wiki?nte=growth
DRIVE_20={
    '橙':{2:(42,560),3:(63,840),4:(84,1120)},
    '紫':{2:(34,448),3:(50,672),4:(67,896)},
    '蓝':{2:(25,336),3:(38,504),4:(50,672)},
}

QUALITY={'橙':1,'紫':.8,'蓝':.6}
CARD_20={'攻击力':37.5,'生命值':37.5,'防御力':52.5,'治疗加成':34.5,
         '暴击率':30,'暴击伤害':60,'环合强度':180,'倾陷强度':180,'侵陷强度':180}

def card_main20(card):
    result={}
    for key in card['main']:
        base=37.5 if key.endswith('伤害增强') else CARD_20[key]
        value=base*QUALITY[card['grade']]
        result[key]=str(round(value)) if key.endswith('强度') else f'{value:.2f}%'
    return result

def stats(item,potential=False):
    project=potential and item['kind']=='驱动块'
    if project:
        atk,hp=DRIVE_20[item['grade']][item['shape'].count('1')]
        values=Counter(攻击力=atk,生命值=hp)
    else:
        main=card_main20(item) if potential and item['kind']=='卡带' else item['main']
        values=Counter({k:float(str(v).strip('%')) for k,v in main.items()})
    for s in item['subs'][:4 if potential else item['level']//5]:
        k,v=affix(s)
        values[k]+=v
    return values

def coords(pattern):
    return [(x,y) for y,row in enumerate(pattern.split('/')) for x,c in enumerate(row) if c=='1']

def tilings(board,patterns,required):
    cells=set(map(tuple,board))
    masks=defaultdict(list)
    for key in sorted(patterns):
        offsets=coords(key)
        for x,y in cells:
            dx=x-offsets[0][0]
            dy=y-offsets[0][1]
            placed={(dx+i,dy+j) for i,j in offsets}
            if placed<=cells:
                mask=sum(1<<(5*j+i) for i,j in placed)
                masks[mask&-mask].append((key,dx,dy,mask))
    need=Counter(required)
    used=Counter()
    path=[]
    seen=set()
    def visit(rem):
        if not rem:
            combo=tuple(sorted((k,v) for k,v in used.items() if v))
            if combo not in seen and not (need-used):
                seen.add(combo)
                yield tuple(path)
            return
        if sum((need[k]-used[k])*k.count('1') for k in need if used[k]<need[k])>rem.bit_count():
            return
        for key,x,y,m in masks[rem&-rem]:
            if rem&m!=m or used[key]>=patterns[key]: continue
            used[key]+=1
            path.append((key,x,y))
            yield from visit(rem^m)
            path.pop()
            used[key]-=1
    yield from visit(sum(1<<(5*y+x) for x,y in cells))

def solve(pool,p,order,borrow=True,potential=True,original=None):
    name=p['name']
    allowed=set(order[order.index(name)+1:] if borrow else [])
    weights=p['weights']
    by=defaultdict(list)
    for a in pool:
        if a['kind']!='驱动块' or a['issues']: continue
        if a['equipped'] and a.get('owner') not in allowed|{name}:continue
        v=stats(a,potential)
        cr=v.pop('暴击率',0)
        score=sum(weights.get(k,0)*n for k,n in v.items())
        if a['shape'].count('1')==p['type']:
            if p['crit_trait']:cr+=p['bonus']
            else:score+=p['bonus']
        by[a['shape']].append((score,cr,a))
    cap=float('inf') if p['base_crit'] is None else max(0,100-p['base_crit'])
    cw=weights.get('暴击率',0)
    best=None
    def quality(vals):
        return round(sum(b for b,c,a in vals)+cw*min(cap,sum(c for b,c,a in vals)),3)
    current=[]
    for item in (original if original is not None else pool):
        if item['kind']=='驱动块' and item.get('owner')==name:
            v=stats(item,potential)
            cr=v.pop('暴击率',0)
            bonus=p.get('bonus',5) if item['shape'].count('1')==p['type'] else 0
            if p['crit_trait']:cr+=bonus;bonus=0
            current.append((sum(weights.get(k,0)*n for k,n in v.items())+bonus,cr,item))
    previous=quality(current)+cw*(min(p['old_cap'],sum(c for b,c,a in current))-min(cap,sum(c for b,c,a in current)))
    # For each shape/count retain the best uncapped score at each reachable crit rate.
    def update(table,rate,entry):
        if rate not in table or entry[:3]>table[rate][:3]: table[rate]=entry

    @lru_cache(None)
    def choices(k,n):
        dp=[{} for _ in range(n+1)]
        dp[0][0]=(0,0,0,())
        for v in by[k]:
            b,c,a=v
            for j in range(n,0,-1):
                for rate,(s,z,q,vs) in dp[j-1].items():
                    update(dp[j],min(cap,round(rate+c,4)),(s+b,z-int(a.get('owner') in allowed),
                        q+int(a.get('owner')==name),vs+(v,)))
        return dp[n]

    for places in tilings(p['board'],{k:len(v) for k,v in by.items()},p['required']):
        counts=Counter(k for k,x,y in places)
        dp={0:(0,0,0,())}
        for k,n in counts.items():
            nxt={}
            for rate,(s,z,q,vs) in dp.items():
                for extra,(v,j,h,add) in choices(k,n).items():
                    update(nxt,min(cap,round(rate+extra,4)),(s+v,z+j,q+h,vs+add))
            dp=nxt
        for _,(s,z,q,vals) in dp.items():
            key=(quality(vals),z,q)
            if best is None or key>best[0]:
                bins=defaultdict(list)
                for val in vals:bins[val[2]['shape']].append(val)
                best=(key,[bins[k].pop() for k,x,y in places],places)
    if not best: return None
    key,pick,places=best
    def totals(items):
        total=Counter()
        for b,c,a in items: total.update(stats(a,potential))
        return {k:round(n,3) for k,n in total.items()}
    return dict(name=name,role=p['role'],old=previous,score=key[0],before=totals(current),after=totals(pick),
                layout=[dict(id=v[2]['id'],shape=k,x=x,y=y,source=v[2].get('owner','空闲')) for v,(k,x,y) in zip(pick,places)])



UNITS={'暴击率':1,'暴击伤害':2,'伤害增加':1,'攻击力%':1.25,'攻击力':8,
       '生命值%':1.25,'生命值':100,'防御力%':1.75,'防御力':8,'环合强度':6,'侵陷强度':6}

def weight_map(guide):
    keys=[k.replace('倾陷','侵陷') for k in guide['subs']]
    return {k:2*(.8**i)/UNITS[k] for i,k in enumerate(keys)}

def card_value(card,p,g,potential=True):
    if not card:return 0,0
    w=p['weights']
    main,value=next(iter((card_main20(card) if potential else card['main']).items()))
    k=main
    if main in ('生命值','攻击力','防御力'):k+='%'
    if main.startswith(p['element']+'属性'): k='本属性伤害'
    main_score=30*(.82**g['main'].index(k)) if k in g['main'] else 0
    set_score=32*(.72**g['cards'].index(card['name'])) if card['name'] in g['cards'] and compatible(card['name'],p['element']) else 0
    scale=QUALITY[card['grade']]
    main_score*=scale*(1 if potential else .2+.04*card['level'])
    sub=stats(dict(card,main={}),potential)
    cr=sub.pop('暴击率',0)
    if k=='暴击率':cr+=float(value.strip('%'))
    return main_score+set_score+sum(w.get(key,0)*v for key,v in sub.items()),cr

def allocate(items,profiles,order,guides,borrow=True,potential=True,strip=False,*,full=False):
    profiles={p['name']:p for p in profiles}
    sources={a['id']:a.get('owner','穿戴者待核对' if a['equipped'] else '空闲') for a in items}
    if len(set(order))!=len(order) or not order or not set(order)<=profiles.keys():raise ValueError('请检查角色优先级')
    pool=[dict(a) for a in items if not a.get("discarded")]
    if full or (strip and borrow):
        # The remaining pool is exclusive. Wearers affect transfers, not eligibility.
        for a in pool:
            a['equipped']=False
    elif strip:
        for a in pool:
            if a['equipped'] and a.get('owner') not in order and (a.get('owner') or borrow):
                a['equipped']=False
                a.pop('owner',None)
    plans=[]
    for idx,name in enumerate(order):
        p=dict(profiles[name])
        g=guides[name]
        w=weight_map(g)
        p.update(role=g['subs'][0]+'优先',weights=w,type=g['type'],board=[(i%5,i//5) for i in g['cells']])
        trait=p['trait']
        m=re.search(r'([0-9.]+)%',trait)
        p['crit_trait']='暴击率' in trait
        p['bonus']=float(m[1]) if m else 0
        current=items[p['card']-1] if p['card'] else None
        old_card,old_cr=card_value(current,p,g,potential)
        # An explicit zero still enables the cap. An unset rate leaves every point valuable.
        base=g.get('external_crit')
        room=float('inf') if base is None else 100-base
        p['old_cap']=max(0,room-old_cr)
        candidates={}
        allowed={name}|(set(order[idx+1:]) if borrow else set())
        for a in pool:
            if a['kind']!='卡带' or a['issues'] or (a['equipped'] and a.get('owner') not in allowed):continue
            if a['name'] not in g['cards'] or not compatible(a['name'],p['element']):continue
            score,cr=card_value(a,p,g,potential)
            key=(a['name'],cr,tuple(sorted(a['required'])))
            val=(score,a.get('owner')==name,not a['equipped'],-a['id'])
            if key not in candidates or candidates[key][0]<val:candidates[key]=(val,a)
        best=None
        for (_,cr,_),(v,card) in candidates.items():
            p.update(required=card['required'],base_crit=None if base is None else base+cr)
            plan=solve(pool,p,order,borrow,potential,items)
            if not plan:continue
            cw=w.get('暴击率',0)
            plan['old']=round(plan['old']+old_card+min(room,old_cr)*cw,2)
            plan['score']=round(plan['score']+v[0]+min(room,cr)*cw,2)
            plan.update(card=card['id'],card_name=card['name'],previous_card=p['card'],required=card['required'],
                        potential=potential,card_source=card.get('owner','空闲'))
            rank=(plan['score'],card['id']==p['card'],not card['equipped'])
            if best is None or rank>best[0]:best=rank,plan
        if not best:raise RuntimeError(name+' 找不到完整四件套，请增加候选卡带或调整借用规则')
        plan=best[1]
        plan['full']=full
        plan['external_crit']=g.get('external_crit')
        plan['old_known']=not any(a['equipped'] and not a.get('owner') for a in items) or (
            bool(current) and sum(items[i-1]['shape'].count('1') for i in p['ids'])==len(p['board']))
        plan['card_source']=sources[plan['card']]
        for block in plan['layout']:block['source']=sources[block['id']]
        plan['element']=p['element']
        plan['set_element']=ELEMENTS.get(plan['card_name'],'通用')
        plan['upgrades']=[v['id'] for v in plan['layout'] if potential and items[v['id']-1]['level']<20]
        selected=items[plan['card']-1]
        plan['card_upgrade']=potential and selected['level']<20
        if potential:plan['card_main20']=card_main20(selected)
        plans.append(plan)
        assigned={plan['card']}|{a['id'] for a in plan['layout']}
        for a in pool:
            if a.get('owner')==name:
                a.pop('owner')
                a['equipped']=False
        pool=[a for a in pool if a['id'] not in assigned]
    return plans




