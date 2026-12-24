# ClusterPilot 历史实验室

本目录供开发者和实验管理员追溯早期设计、模型调用和失败记录。资料来自 [ClusterPilot `f37bbe76`](https://github.com/jzg-lab/ClusterPilot/tree/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/experiments)。当前引擎见[仓库入口](../../../README.md)，新对照从[阶段记录](../README.md)开始。

提取、条件判断和宿主拆分阶段的另外 13 批轨迹在[独立宿主批次](../host-split/README.md)，可从[统一实验室](../../../bench/README.md)一并查阅。

## 先选入口

| 要查什么 | 原始记录 |
| --- | --- |
| 总结与阶段取舍 | [当时的实验总览](docs/experiments/README.md) · [实测与失败](docs/delivery/results.md) · [验收判据](docs/delivery/acceptance.md) · [当时的内核设计](docs/architecture/cognition-kernel.md) |
| 如何从局部线索找到获准的副本 | [副本和复核](docs/experiments/cognition/README.md) · [前台只读](docs/experiments/front-agent/README.md) · [深度续查](docs/experiments/resource-use/README.md) · [跨来源核对](docs/experiments/exploration/README.md) · [压力测试](docs/experiments/limits/README.md) |
| 任务结果、探索轨迹与交接 | [本机实读和回执](docs/experiments/pilot/README.md) · [自主写入和条件误读](docs/experiments/growth/comparison.md) · [本项目的历史快照](docs/experiments/self-project/README.md) · [旧题库](docs/experiments/benchmark/README.md) |
| 模型、日志与时效 | [跨会话记忆](docs/experiments/benchmark/continuity.md) · [四款 DeepSeek](docs/experiments/benchmark/transfer/README.md) · [局部核验](docs/experiments/benchmark/refresh/README.md) · [六种日志交接](docs/experiments/benchmark/grounding/README.md) |
| 公开数据库专项与产品回归 | [官方执行框架](docs/experiments/benchmark/official/README.md) · [逐题对比及误判](docs/experiments/benchmark/ascent/README.md) · [查法接入后](docs/experiments/benchmark/verified_use/README.md) · [独立引擎再验](../live-paths/README.md#旧能力保住了吗) |

## 怎样查看

从 **OntoBraid 根目录** 运行下面的命令，或在 macOS 双击[测试实验室.command](docs/experiments/benchmark/测试实验室.command)。需要 Python 3.9 或更新版本。只读后台在本机回环地址启动，关闭时按 Control+C。独立浏览旧档无需 Rust、模型或设备凭据。

```sh
python3 -B docs/experiments/clusterpilot/docs/experiments/benchmark/admin.py
```

在「批次对比」选 `use-before` 和 `use-reviewed` 看同题进退。查 `reference-v3` 与 `growth-reference-01` 时核对题目版本。先查实际目标、回执、误动作和漏交付，再比较开销。各批次有重复任务和不同判据，不将所有尝试合算成成功率。

在 ClusterPilot 里同时查看工作区和实验室时，由开发者确认本仓库可信后，从 **ClusterPilot 根目录** 运行 `CLUSTERPILOT_BRAIN_ROOT="/absolute/trusted/OntoBraid" bash scripts/resource_pilot.sh`。该选项执行本仓库的[统一启动程序](../../../bench/lab.py)，可查两个目录的 122 个批次。上面的归档命令只打开最初的 109 批。只对本次会话设置，管理入口与工作区分别验权。默认启动 ClusterPilot 不加载本目录的归档服务或题库。一次性地址和启动文件不能交给助手。

## 迁移边界与复验

2026-12-24 核对 `docs/experiments/` 的 21,725 个版本化文件，共 310,251,109 字节，含 17,247 个位于 `raw/` 内的文件。搬迁前后 Git 目录对象均为 `96e1e3cbdd87ba0b04d6d7190cf109092874a307`，文件名、内容和可执行标记一致。管理员索引读到 408 题、109 批、15,735 次尝试及两份计划，未发现损坏或未完成归档。档案完整性和任务是否通过分别核对。

**已作废的原件仍然保留。** 全部 109 批原始清单均能按摘要读回。12 批 `mem-y1-*` 共 192 次尝试，原始结束记录中 `source_unchanged` 为假，已被原实验排除并重跑。另按原版指标，32 批出现过实验异常，共 279 次，两类不能相加。执行 `bench.py audit --all --hash-only` 仍会报告异常并以 2 退出。对照[跨模型复验说明](docs/experiments/benchmark/transfer/README.md)与[重跑结果](docs/experiments/benchmark/transfer/y-recheck.json)核实，勿改写原判分。

历史文档内的路径和实验命令依照当时的 ClusterPilot 根目录编写。本目录维持原相对布局。实验树外附带的是历史引用所需的代码片段、图和文档摘录。这里不包含完整的宿主构建环境。旧 `ui/cognition` 启动器仅供查阅，完整的产品启动和产品验收从 [ClusterPilot](https://github.com/jzg-lab/ClusterPilot) 进行。

从 **OntoBraid 根目录** 复验归档与旧回执，第一条输出应为上面的目录对象。需要 Git、Python 和 `shasum`。

```sh
git rev-parse HEAD:docs/experiments/clusterpilot/docs/experiments
(
  cd docs/experiments/clusterpilot/docs/experiments
  shasum -a 256 --quiet -c .archive.sha256
  python3 -B pilot/audit.py
  python3 -B growth/audit.py
  python3 -B self-project/audit.py
)
```

部分复算会逐文件检查当时的宿主代码。[历史复验脚本](check-host.sh)默认读取[内置历史快照](../../../bench/editions/README.md)，无需另取宿主仓库。也可传入含 `550ec533` 和 `f37bbe76` 的 ClusterPilot 仓库作独立对照。脚本只读指定 Git 对象，在临时目录组合版本化源码和冻结记录，结束后自动清理。无需切换工作树、调用模型或连接设备。此处使用当时的 Python 3.9.6。Python 3.12 对一项历史浮点标准差的末位舍入不同，会触发原校验器的严格比较。

```sh
PYTHON39=/path/to/python3.9 bash docs/experiments/clusterpilot/check-host.sh
```

本次复核了四模型的 57 批、1,776 次 MCP 尝试、旧数据库的 400 个回复、58 项实验室测试、查法接入后的严格对照和日志重算。`comparison gate 1` 是原判据报告的未通过状态。脚本只验证记录和判定能否复现。没有重新生成模型回答。

旧目录按原样保存，包含失败、中断和后来修正的判断。新增实验与更正放在[上一级](../README.md)的新目录，注明对应提交、题号、模型与变化。私有输入、未获分发权的原始材料和凭据不随归档公开。
