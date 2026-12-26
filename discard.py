"""Optional bag flags. Never enter the dismantle screen or toggle a marked item."""
import re
import numpy as np
from . import inventory,reader,solver,preferences

MARK='扫描时标记弃置'
MISMATCH='卡带 · 套装与增伤属性不符'
ZERO='驱动块 · 命中 0 条'
ONE='驱动块 · 仅命中 1 条'
TWO='驱动块 · 仅命中 2 条'
HITS={0:ZERO,1:ONE,2:TWO}
OPTIONS={
    MARK:'开启后展开条件并在扫描时标记。关闭后保留勾选，仅预览。保护已装备、已强化、已锁定和状态不明的物品，不分解。',
    MISMATCH:'仅限已知属性套装搭配另一属性增伤。通用套、心灵伤害和非属性主词条不标记。',
    ZERO:'对名单内每个角色都没有有效副词条。名单为空时检查全部角色。计入未解锁词条。',
    ONE:'最适合的角色恰好命中一条。各档独立勾选。',
    TWO:'最适合的角色恰好命中两条。任一角色命中三条以上就保留。可能影响稀缺形状的拼图。'}
RULES=(MISMATCH,*HITS.values())

def options(t):
    return {k for k in OPTIONS if t.config.get(k,False)}

def reason(a,rules,targets):
    if (a['equipped'] or a.get('owner') or a['level']!=0 or a['issues']
            or a.get('locked') or a.get('discarded') or a.get('uncertain')):return ''
    if a['kind']=='卡带':
        element=solver.ELEMENTS.get(a['name'])
        main=next(iter(a['main']),'')
        m=re.fullmatch('([光暗相咒灵魂])属性异能伤害增强',main)
        if MISMATCH in rules and element and m and element!=m[1]:
            return f'{element}套配{m[1]}属性增伤'
    elif a['kind']=='驱动块' and targets and len(a['subs'])==4:
        try:keys=[solver.affix(s)[0] for s in a['subs']]
        except ValueError:return ''
        if not set(keys)<=solver.UNITS.keys():return ''
        hits=max(sum(k in target for k in keys) for target in targets)
        if hits in HITS and HITS[hits] in rules:return f'最高命中 {hits} 条'
    return ''

def targets(prefs,order):
    return [set(solver.weight_map(prefs[n])) for n in (order or prefs)]

def mark(t,i,frame,x,y,item,rules,order):
    # Re-read the actual selected panel, including all four lines, even on a cache hit.
    from .warehouse import identity
    t.sleep(.15)
    frame=inventory.panel(t)
    detail=frame[160:890,1300:1826]
    lines=reader.batch(t.executor.ocr_lib('default'),[detail])[0]
    now=reader.parse(detail,i,lines)
    if (not inventory.selected(frame,x,y) or identity(now)!=identity(item) or now['issues']
            or now['equipped'] or now['level'] or now['locked'] or now['uncertain'] or now['discarded']):
        item.update(skipped=True)
        if identity(now)==identity(item):item.update(reader.flags(detail))
        return
    t.executor.check_enabled()
    inventory.check(options(t)==rules and list(t.config['角色优先级'])==order,'弃置设置已改变，已停止')
    def stable(a):
        b=a[160:890,1300:1826]
        return (inventory.selected(a,x,y) and not reader.equipped(b) and
                np.abs(b[90:630].astype(float)-detail[90:630]).mean()<1.5)
    before=inventory.panel(t)
    inventory.check(stable(before) and not any(reader.flags(before[160:890,1300:1826]).values()),'弃置前物品状态变化，已停止')
    t.operate_click(1717/1920,235/1080,after_sleep=.32)
    for _ in range(4):
        after=inventory.panel(t)
        flags=reader.flags(after[160:890,1300:1826])
        if stable(after) and flags['discarded'] and not flags['locked']:
            item.update(flags)
            return
        t.sleep(.2)
    raise RuntimeError(f'#{i+1} 弃置状态未确认，已停止。请检查背包后重新建档，不会重复点击')

def process(t,root,folder,items,rules,order):
    groups=targets(preferences.settings(root/'preferences.json'),order)
    wanted=set()
    for i,item in enumerate(items):
        item.pop('skipped',None)
        item.pop('reason',None)
        why=reason(item,rules,groups)
        if why:
            item['reason']=why
            wanted.add(i)
    t.info_set('弃置候选',len(wanted))
    if MARK in rules and wanted:
        (root/'marking.pending').write_text(folder.name,encoding='utf8')
        def visit(i,a,x,y):
            mark(t,i,a,x,y,items[i],rules,order)
            t.info_set('本次标记',sum(bool(v.get('reason') and v.get('discarded')) for v in items))
        inventory.capture(t,folder/'flags',wanted=wanted,visitor=visit,expected=len(items))

