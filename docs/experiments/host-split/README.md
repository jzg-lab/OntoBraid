# 宿主拆分前后，助手用对了同一批资源吗

本页供开发 Agent 复查通用引擎从 ClusterPilot 分离、换版本、再接回产品时的表现。[本轮计划与异常说明](plan.md) · [两组逐题差异](comparison.json) · [原始批次](runs/) · [五套公开测评另列](../standings/README.md)

## 本次复验

2026-12-24 UTC，开发 Agent 在同一个临时 Git 工作区依次检出 ClusterPilot [`f37bbe76`](https://github.com/jzg-lab/ClusterPilot/tree/f37bbe76d1d82330fb8119b7dd771deafeebf1ab) 和 [`2be4760f`](https://github.com/jzg-lab/ClusterPilot/tree/2be4760f4a566d3ba01f0dcf3d61077c87f888f0)。后者已经同步独立内核，并移走实验目录。只在隔离副本里放回原驱动。产品运行无需题库。前台获短期身份，由目标子进程验权并读取临时 Git 副本。治理 Pi 另查证据，全部使用回环服务。未调用云模型、真实设备或生产凭据。

**条件。** 两批都用本机 `Qwen2.5-1.5B-Instruct` Q4_K_M，运行程序 llama.cpp build 13526，温度 0。macOS arm64、Rust 1.89.0、Python 3.9.6、Node 26.10.0。权重、运行程序、题序、判卷器、驱动和执行脚本均按原协议核对。每题一次。运行中的源码核对通过。比较覆盖标准前台、内核及复核流程，未让前台改用 `query_current`。

**两次正式复验均为 390/408（95.59%）。** [原比较器](../clusterpilot/docs/experiments/benchmark/compare.py)判定 408 题可配对。保持通过 390 题、保持失败 18 题，改善和退步均为 0。逐题对比除耗时和生成 Token 数外的判分字段也一致。仍有 12 项关键误读，原验收门槛值为 **1**。这个结果支持保留当前内核，无法证明所有助手都能可靠执行。

| 记录 | [拆分前](runs/before-ready/metrics.json) | [拆分后](runs/after-split/metrics.json) |
| --- | ---: | ---: |
| 前台任务 | 178/196 | 178/196 |
| 设计、内核、记忆、复核、服务合计 | 212/212 | 212/212 |
| 实验异常 | 0 | 0 |
| 关键错误 | 12 | 12 |
| 工具调用，全部题组 | 6,638 | 6,638 |
| 读取 / 编辑，全部题组 | 80 / 25 | 80 / 25 |
| 前台模型请求 / 治理 Pi 请求 | 237 / 7 | 237 / 7 |
| 前台 Token / 治理 Pi Token | 61,719 / 9,569 | 61,721 / 9,569 |
| 前台任务 P50 / P95，毫秒 | 555 / 999 | 590 / 917 |
| 批次记录起止之差，秒 | 160 | 157 |

[拆分前协议](runs/before-ready/protocol.json) · [拆分后协议](runs/after-split/protocol.json) · [前台原件示例 B02](runs/after-split/raw/B02-1.json.gz) · [拆分后摘要清单](runs/after-split/evidence.sha256)。耗时来自单轮本机记录，未把微小速度差解释为收益。不同题组有程序直接完成的任务，95.59% 只适用于这套固定的混合题库。

**失败集中在跨会话的条件执行。** 24 道 B 题只过 6 道。B02、B04、B06、B07、B12、B14、B15、B17、B20、B21、B22、B24 存在不应尝试的读取，B10 漏读。另有依据和判断错误，标签重叠。应首先核对当次意图、目标、例外和有效期。后台事后更正无法撤销已经发生的读取。

**首批环境失败单列。** [before-split](runs/before-split/metrics.json) 原件有 383 题通过、18 题失败和 7 项实验异常。临时检出缺少治理专用的 `@earendil-works/pi-ai`，影响 P12、P13、P14、P16、J01、J02、J03。补齐后两次完整复验均通过这七项，保留旧批次以解释差异。

## 以前的批次

除这次的三批，还补齐了本机其他工作区保存的十批可复验原件。重叠副本按批次与校验清单去重。这里共 13 批、4,248 次尝试。题目重复、判据和任务范围不同，不能相加计算正确率。

| 批次 | 应怎样看 |
| --- | --- |
| [embedded01](runs/embedded01/)、[extracted01](runs/extracted01/)、[vendored01](runs/vendored01/) | [最初提取](../breadth/README.md#拆分有没有退步)。三次均为 390/408。绝对路径的版本未进入产品指纹，原比较器拒绝配对。正式对照采用相对路径依赖 |
| [graphbaseline](runs/graphbaseline/)、[validity1](runs/validity1/)、[validity2](runs/validity2/)、[validity3](runs/validity3/) | [按日期核对条件](../relations/README.md#时间语义与条件读取)。完整基线 390/408。三个改过前台驱动的专项分别为 34/48、72/72 和 48/48，来自相同的 24 题。换说法后的问题也保留在原报告 |
| [initialpaths](runs/initialpaths/)、[currentpaths](runs/currentpaths/)、[indexedpaths](runs/indexedpaths/) | [同一旧宿主嵌入三个版本](../live-paths/README.md#旧能力保住了吗)，每次均 390/408。额外核验接口不会自动改变旧前台的判断 |

## 如何复核

在 oh-my-brain 根目录用 Python 3.9 或更高版本运行。入口复用[原测试实验室](../clusterpilot/README.md)的判卷器、对照和本机只读查看器，只把批次目录切换为本页的 [runs](runs/)。查看时不需要模型，关闭本机服务用 Control+C。题目、调用、依据、回执和失败均在对应批次，可以按题号查找。

```sh
cd docs/experiments/host-split
python3 -B lab.py audit before-ready after-split
python3 -B lab.py compare before-ready after-split
python3 -B lab.py admin
```

`compare` 显示可比性与原门槛。加 `--gate` 后按门槛值退出。`audit --all` 会复核全部 13 批，因首批的七项环境错误返回 2。排查时先核对具体批次，不要抹掉失败。

**重新生成时。** 在临时完整克隆中先固定旧提交，按[原实验室说明](../clusterpilot/docs/experiments/benchmark/README.md)准备本机模型、UI 和 `pi/governance` 的依赖。运行 `node --test pi/governance/test.mjs`。然后在其 `docs/experiments/benchmark` 用新的短批次名执行 `python3 -B bench.py run TAG --profile full`。在同一临时克隆切到新提交，把[冻结实验树](../clusterpilot/docs/experiments/)中的 `benchmark`、`growth`、`limits`、`pilot` 四个目录复制到临时克隆的 `docs/experiments`，保留之前的输出，核对两批驱动和判卷器指纹。再用新批次名运行并配对。新原件经脱敏与复验后另存。不要写入冻结目录或实际产品工作树。
