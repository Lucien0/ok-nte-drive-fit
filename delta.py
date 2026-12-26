"""Addition-only refresh: compare whole groups, not individual lookalike tiles."""
from collections import defaultdict
from pathlib import Path
import cv2,numpy as np
from .inventory import check

def thumbnails(folder,n):
    out=[]
    rows=(n+6)//7
    for row in range(0,rows,3):
        a=cv2.imdecode(np.frombuffer((folder/f'page{row:03}.jpg').read_bytes(),np.uint8),1)
        out.extend(page_features(a,row,n))
    return np.array(out)

def page_features(a,row,n):
    rows=(n+6)//7
    out=[]
    base=min(row,max(0,rows-4))
    guess=round(120+base*97.5-round(base*97.5/16)*16)
    stripe=a[2*(guess+21):2*(guess+47),35:160].astype(float)
    y0=guess+21+np.ptp(stripe,axis=2).mean(1).argmax()/2-34
    for i in range(row*7,min(n,(row+3)*7)):
        x=round(100.5+165*(i%7))
        y=round(2*y0+(i//7-base)*195)
        icon=cv2.resize(a[y-60:y+68,x-60:x+60],(12,13),interpolation=cv2.INTER_AREA)
        level=cv2.resize(a[y+84:y+110,x-32:x+32],(16,7),interpolation=cv2.INTER_AREA)
        symbol=cv2.resize(a[y-32:y+32,x-32:x+32],(16,16),interpolation=cv2.INTER_AREA)
        out.append(np.concatenate((icon.flatten(),symbol.flatten(),level.flatten())).astype(np.float32))
    return out

def save_index(root,scan,features):
    tmp=root/'tiles.tmp'
    with tmp.open('wb') as stream:
        np.savez_compressed(stream,scan=scan,tiles=np.asarray(features,dtype=np.uint8))
    tmp.replace(root/'tiles.npz')

def load_index(root,old):
    from zipfile import BadZipFile
    path=root/'tiles.npz'
    if not path.is_file():return None
    try:
        with np.load(path,allow_pickle=False) as index:
            if index['scan'].item()!=old.get('scan'):return None
            tiles=index['tiles']
            if tiles.dtype==np.uint8 and tiles.shape==(len(old['items']),1572):
                return tiles.astype(np.float32)
    except (OSError,ValueError,KeyError,BadZipFile,EOFError):
        return None

def key(i):
    return i['grade'],i['shape'] or i['name']

def reuse(old,previous,current):
    if len(current)<len(old) or len(previous)!=len(old):return {}
    groups=defaultdict(list)
    for j,a in enumerate(old):groups[key(a)].append(j)
    # Each entry has an icon, rarity stripe and level. No per-item substats
    # are visible in this view; re-read the entire changed group.
    keys=list(groups)
    icon=12*13*3+16*16*3
    templates=np.array([np.median(previous[v,:icon],axis=0) for v in groups.values()])
    observed=defaultdict(list)
    for j,im in enumerate(current):
        diff=abs(templates-im[:icon])
        scores=diff[:,:468].mean(1)+diff[:,468:].mean(1)*.65
        k=scores.argmin()
        if scores[k]<24:observed[keys[k]].append(j)
    cache={}
    for k,indices in groups.items():
        ids=observed[k]
        if len(ids)!=len(indices) or ids[-1]-ids[0]+1!=len(ids):continue
        if np.any(np.mean(abs(previous[indices,icon:]-current[ids,icon:]),axis=1)>16):continue
        for j,i in zip(ids,indices):
            cache[j]=dict(old[i],id=j+1)
    return cache

