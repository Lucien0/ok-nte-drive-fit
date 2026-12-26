import cv2, numpy as np, re
from pathlib import Path

def line(a,y,x1,x2,white=False):
    b=cv2.cvtColor(a[y-17:y+17,x1:x2],cv2.COLOR_BGR2GRAY)
    if white: b=255-b
    ink=b< (144 if white else 183)
    cols=np.where(ink.sum(0)>1)[0]
    if len(cols):
        b=b[:,max(0,cols[0]-5):cols[-1]+6]
    return cv2.cvtColor(b,cv2.COLOR_GRAY2BGR)

def crops(a):
    drive=a[393:404,19:43].mean()<150
    yield line(a,109,214,509,True)
    yield line(a,161,221,368,True)
    yield line(a,350,54,350)
    yield line(a,350,375,493)
    yield line(a,396,388,493) if drive else line(a,161,221,368,True)
    for k in range(4):
        yield line(a,round((471 if drive else 425)+k*46.3),54,364)

def batch(ocr,images):
    flat=[v for a in images for v in crops(a)]
    ans=ocr.ocr(flat,det=False,cls=False)[0]
    return [[s.replace(' ','').replace('％','%') for s,_ in ans[i:i+9]] for i in range(0,len(flat),9)]


def shape(mask,limit=4):
    # Fit a connected tile pattern to the bounding box. Read orientation as displayed.
    y,x=np.where(mask)
    if x.size<5: return ''
    area=mask[y.min():y.max()+1,x.min():x.max()+1]
    h,w=area.shape
    candidates=[]
    for rows in range(1,5):
        for cols in range(1,5):
            if rows*cols<2 or rows*cols>9: continue
            pitch=w/cols
            diff=abs(h/rows-pitch)/max(pitch,h/rows)
            if diff>.27: continue
            a=cv2.resize(area.astype('float32'),(cols,rows),interpolation=cv2.INTER_AREA)
            cells=a>.43
            if not (2<=cells.sum()<=limit) or not cells.any(0).all() or not cells.any(1).all():continue
            key='/'.join(''.join('1' if v else '0' for v in row) for row in cells)
            candidates.append((diff+np.abs(a-cells.astype(float)).mean(),key))
    return min(candidates)[1] if candidates else ''

def geometry(a):
    b,g,r=cv2.split(a[106:269,28:199])
    return shape(((g>175)&(r>232))|((b>230)&(g>95)))

def equipped(a):
    b,g,r=cv2.split(a[18:56,413:516])
    return int(((g>46)&(g.astype(float)-r>12)).sum())>60

# Binary silhouettes of the inactive bin and open padlock, normalized to 1080p.
_MASKS=[np.unpackbits(np.frombuffer(bytes.fromhex(s),np.uint8)).reshape(28,24).astype(bool)
        for s in ['000000000000000000000000003c00007e0003ffc007ffe003ffc00000001ffff83ffffc3ffffc1ffff80ffff00f99f00f99f00f99f00f99f00f99f00f99f00f99f00f99f00ffff007ffe003ffc0000000000000', '000000000000000000003c0000ff0001ff8001e7800383c003818003800003800007ffe00ffff01ffff81ffff81fe7f81fc3f81fc3f81fe7f81fe7f81fe7f81ffff81ffff80ffff007ffe0000000000000000000']]

def flags(a):
    trash,lock=[a[61:89,x-12:x+12] for x in (417,486)]
    def inactive(icon,mask):
        pixels=icon.mean(2)
        return (np.ptp(icon,axis=2).mean()<12 and np.count_nonzero((pixels>57)!=mask)<68 and
                65<pixels[mask].mean()<119 and (icon.max(2)>153).sum()<12)
    free=inactive(lock,_MASKS[1])
    empty=inactive(trash,_MASKS[0])
    bright=trash.max(2)>155
    marked=not empty and free and bright[_MASKS[0]].mean()>.55
    return dict(locked=not free,discarded=bool(marked),uncertain=not (empty or marked))

def parse(a,i,lines):
    title,level,main,value,hp,*subs=lines
    drive=a[393:404,19:43].mean()<150
    b,g,r=a[229:242,309:394].mean((0,1))
    grade='橙' if g>b else '紫' if r>g else '蓝'
    lvl=int(level.strip('+')) if level.strip('+').isdigit() else -1
    problems=[]
    if lvl not in range(21): problems.append('等级')
    if not main or not re.fullmatch(r'\d+(\.\d+)?%?',value):problems.append('主属性')
    if drive and not hp.isdigit(): problems.append('生命值')
    if not all(re.fullmatch(r'.+?(?:增加|提升)\d+(?:\.\d+)?%?',s) for s in subs):problems.append('副属性')
    pattern=geometry(a) if drive else ''
    if drive and pattern.count('1') not in (2,3,4):problems.append('形状')
    if drive and grade=='橙' and lvl in (0,20) and hp!=str((56 if lvl==0 else 280)*pattern.count('1')):
        problems.append('型号校验')
    name=f"{pattern.count('1')}型驱动" if drive else title.strip('「」')
    return dict(id=i+1,kind='驱动块' if drive else '卡带',name=name,shape=pattern,
                grade=grade,level=lvl,main={main:value,**({'生命值':hp} if drive else {})},
                subs=subs,equipped=equipped(a),issues=problems,**flags(a))

def export(folder,items):
    import csv
    folder=Path(folder)
    with (folder/'空幕库存.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f)
        w.writerow('序号 类别 名称 形状 品质 等级 主属性 副属性1 副属性2 副属性3 副属性4 装备状态 待复核 弃置状态 弃置原因'.split())
        for a in items:
            w.writerow([a[k] for k in ('id','kind','name','shape','grade','level')]+
                       [' '.join(k+v for k,v in a['main'].items()),*a['subs'],
                        '已装备' if a['equipped'] else '空闲',' '.join(a['issues']),
                        '已弃置' if a.get('discarded') else '跳过' if a.get('skipped') else '锁定或未确认' if a.get('locked') or a.get('uncertain') else '候选' if a.get('reason') else '',a.get('reason','')])

class BatchReader:
    def __init__(self,t):
        self.task=t
        self.pending=[]
        self.items={}

    def add(self,index,frame):
        self.pending.append((index,frame))
        if len(self.pending)>=14:self.flush()

    def flush(self):
        if not self.pending:return
        t=self.task
        t.executor.check_enabled()
        frames=[a for _,a in self.pending]
        lines=batch(t.executor.ocr_lib('default'),frames)
        for (i,a),row in zip(self.pending,lines,strict=True):
            item=parse(a,i,row)
            if item['kind']=='卡带':
                from .database import needs
                item['required']=needs(a)
                if not all(item['required']):item['issues'].append('卡带图案')
            self.items[i]=item
        self.pending.clear()
        t.info_set('已识别',len(self.items))
