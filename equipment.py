"""Apply an explicit fresh or saved plan after verifying its equipment."""
from .manual import open_drives,return_info,board,required,read_block,matches,wearer
from .inventory import panel,check
from .filters import locate,reset
from .solver import coords

def drag_item(t,x,y,tx,ty):
    """Keep the NTE game cursor and held mouse messages on the same path."""
    import time
    from src.interaction.NTEInteraction import NTEInteraction
    io=t.executor.interaction
    if not isinstance(io,NTEInteraction):
        t.operate(lambda:t.swipe_relative(x/960,y/540,tx/960,ty/540,duration=.7,settle_time=.3))
        return
    def drag():
        def move(i):
            px=round((x+(tx-x)*i/32)*t.width/960)
            py=round((y+(ty-y)*i/32)*t.height/540)
            io._cursor_sync.set_cursor_pos(io.capture.get_abs_cords(px,py))
            io.move(px,py,down_btn=int(i>0))
            return px,py
        start=move(0)
        time.sleep(.12)
        io.mouse_down(*start)
        try:
            time.sleep(.25)
            for i in range(1,33):
                move(i)
                time.sleep(.022)
            time.sleep(.25)
        finally:
            io.mouse_up()
        time.sleep(.18)
    t.operate(drag)

def card_method(t):
    action=t.txt(664,476,796,519)
    if action in ('装配','装备','穿戴','替换'):return 'button'
    # An empty socket only offers a full-width Enhance button. Never click it.
    check(t.txt(659,473,930,523)=='强化','未确认卡带装配方式 '+action)
    return 'drag'

def confirm_transfer(t,kind,donor):
    """Only confirm an explicit transfer for an already verified worn item."""
    from .manual import clean
    buttons=[b for b in t.ocr(.50,.50,.81,.84)
             if clean(b.name) in ('确认','确定','继续','确认装配','确认替换','确认装备','确认穿戴')]
    if not buttons:return  # Direct transfers are verified by board/owner below.
    msg=clean(t.txt(200,100,760,432)).replace('「零」','主角')
    check(len(buttons)==1 and ('取消' in msg or '返回' in msg)
          and (kind in msg or donor in msg)
          and any(w in msg for w in ('装配','穿戴','替换','装备','转移','卸下'))
          and not any(w in msg for w in ('消耗','强化','分解','购买','丢弃','销毁','覆盖方案')),
          f'{donor} 的{kind}转移提示不明确，已停止')
    t.operate_click(buttons[0],after_sleep=1.1)
    t.snap()

def apply_all(t,profiles,plans,items,strip,folder,*,borrow,done,checkpoint,partial=(),full=False,grid_open=False):
    from .manual import clean
    from .warehouse import inspect,set_owner
    people={p['name']:p for p in profiles}
    byid={v['id']:v for v in items}
    goals={q['name']:q for q in plans}
    order=list(goals)
    check(len(goals)==len(plans) and plans and set(order)<=people.keys(),'角色名单异常')
    wanted={n:{q['card']}|{v['id'] for v in q['layout']} for n,q in goals.items()}
    check(sum(map(len,wanted.values()))==len(set().union(*wanted.values())),'装备重复')
    visits=order+[n for n in people if strip and n not in goals]
    check(done==visits[:len(done)],'断点与当前角色顺序不匹配')
    started=False
    changed=False
    def log(s):
        with (folder/'actions.log').open('a',encoding='utf8') as f:print(s,file=f)
        t.info_set('当前操作',s)
    def unload(n,ids,a):
        nonlocal changed
        occupied=set(board(a))
        while ids:
            if occupied:
                for attempt in range(3):
                    if attempt:t.sleep(.35)
                    rec=read_block(t,47,161)
                    same=[j for j in ids if byid[j]['kind']=='驱动块' and matches(rec,byid[j])]
                    if rec[2]==n and same:break
                check(rec[2]==n,f'{n} 首块归属不符，识别到 {rec[2] or "空白"}')
                check(same,f'{n} 首块形状、等级或词条不符，识别到 {rec}')
                i=same[0]
            else:
                i=next(iter(ids))
                check(byid[i]['kind']=='卡带','棋盘与卸下清单不符')
                t.tap(86,115,.55)
                locate(t,byid[i],n)
            item=byid[i]
            check('卸下' in t.txt(664,476,796,520),'未核实卸下按钮')
            log(f'{n} 卸下 #{i}')
            a=t.tap(727,496,.9)
            if item['kind']=='驱动块':
                new=set(board(a))
                check(new<occupied and len(occupied-new)==item['shape'].count('1'),'卸下位置未核实')
                occupied=new
            else:
                check('装备中' not in t.txt(711,443,903,478) and '驱动块' in t.txt(159,97,258,132),'卡带未卸下')
            changed=True
            ids.remove(i)
            set_owner(item,'')
            checkpoint(done,[])
            if item['kind']=='卡带':reset(t)

    for idx in range(len(done),len(visits)):
        n=visits[idx]
        t.info_set('状态',f'{idx+1}/{len(visits)} · {n} · 核对当前穿戴')
        if not started and grid_open:started=True
        elif started:t.grid()
        else:
            t.start_grid()
            started=True
        _,a=open_drives(t,n,people[n]['pos'])
        worn,a=inspect(t,n,a,byid,set(done))
        def permitted(owner):
            if not owner:return True
            if owner not in people or owner in done or owner==n:return False
            return full or (borrow if owner in goals else strip)
        def fetch(i):
            t.info_set('定位装备',f'{n} #{i}')
            return locate(t,byid[i],permitted)
        def complete(label):
            done.append(n)
            checkpoint(done,[])
            log(n+' '+label)
            return_info(t)
        if n not in goals:
            unload(n,worn,a)
            complete('已全部卸下')
            continue
        q=goals[n]
        card=q['card']
        if worn==wanted[n] and len(board(a))==20 and required(a)==q['required']:
            complete('已符合方案')
            partial=[]
            continue
        # Only resume a partial layout when the board and every worn ID agree.
        placed=[v for v in q['layout'] if v['id'] in partial]
        occupied={(v['x']+x,v['y']+y) for v in placed for x,y in coords(v['shape'])}
        if not (partial and set(board(a))==occupied and worn=={card}|{v['id'] for v in placed}):
            placed=[]
            occupied=set()
            unload(n,worn-{card},a)
            a=t.tap(207,115,.65)
            check(not board(a),'棋盘未清空')
        partial=[]
        keep=card in worn
        checkpoint(done,[v['id'] for v in placed])
        if not keep:
            t.tap(87,115,.6)
            x,y,donor=fetch(card)
            method=card_method(t)
            changed=True
            log(f"{n} 装入卡带 #{q['card']}" + (f" · 从{donor}转移" if donor else ''))
            if method=='drag':
                drag_item(t,x,y,475,412)
                t.sleep(1)
                t.snap()
            else:
                t.tap(728,498,.9)
            if donor:confirm_transfer(t,'卡带',donor)
            check(wearer(t)==n,'卡带装配未核实')
            set_owner(byid[card],n)
            checkpoint(done,[])
            reset(t)
            a=t.tap(207,115,.6)
        for v in q['layout']:
            if v in placed:continue
            i=v['id']
            x,y,donor=fetch(i)
            dx,dy=v['x'],v['y']
            points=coords(v['shape'])
            tx=405+35*(dx+max(x0 for x0,y0 in points)/2)
            ty=136.5+35*(dy+max(y0 for x0,y0 in points)/2)
            changed=True
            log(f'{n} 放置 #{i} 到 {dx+1},{dy+1}' + (f' · 从{donor}转移' if donor else ''))
            drag_item(t,x,y,tx,ty)
            t.sleep(.8)
            if donor:
                t.snap()
                confirm_transfer(t,'驱动块',donor)
            a=panel(t)
            occupied.update((dx+x0,dy+y0) for x0,y0 in points)
            check(set(board(a))==occupied,'未核实落点，停止操作，请检查棋盘')
            set_owner(byid[i],n)
            placed.append(v)
            checkpoint(done,[z['id'] for z in placed])
            reset(t)
        check(required(a)==q['required'] and len(occupied)==20,'未通过卡带要求复核')
        complete('装配完成')
    if started:
        t.back()
        t.ensure_main()
    return changed
