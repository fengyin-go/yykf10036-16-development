"""exhibition领域服务"""
from __future__ import annotations
from datetime import date
from typing import Any
from app.services.base import BaseModuleService
from app.store import store

class ExhibitionService(BaseModuleService):
    MODULE = "exhibition"
    ENTITY = "展品"
    OPERATION_TERM = "审批展出"
    LIST_FIELDS = ["展品名称", "展出地点", "起止日期", "展厅条件", "责任人", "运输方式", "展出状态", "备注说明"]
    REQUIRED_FIELDS = ["展品名称", "展出地点", "起止日期"]
    STATUS_ORDER = ["草稿", "待审批", "展出中", "已撤展"]
    ACTION_RULES = {"审批展出": "展出中", "调整条件": "草稿", "执行撤展": "已撤展"}
    NEGATIVE_ACTIONS = []

    def venue_summary(self) -> dict[str,int]:
        rows = store.rows(self.MODULE)
        s: dict[str,int] = {}
        for row in rows:
            v = row.get("展出地点","未指定"); s[v] = s.get(v,0)+1
        return dict(sorted(s.items(),key=lambda kv:-kv[1]))

    def active_exhibits(self) -> list[dict[str,Any]]:
        rows = store.rows(self.MODULE)
        return [row for row in rows if row.get("status")=="展出中"]

    def check_transport_ready(self, exhibit_id:int) -> dict[str,Any]:
        entry = store.find(self.MODULE, exhibit_id)
        if entry is None: return {"ok":False}
        relic = entry.get("展品名称","")
        trans_rows = store.rows("transportation")
        matched = [t for t in trans_rows if t.get("文物名称")==relic and t.get("status")=="已送达"]
        return {"ok":len(matched)>0,"transport_count":len(matched),"relic":relic}

    # ---------- 撤展记录与场次改期回执 ----------

    def _execute_withdrawal(self, entry: dict[str, Any]) -> tuple:
        existing = entry.get("撤展记录")
        entry["status"] = "已撤展"; entry["pending"] = False; entry["abnormal"] = False
        if existing is not None:
            # 同一次撤展重复登记：只保留一份改期回执，不重复生成
            receipt_no = existing["改期回执"]["回执编号"]
            return entry, f"{self.ENTITY}已撤展，场次改期回执{receipt_no}已存在，不重复生成"
        record = self._build_withdrawal_record(entry)
        entry["撤展记录"] = record
        affected = len(record["改期回执"]["影响场次"])
        return entry, (f"{self.ENTITY}已执行撤展，生成场次改期回执{record['改期回执']['回执编号']}"
                       f"，涉及{affected}个依赖场次")

    def _build_withdrawal_record(self, entry: dict[str, Any]) -> dict[str, Any]:
        """撤展时扫描宣传教育中依赖本展品的待开/开讲中场次，生成改期回执与撤展待办。

        只匹配「关联展品」等于本展品的场次；同展厅但不使用该展品的活动不受影响。
        """
        exhibit = entry.get("展品名称", "")
        affected: list[dict[str, Any]] = []
        todos: list[dict[str, Any]] = []
        for activity in store.rows("outreach"):
            for session in activity.get("场次列表") or []:
                if session.get("关联展品") != exhibit:
                    continue
                if session.get("状态") not in ("待开讲", "开讲中"):
                    continue
                ref = {"活动id": activity.get("id"), "活动主题": activity.get("活动主题"),
                       "场次id": session.get("场次id"), "场次名称": session.get("场次名称"),
                       "原场次时间": session.get("场次时间"), "报名人数": session.get("报名人数"),
                       "场次状态": session.get("状态")}
                affected.append({**ref, "已消费": False})
                # 开讲中的场次补记实绩即可，待开讲的场次必须办理改期
                kind = "补记实际到场" if session.get("状态") == "开讲中" else "办理场次改期"
                todos.append({**ref, "事项": kind, "状态": "待办", "结果": ""})
        today = date.today().isoformat()
        receipt = {"回执编号": f"RSCH-{int(entry.get('id', 0)):04d}", "展品名称": exhibit,
                   "登记日期": today, "影响场次": affected}
        return {"登记日期": today, "改期回执": receipt, "撤展待办": todos,
                "办结状态": "待办中" if todos else "已办结"}

    def withdrawal_record(self, entry_id: int) -> dict[str, Any] | None:
        """查看某展品的撤展记录（改期回执 + 撤展待办），刷新页面后仍可回查。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None
        return {"展品id": entry.get("id"), "展品名称": entry.get("展品名称"),
                "展出地点": entry.get("展出地点"), "展出状态": entry.get("status"),
                "撤展记录": entry.get("撤展记录")}

    def find_withdrawn(self, exhibit_name: str) -> dict[str, Any] | None:
        for row in store.rows(self.MODULE):
            if row.get("展品名称") == exhibit_name and row.get("status") == "已撤展":
                return row
        return None

    def consume_receipt(self, exhibit_name: str, activity_id: int, session_id: int,
                        kind: str, result: str) -> dict[str, Any] | None:
        """宣传教育消费场次改期回执：把办理结果回写撤展待办。

        按（活动, 场次, 事项）定位待办，重复消费只更新结果，不新增待办。
        """
        entry = self.find_withdrawn(exhibit_name)
        if entry is None:
            return None
        record = entry.get("撤展记录")
        if record is None:
            return None
        receipt = record["改期回执"]
        consumed = False
        for item in receipt["影响场次"]:
            if item["活动id"] == activity_id and item["场次id"] == session_id:
                item["已消费"] = True
                consumed = True
        todo_closed = False
        for todo in record["撤展待办"]:
            if (todo["活动id"] == activity_id and todo["场次id"] == session_id
                    and todo["事项"] == kind):
                todo["状态"] = "已办"; todo["结果"] = result
                todo_closed = True
        if record["撤展待办"] and all(t["状态"] == "已办" for t in record["撤展待办"]):
            record["办结状态"] = "已办结"
        return {"回执编号": receipt["回执编号"], "已消费": consumed, "待办已回写": todo_closed}

    def run_action(self, entry_id:int, action:str) -> tuple:
        entry = store.find(self.MODULE, entry_id)
        if entry is None: return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action == "审批展出":
            transport = self.check_transport_ready(entry_id)
            if not transport["ok"]: return None, f"展品「{transport['relic']}」运输尚未确认送达不能展出"
        if action == "执行撤展":
            return self._execute_withdrawal(entry)
        target = self.ACTION_RULES.get(action)
        if target is None: return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        entry["status"] = target; entry["pending"] = target != self.STATUS_ORDER[-1]
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return entry, f"{self.ENTITY}已{action}"
