from pathlib import Path
import json
from .solver import compatible

SUBS='暴击率 暴击伤害 伤害增加 攻击力% 攻击力 生命值% 生命值 防御力% 防御力 环合强度 倾陷强度'.split()
MAIN='暴击率 暴击伤害 本属性伤害 攻击力% 生命值% 防御力% 环合强度 倾陷强度 治疗加成'.split()
SETS='恶魔之血：诅咒 迪亚波罗斯 失落光芒 街头拳王 真红：双生蝶 森林萤火之心 音速蓝刺猬 守卫王国 影之信条 小小大冒险 缇娅的夜间酒馆 静谧山庄'.split()
def defaults():
    return json.loads(Path(__file__).with_name('guides.json').read_text(encoding='utf8'))

def settings(path):
    d=defaults()
    if path.exists():
        for n,v in json.loads(path.read_text(encoding='utf8')).items():
            if v.get('url','').endswith('/characters/zero/'):n='主角'
            if n in d:
                if 'external_crit' in v:
                    rate=float(v['external_crit'])
                    if 0<=rate<=100:d[n]['external_crit']=rate
                for k in ('subs','main'):d[n][k]=v[k]
                d[n]['cards']=[c for c in v['cards'] if compatible(c,d[n]['element'])] or d[n]['cards']
    return d

def edit(path,testing=False):
    from PySide6.QtWidgets import (QDialog,QLabel,QListWidget,QListWidgetItem,QHBoxLayout,QVBoxLayout,
        QDoubleSpinBox,QPushButton,QDialogButtonBox,QAbstractItemView,QMessageBox,QApplication)
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtCore import QUrl
    values=settings(path)
    dlg=QDialog(QApplication.activeWindow())
    dlg.setWindowTitle('空幕配装 · 角色偏好')
    dlg.resize(930,620)
    root=QVBoxLayout(dlg)
    root.addWidget(QLabel('勾选需要的词条和套装，拖动排序。越靠前权重越高。双击角色名可查看参考攻略。'))
    panel=QHBoxLayout()
    panel.addWidget(QLabel('该角色不含空幕的暴击率'))
    rate=QDoubleSpinBox()
    rate.setObjectName('external_crit')
    rate.setRange(-1,100)
    rate.setSuffix('%')
    rate.setSpecialValueText('不限制')
    rate.setDecimals(2)
    panel.addWidget(rate)
    clear=QPushButton('清空')
    clear.clicked.connect(lambda:rate.setValue(-1))
    panel.addWidget(clear)
    panel.addWidget(QLabel('默认不限制。填写后按总暴击率 100% 封顶，清空可恢复默认。'))
    panel.addStretch()
    root.addLayout(panel)
    row=QHBoxLayout()
    root.addLayout(row,1)
    def column(title):
        v=QVBoxLayout()
        row.addLayout(v,1)
        v.addWidget(QLabel(title))
        w=QListWidget()
        w.setSpacing(3)
        v.addWidget(w)
        return w
    names=column('角色')
    names.addItems(list(values))
    lists={}
    current=[None]
    for k,title,opts in [('subs','副词条',SUBS),('main','卡带主属性',MAIN),('cards','卡带套装',SETS)]:
        w=column(title)
        w.setDragDropMode(QAbstractItemView.InternalMove)
        lists[k]=(w,opts)
    def commit():
        if current[0]:
            if rate.value()<0:values[current[0]].pop('external_crit',None)
            else:values[current[0]]['external_crit']=rate.value()
            for k,(w,opts) in lists.items():
                values[current[0]][k]=[w.item(j).text() for j in range(w.count()) if w.item(j).checkState()==Qt.Checked]
    def load(n):
        commit()
        current[0]=n
        rate.setValue(values[n].get('external_crit',-1))
        for k,(w,opts) in lists.items():
            w.clear()
            chosen=values[n][k]
            for opt in chosen+[o for o in opts if o not in chosen]:
                if k=='cards' and not compatible(opt,values[n]['element']):continue
                i=QListWidgetItem(opt,w)
                i.setCheckState(Qt.Checked if opt in chosen else Qt.Unchecked)
    def reset():
        n=current[0]
        values[n]=defaults()[n]
        current[0]=None
        load(n)
    def save():
        commit()
        for n,v in values.items():
            if not all(v[k] for k in lists):
                QMessageBox.warning(dlg,'请补全',n+' 每栏至少保留一项')
                return
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=path.with_suffix('.tmp')
        temp.write_text(json.dumps(values,ensure_ascii=False,indent=1),encoding='utf8')
        temp.replace(path)
        dlg.accept()
    names.currentTextChanged.connect(load)
    names.itemDoubleClicked.connect(lambda i: QDesktopServices.openUrl(QUrl(values[i.text()]['url'])))
    names.setCurrentRow(0)
    buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
    buttons.addButton('恢复该角色攻略默认值',QDialogButtonBox.ResetRole).clicked.connect(reset)
    buttons.accepted.connect(save)
    buttons.rejected.connect(dlg.reject)
    root.addWidget(buttons)
    if testing:return dlg,names,lists,save,reset
    dlg.exec()

