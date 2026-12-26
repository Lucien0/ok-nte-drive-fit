import re,cv2,numpy as np
from .reader import shape
from .inventory import check,panel
from .solver import coords

def board(a):
    cells=[]
    for y in range(5):
        for x in range(5):
            cx,cy=810+70*x,273+70*y
            patch=a[cy-16:cy+16,cx-16:cx+16]
            if patch.max(axis=2).mean()>145: cells.append((x,y))
    return cells

def required(a):
    keys=[]
    for x in [1546,1621,1696,1771]:
        b,g,r=cv2.split(a[651:685,x-17:x+17])
        disk=sum(v*v for v in np.ogrid[-17:17,-17:17])<295
        keys.append(shape((g>90)&(r>120)&(b<110)&disk))
    check(all(keys),'卡带要求图案不完整')
    return keys

def pattern(a,x,y):
    x,y=round(x*2),round(y*2)
    b,g,r=cv2.split(a[y-39:y+39,x-39:x+39])
    mask=((r>135)&(g>94)&(b>50))|((b>165)&(g>110)&(r<135))
    mask[:22,62:]=False
    # Lower-right padlock on locked pieces can extend the detected bounding box.
    mask[58:,65:]=False
    return shape(mask)

def clean(s):
    return s.replace('強','强').replace('倾陷','侵陷').replace('％','%').replace(' ','').replace('哈尼娅','哈妮娅')

def wearer(t):
    """Cross-check just the name strip, excluding the portrait and effects."""
    from .preferences import defaults
    from .roster import canonical
    names=defaults()
    votes=[]
    for box in [(710,445,901,478),(765,450,845,473),(750,447,860,475),(710,442,903,478)]:
        s=clean(t.txt(*box))
        if not s:
            votes.append('')
        elif s.endswith('装备中') and canonical(t,s[:-3]) in names:
            votes.append(canonical(t,s[:-3]))
        else:
            continue
        nonempty=set(votes)-{''}
        check(len(nonempty)<=1,'穿戴者识别冲突 '+str(votes))
        if votes[-1] and votes.count(votes[-1])>=2:return votes[-1]
        if not nonempty and len(votes)>=3:return ''
    raise RuntimeError('未能核实穿戴者 '+str(votes))

def selected_center(a,x,y):
    # With fewer results the grid contracts. Require both sides of the same
    # outline around the tapped slot, so an adjacent selection cannot pass.
    cx,cy=round(2*x),round(2*y)
    b,g,r=cv2.split(a[cy-26:cy+26,:560])
    edges=np.flatnonzero(((r>170)&(b>80)&(g<107)).sum(axis=0)>24)
    left=edges[(edges>=cx-81)&(edges<=cx-25)]
    right=edges[(edges>=cx+25)&(edges<=cx+81)]
    if left.size and right.size:
        l,r=float(np.median(left)),float(np.median(right))
        if 99<=r-l<=111 and abs((l+r)/2-cx)<=27:
            return round((l+r)/4)
    return None

def read_block(t,x,y,*,with_center=False):
    for delay in (.28,.55):
        a=t.tap(x,y,delay)
        center=selected_center(a,x,y)
        if center is not None:break
    check(center is not None,f'未选中驱动块，位置 {x},{y}')
    key=pattern(a,center,y)
    title=t.txt(653,67,817,100)
    m=re.search(r'\+(\d+)',title)
    check('驱动' in title and m,'未识别型号等级 '+title)
    owner=wearer(t)
    subs=[]
    for b in t.ocr(.725,.356,.906,.54):
        s=clean(b.name)
        if '提升' in s or '增加' in s:
            subs.append((b.y,s))
    record=key,int(m[1]),owner,[s for _,s in sorted(subs)]
    return (record,center) if with_center else record

def matches(record,item):
    key,lvl,owner,subs=record
    return (key==item['shape'] and lvl==item['level'] and
            [clean(s) for s in item['subs']]==subs and len(subs)==4)

def open_drives(t,name,pos):
    t.page(pos[0])
    t.tap(*pos[1:],.85)
    check(t.name_now()==name,'目标角色变化')
    t.back()
    check(t.name_now()==name and '信息' in t.title(),'未核对角色')
    t.tap(72,218,1.25)
    check('装配' in t.txt(753,473,875,523),'未进入空幕')
    t.tap(805,497,1.4)
    check('驱动块' in t.txt(159,97,258,132),'未进入手动配装')
    a=t.tap(207,115,.9)
    return None,a

def return_info(t):
    t.back()
    t.sleep(.65)
    t.tap(73,128,1.2)
    check('信息' in t.title(),'返回信息失败')


