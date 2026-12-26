"""Bound only plugin-owned run artifacts. Never recursively remove a directory."""
import json
import re
from contextlib import suppress
from datetime import datetime

STAMP='.drive-fit-run'
KEEP=3
FILES=('scan.json','scan.tmp','空幕库存.csv','库存与拼图.html','plan.json','plan.tmp',
       'before_apply.json','before_apply.tmp','applied_preview.json','actions.log')
def local(path):
    return path.resolve()==path.absolute()

def begin(root):
    folder=root/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    folder.mkdir(parents=True,exist_ok=False)
    (folder/STAMP).write_text(folder.name,encoding='ascii')
    return folder

def prune(root):
    try:
        root=root.resolve(strict=True)
        def get(name):
            p=root/name
            return json.loads(p.read_text(encoding='utf8')) if p.is_file() else {}
        data=get('latest.json')
        protected={data.get('scan'),get('preview.json').get('folder'),
                   data.get('retry',{}).get('meta',{}).get('folder')}
        pending=root/'marking.pending'
        if pending.is_file():protected.add(pending.read_text(encoding='utf8'))
        runs=[]
        for path in root.iterdir():
            if not re.fullmatch(r'\d{8}-\d{6}-\d{6}',path.name):continue
            marker=path/STAMP
            if (path.is_dir() and local(path) and marker.is_file() and local(marker)
                    and marker.read_text(encoding='ascii')==path.name):
                runs.append(path)
        runs.sort(reverse=True)
        protected.add(next((p.name for p in runs if (p/'库存与拼图.html').is_file()),None))
    except (OSError,ValueError,TypeError,AttributeError,RuntimeError):
        return
    for path in runs[KEEP:]:
        if path.name in protected:continue
        with suppress(OSError,RuntimeError):
            if not local(path):continue
            for parent,names in ((path/'flags',('scan.json','scan.tmp')),(path,FILES)):
                if not parent.is_dir() or not local(parent):continue
                for name in names:
                    f=parent/name
                    if f.is_file() and local(f):f.unlink()
                if parent!=path:
                    with suppress(OSError):parent.rmdir()
            (path/STAMP).unlink()
            with suppress(OSError):path.rmdir()

