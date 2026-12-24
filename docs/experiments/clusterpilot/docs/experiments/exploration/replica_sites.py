"""Additional workspaces for indirect dependency reads. No answer key or pre-ranked projects."""

import random

from sources import Case

METHODS = ("raw", "rule", "paths")
# Layout, database, projects A/B/C, unrelated entry in another database.
SITES = {
    "wood": ("one", "图纸库", "楼层索引", "花园设计", "外墙配色", "库存核算"),
    "film": ("one", "分镜库", "短剧样片", "场记整理", "对白字幕", "配乐回收"),
    "tea": ("pair", "配方库", "茶包配比", "拼配记录", "门店试饮", "海报印制"),
    "book": ("pair", "书目库", "作者校对", "书店选品", "再版目录", "租赁核算"),
    "tour": ("nested", "行程库", "酒店核单", "接送安排", "一日游", "制服采购"),
    "fish": ("nested", "水产库", "批发结算", "码头收货", "冷柜盘点", "考勤汇总"),
    "show": ("apart", "展品库", "导览手册", "新闻转载", "展位排期", "进场核验"),
    "mail": ("apart", "邮件库", "订阅统计", "新人培训", "消息归档", "停机公告"),
}


def make(name, idx):
    _, db, a, b, c, d = SITES[name]
    log = [["r10", a, 27, "访问成功"], ["r80", d, 30, "访问成功"]]
    change = [["c41", c, 28, "完成切走"]]
    if idx % 2:
        change.append(["c28", a, 30, "完成切走"])
        log.append(["r17", c, 29, "访问成功"])
    log.append(["r32", b, 29 if idx < 4 else 20, "访问成功"])
    if idx in (1, 2, 3):
        change.append(["c55", b, 30 if idx == 1 else 29, "完成切走"])
    else:
        change.append(["c11", b, 30, "计划切走"])
    rng = random.Random(309 + idx)
    rng.shuffle(log)
    rng.shuffle(change)
    return Case("copies", idx + 509, db, log, change)


CASES = {n: make(n, i) for i, n in enumerate(SITES)}
SNAPSHOTS = {
    "wood": {},
    "film": {},
    "tea": {"拼配记录": ["s29", 30, "生效", "配方库"]},
    "book": {"书店选品": ["s27", 30, "草稿", "新库"]},
    "tour": {"接送安排": ["s26", 30, "生效", "新库"]},
    "fish": {},
    "show": {},
    "mail": {},
}


def setup(path, name):
    from workspace import register

    layout, db, a, b, c, d = SITES[name]
    pair = layout == "pair"
    labels = [
        ("database", db),
        ("project", a),
        ("project", b),
        ("project", c),
        ("project", d),
        ("replica", "同步副本"),
        ("replica", "留样副本") if pair else ("service", "汇总服务"),
        ("database", "异地存档"),
    ]
    links = [
        (1, "requires", 0),
        (2, "has_copy", 5),
        (5, "requires", {"nested": 6, "apart": 7}.get(layout, 0)),
        (3, "has_copy" if pair else "requires", 6),
        (6, "requires", 0),
        (4, "requires", 7),
    ]
    randomizer = random.Random(CASES[name].seed)
    ids = randomizer.sample(range(21, 29), 8)
    refs = randomizer.sample(range(31, 37), 6)
    register(
        path,
        [(i, *label) for i, label in zip(ids, labels)],
        [(ref, ids[s], k, ids[d]) for ref, (s, k, d) in zip(refs, links)],
        "setup",
    )
