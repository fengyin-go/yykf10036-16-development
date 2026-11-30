"""outreach领域服务"""
from __future__ import annotations
from typing import Any
from app.services.base import BaseModuleService
from app.store import store

class OutreachService(BaseModuleService):
    MODULE = "outreach"
    ENTITY = "活动"
    OPERATION_TERM = "审批活动"
    LIST_FIELDS = ["活动主题", "受众群体", "活动形式", "举办日期", "参与人数", "宣传渠道", "活动状态", "备注说明"]
    REQUIRED_FIELDS = ["活动主题", "受众群体", "活动形式"]
    STATUS_ORDER = ["草稿", "待审批", "已开展", "已总结"]
    ACTION_RULES = {"审批活动": "已开展", "调整方案": "草稿", "总结归档": "已总结"}
    NEGATIVE_ACTIONS = []

    def total_audience(self) -> dict[str,Any]:
        rows = store.rows(self.MODULE)
        conducted = [row for row in rows if row.get("status")=="已开展"]
        total = len(rows)
        audience = sum(int(row.get("参与人数",0)) for row in rows)
        return {"total_events":total,"conducted":len(conducted),"total_audience":audience}

    def channel_breakdown(self) -> dict[str,int]:
        rows = store.rows(self.MODULE)
        bd: dict[str,int] = {}
        for row in rows:
            c = row.get("宣传渠道","未知"); bd[c]=bd.get(c,0)+1
        return dict(sorted(bd.items(),key=lambda kv:-kv[1]))

    def audience_distribution(self) -> dict[str,int]:
        rows = store.rows(self.MODULE)
        d: dict[str,int] = {}
        for row in rows:
            a = row.get("受众群体","未知"); d[a]=d.get(a,0)+1
        return dict(sorted(d.items(),key=lambda kv:-kv[1]))

    # ---------- 场次办理与撤展改期回执消费 ----------

    def _sessions(self, entry: dict[str, Any]) -> list[dict[str, Any]]:
        return entry.get("场次列表") or []

    def _find_session(self, entry: dict[str, Any], session_id: int) -> dict[str, Any] | None:
        for session in self._sessions(entry):
            if int(session.get("场次id", 0)) == int(session_id):
                return session
        return None

    def _exhibition_service(self):
        # 延迟导入避免与 services 注册表循环引用
        from app.services import service_for
        return service_for("exhibition")

    def _withdrawn_exhibit(self, exhibit_name: str) -> dict[str, Any] | None:
        svc = self._exhibition_service()
        if svc is None or not exhibit_name or not hasattr(svc, "find_withdrawn"):
            return None
        return svc.find_withdrawn(exhibit_name)

    def _needs_reschedule(self, session: dict[str, Any]) -> bool:
        """待开讲场次是否被撤展阻断、须先办理改期。

        已凭改期回执改期的场次视为已脱离旧安排，不再阻断。
        """
        if session.get("状态") != "待开讲":
            return False
        exhibit = session.get("关联展品") or ""
        if not exhibit or session.get("改期回执"):
            return False
        return self._withdrawn_exhibit(exhibit) is not None

    def session_actions(self, session: dict[str, Any]) -> list[str]:
        """负责人回到页面时的实际可办事项：按场次状态与依赖展品撤展情况给出。"""
        status = session.get("状态")
        if status == "开讲中":
            # 已经实际开始的场次仍可保存到场人数，撤展不阻断补记
            return ["保存实际到场"]
        if status == "待开讲":
            if self._needs_reschedule(session):
                # 撤展之后不能开始依赖该展品的旧场次，只能先办理改期
                return ["办理改期"]
            return ["开始场次"]
        return []

    def activity_sessions(self, activity_id: int) -> dict[str, Any] | None:
        """活动场次列表 + 每个场次的可办事项，供负责人刷新页面后继续办理。"""
        entry = store.find(self.MODULE, activity_id)
        if entry is None:
            return None
        sessions = []
        for session in self._sessions(entry):
            item = dict(session)
            item["可办事项"] = self.session_actions(session)
            sessions.append(item)
        return {"活动id": entry.get("id"), "活动主题": entry.get("活动主题"),
                "活动状态": entry.get("status"), "参与人数": entry.get("参与人数"),
                "场次列表": sessions}

    def start_session(self, activity_id: int, session_id: int) -> tuple:
        entry = store.find(self.MODULE, activity_id)
        if entry is None:
            return None, f"{self.ENTITY} {activity_id} 不存在或已归档"
        session = self._find_session(entry, session_id)
        if session is None:
            return None, f"{self.ENTITY} {activity_id} 没有场次 {session_id}"
        if session.get("状态") != "待开讲":
            return None, f"场次「{session.get('场次名称')}」当前为{session.get('状态')}，不能开始"
        exhibit = session.get("关联展品") or ""
        if self._needs_reschedule(session):
            return None, f"展品「{exhibit}」已撤展，依赖该展品的旧场次不能开始，请先办理改期"
        session["状态"] = "开讲中"
        return session, f"场次「{session.get('场次名称')}」已开始"

    def save_attendance(self, activity_id: int, session_id: int, count: int) -> tuple:
        """保存正在结束的实绩：开讲中的场次即使展品已撤展也可补记实际到场。"""
        entry = store.find(self.MODULE, activity_id)
        if entry is None:
            return None, f"{self.ENTITY} {activity_id} 不存在或已归档"
        session = self._find_session(entry, session_id)
        if session is None:
            return None, f"{self.ENTITY} {activity_id} 没有场次 {session_id}"
        if session.get("状态") != "开讲中":
            return None, f"场次「{session.get('场次名称')}」当前为{session.get('状态')}，不能保存实际到场"
        if int(count) <= 0:
            return None, "实际到场人数必须大于零"
        session["实际到场"] = int(count)
        session["状态"] = "已结束"
        # 汇总活动实际参与人数，已开讲场次仍能总结实际到场
        total = sum(int(s.get("实际到场") or 0) for s in self._sessions(entry))
        if total > 0:
            entry["参与人数"] = total
        message = f"场次「{session.get('场次名称')}」已结束，实际到场{int(count)}人"
        # 消费撤展改期回执：补记实绩回写撤展待办（撤展提交未返回时跳过，不阻断保存）
        exhibit = session.get("关联展品") or ""
        svc = self._exhibition_service()
        if exhibit and svc is not None and hasattr(svc, "consume_receipt"):
            consumed = svc.consume_receipt(exhibit, activity_id, session_id,
                                           "补记实际到场", f"实际到场{int(count)}人")
            if consumed and consumed.get("待办已回写"):
                message += f"，实绩已回写撤展待办（回执{consumed['回执编号']}）"
        return session, message

    def reschedule_session(self, activity_id: int, session_id: int, new_time: str) -> tuple:
        """办理场次改期：消费撤展改期回执，保留原场次可回查，改期结果回写撤展待办。"""
        entry = store.find(self.MODULE, activity_id)
        if entry is None:
            return None, f"{self.ENTITY} {activity_id} 不存在或已归档"
        session = self._find_session(entry, session_id)
        if session is None:
            return None, f"{self.ENTITY} {activity_id} 没有场次 {session_id}"
        if session.get("状态") != "待开讲":
            return None, f"场次「{session.get('场次名称')}」当前为{session.get('状态')}，不能办理改期"
        new_time = str(new_time or "").strip()
        if not new_time:
            return None, "改期后的场次时间不能为空"
        exhibit = session.get("关联展品") or ""
        if session.get("改期回执"):
            return None, f"该场次已凭回执{session['改期回执']}完成改期，无需重复办理"
        withdrawn = self._withdrawn_exhibit(exhibit) if exhibit else None
        if withdrawn is None:
            return None, "仅依赖已撤展展品的待开场次需要办理改期"
        record = withdrawn.get("撤展记录") or {}
        receipt = record.get("改期回执") or {}
        if not receipt:
            return None, f"展品「{exhibit}」撤展时未生成改期回执，无法办理改期"
        session["原场次时间"] = session.get("场次时间")
        session["场次时间"] = new_time
        session["改期回执"] = receipt.get("回执编号")
        svc = self._exhibition_service()
        consumed = svc.consume_receipt(exhibit, activity_id, session_id,
                                       "办理场次改期", f"改期至{new_time}") if svc else None
        message = (f"场次「{session.get('场次名称')}」已改期至{new_time}"
                   f"，原场次{session['原场次时间']}可回查")
        if consumed and consumed.get("待办已回写"):
            message += f"，改期结果已回写撤展待办（回执{consumed['回执编号']}）"
        return session, message

    def run_action(self, entry_id:int, action:str) -> tuple:
        entry = store.find(self.MODULE, entry_id)
        if entry is None: return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action == "总结归档":
            if not entry.get("参与人数") or int(entry.get("参与人数",0)) <= 0:
                return None, "参与人数不能为空或为零请填写实际参与情况后总结"
        target = self.ACTION_RULES.get(action)
        if target is None: return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        entry["status"]=target; entry["pending"]=target!=self.STATUS_ORDER[-1]
        entry["abnormal"]=action in self.NEGATIVE_ACTIONS
        return entry, f"{self.ENTITY}已{action}"
