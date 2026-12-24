# CL-Bench 官方框架下的双网实验

开发 Agent 改动认知网络前，用本页复核同一名前台在换库前后的表现。用户授权调用指定模型。所有题目和数据库均来自公开基准，执行、读图与复核仅在开发机的临时目录。无生产连接、真实项目数据、部署或榜单提交。管理机 A 和引导执行服务不参与。

[五组结果与取舍](../../../delivery/results.md#官方框架下的数据库迁移) · [项目交接](../../../delivery/cognition-handoff.md#改动认知网络前的对照) · [事前方案](plan.json) · [启动失败记录](preflight.json)

## 查看已归档批次

打开[离线逐题对照](comparison.html)切换阶段、题号和轮次。按答对数优先排列，另列奖励、调用和范例来源。[计量与版本](official02/protocol.json)记录分组代码和内核源码指纹，[结果](official02/results.json)列出每轮得分、按阶段统计及同位置配对，[图与 SQL 回读](official02/readback.json)供交叉核对。批次目录下每份 `组名-轮号.json.gz` 包含完整 40 个位置，轮号从 0 开始。图组的 hits 和 warnings 记录同轮题目位置，从 1 开始，对照页换算为公开题号。paired 中的 better 和 worse 分别表示只有左组答对与只有右组答对。net_reward_common 是双方都答对时的分差，net_reward_exclusive 是只有一方答对时的净分差。

在本目录运行以下命令，无需凭据或下载。最后一项在内存中改坏样本，确认计分、漏计查询、跨阶段召回与未来信息泄漏能被检查发现。

```sh
python3 -B audit.py
python3 -B view.py
python3 -B -m unittest test_official
```

## 这次实测的边界

使用 [Continual Learning Bench 固定提交](https://github.com/pgasawa/continual-learning-bench/tree/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26)，任务为 `database_exploration`，调度为 `default`。在官方 Python 接口注册 `clusterpilot_local`。每轮调用 [run_single](https://github.com/pgasawa/continual-learning-bench/blob/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26/src/runs/single.py)，由上游 `run_task` 和 [DatabaseExploration](https://github.com/pgasawa/continual-learning-bench/blob/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26/src/tasks/database_exploration/task.py) 发题、执行 SQL、换库、反馈、判定与返回逐题奖励。上游代码未修改。外层[实验脚本](launch.py)负责并行、配对和脱敏。没有运行六任务总榜、CLI 的默认基线合并及提交打包。

- 同一前台 `deepseek-v4.1-flash-1214`，温度 0，关闭思考，请求 900 输出 Token，结构化决策。复用[冻结的前台配置](../transfer/public/run.py)。只能核对网关返回标签，不能证明底层权重恒定。每轮 40 个位置串行执行，5 种顺序和 5 组独立并行，共 25 个工作区。时间与错误可能受并发影响。
- 各组只收到正式题面、本次查询结果、相同策略生成的结构与一条格式样本，以及组内可用的历史。模型没有数据库路径、文件工具、评分函数、未来题目或答案。首次使用时由前台把 `.schema` 与按表结构生成的一次抽样作为两个正式 QUERY 发送。每题上限 15 次，SQL 最多 10 秒、50 行。外层对每次响应检查 60 秒。模型指定单值查询时，只有返回单行单列才自动 ANSWER。也允许模型显式作答。传输失败、解析失败与空提交保留计零。
- 每轮两段各 20 题，种子 42，轮号 0 到 4。第 21 题收到官方迁移通知后，各记忆组开启空白阶段。所有环境观察都重新取得。只有已经完成、官方判定正确、且自动提交了单值的历史查询可当成功范例。错题的官方反馈中有参考答案，适配器只认是否答对，不把该参考答案写进图或交给后续模型。
- 迁移触发机制由宿主实现。换阶段即换库。这里没有测无通知失效检测、自主合并或按频率遗忘。图中概念由程序从题干英文词提取，检索策略与前台工具均属实验。未改产品内核、权限策略或治理 Pi。

| 组 | 每道题可见的跨题信息 |
| --- | --- |
| reset | 官方 `reset_between_instances=True`，每题重新查。五轮共用一套独立对照 |
| history | 本阶段结构和全部成功范例，按发生顺序放进上下文。属于筛选后的 ICL |
| mem0 | 相同结构，Mem0 2.0.0 和本地 Qdrant 在成功范例中取最多 3 条。用 MiniLM 本机嵌入，`infer=False`，不做额外模型抽取，未启用 BM25、spaCy 或重排 |
| graph | 由 [Rust 桥](graph.rs)打开真实 Kernel，从数据库实体沿 Requires 取结构记录。按概念名称定位，再反向沿 ConceptOf 找尝试，按共同词数与最近顺序取最多 3 条成功范例 |
| review | 同上。独立的 curator 身份核对本题操作日志、工具轨迹和当前节点，对照官方反馈。失败的单值查询另写警示标记，后续最多给 1 条相关失败尝试。每题调用 review_task。用程序复核，未调用后台模型 |

[前台](system.py)每题只处理当次上下文，图组逐题关闭并重开 Rust 进程。知识与轨迹通过 [记忆适配器](recall.py)进出隔离工作区。每条记录只在当前轮当前阶段可用。历史和向量组是受控的自定义配置，和公开榜的 ICL、Mem0 使用了不同的模型和提示。图组与向量组同时改变表示和召回，不能把分差直接归给存储引擎。

## 计分与核查

每题答错得 0。答对按 `round(1 - QUERY 次数 / 15, 4)` 计分。用尽 15 次时即使答对也得 0。官方 `TaskResult.score` 是逐题均值。单项表按每轮 40 题的逐题奖励求和，再报五轮均值与样本标准差除以 √5。答题正确率另列。误差只涵盖本次五轮波动，40 题重复打乱不能按 200 种独立题计算。旧的 15.080 及四个公开系统见[旧版对照](../grounding/comparability/results.json)。

1. [归档脚本](launch.py)在内存中将提交值、题号、正确性和查询次数同官方历史逐条核对，只保存摘要与计量。首个正式批次清理导入时误删 json，全部在首题写档时中断，整体废弃。修复后重跑全部组。首批、连通性检查和离线模拟都不计入正式用量，首批实际消耗无法还原。
2. [回读脚本](replay.py)在隔离库清理前核对概念边、每次取回的来源、任务状态、操作日志与执行轨迹。仅对两组 Rust 自动提交的 SQL 在只读副本上重放，对比观察、提交值摘要和原判。对模型直接生成的答案没有这层重放。
3. [离线审计](audit.py)检查轮次、迁移位置、跨题引用、预算、逐题得分与汇总。默认无需网关或数据库。加 `--strict` 同时检查当前适配器与内核源码是否仍是实验版本。加 `--upstream` 核对公开输入与题面摘要。四个公开系统的逐题来源和参考答案另由[公开档案核查](../grounding/comparability/audit.py)核对。

**事后诊断。** 这批已经全部判完，再用[诊断程序](diagnose.py)找出所有组和轮次均失败的题。在清理临时库之前，对照参考查询与 Rust 组末条查询触及的表数，并统计末条 SQL 只做计算的情况。运行 `"$W/meta/.venv/bin/python" -B "$E/diagnose.py" "$W" official02` 得到[独立诊断](diagnostics.json)。脚本只对这批全错题所在的迁移前阶段设计，结果不回传给前台，也不改变计分。

## 从空目录复跑

在仓库根目录运行。需要 uv、Python、Rust 1.100.1，预留数据库副本和编译空间。准备脚本只接受新建的私有空目录。首次下载从 GitHub 和 Hugging Face 获取固定版本与摘要匹配的文件。Cargo 命令假设本地已有锁定依赖。上游依赖仅安装到临时环境。

```sh
E="$PWD/docs/experiments/benchmark/official"
W="$(mktemp -d)"
python3 -B "$E/prepare.py" "$W"
(cd "$W/meta" && uv sync --frozen --no-dev --extra mem0)
uv pip install --python "$W/meta/.venv/bin/python" onnxruntime==1.32.0 flatbuffers==26.12.11
(cd "$W/engine" && RUSTUP_TOOLCHAIN=1.100.1 cargo build --locked --offline --example graph)
"$W/meta/.venv/bin/python" -B "$E/console.py" "$W" smoke dry --workers 5
python3 -B "$E/replay.py" "$W" dry --smoke
```

模拟使用固定无意义单值，检查换库与失败路径，不能计作模型得分。下面的正式运行消耗网关额度。只在已授权的终端隐藏输入框交付凭据。批次名必须新建，原件不能混跑或覆盖。

```sh
"$W/meta/.venv/bin/python" -B "$E/console.py" "$W" full trial03 --workers 25
python3 -B "$E/replay.py" "$W" trial03
python3 -B "$E/audit.py" "$W/trial03" --upstream "$W/meta" --seal
```

只保留批次顶层的脱敏 JSON、压缩轮次和 evidence.sha256。不要提交私有工作区、题库、SQLite、原始 SQL、正式响应、会话或上游失败跟踪。日后改动代码时保留原档与首次失败记录，另建新批次。跨轮对照按轮号和题号配对，遗漏、工具错误和模型错误分别检查。
