"""Index the live three-column character grid without opening equipment pages."""
import json
import cv2
import numpy as np
from .inventory import check

NICK='主角昵称'
def canonical(t,text):
    name=text.replace(' ','').replace('哈尼娅','哈妮娅')
    nick=t.config.get(NICK,'')
    if name=='「零」' or (isinstance(nick,str) and nick and name==nick.replace(' ','')):
        return '主角'
    return name

def save(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=1),encoding='utf8')
    tmp.replace(path)

GRID=[(x,y) for y in (74,171,268,365) for x in (63,153,243)]

def slots(frame):
    for x,y in GRID:
        tile=frame[y*2-86:y*2+86,x*2-86:x*2+86]
        hsv=cv2.cvtColor(tile,cv2.COLOR_BGR2HSV)
        if tile[40:128,40:128].std()<18 or ((hsv[:,:,1]>85)&(hsv[:,:,2]>130)).sum()<500:
            continue
        face=cv2.cvtColor(tile[35:125,41:131],cv2.COLOR_BGR2GRAY)
        small=cv2.resize(face,(13,12),interpolation=cv2.INTER_AREA)
        signature=np.packbits(small[:,1:]>small[:,:-1]).tobytes().hex()
        yield x,y,signature

def load(path):
    try:
        data=json.loads(path.read_text(encoding='utf8'))
        if isinstance(data,dict) and all(isinstance(k,str) and isinstance(v,str) for k,v in data.items()):
            return data
    except (OSError,ValueError):pass
    return {}

def grid_sample(frame):
    # Compare portrait interiors, independent of slot detection, selection
    # rings, character animation on the right and OCR confidence.
    return np.stack([cv2.resize(frame[2*y-48:2*y+32,2*x-40:2*x+40],
                                (12,12),interpolation=cv2.INTER_AREA)
                     for x,y in GRID]).astype(np.float32)

def same_page(a,b):
    return np.count_nonzero(np.abs(a-b).mean(axis=(1,2,3))>10)<=1

def read_page(t,frame):
    cells={}
    for attempt in range(3):
        if attempt:
            t.executor.check_enabled()
            t.sleep(.3)
            fresh=t.snap()
            if not same_page(grid_sample(frame),grid_sample(fresh)):
                cells.clear()
            frame=fresh
        cells.update({(x,y):s for x,y,s in slots(frame)})
        if len(cells)==len(GRID):break
    check(cells,'未识别到角色头像，请检查分辨率与角色列表')
    return [(x,y,cells[x,y]) for x,y in GRID if (x,y) in cells]

def next_page(t):
    before=grid_sample(t.snap())
    for _ in range(3):
        t.executor.check_enabled()
        t.scroll(.16,.42,-12)
        t.sleep(.85)
        frame=t.snap()
        if not same_page(before,grid_sample(frame)):
            return frame
    return None

def discover(t,path,names,refresh=False):
    # Only use unambiguous portrait fingerprints. The name is verified again
    # immediately before entering a character's equipment page.
    known={} if refresh else load(path)
    found={}
    new={}
    t.start_grid()
    frame=t.page(0)
    incomplete=[]
    for page in range(12):
        cells=read_page(t,frame)
        for x,y,signature in cells:
            t.executor.check_enabled()
            name=new.get(signature) or known.get(signature)
            if name not in names:
                t.tap(x,y,.65)
                name=t.name_now()
                t.sleep(.18)
                t.snap()
                if not name or name!=t.name_now():
                    t.tap(x,y,.9)
                    name=t.name_now()
                    t.sleep(.25)
                    t.snap()
                    check(name and name==t.name_now(),'角色姓名不稳定，请重试')
                if name not in names:
                    t.info_set('未适配或未识别',name)
                    continue
            new[signature]=name
            found.setdefault(name,[page,x,y])
        t.info_set('角色列表',f'已识别 {len(found)} 人')
        if len(found)==len(names):break
        frame=next_page(t)
        # Only the final page may end with empty slots. Keep looking even
        # after an incomplete page, but don't publish a partial roster.
        if (frame is not None and len(cells)<len(GRID)) or (
                frame is None and [(x,y) for x,y,_ in cells]!=GRID[:len(cells)]):
            incomplete.append(str(page+1))
        if frame is None:break
    else:raise RuntimeError('未确认角色列表末尾，已停止')
    check(not incomplete or len(found)==len(names),
          '角色列表第 '+ '、'.join(incomplete)+' 页头像识别不完整，请检查后重新同步')
    check(found,'没有可用角色')
    save(path,new)
    return found

