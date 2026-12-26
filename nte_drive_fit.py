from pathlib import Path
import json,time
from . import inventory,reader,manual,solver,report,discard
from src.runtime.paths import USER_DATA_DIR
CACHE='用上次库存预览'
ONLY="背包建档"
RETRY="从失败角色重试"
OUT="名单外角色"
KEEP="保留装备"
FULL="全背包调配，保留未用装备"
SYNC="建档时同步角色名单"
STRIP="全部卸下卡带和驱动块"
DELTA="背包增量更新"
from . import database,roster,preferences,equipment,saved,warehouse,history
LAST='应用上次预览方案'
"""空幕优先配装。只读取当前画面，不缓存跨账号的角色、物品或坐标。"""
import re
import cv2
import numpy as np
from src.tasks.BaseNTETask import BaseNTETask
from src.tasks.NTEOneTimeTask import NTEOneTimeTask
from src.ui.icons import task_icon

NAMES = "妮夏 伊洛伊 黑羽 达芙蒂尔 残虹 安魂曲 浔 主角 真红 娜娜莉 灵可 早雾 明音凛 曳尔沐 阿德勒 九原 法帝娅 哈妮娅 白藏 小吱 哈索尔 薄荷 翳 卡厄斯 海月 埃德嘉".split()
ORDER, MODE, BORROW = "角色优先级", "执行模式", "允许借用低优先级装备"
MODES=[ONLY,DELTA,CACHE,LAST,RETRY]
def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def norm(frame):
    return cv2.resize(frame[:, :, :3], (1920,1080), interpolation=cv2.INTER_AREA)


class DriveFitTask(NTEOneTimeTask, BaseNTETask):
    # The host otherwise assigns the plugin title and hides us from Tasks.
    @property
    def group_name(self):
        return None

    @group_name.setter
    def group_name(self, value):
        pass

    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.name="空幕 · 驱动块优先配装"
        self.icon = task_icon("kongmu")
        self.description="卡带和驱动块均按20级、四条副属性全解锁评分。只装配，不自动强化。"
        self.instructions="简中大世界，16:9。首次背包建档，仅新增物品时用背包增量更新。用上次库存预览后打开最近报告，确认再应用。中断后从失败角色重试，跳过已完成角色。换账号或强化、分解、手动换装后请重新背包建档。"
        self.default_config.update({ORDER:[],MODE:ONLY,BORROW:True,OUT:FULL,SYNC:False,roster.NICK:""})
        known=set(roster.load(Path(USER_DATA_DIR)/'drive_fit'/'portraits.json').values())
        self.available_names=[n for n in NAMES if n in known] or NAMES.copy()
        self.config_type.update({
            ORDER:dict(type='drop_down',options_available=self.available_names,allow_duplication=False),
            MODE:dict(type='drop_down',options=MODES),
            OUT:dict(type='drop_down',options=[FULL,KEEP,STRIP],sub_configs={KEEP:[BORROW],STRIP:[BORROW]}),
            '攻略与自定义':dict(type='button',text='词条与暴击率',callback=self.edit_guides),
            '库存与拼图':dict(type='button',text='打开最近报告',callback=self.open_report)})
        self.config_description.update({
            ORDER:'选择后上下排序。建档无需指定角色。',
            MODE:'应用和重试会实际换装。筛选命中后立即操作。中断不会回滚，重试沿用原方案。',
            roster.NICK:'填写角色列表里主角的实际昵称。若显示「零」可留空。更改后请同步名单。',
            SYNC:'背包建档后只读角色列表，不进装备页。首次应用也会自动识别。换账号或获得新角色后可重新同步。',
            BORROW:'允许调配优先级更低的角色装备。关闭时，归属未知的已穿戴装备不参加。',
            OUT:'全背包按优先级选用所有可用装备，名单外只转移被选中的装备。保留装备会保护名单外角色。全部卸下会清空名单外角色。'})
        self.default_config.update(dict.fromkeys(discard.OPTIONS,False))
        self.config_type[discard.MARK]=dict(sub_configs={True:list(discard.RULES)})
        self.config_description.update(discard.OPTIONS)
        self.instructions+=' 打开「扫描时标记弃置」展开并勾选条件。仅预览时请在运行前关闭总开关，已选条件会保留。'
    def load_config(self):
        super().load_config()
        order=list(self.config[ORDER])
        path=Path(USER_DATA_DIR)/'drive_fit'/'latest.json'
        alias=None
        if path.is_file() and (set(order)-set(NAMES) or not self.config.get(roster.NICK)):
            try:alias=saved.legacy_name(json.loads(path.read_text(encoding='utf8')))
            except (ValueError,OSError,KeyError):pass
        if alias and not self.config.get(roster.NICK):self.config[roster.NICK]=alias
        if alias and alias in order:
            order=['主角' if n==alias else n for n in order]
            self.config[ORDER]=order
        self.available_names.extend(n for n in order if n in NAMES and n not in self.available_names)

    def discover(self,root,refresh=False):
        found=roster.discover(self,root/'portraits.json',NAMES,refresh)
        self.available_names[:]=[n for n in NAMES if n in found or n in self.config[ORDER]]
        return found

    def open_report(self,*args):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        from PySide6.QtWidgets import QMessageBox
        root=Path(USER_DATA_DIR)/'drive_fit'
        reports=list(root.glob('*/库存与拼图.html'))
        if reports:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(max(reports,key=lambda p:p.stat().st_mtime))))
        else:
            QMessageBox.information(None,'空幕','请先完成建档')
    def edit_guides(self,*args):
        preferences.edit(Path(USER_DATA_DIR)/'drive_fit'/'preferences.json')

    def snap(self):
        self.next_frame()
        return norm(self.frame)

    def txt(self,l,t,r,b):
        return ''.join(box.name.replace(' ','') for box in self.ocr(l/960,t/540,r/960,b/540))

    def tap(self,x,y,delay=.7):
        self.operate_click(x/960,y/540,after_sleep=delay)
        return self.snap()

    def back(self):
        self.send_key("esc",after_sleep=.75)
        self.snap()

    def title(self):
        return self.txt(45,9,143,54)

    def name_now(self):
        return roster.canonical(self,self.txt(645,80,801,125))

    def start_grid(self):
        self.ensure_main()
        self.send_key("c",after_sleep=2)
        self.snap()
        require("信息" in self.title(),"未进入角色信息页")
        self.grid()

    def grid(self):
        for attempt in range(2):
            self.tap(919,495,.8)
            for _ in range(3):
                if "等级" in self.txt(54,463,232,519) or "角色列表" in self.txt(180,427,282,468):
                    return
                self.sleep(.25)
                self.snap()
            if "信息" not in self.title():break
        raise RuntimeError("未识别角色列表，请确认游戏窗口没有超出屏幕")

    def page(self,index):
        self.scroll(.16,.42,90)
        self.sleep(.85)
        for _ in range(index):
            self.scroll(.16,.42,-12)
            self.sleep(.85)
        return self.snap()

    def run(self):
        require(self.config.get(roster.NICK,'').strip() not in set(NAMES)-{'主角'},'主角昵称与其他角色重名，无法区分')
        mode=self.config[MODE]
        order=list(self.config[ORDER])
        strip=self.config[OUT]==STRIP
        full=self.config[OUT]==FULL
        borrow=full or bool(self.config[BORROW])
        require(mode in MODES,'请选择执行模式')
        require(mode in (ONLY,DELTA) or (order and len(order)==len(set(order))),'请先选择角色优先级')
        root=Path(USER_DATA_DIR)/'drive_fit'
        folder=history.begin(root)
        try:
            return self._run_in_folder(mode,order,strip,borrow,full,root,folder)
        finally:
            history.prune(root)

    def _run_in_folder(self,mode,order,strip,borrow,full,root,folder):
        self.info_set('记录位置',str(folder))
        latest=root/'latest.json'
        pointer=root/'preview.json'
        pending=root/'marking.pending'
        require(mode==ONLY or not pending.exists(),'上次弃置中断，请先执行背包建档')
        if mode in (LAST,RETRY):
            meta,obj,plans=saved.load(root,order,borrow,strip,retry=mode==RETRY,full=full)
            state=obj['retry'] if mode==RETRY else dict(done=[],partial=[],meta=meta)
            done=state['done']
            self.info_set('原方案',meta['folder']+' · 已完成 '+str(len(done))+' 人')
            super().run()
            require(self.width>=1920 and abs(self.width/self.height-16/9)<.02,'请使用16:9中文客户端，至少1920×1080')
            self.ensure_main()
            positions=self.discover(root)
            missing=[n for n in order if n not in positions]
            require(not missing,'当前角色列表未找到 '+ '、'.join(missing)+'，请重新同步名单')
            active=[dict(p,pos=positions[p['name']]) for p in obj['profiles'] if p['name'] in positions]
            visits=order+([p['name'] for p in active if p['name'] not in order] if strip else [])
            require(done==visits[:len(done)],'断点与当前角色名单不匹配，请重新预览')
            require(mode==self.config[MODE] and order==list(self.config[ORDER]) and strip==(self.config[OUT]==STRIP)
                    and full==(self.config[OUT]==FULL) and (full or borrow==self.config[BORROW]),'配置已变化，已停止')
            saved.load(root,order,borrow,strip,retry=mode==RETRY,full=full)
            roster.save(folder/'before_apply.json',obj)
            def checkpoint(names,placed):
                state.update(done=list(names),partial=list(placed))
                data=warehouse.snapshot(obj['items'],obj.get('scan',''))
                if len(names)<len(visits):data['retry']=state
                roster.save(latest,data)
            checkpoint(done,state['partial'])
            if pointer.exists():pointer.replace(folder/'applied_preview.json')
            try:
                equipment.apply_all(self,active,plans,obj['items'],strip,folder,
                                    borrow=borrow,done=done,checkpoint=checkpoint,partial=state['partial'],full=full,grid_open=True)
            except Exception:
                if len(done)<len(visits):self.info_set('状态',f'中断于{visits[len(done)]}，请选「从失败角色重试」')
                raise
            self.info_set('状态','装配完成，库存已同步')
            return plans
        if mode in (ONLY,DELTA):
            super().run()
            require(self.width>=1920 and abs(self.width/self.height-16/9)<.02,'请使用16:9中文客户端，至少1920×1080')
            self.ensure_main()
            self.send_key('b',after_sleep=1.8)
            self.snap()
            require('背包' in self.title(),'未进入背包')
            self.tap(249,34,.9)
            obj=warehouse.scan(self,root,folder,mode==DELTA)
            report.write(folder,obj['items'])
            roster.save(latest,obj)
            pointer.unlink(missing_ok=True)
            pending.unlink(missing_ok=True)
            if self.config.get(SYNC,False):
                self.discover(root,True)
                self.back()
                self.ensure_main()
            self.info_set('状态',f"{mode}完成 · {len(obj['items'])} 件，可预览")
            return True
        require(latest.exists(),'请先进行背包建档')
        obj=saved.read(latest)
        items,profiles=obj['items'],obj['profiles']
        prefs=preferences.settings(root/'preferences.json')
        plans=solver.allocate(items,profiles,order,prefs,borrow,potential=True,strip=strip,full=full)
        roster.save(folder/'plan.json',plans)
        report.write(folder,items,plans,(),strip)
        saved.publish(root,folder,order,borrow,strip,prefs,full=full)
        self.info_set('满级预估',f"需手动强化 {sum(p['card_upgrade'] for p in plans)} 张卡带、{sum(len(p['upgrades']) for p in plans)} 块驱动块，详见报告")
        self.info_set('可直接应用',folder.name+' · 切换到「应用上次预览方案」')
        for p in plans:
            self.info_set(p['name'],f"卡带 #{p['card']} {p['card_name']} · 权重分 {p['old'] if p['old_known'] else '未知'} → {p['score']}")
        return plans


def _register_manual_task():
    # Share the inline registry with other installed task plugins, in either load order.
    import inspect
    from ok.ui.qt.plugins.imported_tabs import ImportedTabs
    namespaces = getattr(ImportedTabs, '_inline_task_namespaces', None)
    if namespaces is None:
        original = ImportedTabs._create
        if list(inspect.signature(original).parameters) != ['self', 'namespace', 'entry']:
            return
        namespaces = set()

        def _create(self, namespace, entry):
            if namespace not in namespaces:
                return original(self, namespace, entry)
            from ok.core.plugin_staging import finish_plugin_update
            finish_plugin_update(namespace, error='\n'.join(entry.get('tab_errors', {}).values()) or None)

        ImportedTabs._create = _create
        ImportedTabs._inline_task_namespaces = namespaces
    namespaces.add('nte_drive_fit')


try:
    _register_manual_task()
except (ImportError, AttributeError) as exc:
    import logging
    logging.getLogger(__name__).warning('配装任务保留独立入口，无法合并到任务页: %s', exc)




