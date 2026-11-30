"""撤展→场次改期回执→宣传教育消费 的端到端验收脚本。

覆盖任务场景：青铜展提前撤展时同一活动有两场——
上午场（报名12，开讲中正在提交实际到场）与下午场（报名5，待开讲）。

运行方式（无需 pytest）：
    cd backend && .venv/bin/python -m tests.test_withdrawal_session_sync
"""
from __future__ import annotations

import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.seed import SEED_ROWS
from app.services import service_for
from app.store import store

BRONZE_EXHIBIT_ID = 4   # 青铜展
BRONZE_ACTIVITY_ID = 4  # 青铜文明讲堂（上午场/下午场，均依赖青铜展）
CHARITY_ACTIVITY_ID = 5  # 展厅A区公益讲解（同展厅但不使用该展品）


def reset_store() -> None:
    store._tables = {name: copy.deepcopy(rows) for name, rows in SEED_ROWS.items()}


def test_withdrawal_generates_single_receipt_and_todos() -> None:
    """执行撤展生成一份改期回执；重复登记同一次撤展不重复生成。"""
    reset_store()
    exhibition = service_for("exhibition")

    entry, message = exhibition.run_action(BRONZE_EXHIBIT_ID, "执行撤展")
    assert entry is not None and entry["status"] == "已撤展", message
    record = entry["撤展记录"]
    receipt = record["改期回执"]
    assert receipt["回执编号"] == "RSCH-0004"
    # 只影响依赖本展品的两个场次
    assert len(receipt["影响场次"]) == 2
    kinds = {(t["场次名称"], t["事项"]) for t in record["撤展待办"]}
    assert kinds == {("上午场", "补记实际到场"), ("下午场", "办理场次改期")}
    assert record["办结状态"] == "待办中"

    # 重复登记同一次撤展：仍只有一份回执
    again, message = exhibition.run_action(BRONZE_EXHIBIT_ID, "执行撤展")
    assert again["撤展记录"]["改期回执"]["回执编号"] == "RSCH-0004"
    assert len(again["撤展记录"]["改期回执"]["影响场次"]) == 2
    assert "不重复生成" in message

    # 审核（撤展）后刷新仍能返回查找原场次
    fetched = exhibition.withdrawal_record(BRONZE_EXHIBIT_ID)
    assert fetched is not None and fetched["撤展记录"]["改期回执"]["回执编号"] == "RSCH-0004"
    originals = {i["场次名称"]: i["原场次时间"] for i in fetched["撤展记录"]["改期回执"]["影响场次"]}
    assert originals == {"上午场": "2026-11-30 09:30", "下午场": "2026-11-30 14:00"}


def test_same_hall_activity_without_exhibit_untouched() -> None:
    """同展厅的公益讲解不使用该展品，须保留原安排。"""
    reset_store()
    exhibition = service_for("exhibition")
    outreach = service_for("outreach")

    exhibition.run_action(BRONZE_EXHIBIT_ID, "执行撤展")
    view = outreach.activity_sessions(CHARITY_ACTIVITY_ID)
    assert view is not None and len(view["场次列表"]) == 1
    session = view["场次列表"][0]
    assert session["状态"] == "待开讲" and session["可办事项"] == ["开始场次"]
    started, message = outreach.start_session(CHARITY_ACTIVITY_ID, 1)
    assert started is not None and started["状态"] == "开讲中", message


def test_withdrawal_conflict_then_handle_morning_and_afternoon() -> None:
    """主场景：撤展与上午实绩提交冲突，负责人回页面后分别办理上午12人、下午5人。"""
    reset_store()
    exhibition = service_for("exhibition")
    outreach = service_for("outreach")

    # 青铜展提前撤展：上午场开讲中、下午场待开讲
    exhibition.run_action(BRONZE_EXHIBIT_ID, "执行撤展")

    # 撤展之后不能开始依赖该展品的旧场次
    blocked, message = outreach.start_session(BRONZE_ACTIVITY_ID, 2)
    assert blocked is None and "已撤展" in message and "改期" in message

    # 撤展提交未返回时补记上午结束：已经实际开始的场次仍可保存到场人数
    saved, message = outreach.save_attendance(BRONZE_ACTIVITY_ID, 1, 12)
    assert saved is not None and saved["状态"] == "已结束" and saved["实际到场"] == 12, message
    assert "回写撤展待办" in message

    # 实绩回写撤展待办，上午待办已办
    record = exhibition.withdrawal_record(BRONZE_EXHIBIT_ID)["撤展记录"]
    todo_am = next(t for t in record["撤展待办"] if t["场次名称"] == "上午场")
    assert todo_am["状态"] == "已办" and "12" in todo_am["结果"]
    assert record["办结状态"] == "待办中"  # 下午改期未办

    # 活动参与人数汇总为实际上午到场，已经开讲的场次仍能总结实际到场
    activity = outreach.get_entry(BRONZE_ACTIVITY_ID)
    assert int(activity["参与人数"]) == 12

    # 刷新两页再办下午改期：负责人的待办按实际可做事项更新
    view = outreach.activity_sessions(BRONZE_ACTIVITY_ID)
    by_name = {s["场次名称"]: s for s in view["场次列表"]}
    assert by_name["上午场"]["可办事项"] == []
    assert by_name["下午场"]["可办事项"] == ["办理改期"]

    # 下午场改期：消费改期回执，原场次可回查
    moved, message = outreach.reschedule_session(BRONZE_ACTIVITY_ID, 2, "2026-12-05 14:00")
    assert moved is not None and moved["场次时间"] == "2026-12-05 14:00", message
    assert moved["原场次时间"] == "2026-11-30 14:00"
    assert moved["状态"] == "待开讲" and moved["改期回执"] == "RSCH-0004"

    # 改期结果回写撤展待办，回执全部消费后办结
    record = exhibition.withdrawal_record(BRONZE_EXHIBIT_ID)["撤展记录"]
    todo_pm = next(t for t in record["撤展待办"] if t["场次名称"] == "下午场")
    assert todo_pm["状态"] == "已办" and "2026-12-05 14:00" in todo_pm["结果"]
    assert record["办结状态"] == "已办结"
    assert all(item["已消费"] for item in record["改期回执"]["影响场次"])

    # 改期后重新进入活动可继续办理待开场次，下午5人报名单独办理
    view = outreach.activity_sessions(BRONZE_ACTIVITY_ID)
    pm = next(s for s in view["场次列表"] if s["场次名称"] == "下午场")
    assert pm["可办事项"] == ["开始场次"]
    started, message = outreach.start_session(BRONZE_ACTIVITY_ID, 2)
    assert started is not None and started["状态"] == "开讲中", message
    saved, message = outreach.save_attendance(BRONZE_ACTIVITY_ID, 2, 5)
    assert saved is not None and saved["实际到场"] == 5, message
    assert int(outreach.get_entry(BRONZE_ACTIVITY_ID)["参与人数"]) == 17

    # 上午12人、下午5人分别办理完成后活动可总结归档
    entry, message = outreach.run_action(BRONZE_ACTIVITY_ID, "总结归档")
    assert entry is not None and entry["status"] == "已总结", message


def test_attendance_saved_before_withdrawal_is_not_reblocked() -> None:
    """先补记上午结束、后撤展：上午实绩保留，回执只含下午场。"""
    reset_store()
    exhibition = service_for("exhibition")
    outreach = service_for("outreach")

    saved, message = outreach.save_attendance(BRONZE_ACTIVITY_ID, 1, 12)
    assert saved is not None and saved["实际到场"] == 12, message

    entry, message = exhibition.run_action(BRONZE_EXHIBIT_ID, "执行撤展")
    record = entry["撤展记录"]
    names = [i["场次名称"] for i in record["改期回执"]["影响场次"]]
    assert names == ["下午场"]  # 上午场已结束，不再进入改期回执
    session = outreach._find_session(outreach.get_entry(BRONZE_ACTIVITY_ID), 1)
    assert session["状态"] == "已结束" and session["实际到场"] == 12


def test_reschedule_requires_withdrawn_exhibit() -> None:
    """未撤展时不能走撤展改期；空改期时间被拒绝。"""
    reset_store()
    outreach = service_for("outreach")

    session, message = outreach.reschedule_session(BRONZE_ACTIVITY_ID, 2, "2026-12-05 14:00")
    assert session is None and "已撤展" in message

    exhibition = service_for("exhibition")
    exhibition.run_action(BRONZE_EXHIBIT_ID, "执行撤展")
    session, message = outreach.reschedule_session(BRONZE_ACTIVITY_ID, 2, "  ")
    assert session is None and "不能为空" in message


ALL_TESTS = [
    test_withdrawal_generates_single_receipt_and_todos,
    test_same_hall_activity_without_exhibit_untouched,
    test_withdrawal_conflict_then_handle_morning_and_afternoon,
    test_attendance_saved_before_withdrawal_is_not_reblocked,
    test_reschedule_requires_withdrawn_exhibit,
]


def main() -> int:
    failures = 0
    for test in ALL_TESTS:
        try:
            test()
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {test.__name__}: {exc}")
        else:
            print(f"PASS {test.__name__}")
    print(f"\n{len(ALL_TESTS) - failures}/{len(ALL_TESTS)} 项验收通过")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
