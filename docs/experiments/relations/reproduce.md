# 离线复核与重跑

供本机开发者检查[实验结论](README.md)与未来候选版本。题面、模型、预测文本、参考路径和原始工具日志留在私有工作区。仓库只包含脚本、逐题指标、匿名位置、摘要和本地网页。不向外部服务发送请求。下载上游公开输入时先查其授权。

## 直接复核

在本目录用 Python 3.11+ 执行。打开 [comparison.html](comparison.html) 无需启动服务。查看[分数文件](results/)或用[离线脚本](report.py)重算。该步骤复核摘要、配对、样本量和计分汇总，不能由摘要恢复原文。

```sh
python3 report.py
python3 test_lab.py
python3 compare.py results
python3 compare.py results --arm linked
```

[compare.py](compare.py) 默认以本次 ordered 为基线，把参数目录中的 800 个题位、500 题自然问答、证据召回、2,176 个时间变体、216 个绑定检查、数据库选择和 408 项宿主状态分开。每次升级用新的证据目录。自比没有题目进退。改用 linked 作对照可见 140 个回退、26 个改善。上面两次检查仍会返回 2，因为[宿主原生比较器](results/native-compare.json)判定两次不同路径的构建摘要不兼容。0 仅表示检查中没有新警告，1 表示有退步或关键异常，2 表示证据不全或配置不兼容。这是人工复核入口，不能代替生产验收。更换模型、提示、语料或宿主任务时请重做对应基线。

[tests](test_lab.py) 包含确认缺题、改题、二进制漂移、得失相抵和历史选择顺序的检查，另查模型漂移和损坏的清单，并覆盖时间、身份、换库、成功反馈及授权绑定。若只有 Python 3.11，本轮离线命令不需要第三方库。不使用 -O。网页用 page.py 从已校验结果生成，传入路径可另存，默认重建本目录页面。

## 完全重跑的输入

本轮来源校验包含原始 Cargo.toml 和旧版宿主补丁。复现原环境时请在改名前的独立检出（`git worktree add --detach ../ontobraid-relations 145aac0a`）中执行，并遵循各步骤固定的内核版本。

以下脚本按独立进程执行。只在新的私有目录设置 BENCH_ROOT，拒绝复用他人的模型端口或工作目录。本轮使用 macOS arm64、Rust 1.89.0、Python 3.12.16，pyarrow 18.1.0、numpy 1.26.4、nltk 3.10.4、tiktoken 0.14.0、rouge-score 0.1.2、editdistance 0.8.1、regex 和 ujson 6.1.0。数据库桥另用[上轮 Python 3.13 环境](../breadth/reproduce.md)。数据哈希见 [inputs-public.json](results/inputs-public.json)。

| 工作区中的路径 | 上游或内容 |
|---|---|
| Conflict_Resolution.parquet | [MemoryAgentBench](https://huggingface.co/datasets/ai-hyz/MemoryAgentBench/tree/7ea066982b140a19337e17e60d45d4076e042faf/data) 的 Conflict_Resolution-00000-of-00001.parquet |
| mab | [上游评分和审计](https://github.com/HUST-AI-HYZ/MemoryAgentBench/tree/477003a471ba343a0ca54058c5dff2545656aae0) |
| mquake | [MQuAKE](https://github.com/princeton-nlp/MQuAKE/tree/fb43dadc2d8cd19d08ce81c63d957b59deb3f3cd) 只给事后审计 |
| hotpot.parquet、hotpot-extra.parquet | [HotpotQA](https://huggingface.co/datasets/hotpotqa/hotpot_qa/tree/main/distractor) 中的 validation-00000-of-00001.parquet、train-00000-of-00002.parquet，按摘要固定 |
| hpcode | [HotpotQA 官方评分器](https://github.com/hotpotqa/hotpot/tree/3635853403a8735609ee997664e1528f4480762a) |
| mab-pred.jsonl、targeted-pred.jsonl | 上轮私有输出。只用于重建上轮提示、回退归因与回答重复性。缺少时可按[上轮记录](../breadth/reproduce.md)重跑，摘要不一致时必须作为新基线 |
| host、embedded | [ClusterPilot 314c4964](https://github.com/jzg-lab/ClusterPilot/tree/314c49648334b24bbf0da8e8444c761fe8e99122) 两份独立检出，后者始终用原模块 |
| cl、model.onnx、tokenizer.json | [CL-Bench 固定版](https://github.com/pgasawa/continual-learning-bench/tree/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26) 及 host/docs/experiments/benchmark/official/plan.json 指定的 MiniLM |

本地语言模型按[上轮配置](../breadth/reproduce.md)启动 Qwen2.5 1.5B，指定端口并把号码写到私有工作区的 port 文件。权重 SHA-256、llama.cpp 版本见 [host.json](results/host.json)。文字组使用 32,768 总上下文与 8 个并发槽，宿主另行启动自己的单槽服务。仅向回环地址发送题目。模型请求可按摘要复用，计分时仍对每个位置独立统计。本机使用了 4,222 条主请求、1,977 条额外过滤顺序请求、800 条独立复跑、594 条文章请求、320 条整段判断、208 条逐句分类、1,600 条 JSON 编号与 800 条纯文本编号。宿主的调用另计。

从仓库根目录准备实验可执行文件。以下 shell 片段在同一会话中运行。Python 命令使用已安装依赖的实验环境。

```sh
export BENCH_ROOT="${BENCH_ROOT:?请先指定独立的私有目录}"
export PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1
D="$PWD/docs/experiments/relations"
W="$BENCH_ROOT"
cargo build --locked --example graph
CARGO_TARGET_DIR="$PWD/target" cargo build --locked --release --manifest-path "$D/engine/Cargo.toml"
cd "$D"
python inputs.py
python rank.py
python walk.py
python focus.py
python pool.py
python timing.py prepare
python timing.py predict
python pointer.py run
python plain.py predict
python controls.py predict
python hotpot.py predict
python transfer.py predict
python passage.py predict
```

先固定预测，再接上审计与分数。上游审计重建的是最新事实对应的参考路径，绝不导入问答进程。统计按相同问句做 2,000 次分组重采样，文章样本按问题重采样。区间描述样本敏感度，不代表跨用户分布。

```sh
python "$W/mab/utils/audit_factconsolidation.py" "$W/Conflict_Resolution.parquet" "$W/mquake/datasets" > "$W/gold-audit.private.jsonl"
python audit.py previous history current anchor linked shuffled compact ordered raw_anchor raw_linked late late_ordered
python controls.py grade
python pointer.py grade
python plain.py grade
python replay.py
python hotpot.py grade
python transfer.py grade
python passage.py grade
python temporal.py
python native.py
python handoff_gate.py
python edge_cases.py
python strict.py
python verify_edges.py
python language.py run
python language.py grade
python classify.py predict
python classify.py grade
python workspaces.py
python project.py
python scale.py
```

[timing.py](timing.py) 在主实验后立项，在四组单独的请求里重建全历史路径与当前路径。打包前可用 report.py 查看按证据齐全情况拆分的多跳配对。[native.py](native.py) 只向临时目录内的空数据库写入本地样本，重新打开验证任务与两份日志后自动清理。

scale.py 先暖机，再按轮次改变执行次序。单独在本机模型停止且没有其他重负载时运行更便于比较。首轮机器并非独占，不能把小的耗时差异当绝对优势。

## 专项复验

1. 按[上轮分离步骤](../breadth/reproduce.md)将原始 host 的临时副本接回本库，使用相对路径的 vendored01 配置。在 host 的 docs/experiments/benchmark 中运行 `python3 -B bench.py run graphbaseline --profile full` 和 `python3 -B bench.py audit graphbaseline`。保留上轮本机原始 runs/vendored01。执行 `python3 -B bench.py compare vendored01 graphbaseline --json`，输出保存到工作区根下的 native-compare.json。未过验收的分数也要记录。
2. 以下三个交接实验只在临时 host 更换驱动，始终保留原判题器和真实工具回执。脚本校验原驱动摘要，结束后复原。实验期间同一 host 不可并行操作。validity1 额外给核对意见，validity2 改进依据并只转述，validity3 再收紧对象及表达范围。格式整理后按原可见材料复核 168 次建议，内容一致，脚本指纹可能变化。不要改历史记录来消除差异。
3. 旧版数据库对照按[上轮步骤](../breadth/reproduce.md)编译到 control/legacy，依赖路径指向 embedded/node-rs。注意编译时需要同一快照下的 deploy/bootstrap 服务文件。让 control 下的 host、cl、tokenizer.json、model.onnx 分别指向本轮私有输入，运行 `BENCH_ROOT="$W/control" "$W/sqlcheck/bin/python" "$D/../breadth/database.py"`。这是选择次序与复核日志的重放，不调用 SQL 模型。
4. 保留新结果。replay_gate.py 返回 2 时先查详细原因。本轮因为二进制指纹有差异保留了原始返回值。程序核对有无缺题、题面、判题器、驱动、模型、构建、重复次数、原始证据摘要等。另查独立库自身的源码指纹，原宿主并未完整覆盖外部源码。宿主条件不一致时不能以总分相同宣布验收通过。

```sh
python handoff.py predict "$W/host/docs/experiments/benchmark/runs/vendored01"
python handoff.py grade "$W/host/docs/experiments/benchmark/runs/vendored01"
python guarded.py validity.py validity1 2
python constrained.py validity2 3
python guarded_strict.py validity3 2
python safeguards.py graphbaseline validity1 validity2 validity3
python replay_gate.py "$W/control/selection.json" "$W/host/docs/experiments/benchmark/runs/graphbaseline" > "$W/replay-gate.json"
```

### 用普通列表重放选例

用同一个 Python 3.13 环境，从私有 host 检出的固定历史批次读取换库通知、题面摘要和上一题反馈。在本目录运行下面两条命令。第一步将列表策略的选择写到私有 list.pred。第二步逐项核对本地已冻结的 25 个历史轮次摘要，读取当时的图选择及各组官方查询次数、判定，汇总到 list.graded。两步均不产生新的 SQL 请求。公开包只包含位置、选择序号、标记、次数和摘要。

```sh
"$W/sqlcheck/bin/python" database_flat.py predict
python database_flat.py grade
```

### 归档与排错

运行 `python inputs_hash.py` 后用 `python package.py 新输出目录` 生成匿名结果。公开目录不含模型回复、原题、原始执行日志或凭据。首轮语法预检曾漏掉汉字“两”，产生 strict-pilot.graded 并单独保留。它是历史试跑，重跑时从 results/strict-pilot.jsonl.gz 解压到工作区同名 strict-pilot.graded，不要给它标记为新成绩。复核新目录用 `python report.py 新输出目录`。统计脚本使用本轮的固定样本数，不是任意数据集的通用评分器。

首轮词项检索 1 条历史和 4 条有效视图不足 8 条，正式调用前统一用未入选的新近原句补足。损伤曲线初次只保留 16 个排序位置，100% 断开时未能回到起点基线，改为重建完整 32 条内部排序后才计分。HotpotQA 初次读取嵌套标签的字段路径错误，重新按列读取，保留已经冻结的预测。旧内核第一次编译缺少两个服务模板，补齐同一提交的文件后重跑。没有剔除评分不利的正式调用。
