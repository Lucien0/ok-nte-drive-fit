from html import escape
from .solver import coords
import json

def write(folder,items,plans=(),profiles=(),strip=False):
    h=['''<!doctype html><html lang="zh"><meta charset="utf-8"><title>空幕库存与拼图</title>
<style>body{background:#10151e;color:#dbe4f2;font:15px/1.6 "Microsoft YaHei",sans-serif;max-width:1280px;margin:40px auto;padding:0 24px}
h1,h2{color:white}small,p{color:#a9bad1}article{display:inline-block;vertical-align:top;padding:20px 28px;background:#192334;margin:0 16px 20px 0;border-radius:16px}b{color:#75e8ce}
table{border-collapse:collapse;width:100%}td,th{padding:8px 6px;border-bottom:1px solid #334155;text-align:left;font-size:14px}
th{position:sticky;top:0;background:#222e40}input,select{background:#233047;font:inherit;border:1px solid #53627a;color:#fff;padding:7px 12px;border-radius:6px;margin:4px 6px 16px 0}
.grid{display:grid;grid-template-columns:repeat(5,52px);gap:3px;margin:10px 0}i{font:700 15px/48px monospace;text-align:center;border-radius:5px;color:#142235;background:#10151e}
summary{cursor:pointer}code{white-space:pre;color:#f3c477}tr:hover{background:#1c2738}</style><h1>空幕库存与拼图</h1>''']
    drives=sum(a['kind']=='驱动块' for a in items)
    h.append(f'<p>背包共 {len(items)} 件　·　驱动块 {drives} 件　·　卡带 {len(items)-drives} 件　·　已装备 {sum(a["equipped"] for a in items)} 件</p>')
    flagged=[a for a in items if a.get('reason')]
    if flagged:
        h.append(f"<details open><summary>弃置规则命中 {len(flagged)} 件 · 本次标记 {sum(bool(a.get('discarded') and not a.get('skipped')) for a in flagged)} 件</summary><table><tr><th>编号</th><th>装备</th><th>命中原因</th><th>副词条</th><th>状态</th></tr>")
        for a in flagged:
            status='跳过' if a.get('skipped') else '已弃置' if a.get('discarded') else '仅预览'
            h.append(f"<tr><td>#{a['id']}</td><td>{escape(a['name'])}</td><td>{escape(a['reason'])}</td><td>{escape('、'.join(a['subs']))}</td><td>{status}</td></tr>")
        h.append('</table></details>')
    if profiles:
        h.append('<details open><summary>当前角色装备 · '+str(len(profiles))+' 人</summary><table><tr><th>角色</th><th>当前卡带</th><th>驱动块编号</th><th>覆盖格数</th></tr>')
        for p in profiles:
            card=p['card']
            tape=('#'+str(card)+' '+escape(items[card-1]['name'])) if card else '未装配'
            h.append(f"<tr><td>{escape(p['name'])}</td><td>{tape}</td><td>{', '.join(map(str,p['ids']))}</td><td>{len(p['board'])} / 20</td></tr>")
        h.append('</table></details>')
    if plans:
        h.append('<p>名单外角色按全部卸下计算</p>' if strip else '<p>全背包调配 · 可从任何角色取用选中装备，其余保留</p>' if plans[0].get('full') else '<p>保留名单外角色装备</p>')
    projected=bool(plans and plans[0].get('potential'))
    if projected:
        count=sum(len(p['upgrades']) for p in plans)
        total=sum(len(p['layout']) for p in plans)
        cards=sum(p['card_upgrade'] for p in plans)
        h.append(f'<h2>20 级预估 · 待强化卡带 {cards}/{len(plans)} 张，驱动块 {count}/{total} 块</h2>'
                 '<p>新旧方案均按卡带和驱动块的满级主属性及全部四条副属性比较。装配不会自动强化，升级前实际表现可能下降。★ 标记待强化的卡带和驱动块。</p>')
        h.append('<details open><summary>按角色查看强化清单</summary><table><tr><th>角色</th><th>卡带与当前等级</th><th>待强化驱动块</th><th>库存编号与当前等级</th></tr>')
        for p in plans:
            card=items[p['card']-1]
            label=f"{'★ ' if p['card_upgrade'] else ''}#{p['card']} {escape(p['card_name'])}（{card['level']}级）"
            ids=p['upgrades']
            labels='　'.join(f"#{i}（{items[i-1]['level']}级）" for i in ids)
            h.append(f"<tr><td>{escape(p['name'])}</td><td>{label}</td><td>{len(ids)} 块</td><td>{labels or '已满级'}</td></tr>")
        h.append('</table></details>')
    if plans:h.append('<p>格子数字对应本次库存编号。装备来源为上次记录，实装时核对。原装备归属不完整时显示未知。未填空幕外暴击率时，暴击率全部计分。权重分用于比较同角色的方案，不能直接换算为伤害增幅。</p>')
    for p in plans:
        old=p['old'] if p.get('old_known',True) else '未知'
        rate=p.get('external_crit')
        h.append(f'<article><h2>{escape(p["name"])}　<small>{p["role"]}</small></h2>卡带 #{p["card"]} {escape(p["card_name"])} · {escape(p["card_source"])}<br>权重分 {old} → <b>{p["score"]}</b>')
        h.append('<br>空幕外暴击率 '+('未设置 · 不限制' if rate is None else f'{rate:g}% · 总暴击率按 100% 封顶'))
        if projected:
            card=items[p['card']-1]
            key,value=next(iter(p['card_main20'].items()))
            level=f"★ {card['level']}级 → 20级" if p['card_upgrade'] else '20级'
            h.append(f"<p>卡带 {level}　满级主属性 {escape(key)} {escape(value)}　副属性全解锁　{escape('、'.join(card['subs'][:4]))}</p>")
        if 'element' in p:
            h.append(f"<p>角色属性 {escape(p['element'])}　·　套装属性 {escape(p['set_element'])}　·　满足四件套</p>")
        h.append('<div class="grid">')
        cells={}
        for j,v in enumerate(p['layout']):
            for x,y in coords(v['shape']):
                cells[v['x']+x,v['y']+y]=f'<i style="background:hsl({(j*137+34)%360} 65% 72%)">{v["id"]}</i>'
        h.extend(cells.get((x,y),'<i></i>') for y in range(5) for x in range(5))
        h.append('</div>')
        for v in p['layout']:
            item=items[v['id']-1]
            level=f"{item['level']}级"
            if projected and item['level']<20:level=f'<b>★ {level} → 20级</b>'
            h.append(f'<div>#{v["id"]}　{level}　{escape(v["source"])}　→　第 {v["y"]+1} 行，第 {v["x"]+1} 列</div>')
        h.append('<details><summary>驱动块满级属性合计</summary>' if projected else '<details><summary>驱动块属性合计</summary>')
        for k in sorted(set(p['before'])|set(p['after'])):
            before=f"{p['before'].get(k,0):g}" if p.get('old_known',True) else '未知'
            h.append(f'<div>{escape(k)}　{before} → {p["after"].get(k,0):g}</div>')
        h.append('</details></article>')
    h.append('''<h2>逐件记录</h2><input id="q" placeholder="序号、名称、属性或角色"><select id="kind"><option value="">全部类型</option><option>驱动块</option><option>卡带</option></select><select id="owner"><option value="">全部状态</option><option>空闲</option><option>已装备</option><option>已弃置</option></select><b id="count"></b>
<table><thead><tr><th>序号</th><th>名称</th><th>形状</th><th>品质</th><th>等级</th><th>主属性</th><th>副属性（含未解锁）</th><th>状态</th></tr></thead><tbody>''')
    for a in items:
        state='已弃置' if a.get('discarded') else '已装备' if a['equipped'] else '空闲'
        pattern=a['shape'].replace('1','■').replace('0','·').replace('/','<br>')
        main='<br>'.join(escape(k+v) for k,v in a['main'].items())
        subs='　'.join(escape(v) for v in a['subs'])
        h.append(f'<tr data-kind="{a["kind"]}" data-state="{state}"><td>{a["id"]}</td><td>{escape(a["name"])}</td><td><code>{pattern}</code></td><td>{a["grade"]}</td><td>+{a["level"]}</td><td>{main}</td><td>{subs}</td><td>{escape(a.get("owner",state))}</td></tr>')
    h.append('''</tbody></table><script>
const [q,k,o,c]=['q','kind','owner','count'].map(id=>document.getElementById(id));
function filter(){let n=0;for(let r of document.querySelectorAll('tr[data-kind]')){
r.hidden=!!((k.value&&r.dataset.kind!==k.value)||(o.value&&r.dataset.state!==o.value)||!r.textContent.includes(q.value.trim()));if(!r.hidden)n++}c.textContent=n+' 件'}
q.oninput=k.onchange=o.onchange=filter;filter()</script></html>''')
    (folder/'库存与拼图.html').write_text(''.join(h),encoding='utf8')


