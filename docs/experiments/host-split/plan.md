# 宿主拆分同题复验计划

2026-12-24。这个对照检验引擎同步及题库迁出之后，原前台是否依然能完成它做对过的任务。由开发 Agent 在本机临时副本实施，限定为隔离 Git 仓库、合成登记、回环地址和已安装的 Qwen2.5-1.5B-Instruct Q4_K_M。不给受测前台判据、旧会话、实验室权限或生产凭据。

1. 先在 ClusterPilot `f37bbe76` 原版运行 `before-split`，再在 `2be4760f` 运行 `after-split`。使用同一临时检出目录及同一 Rust、Node、Python、模型、模型运行程序。新宿主从[冻结副本](../clusterpilot/README.md)临时放回 `benchmark`、`growth`、`limits` 和 `pilot` 四个适配目录。不得向产品主树写入题库。
2. 沿用 `bench.py run TAG --profile full`、默认标准方案、原顺序、每题一次、原来的 408 题。按 `bench.py audit` 逐题复算，再用 `bench.py compare` 配对核对。固定问题、判卷器、前台驱动与运行器，验证运行期间源码不变。先看错误目标、误动作、中断和未交付，再看耗时和用量。原始判定与实验异常均保留。
3. 先前 [use-reviewed](../clusterpilot/docs/experiments/benchmark/verified_use/README.md) 和[已嵌入版本](../live-paths/README.md#旧能力保住了吗)均为 390/408。单看总数无法排除进退相抵。若任一已通过任务退步、有新增关键错误或运行异常，逐题说明。比较器报告的总体门槛单列。未改前台的默认查询入口，本轮不评估主动调用 `query_current` 的效果。
4. 每组保存原生脱敏协议、逐题轨迹、指标和校验清单。重跑使用新目录及新批次名。历史实验树保持不变。比较只覆盖这套隔离任务。不能由一次同题结果推断陌生项目或多轮稳定性。
