from pathlib import Path
import re,json,time,cv2
import numpy as np

def check(ok,msg):
    if not ok: raise RuntimeError(msg)

def panel(task):
    task.next_frame()
    return cv2.resize(task.frame[:,:,:3],(1920,1080),interpolation=cv2.INTER_AREA)

def selected(a,x,y):
    b,g,r=cv2.split(a[int(y*2)-30:int(y*2)+30,int(x*2)-86:int(x*2)-72])
    return ((r>185)&(g<105)&(b>87)&(b<185)).sum()>75

def total(t):
    raw=t.txt(58,53,172,82)
    m=re.search(r'空幕(\d+)/(\d+)',raw)
    check(m and 0<int(m[1])<=int(m[2]),'须在背包空幕页 '+raw)
    return int(m[1])

def to_top(t):
    for _ in range(10):
        a=panel(t)
        if a[179:201,1279:1285,1].mean()>125: return
        t.scroll(.36,.46,220)
        t.sleep(.4)
    raise RuntimeError("未到列表顶部")

def capture(t,folder,start=0,wanted=None,visitor=None,expected=None,features=None,on_detail=None):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    t.next_frame()
    n=total(t)
    check(expected is None or expected==n,"背包数量已变化")
    to_top(t)
    rows=(n+6)//7
    meta={'total':n,'captured':start,'complete':False}
    def save():
        f=folder/'scan.tmp'
        f.write_text(json.dumps(meta),encoding='utf8')
        f.replace(folder/'scan.json')
    save()
    pos=0
    for row in range(0,rows,3):
        if (row+3)*7<=start: continue
        indices=[i for i in range(max(start,row*7),min(n,(row+3)*7)) if wanted is None or i in wanted]
        if wanted and not indices:continue
        base=min(row,max(0,rows-4))
        delta=round(base*97.5/16)-pos
        while delta>0:
            step=min(delta,200)
            t.scroll(.36,.46,-step)
            t.sleep(.55)
            pos+=step
            delta-=step
        a=panel(t)
        check(total(t)==n,'背包发生变化')
        off=base*97.5-pos*16
        # Determine vertical registration from the quality stripe on each row.
        guess=round(120+off)
        stripe=a[2*(guess+21):2*(guess+47),125:250,:].astype(float)
        peak=np.ptp(stripe,axis=2).mean(1)
        y0=guess+21+peak.argmax()/2-34
        check(abs(y0-guess)<12 and peak.max()>70,f'第{row+1}排位置异常 {y0} {guess}')
        if base==rows-4 and rows>4:
            check(a[901:925,1279:1285,1].mean()>100,'未确认背包底部')
        if features is not None:
            from .delta import page_features
            # Match the legacy JPEG baseline without persisting a screenshot.
            page=cv2.imdecode(cv2.imencode('.jpg',a[:,90:1300])[1],1)
            features.extend(page_features(page,row,n))
        if wanted==set():t.info_set('对比背包',f'{min(n,(row+3)*7)}/{n}')
        for i in indices:
            x=95.25+82.5*(i%7)
            y=y0+(i//7-base)*97.5
            for attempt in range(3):
                t.operate_click(x/960,y/540,after_sleep=.115+attempt*.17)
                a=panel(t)
                if selected(a,x,y): break
            else: raise RuntimeError(f'未选中第{i+1}格，已停止')
            if visitor:
                visitor(i,a,x,y)
                continue
            on_detail(i,a[160:890,1300:1826].copy())
            meta['captured']=i+1
            if i%7==6:
                save()
                t.info_set('已采集',f'{i+1}/{n}')
    check(total(t)==n,'背包数量不一致')
    meta['captured']=n
    meta['details']=n if wanted is None else len(wanted)
    meta['complete']=True
    save()
    return n


