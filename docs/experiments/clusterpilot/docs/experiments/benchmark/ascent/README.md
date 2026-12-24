# CL-Bench 数据库探索的公开对照与独立复验

开发 Agent 在改动认知网络之前，用本页复算单项成绩、检查是否迁移到新数据，或在新目录重跑。用户授权使用指定模型网关。开发机上的实验进程执行上游任务，隔离的 Rust 内核保存知识和两份日志，独立的程序身份复核。管理机 A、生产设备、引导执行服务和用户展示与交互页均未参与。实验不授予真实资源访问权，不向榜单提交。

[看逐题对照](comparison.html) · [看结论和全部分数](../../../delivery/results.md#数据库探索单项与公开榜首复核) · [看下一步](../../../delivery/cognition-handoff.md#改动认知网络前的对照) · [看最初五组](../official/README.md)

## 先看哪份证据

| 问题 | 复查入口 |
| --- | --- |
| 22.053 和本地分数怎么算 | [公开榜单](https://continual-learning-bench.com/leaderboard.html)、[公开 JSON](https://continual-learning-bench.com/leaderboard_data.json)、[12 个系统的逐轮核算](leaders.json)、[最初方案](plan.json) |
| 先选了什么，后来又验证了什么 | [选择约定](confirm.json)和[入选凭据](selection.json)，[第一次独立复验](round2check/results.json)、[预选方案复验](roundfinal/results.json)、[追加条件](r6.json)、[追加记录](challenge.json)、[追加复验](roundchallenge/results.json)、[跨模型判定](alternate.json) |
| 哪些改善来自少查，哪些来自多答对 | [跨批次配对](summary.json)中的 paired 和 replications。每个 results.json 均独立列出各轮得分、用量、空交付和逐题成功次数 |
| 多个助手给出同一答案还会错吗 | [交付值一致性](agreement.json)按题序配对，统计共同答错、意见分歧和没有交付。concentration 按 40 道不同的题核查领先幅度 |
| 公开库和本地是否一致 | [目录与样本对照](concordance_with_empty.json)、[上游重置行为](drift.json)、[逐项核对脚本](leaders.py)。早期的[空结果过滤记录](concordance.json)和[试跑记录](preflight.json)也已保留 |
| 能否推到其他数据 | [正常换库](shifted/results.json)、[目录极端情况](scope_stress_results.json)、[同名子类别](counter/results.json)、[错误引用](previous_attributes.json)、[另换种子复测](retest/results.json)。这些分数不加到公开单项 |
| 直接核实范围会不会在普通数据上改变提示 | [固定相同历史重建首个请求](isolation.json)、[核实范围五轮](round9/results.json)、[保留字段区分五轮](round10/results.json) |

## 只读复算

从本目录运行，使用仓库自带的 Python 脚本。以下操作不需要外部模型、网关凭据或原库。三组合成检查会在临时目录重新生成数据和 Python 真值，核对摘要和计量。归档没有真实问答原文，不能靠摘要重新执行 SQL。

```sh
python3 -B leaders.py
python3 -B scoreboard.py
python3 -B choose.py
python3 -B challenge.py 6
python3 -B challenge.py 7
python3 -B shift_report.py
python3 -B countertest.py
python3 -B retest.py
python3 -B summary.py
python3 -B agreement.py
python3 -B view.py
python3 -B -m unittest test_ascent
shasum -a 256 -c evidence.sha256
```

[归档检查](scoreboard.py)对照[原始官方框架批次](../official/official02/protocol.json)检查上游输入。加 `--strict` 还会逐项确认记录的实验模块、上轮依赖和适配器源码。若其他窗口改过这些文件，先比较摘要，不要改旧档。要核对当时内核快照、桥和编译输出，需在对应私有环境加 `--upstream "$W/meta"`。二进制指纹可能因编译目录变化而不同。摘要能发现文件变化，不能独立证明采集者身份。

## 任务与计分

固定 [Continual Learning Bench 5f8c50e](https://github.com/pgasawa/continual-learning-bench/tree/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26)。数据库探索单项 `database_exploration` 的 `default` 调度有两个阶段各 20 题，默认轮号 0 到 4。每轮新开系统和图，题目按上游种子和轮号洗牌，轮内串行。第 21 题有明确更换数据库通知。开发组用 [run_single](https://github.com/pgasawa/continual-learning-bench/blob/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26/src/runs/single.py)，独立复验用 [run_benchmark_runs](https://github.com/pgasawa/continual-learning-bench/blob/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26/src/runs/benchmark.py) 直接调度五轮。两种都由上游发题、接收动作、执行查询、换库、反馈和判定。开发脚本编排各组并行，不改上游任务与评分。

1. 预算每题 15 次 QUERY，每条 SQL 10 秒、最多返回 50 行，每次响应 60 秒。查结构、聚合、检查数据和重试全部计费。只在实际获得单行单列的非空值时提交这个值。答错、超时或空交付计 0。用足 15 次即便答对也得 0。
2. 答对时得 1 减去本题查询次数除以 15。网页按完整精度计算每轮 40 题总分，五轮均分为 mean，五轮样本标准差除以 √5 为 sem。单项上限 40。[上游任务](https://github.com/pgasawa/continual-learning-bench/blob/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26/src/tasks/database_exploration/task.py) 的逐题奖励另舍入到四位小数。其 TaskResult.score 乘以 40 对应每轮的 trace。离线页两种都列出。
3. 每组 200 个位置只含 40 道不同的题。按轮号、阶段、题面摘要和位置配对。better 与 worse 分别为仅左边答对、仅右边答对。双方都答对时省下的总查询除以 75 是 efficiency，其余净分差是 exclusive。descriptive_95 只按五组轮差给出描述性区间，不代表未知题总体。各批次会生成不同历史，且网关负载、超时与采样结果可能变化。没有按题或按轮挑好成绩替换。
4. 网页的累计奖励 reward、相对无记忆基线的 gain 和六任务汇总分是不同指标。[结构复查](drift.py)显示固定上游逐题单独初始化第 21 题时得到迁移前结构。采用顺序跑完整任务并用 `reset_between_instances=True` 清空系统作为内部对照。不能把这组差额作为公开榜 gain。没有计算六任务总榜或生成正式提交包。
5. 公开库已经参与开发。模型没收到题号、参考值、未来题目、官方错题答案、题库路径或可用的文件工具。开发者可在判完后分析失败，再立下一批方案。检查历次经过只支持本地复现，不能证明模型从未接触过公开题，也不能把同题复验称作盲测。
6. [一致性核对](agreement.py)是事后分析。只有各方均交付且提交字符串摘要完全相同才算一致，至少一方未交付单列。再用原判统计共同失误，并区分末条 SQL 摘要是否相同。文本格式不同也会算作分歧，上游可接受不同精度的数字。各组独立积累历史，不能用多个结果拼成新成绩。逐题敏感性检查只减去同一题五次出现的贡献，保持后续历史不变。

## 怎么借鉴领先系统

- [Claude Code](https://github.com/pgasawa/continual-learning-bench/blob/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26/src/systems/claude/README.md) 在每轮独立容器中延续会话，传回上一轮反馈，可保留文件。对照实际档案中的会话数和非空文件次数。这里将可复用部分拆成当前环境证据和已成功的做法，让新会话能直接取回。文件出现与否不能单独解释其分数。
- [Mem0](https://github.com/pgasawa/continual-learning-bench/blob/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26/src/systems/mem0/README.md) 抽取事实，去重并在 Qdrant 中取相关记忆。公开 GPT-5.4 组取 10 条，用 text-embedding-3-small。本地把抽取交给程序，先限制在当前对象和版本内，另测本机语义排序。上轮本地 Mem0 关闭了模型抽取，两者不能当同一实现。
- [ICL](https://github.com/pgasawa/continual-learning-bench/blob/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26/src/systems/icl/README.md) 保留运行历史，[Notepad](https://github.com/pgasawa/continual-learning-bench/blob/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26/src/systems/icl_notepad/README.md) 每次可整体改写笔记，[ACE](https://github.com/pgasawa/continual-learning-bench/blob/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26/src/systems/ace/README.md) 分生成、反思与整理角色。这里直接比较全部成功范例、最多三条与不提供范例，后台只核对已结束任务，避免额外模型推理成为隐含变量。

## 认知网络和前台分别做什么

1. [实验前台](agent.py)只解析当题与正式观察。阶段第一次接触时用 `.schema` 和一次有界聚合获取可见结构、每表至多 3,000 行的[字段样本](profiles.py)。后续特定组再付一次查询，集中[核实](calibrate.py)层级、转换列覆盖、日期编码和时间范围。把许多统计合在一条 SQL 会减少 QUERY 次数，但仍可能消耗数据库资源。公开分没有为每行扫描计费。
2. 真实 [Rust 桥](../official/graph.rs)在私有快照由[构建脚本](graph.py)扩充候选上限。每题关闭进程，下一题重新打开 SQLite。前台沿 Requires 读当前结构，经 ConceptOf 反向定位尝试，Details 读事实。关键词组按共同词和新近程度取三条。语义组加本地共同概念，最多取 20 个候选，经 MiniLM 在当前阶段的成功范例中选三条。全部组带入本阶段已成功的所有题目和 SQL，最多 19 条，不携带答案值。对照组可完全不展示历史。换库收到通知后开启新图。没有测无通知自动失效、遗忘或自主合并。
3. [范围推断](scope.py)按外键连通分组，将观测到的分类与公开数据集说明匹配。[字段说明](guide.py)和[补充规则](field_notes.py)提示单位、缺失、时间、分母与多表统计对象。[核实范围](anchored.py)按真实对象统计根类别，对没有层级的表退到主类别，超过三分之二且唯一时收窄。这个门槛属于业务实验。样本和核实结果冲突时，[后续方案](consistent.py)继续区分整组与单行属性。明确按主类别查询或修正失败时恢复相关列。推断只能缩小提示，不能作为授权或强制执行依据。
4. [模型适配](client.py)以温度 0、关闭思考、1,300 输出 Token 上限请求结构化决策。只核实供应商返回的模型标签。[检查器](checked.py)在临时零行库按已见名称和类型生成空表，用 EXPLAIN 检查字段和读表依赖，拒绝无读表的常数等情况，每次响应最多请求两次。静态检查不能证明统计口径正确。正式计算仍通过计费工具。只有真实查询的单值才可交付。
5. 图中操作日志和工具轨迹由独立 curator 对照当前事实及判定，标记失败。错误反馈只取是否成功，不转发参考答案。实验中使用官方即时反馈，真实操作需要独立回执。日志、图读写和复核由程序执行，未调用后台治理模型。试验工作区策略用于隔离数据，未验证生产权限配置。
6. [只读重放](readback.py)逐图检查历史来源、边、两份日志和提交。每个 QUERY 都在隔离副本上回放，交付值再按上游规则核对。原始超时原样计分。若重放时单独超时，[复查脚本](reconcile.py)在判分后单独复算，必要时延至 90 秒，仅接受摘要和原判一致的诊断。各组 rechecked 与 extended_diagnostics 记录次数。未报告的 Token 保持未知。elapsed_ms 与 sum_ms 反映运行用时，很多任务并行，不等于人等待的总时长。

## 复跑和留档

在仓库根执行。准备全新的私有目录。要求 uv、上游 Python 3.13、Rust 1.100.1 和本机已缓存的 Cargo 依赖。准备脚本核查固定输入并复制当前内核，当前工作树若已变化，应记录为新版本。

```sh
E="$PWD/docs/experiments/benchmark/official"
A="$PWD/docs/experiments/benchmark/ascent"
W="$(mktemp -d /tmp/clusterpilot-ascent.XXXXXXXX)"
python3 -B "$E/prepare.py" "$W"
(cd "$W/meta" && uv sync --frozen --no-dev --extra mem0)
P="$W/meta/.venv/bin/python"
uv pip install --python "$P" onnxruntime==1.32.0 flatbuffers==26.12.11
(cd "$W/engine" && RUSTUP_TOOLCHAIN=1.100.1 cargo build --locked --offline --example graph)
python3 -B "$A/graph.py" "$W"
(cd "$W/engine" && RUSTUP_TOOLCHAIN=1.100.1 cargo test --offline --locked --lib cognition::)
"$P" -B "$A/test_solver.py" "$W"
"$P" -B "$A/drift.py" "$W"
"$P" -B "$A/scope_stress.py" "$W"
"$P" -B "$A/replicate.py" "$W" "$A/rcheck.json" dryrun --smoke
```

上游公开档案可另行下载核对。若网站变更，先保留原始批次，单独记录新版本和新目标。

```sh
python3 -B "$A/leaders.py" --work "$W" --fetch
"$P" -B "$A/concordance.py" "$W"
"$P" -B "$A/concordance.py" "$W" --include-empty
```

再由获准的操作者在单独的交互终端运行 `python3 -B "$A/gateway.py" "$W"`，通过隐藏输入交付凭据。使用相同绝对路径变量。不要把凭据放在命令参数、文件、日志或版本库里。完成后在该终端输入 `quit` 关闭。以下命令使用真实网关额度。先选一个批次。例子复跑简短字段说明的独立五轮，始终换新标签，禁止覆盖原档。

```sh
TAG=verify01
"$P" -Bu "$A/replicate.py" "$W" "$A/rchallenge.json" "$TAG"
"$P" -Bu "$A/readback.py" "$W" "$TAG" --workers 2
"$P" -Bu "$A/reconcile.py" "$W" "$TAG"
python3 -B "$A/scoreboard.py" "$W/$TAG" --strict --upstream "$W/meta" --seal
```

| 执行入口 | 对应方案及归档 |
| --- | --- |
| trial.py | [r1](r1.json) 结构和范例、[r2](r2.json) 说明和范围、[r3](r3.json) 增加核查、[r4](r4.json) 静态检查和模型、[r5](r5.json) 记忆对照、[r6](r6.json) 工具说明、[r7](r7.json) 跨模型、[r8](r8.json) 同说明的记忆对照。批次目录为 round 加对应编号 |
| replicate.py | [r2check](r2check.json)、[rfinal](rfinal.json)、[rchallenge](rchallenge.json) 同名 round 批次。另有 [r9](r9.json) 与 [r10](r10.json)，分别用 [anchor_replay.py](anchor_replay.py) 和 [scope_replay.py](scope_replay.py) 替换上述 readback.py |
| shift.py | [首次迁移约定](transfer.json)。用 `"$P" -Bu "$A/shift.py" "$W" "$A/rfinal.json" newshift` 生成三对新库，自动做私有复核。可用 `--repeat "$A/shifted/protocol.json"` 复查旧种子，旧种子不算新验证 |
| countertest.py、retest.py | [同名压力约定](countertest.json)和[重新换样本的约定](retest.json)。分别用 `"$P" -Bu "$A/countertest.py" --work "$W" --tag newcounter` 和 `"$P" -Bu "$A/retest.py" --work "$W" --tag newretest`。均自带私有图和 SQL 回放。加 `--smoke` 可做零模型模拟 |

发布前只允许复制经检查的协议、压缩轮次、摘要、重放计数和校验清单。每个批次的 protocol.json 记录实际执行版本，finish.json 记录完成时刻。按批次保存的摘要无法还原非公开 SQL。私有原件清理前，另用 `isolate.py` 在固定成功历史下核对模型首个请求，`retest.py --check-earlier` 核对第一次压力题的错误字段。它们按原始标签定位。每次新实验从独立目录生成，禁止用 `--publish` 合并到已经存在的批次。原始工作区含模型请求所依据的资料、SQL、图、公开题和参考值，不要打包，不要提交。
