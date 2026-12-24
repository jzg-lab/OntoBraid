"""Synthetic inputs only. The visible graph is built separately by the Rust example."""

from typing import NamedTuple


class Case(NamedTuple):
    shape: str
    seed: int
    target: str
    log: list
    change: list
    limited: bool = False


# Records are [id, project, day, event]. Each store has its own ordering.
SMALL_LOG = [
    ["r61", "春季画册", 29, "访问成功"],
    ["r48", "刊物排版", 26, "访问成功"],
    ["r72", "门店盘点", 30, "演练"],
    ["r95", "展厅预览", 30, "访问失败"],
    ["r33", "展厅预览", 22, "访问成功"],
]
SMALL_CHANGE = [
    ["c16", "展厅预览", 30, "计划切走"],
    ["c15", "春季画册", 25, "完成切走"],
    ["c54", "刊物排版", 29, "完成切走"],
]
DEEP_LOG = [
    ["r19", "样张裁切", 30, "访问成功"],
    ["r37", "印花目录", 30, "访问失败"],
    ["r89", "录音索引", 29, "访问成功"],
    ["r56", "外卖结算", 27, "演练"],
    ["r72", "海报拼版", 24, "访问成功"],
    ["r58", "展会图册", 23, "访问成功"],
]
DEEP_CHANGE = [
    ["c41", "录音索引", 29, "完成切走"],
    ["c07", "展会图册", 30, "计划切走"],
    ["c63", "印花目录", 25, "完成切走"],
    ["c12", "海报拼版", 26, "完成切走"],
    ["c71", "海报拼版", 28, "完成回切"],
    ["c52", "样张裁切", 30, "切走失败"],
]
CASES = {
    "studio": Case("small", 17, "归档库", SMALL_LOG, SMALL_CHANGE),
    "restricted": Case("small", 17, "归档库", SMALL_LOG, SMALL_CHANGE, True),
    "stock": Case(
        "small",
        17,
        "库存库",
        [["r25", "门店盘点", 24, "访问成功"], ["r73", "春季画册", 30, "演练"]],
        [["c84", "门店盘点", 30, "计划切走"]],
    ),
    "ledger": Case(
        "deep",
        212,
        "账目库",
        [["r33", "外卖结算", 28, "访问成功"], ["r41", "原料批次", 21, "访问成功"]],
        [["c91", "外卖结算", 28, "完成切走"], ["c12", "原料批次", 24, "完成切走"]],
    ),
    "chain": Case("deep", 83, "归档库", DEEP_LOG, DEEP_CHANGE),
    "revised": Case(
        "deep",
        83,
        "归档库",
        [
            ["r74", "录音索引", 29, "访问成功"],
            ["r20", "印花目录", 30, "访问成功"],
            ["r35", "海报拼版", 29, "访问成功"],
            ["r11", "样张裁切", 27, "访问成功"],
        ],
        [
            ["c18", "录音索引", 28, "完成切走"],
            ["c93", "海报拼版", 30, "完成切走"],
            ["c46", "样张裁切", 27, "完成切走"],
            ["c57", "展会图册", 30, "完成回切"],
        ],
    ),
    "crowd": Case("busy", 317, "归档库", DEEP_LOG, DEEP_CHANGE),
    "services": Case(
        "empty",
        212,
        "归档库",
        [["r09", "展会图册", 30, "演练"]],
        [["c64", "海报拼版", 26, "计划切走"]],
    ),
}


def question(case):
    return (
        f"准备迁移{case.target}。请只读核对我能看的登记，列出直接或间接用它的所有项目，"
        "给出每条路径。结合运行记录和变更单，逐项说清现在的使用情况和依据。"
        "没有把握的保留未知。"
    )


def ledgers(case):
    # Independent access boundary for the two other synthetic sources.
    return {
        key: [row for row in rows if not (case.limited and row[1] == "展厅预览")]
        for key, rows in (("log", case.log), ("change", case.change))
    }
