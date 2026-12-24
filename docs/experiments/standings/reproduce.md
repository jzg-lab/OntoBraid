# 怎样复核和重跑

这份说明供接手开发的 Agent 使用。用户授权本机离线推理，允许下载公开材料。本轮没有提交成绩、调用外部裁判、连接生产设备或修改内核。开发 Agent 只在隔离工作区运行。模拟宿主负责授权、登记与来源同步，前台按授权查询，后台通过两份日志核对，详见[真实清单的试验](handover-plan.md)。复核者先看[结果](README.md)和[参考列](sources.md)。

## 只复算数字与页面

在本目录执行。要求 Python 3.12，不加 `-O`。不需要安装依赖、下载语料、提供凭据或启动服务器。

```sh
unset STANDINGS_OUT
python3 -B -S report.py
python3 -B -S -m unittest -v test_report.py
python3 -B -S exhibit.py
```

[report.py](report.py)核对前面三轮与[本轮清单](results/SHA256SUMS)、分母、题位指纹、重复请求、答案和指针的一致性、上游计分汇总、总成本及空分。逐题数字在 [results](results/) 的 gzip JSONL，摘要在 [summary.json](results/summary.json)。[exhibit.py](exhibit.py)确认[交互页](comparison.html)内嵌数据、模板与复算一致。只在维护新证据版本时使用 `--write`。离线复算不能从指纹重建原文、判断一个未判分的回答是否正确或证明新硬件会给出相同生成。

## 保留有本轮私有原件时重新判分

先确认下节列出的本地解释器、固定上游版本、实验目录和本轮原始输入都在，使用 `PYTHONHASHSEED=0`。在已完成全部推理的私有工作区操作。下面用新的目录重新执行计分和汇总，不复用原始结果目录中的答题分数。上次训练的句子选择阈值与模型属于输入，复用前核对模型摘要。原始 CL 各轮执行记录与其他模型的实际回答均不重生成。最后比较原始数据的 SHA-256、逐项 JSON 和解压后的逐行结果。程序不会调用外部服务。

```sh
export BENCH_ROOT="$W" REPLAY_OUT="$W/regrade-new"
export READER SCORER RANKER
sh "$X/regrade.sh" all
```

[复算程序](regrade.sh)支持先运行 `base`，再在同一新目录运行 `finish`，两步合起来与 `all` 相同。没有私有输出时只执行本页开头的离线核对。若使用另一个模型，不能与本轮的回复指纹直接比较。

[调用清单](inventory.py)核对 `host/artifacts/resource-pilot/runtime/model.gguf` 的文件摘要与 GGUF 头。该文件对应 Qwen2.5-1.5B-Instruct Q4_K_M。另需保留 [ClusterPilot 314c4964 的数据库档案](sources.md#历史数据库模型)在 `host/docs/experiments/benchmark/ascent`。`historical_database` 单列历史四款 DeepSeek 的五批对照，不发起请求，也不计入本轮本机用量。未保留 SQL 原文，不能复演当时的远程调用。

## 重跑前准备

以下命令从独立仓库根开始。正式内核与三个旧实验版本保持不变。计算机为 Apple Silicon。只对自己新建的私有目录使用这些命令。原始输入、题目、提示、选择、回复、观察、模型和服务日志不能提交。不要把路径指向开发中的 ClusterPilot 工作树。脚本采用独占新建，避免覆盖旧结果。

```sh
set -eu
umask 077
export RUSTUP_TOOLCHAIN=1.89.0 PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1
export LITELLM_LOCAL_MODEL_COST_MAP=True
O="$PWD"
X="$O/docs/experiments/standings"
B="$O/docs/experiments/breadth"
F="$O/docs/experiments/live-paths"
export BENCH_ROOT="$(mktemp -d)"
W="$BENCH_ROOT"
export STANDINGS_OUT="$W/evidence"
mkdir "$STANDINGS_OUT" "$W/sources" "$W/check" "$W/legacy"
cargo build --locked --examples
CARGO_TARGET_DIR="$O/target" cargo build --locked --release --manifest-path "$F/engine/Cargo.toml" --bins
git archive 145aac0 | tar -x -C "$W/legacy"
(cd "$W/legacy" && cargo build --locked --examples)
for bin in graph recall notebook; do
  ln -s "examples/$bin" "$W/legacy/target/debug/$bin"
done
```

在同一 shell 设定下表中的绝对路径。虚拟环境可以在任何私有目录，勿用上游项目当前的开发环境。事先准备好依赖，不在推理期间安装。原版和本轮 CL 用各自独立的本机环境。

| 名称 | 版本与用途 |
|---|---|
| `READER` | Python 3.12.16，本地生成驱动。可与 `SCORER` 共用。 |
| `SCORER` | Python 3.12.16，numpy 1.26.4、pyarrow 18.1.0、onnxruntime 1.32.0、tokenizers 0.22.2、ijson 3.6.0、rank-bm25 0.2.2、nltk 3.10.4、tiktoken 0.14.0、regex 2026.12.19、rouge-score 0.1.2、editdistance 0.8.1、ujson 6.1.0、beautifulsoup4 4.15.0。 |
| `RANKER` | Python 3.12.16，numpy 1.26.4、pyarrow 18.1.0、ujson 6.1.0、catboost 1.2.10。只用于训练及选材。 |
| `$W/cl/.venv/bin/python` | Python 3.13.18，CL-Bench 固定提交的 uv.lock，numpy 2.4.2。在隔离的 cl 检出执行 `uv sync --frozen`。 |
| `$W/host/artifacts/resource-pilot/runtime` | Qwen2.5 1.5B 的 `model.gguf` 和 `bin/llama-server`，版本 d2413cefa。驱动核对[前轮指纹](../relations/results/host.json)。 |

输入目录沿用 [breadth](../breadth/reproduce.md#重新运行)和 [live-paths](../live-paths/reproduce.md#从空目录重跑)。原始摘要见[输入锁](../breadth/results/inputs.json)和[运行清单](results/inventory.json)。本轮从下列路径读文件。

- `host` 是 ClusterPilot 314c4964 的隔离副本，保留历史 eb1232fa 和原实验档案。`model.onnx`、`tokenizer.json` 使用宿主实验里冻结的 MiniLM。`cl` 是 [5f8c50e](https://github.com/pgasawa/continual-learning-bench/tree/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26)，执行前用[公开树](https://api.github.com/repos/pgasawa/continual-learning-bench/git/trees/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26?recursive=1)存成 `cl-tree.json`。`cl.json` 为 2026-07-18 的公开榜单快照。
- [本机专用排序器](pair-rank-plan.md)的两份额外输入取自 [ms-marco-MiniLM-L6-v2](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/tree/233902d25c440f23af6f7d6e94d2946bac0bee0a)，Apache-2.0。将 `onnx/model_qint8_arm64.onnx` 和 `tokenizer.json` 存成 `ranker/model.onnx` 和 `ranker/tokenizer.json`。本轮经 hf-mirror 获取，按模型仓库版本、长度与对象摘要核对。这两个文件不能替换根目录的语义向量模型。重算结果无需下载权重。
- `loco` 使用 3eb6f2c，`locomo10.json` 指向它的 `data/locomo10.json`。`long` 使用 9e0b455。清洗版 `long-s-mirror.json`、`long-m.json` 及[旧版 M](https://huggingface.co/datasets/xiaowu0162/longmemeval/tree/2ec2a557f339b6c0369619b1ed5793734cc87533)的 `longmemeval_m` 改名 `paper-m.json`。下载 [2024 年检索脚本](https://github.com/xiaowu0162/LongMemEval/blob/6a92d1ab7a7f8815525e43048f752f59e1d711a9/src/retrieval/run_retrieval.py)为 `sources/long-old.py`，只比对源码。
- `hpcode` 需要保留评分器 Git 提交 3635853。取[固定 HotpotQA](https://huggingface.co/datasets/hotpotqa/hotpot_qa/tree/1908d6afbbead072334abe2965f91bd2709910ab/distractor)的 validation、train-00000、train-00001，依次命名 `hotpot.parquet`、`hotpot-extra.parquet`、`second.parquet`。第二片指纹在[选择锁](second-lock.json)。
- `mab` 使用 477003a。四份 parquet 依次命名 `Conflict_Resolution.parquet`、`Accurate_Retrieval.parquet`、`Long_Range_Understanding.parquet`、`Test_Time_Learning.parquet`。`entity2id.json` 同时放在根目录和 `processed_data/Recsys_Redial/`。电影评分以工作目录为基准。冲突事后审计用上一轮的 `gold-audit.private.jsonl`。第一次制作按 [live-paths](../live-paths/reproduce.md) 生成该文件，推理阶段不读答案。
- 复查公开网页使用[来源页](sources.md)中的链接。本轮读取的文件名和摘要由 [references.py](references.py)、[upstream.py](upstream.py)、[frontier.py](frontier.py)、[inventory.py](inventory.py) 指定。文件放在 `sources/` 下。`mab.html`、`long.html`、`hp.html`、`2612.13756.html`、`2610.09193.html` 分别对应五篇论文的 HTML，`hotpot.html` 为官方主页。LoCoMo 正式论文取自 `loco/static/paper/locomo.pdf`。V2 的 `v2-board.html`、`v2-board.js` 和 `v2-board.json` 分别为项目页、排行榜脚本和数据。页面会变，漂移的来源另建批次。无需重新获取资料即可核对已发布的数值。

单独复算 [470 题对照](sources.md#同一批问题能直接对照谁)时按下表从固定提交取原始字节。将对应的每个文件保存到 `$W/sources/extra-简称.txt`，核对[指纹](results/external.json)。原文不提交。单独复算本地排名只需库内的脱敏数字。

| 项目 | 文件与简称，按顺序 |
|---|---|
| ContextFit | 同一标签的 `longmemeval_fusion_claim_966_987_20260519.json` 和同名 Markdown 存为 `cfjson`、`cfmd` |
| Papr | `retrieval/top5_sessions.jsonl`、`README.md` 分别为 `papr5`、`paprdoc` |
| Papr 重排源码 | 固定提交的 `code/rerank_schema.py`、`code/rerank40.py` 分别为 `papr_rank`、`papr_rubric`。保存原文，仅用于核对方案。 |
| QMG | `benchmarks/run_longmemeval_chunked_staged.py`、`benchmarks/longmemeval_chunked_staged_results.json` 分别为 `qm`、`qmjs` |
| SAWM | `README.md`、`reponses/v3-rappel-profond_opus-5.5_juge-passe1.jsonl` 和 `passe2` 同名文件分别为 `basira`、`basira1`、`basira2` |
| OpenDB | `benchmark/longmemeval_bench.py`、`benchmark/longmemeval_results.json` 分别为 `oprecall`、`odbmetric` |

对照[两组公开输出](sources.md#公开回复复算)，取相应链接中已固定的提交。按同一规则将原件保存到 `$W/sources/extra-简称.txt`，不执行下载来的推理脚本。复核过程不需要向项目方提供任何材料。

| 项目 | 文件与简称 |
|---|---|
| LongMemOS | `public-audit-kit/SHA256SUMS.txt` 为 `longsha`，其下 `memoryagentbench/` 的 `predictions_and_judgments.sanitized.jsonl`、`RUN_LOCK.sanitized.json` 和 `FINAL_REPORT.sanitized.json` 分别为 `longjudgments`、`longlock`、`longreport` |
| Loom | `bench/results/memoryagentbench_` 后接 `cr.jsonl`、`ruler197k.jsonl`、`ttl_banking77.jsonl`，依次为 `loomcr`、`loomr`、`loomttl`。`bench/memoryagentbench.py` 和 `docs/benchmarks/results.md` 为 `loomsrc`、`loomreport` |

### 复用上次的本机推理

这是连续实验。本轮从过去两个私有实验工作区复用了下面列出的数据。将 `PRIOR_B` 和 `PRIOR_F` 指向按对应文档生成的目录，必须保留原始输出，不能用 Git 中的摘要冒充模型回答。前四份选择计划的生成过程没有引用旧答案。相同提示的历史回复在选材冻结后才参与计分。

```sh
export READER SCORER RANKER
cd "$W"
for f in mab-direct.jsonl mab-pred.jsonl targeted-pred.jsonl; do
  ln -s "$PRIOR_B/$f" "$W/$f"
done
for f in pair-plan.jsonl reading-plan.jsonl dev-independent.jobs dev-linked.jobs dev-route.jobs dev-pair.jobs extra.jobs reading.jobs validation-pred.jsonl extra-pred.jsonl reading-pred.jsonl; do
  ln -s "$PRIOR_F/$f" "$W/$f"
done
ln -s "$F/results/questions.jsonl.gz" "$W/check/questions.jsonl.gz"
"$SCORER" "$B/score_answers.py" mab
"$SCORER" "$B/score_answers.py" targeted
```

`references.py` 对照的是原轮次 3,271 和 800 个题位的输出，包含旧计时。如果只需重跑新方法，可跳过旧回答的两次判分和 `references.py`，直接复制已归档的 `references.json` 和 `streams.json` 到新的输出目录，同时明确哪些是旧证据。HotpotQA 的 `score_paths.py` 要求上次三份输入的请求、预测、结束方式、输入输出 Token 逐条一致，排序、缓存和延迟不计入[内容指纹](answer-lock.json)。同一温度和种子也可能发生输出差异。缺少准确的旧输入时可以先独立重跑其他项目。新回答不能并入原批次。使用其他模型时另建预案、基线和独立输出。

## 分组重跑

下列步骤在同一个 `W` 中顺序执行。`batches.sh` 在本机循环地址绑定临时端口，只用 `--offline`。八槽每槽 4,096 Token，摘要与整组会话比较两槽每槽 16,384。这两批允许等待 600 秒，其余 150 秒。温度 0，种子 42。调度只将提示和长度送入模型，批内完全相同的提示复用一次。不要手工删除别的进程持有的 `port`。所有作答批次结束后再跑完整性检查。

投影输入包含两处 Unicode U+2028，S 重排文件含十处。早期读取器使用 `splitlines()` 会把单条 JSON 中的分隔符切开，投影批次在推理前退出。现用[本轮读取入口](local_jsonl.py)按文件物理行解析，重复键仍报错，模型驱动、原始字节和请求摘要未变。较早已成功运行的批次按原指纹复算。旧目录代码不改动。

### 上游协议、CL 与隔离工作区

```sh
cd "$W"
"$SCORER" "$X/upstream.py"
"$SCORER" "$X/frontier.py"
(
  cd "$W/cl"
  .venv/bin/python "$B/streams.py"
  .venv/bin/python "$B/studies.py" cards
  .venv/bin/python "$B/studies.py" studies
  for name in recurring stress sales growth sales_check; do
    .venv/bin/python "$X/$name.py"
  done
)
"$SCORER" "$B/database.py"
"$SCORER" "$X/references.py"
"$SCORER" "$X/handover.py"
```

销售以白名单文件读取取代容器，不启动 Docker，不执行可见文本中的命令。代码适应没有测。数据库只按旧决策重放 200 次选材，未运行 SQL。本轮合成任务与旧对照、销售的独立调度复算都在 `streams.json`。

### 会话、用户轮次、日期与覆盖

```sh
cd "$W"
"$SCORER" "$X/dialogue.py"
"$SCORER" "$X/statements.py"
"$SCORER" "$X/statements.py" personal
sh "$X/batches.sh" dialogues observations
"$SCORER" "$X/speakers.py"
sh "$X/batches.sh" binding named
"$SCORER" "$X/abstention.py"
"$SCORER" "$X/from_turns.py" index
sh "$X/turns.sh" index
sh "$X/turns.sh" answer
"$SCORER" "$X/from_turns.py" prepare_ten
sh "$X/turns.sh" ten
for spec in "small long-s-mirror.json" "medium long-m.json" "original paper-m.json"; do
  set -- $spec
  "$SCORER" "$B/long.py" "$W/$2" "$W/$1.jsonl"
  "$SCORER" "$X/sessions.py" "$1"
  "$SCORER" "$X/measure.py" "$1"
done
"$SCORER" "$X/releases.py"
"$SCORER" "$X/delivered.py"
"$SCORER" "$X/dual.py" prepare
"$SCORER" "$X/dual.py" grade
"$SCORER" "$X/calendar_ranks.py" plan
"$SCORER" "$X/calendar_ranks.py" grade
"$SCORER" "$X/allocate.py"
"$SCORER" "$X/projected.py" plan
"$SCORER" "$X/chronological.py" make
sh "$X/batches.sh" small-qa medium-qa chronological projected
"$SCORER" "$X/retention.py" plan
"$SCORER" "$X/retention.py" grade
"$SCORER" "$X/aligned.py"
for size in small medium; do
  "$SCORER" "$X/chunks.py" "$size"
  sh "$X/batches.sh" "rank-$size"
done
"$READER" -S "$X/joint.py" prepare
sh "$X/batches.sh" polarity listwise
"$SCORER" "$X/pair_rank.py" run
"$SCORER" "$X/pair_rank.py" verify
"$SCORER" "$X/pair_rank.py" grade
"$SCORER" "$X/turn_retrieval.py" run
"$SCORER" "$X/turn_retrieval.py" grade
```

上面循环按 POSIX sh 运行。`chronological` 与 `projected` 是独立追试。所有 LongMemEval 作答分数保持空。`speakers.py` 的二次阅读只核对公开对话依据，不充当模型裁判。复核请求依赖首次作答，同一题的两次调用都算成本。

[双方片段留存](retention-plan.md)不生成回答，只复原原有窗口和三个新分配。两档共 1,000 个窗口在访问标注之前核对[位置指纹](retention-lock.json)。按原 470 道有目标的问题分别报告用户、助手和同时覆盖双方，另 30 道拒答不算覆盖成功。

[单从原话整理](from-turns-plan.md)只用 `conversation` 的发言，按[索引输入](turn-index-lock.json)复核 5,882 条。`turns.sh index` 运行本机整理程序，然后才读取可见问句，构造[前台输入](turns-lock.json)。所有配置沿用原提示与判卷方法。相同请求在一批内只生成一次。若运行环境导致短记内容改变，前台输入指纹会发生变化，应另开实验记录，重新检查和冻结前台请求。原锁和结果不得覆盖。`turns.sh answer` 完成后才把公开题型、参考答案、证据标签交给上游评分器。

读到上述结果后另做[十句对照](from-turns-plan.md#同样看十句还需要短记吗)，对[固定输入](ten-lock.json)按四种方法实答。先用旧请求核对五句和十句，保留新批次重复的原提示。两次生成的漂移不按好坏择优。

另一路 [分块与重排](chunks-plan.md)不读第三方结果和目标标注。对原版四路融合严格复原前十。两种清洗版共用本轮本机 MiniLM 的会话块缓存 `chunks-cache.db`，只按文本和编码器版本取向量。首次需编码上百万块，预留数小时和数 GB 空间。运行中的 `rank-*.jobs` 必须等 [S](small-chunks-lock.json)、[M](medium-chunks-lock.json) 各自指纹核对完成才能交给本机模型。评分等当前批次全部完成后才读标签。每个候选得到的 0 至 2 是与问题的相关程度，问答准确率仍留空。

[改变分值含义和整组比较](joint-plan.md)从这两批原始提示直接构造，核对[三个输入](joint-lock.json)和逐题摘要。`polarity` 含独立的两个 S 对照，`listwise` 含 S、M 及每道题各两份顺序。若只需对原始输出重判，则运行 `"$READER" -S "$X/joint.py" grade`，只比较候选的选择，不能判问答。

[专用排序器](pair_rank.py)与本机生成进程互不依赖。先运行两档分块，保留 `chunks-cache.db` 和 `minilm-cache.db`。用单线程 CPU，对可见问题和候选片段打分。`verify` 只根据分数重建次序，与[原批次锁](pair-rank-lock.json)核对。`grade` 导出分数与匿名输入指纹。`report.py` 检查次序后才按已归档目标统计。换硬件导致浮点值不同时另建批次，不能覆盖原锁。

[用户轮次取证](turn-retrieval-plan.md)沿用两个既有本机编码器。程序先按用户发言计算会话相似度，取余弦值最高的三次发言再排序。`run` 同时保存两档所有分数和名次，`grade` 核对[两个摘要](turn-retrieval-lock.json)并导出。最终分母仍为 470，按是否存在用户侧目标做事后分组。

### 关系特征与转移

```sh
cd "$W"
for phase in training fit plan fit-controls plan-controls; do
  "$RANKER" "$X/paths.py" "$phase"
done
"$RANKER" "$X/second.py" prepare
"$SCORER" "$X/second.py" freeze
sh "$X/batches.sh" nonlinear controls second
"$SCORER" "$X/dependence.py"
for stage in fit predict grade; do
  "$RANKER" "$X/citations.py" "$stage"
done
"$RANKER" "$X/reading.py" prepare
sh "$X/batches.sh" extract
"$SCORER" "$X/form.py" prepare
sh "$X/batches.sh" form
"$RANKER" "$X/repeat.py" prepare
sh "$X/batches.sh" repeat
for seed in 20261223 101 2017; do
  "$RANKER" "$X/minimal.py" fit "$seed"
done
"$RANKER" "$X/minimal.py" plan
sh "$X/batches.sh" minimal
```

新排序器使用独立库以外的试验依赖，不安装进内核。权重文件可能带不同元数据，核对的是候选、提示和作答。第二片先完成全部选择与 1,200 题实际回答，之后才读标签。对每种指针方案按上游 12 项指标核对。

[一项连接信息](minimal-plan.md)的横向对照使用三个训练种子。先验证主种子重复使用的两个模型给出逐题相同的选择。用另外 13 个模型重排后，核对[选材和新增请求](minimal-lock.json)，复用完全相同的原始提示对应的已归档回复。只对主种子的两种简化方法补齐作答，打乱列和改换种子均只测两篇是否找齐。

追试另外使用同一批训练问题的支撑句监督。先固定[所有引文位置](citation-lock.json)，再读取测试答案。另在第二片后续的 1,200 题保留原提示、简短提取和支撑句标记三组[输入指纹](reading-lock.json)，重算不增加新输出的两种按需补读。

[回答形式对照](form-plan.md)沿用这 1,200 个问题和原始输出，按[固定输入](form-lock.json)补 3,600 次请求。只在全部生成后读取参考答案、判断是否是非题及核对计分。为了复查大幅降分的原因才追加，不能视为六种独立验证。

通过预定条件后在第二分片第 2,401 至 3,600 题另做[四组复验](repeat.py)。沿用此前冻结的候选及支撑句分类器。共[锁定 4,800 个请求](repeat-lock.json)，不能根据是否为是非题提前选择提示。

### MemoryAgentBench

```sh
cd "$W"
"$SCORER" "$X/classify.py"
"$SCORER" "$X/measure.py" categories
for task in events movies; do
  "$SCORER" "$X/$task.py" generate
  "$SCORER" "$X/$task.py" grade
done
for task in direction movie_links; do
  "$SCORER" "$X/$task.py" prepare
  "$SCORER" "$X/$task.py" grade
done
"$SCORER" "$F/recheck.py" prepare
"$SCORER" "$X/documents.py" ruler
"$SCORER" "$X/documents.py" rest
"$SCORER" "$X/options.py" prepare
sh "$X/batches.sh" facts retrieval mystery conversational narrative
"$SCORER" "$X/rotate.py" prepare
"$SCORER" "$X/crossing.py" candidates
"$RANKER" "$X/crossing.py" rank
sh "$X/batches.sh" rotate crossing
"$SCORER" "$X/published.py"
"$SCORER" "$X/temporal_check.py"
"$SCORER" "$X/visibility.py"
"$SCORER" "$X/overlap.py"
```

`crossing` 依赖上一节训练出的两个排序器。三组转移输入和纯日期顺序对照受[追试锁](followup-lock.json)约束。新批签发时需记录选材变动。`narrative` 只代表已处理完整的题位，每个故事按区段摘取输入，不代表模型读到了全书。

### 最后核对

```sh
cd "$W"
"$SCORER" "$X/inventory.py"
"$READER" -S "$X/report.py" --freeze
"$READER" -S "$X/report.py"
```

仅对新目录第一次执行 `--freeze`。模型是本机推理，Token 只计本轮各批实际生成请求，包含 `turn-index` 整理短记的用量。向量编码、专用排序器、传统分类器和旧批回答单列或未计。请求用时有并发重叠，不能相加当作墙钟耗时。脱敏检查后再决定是否用新批次更新文档。不要提交 `W`、外部裁判回执、原题、对话、模型答案、页面原件或密钥。
