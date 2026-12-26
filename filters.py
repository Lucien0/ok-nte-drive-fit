from .inventory import check,panel
from .solver import affix
from .manual import clean,matches,read_block,selected_center,wearer
from .database import read_card
import cv2

SHAPES=dict(zip(('11','1/1','111','1/1/1','10/11','11/10','11/01','01/11','1111','1/1/1/1','011/110','01/11/10'),
                [(249+46.7*j,y) for y,count in ((153,2),(232,6),(312,4)) for j in range(count)]))
KEYS='生命值% 攻击力% 防御力% 生命值 攻击力 防御力 暴击率 暴击伤害 环合强度 侵陷强度 伤害增加'.split()

def tap(t,x,y,wait=.23):
    t.operate_click(x/800,y/450,after_sleep=wait)

def is_pink(a,x,y):
    px,py=int(2.4*x),int(2.4*y)
    b,g,r=cv2.split(a[py-10:py+10,px-104:px-66])
    return ((r>190)&(b>100)&(g<135)).mean()>.6

def reset(t,close=True):
    tap(t,34,418,.43)
    panel(t)
    check('重置' in t.txt(635,478,750,516),'未找到筛选重置')
    tap(t,577,415,.32)
    if close:tap(t,713,415,.45)

def narrow(t,item):
    drive=item['kind']=='驱动块'
    reset(t,False)
    t.scroll(.79,.56,48)
    t.sleep(.4)
    if drive:
        tap(t,641,170,.38)
        panel(t)
        check('筛选' in t.txt(405,78,562,122),'形状筛选未打开')
        tap(t,*SHAPES[item['shape']])
        tap(t,490,370,.45)
    # Expansion persists across successive searches on some clients.
    t.scroll(.81,.56,-55)
    t.sleep(.43)
    a=panel(t)
    if '生命值百分比' not in t.txt(625,157,770,193):
        # Locate the substat expansion control in the scrolled view.
        labels=[b for b in t.ocr(.646,.18,.967,.87) if '展开' in b.name]
        check(labels,'无法展开副属性筛选')
        t.operate_click(max(labels,key=lambda b:b.y),after_sleep=.38)
        t.scroll(.81,.57,-55)
        t.sleep(.44)
        a=panel(t)
    check('生命值百分比' in t.txt(625,157,770,193),'副属性筛选位置不符')
    chosen={KEYS.index(affix(s)[0]) for s in item['subs']}
    check(len(chosen)==4,'需要四个不同副属性')
    def active():
        return {j for j in range(len(KEYS)) if is_pink(a,581+128*(j%2),145+26.65*(j//2))}
    for attempt in range(3):
        missed=active()^chosen
        if not missed:break
        for j in sorted(missed):
            tap(t,581+128*(j%2),145+26.65*(j//2),.2+attempt*.12)
        t.sleep(.25)
        a=panel(t)
    check(active()==chosen,'副属性筛选失败 #'+str(item['id']))
    for _ in range(2):
        if is_pink(a,581,375):break
        tap(t,581,375,.4)
        a=panel(t)
    check(is_pink(a,581,375) and active()==chosen,'未选中四项匹配 #'+str(item['id']))
    tap(t,711,414,.52)

def locate(t,item,owner):
    drive=item['kind']=='驱动块'
    narrow(t,item)
    a=panel(t)
    for i in range(16):
        # Aim inside both the compact filtered grid and the scrolling grid.
        x,y=46+61*(i%4),161+70*(i//4)
        if a[y*2-22:y*2+22,x*2-22:x*2+22].max()<80:break
        if drive:
            rec,x=read_block(t,x,y,with_center=True)
            actual=rec[2]
            if not matches(rec,item):continue
            if t.txt(873,112,930,146)!=item['main']['攻击力'] or t.txt(873,143,930,173)!=item['main']['生命值']:continue
        else:
            image=t.tap(x,y,.37)
            center=selected_center(image,x,y)
            if center is None:continue
            x=center
            actual=wearer(t)
            title,main,val,*subs=read_card(t.executor.ocr_lib('default'),image)
            if not (item['name'] in title and title.endswith('+'+str(item['level'])) and
                    val in item['main'].values() and main in [clean(k) for k in item['main']] and
                    subs==[clean(s) for s in item['subs']]):continue
        if callable(owner):
            if owner(actual):return x,y,actual
            continue
        if actual==owner:return x,y
    raise RuntimeError(f"筛选后未核实 #{item['id']}，已停止")

