# 本机复验和接手步骤

本页给开发 Agent。只在本机读公开输入、冻结的 ClusterPilot 副本及合成工作区。无需云端密钥。不要把本轮程序指向真实设备、用户数据库、现用模型端口或并行开发的检出。重跑要新建私有目录。参考[结论和接入边界](README.md)选择检查范围。

## 已归档结果

在本目录用 Python 3.11+ 执行。下面的离线检查只需标准库，包含上轮同仓库的结果。网页双击即可查看，不需要服务。检查损坏会报错。已有真实业务关键错误不会因为复算程序正常退出而自动消失。

```sh
python3 -B -S report.py
python3 -B -S measurements.py
python3 -B -S articles.py
python3 -B -S reading_report.py
python3 -B -S maintenance.py
python3 -B -S hints.py
python3 -B -S -m unittest -v test_report.py
python3 -B -S page.py
```

[归档](results/)只含摘要、匿名题位、聚合数值和实验模型的少量数值权重。通过 [SHA256SUMS](results/SHA256SUMS) 校验全体文件，再核对完整题集、模型、判题器、按题对齐、独立重跑及已复用的答案。它可以检出文件变动，无法从摘要还原原始文本或证明新机器一定复现相同答案。网页的数据来自 [page.py](page.py)，只有在维护新证据版本时使用 `--write`。

## 直接试用内核

从独立库根目录执行。Rust 1.89.0。本机为 Apple Silicon，测试与示例只使用临时工作区。内核版本为 `2b7e3ac`，以后添加的实验和说明没有改变该内核。旧版本为 `145aac0`，接入后首版为 `1ef6739`。

```sh
cargo fmt --all -- --check
cargo test --locked --all-targets
cargo test --locked --all-features --all-targets
cargo clippy --locked --all-targets --all-features -- -D warnings
cargo run --locked --example current_paths
F="$PWD/docs/experiments/live-paths"
cargo fmt --manifest-path "$F/engine/Cargo.toml" --all -- --check
CARGO_TARGET_DIR="$PWD/target" cargo clippy --locked --manifest-path "$F/engine/Cargo.toml" --all-targets -- -D warnings
CARGO_TARGET_DIR="$PWD/target" cargo build --locked --manifest-path "$F/engine/Cargo.toml" --release --bins
```

[内核测试](../../../src/cognition/current_tests.rs)覆盖角色、备选路、争议、证据窗口、默认与例外、不同连接间的分页、审计和新旧程序兼容性。[拓扑实验](topology-plan.md)的独立闭包与最短路可直接跑，无需外部数据。不要给老版本或真实宿主设置上面的共享 Cargo 输出路径。

## 从空目录重跑

下列命令在同一 shell 中从独立库根目录开始运行。使用本机 Python 3.12.16，先按[上轮依赖和输入表](../relations/reproduce.md#完全重跑的输入)准备。Python 的 `assert` 用来检查实验约束，不用 `-O`。首次运行时先执行上一节的实验构建。

```sh
set -eu
umask 077
export PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1
O="$PWD"
F="$O/docs/experiments/live-paths"
D="$O/docs/experiments/relations"
export BENCH_ROOT="$(mktemp -d)"
W="$BENCH_ROOT"
OUT="$W/record"
mkdir "$OUT"
cargo run --locked --example current_paths > "$OUT/example.jsonl"
python "$F/topology.py" "$OUT"
python -S "$F/hints.py" "$OUT"
python -S "$F/hints.py" "$OUT" --named
```

在下文相应步骤前准备所需文件。公开数据仍须遵循各自的授权。不要把原题、原文、模型回答、服务运行日志或身份信息放进 Git。

| `$W` 下的材料 | 版本和用途 |
|---|---|
| `host` | [ClusterPilot 314c4964](https://github.com/jzg-lab/ClusterPilot/tree/314c49648334b24bbf0da8e8444c761fe8e99122) 的独立检出，保留历史 eb1232fa。按宿主 benchmark/README.md 准备前端、治理依赖和本机实验环境。三批在同一路径顺序重建。 |
| `host/artifacts/resource-pilot/runtime` | 本地 Qwen2.5 1.5B 权重 `model.gguf` 与 `bin/llama-server`。权重和可执行文件摘要见[宿主记录](results/protocol.json)。本机 llama.cpp d2413cefa。 |
| `Conflict_Resolution.parquet`、`mab`、`mquake` | [MemoryAgentBench 数据](https://huggingface.co/datasets/ai-hyz/MemoryAgentBench/tree/7ea066982b140a19337e17e60d45d4076e042faf/data)、[计分程序](https://github.com/HUST-AI-HYZ/MemoryAgentBench/tree/477003a471ba343a0ca54058c5dff2545656aae0)、[事后审计依赖](https://github.com/princeton-nlp/MQuAKE/tree/fb43dadc2d8cd19d08ce81c63d957b59deb3f3cd)。取 Conflict_Resolution-00000-of-00001.parquet。 |
| `hotpot.parquet`、`hotpot-extra.parquet`、`hpcode` | [HotpotQA distractor](https://huggingface.co/datasets/hotpotqa/hotpot_qa/tree/main/distractor) 的 validation-00000-of-00001.parquet、train-00000-of-00002.parquet 及[评分脚本](https://github.com/hotpotqa/hotpot/tree/3635853403a8735609ee997664e1528f4480762a)。分片完整摘要见 [transfer.py](../relations/transfer.py)。 |
| `cl`、`model.onnx`、`tokenizer.json` | [CL-Bench 固定版](https://github.com/pgasawa/continual-learning-bench/tree/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26) 及宿主 `docs/experiments/benchmark/official/plan.json` 指定的 MiniLM。仅重放选例。 |

文字实验使用 numpy 1.26.4、pyarrow 18.1.0、nltk 3.10.4、tiktoken 0.14.0、rouge-score 0.1.2、editdistance 0.8.1、regex、ujson 6.1.0。数据库另用 [Python 3.13 环境](../breadth/reproduce.md)。让 `SQL_PYTHON` 指向该环境的 Python。所有生成文件均留在私有目录。

### 真实清单与性能

```sh
cd "$O"
python "$F/project.py" "$OUT"
python "$F/project.py" "$OUT" --publish
mkdir "$W/legacy" "$W/first"
git archive 145aac0 | tar -xf - -C "$W/legacy"
git archive aa831b1 | tar -xf - -C "$W/first"
cp "$F/engine/src/bin/writer.rs" "$W/legacy/examples/observation_writer.rs"
cargo build --locked --manifest-path "$W/legacy/Cargo.toml" --example observation_writer --release
cargo build --locked --manifest-path "$W/legacy/Cargo.toml" --example graph
cargo build --locked --release --manifest-path "$W/first/docs/experiments/live-paths/engine/Cargo.toml" --bin scale
python "$F/writer.py" "$W/legacy/target/release/examples/observation_writer" "$O/target/release/writer" "$O/target/release/compat" "$OUT/writer.json"
python "$F/scale.py" "$W/first/docs/experiments/live-paths/engine/target/release/scale" "$OUT/scale-first.json"
python "$F/scale.py" "$O/target/release/scale" "$OUT/scale-final.json"
```

[性能协议](scale-plan.md)包括预热方式、变体及测量边界。原始计时使用普通文件系统，另有本机推理负载。若只比性能，建议模型停止后重新计时。程序不以写慢或读快作为必过条件。

### 三次宿主全量复验与数据库选例

仅在 **全新的临时 host** 操作，三批都要使用同一目录、环境、驱动、题面和判题器。首次运行前检查 `git -C "$W/host" status --short`，须与上面的独立检出匹配。下列补丁直接放进临时宿主的认知源码，让变动进入产品指纹。原宿主常开资源模块，独立库仅在编译时另有三处特性开关。在本轮实际操作中首版和最终版之间还做了其他实验，复验时可按相同版本顺序连续执行。

```sh
H="$W/host/docs/experiments/benchmark"
cd "$H"
python3 -B bench.py run initialpaths --profile full
python3 -B bench.py audit initialpaths
git -C "$O" diff 145aac0 1ef6739 -- src/cognition > "$W/first.patch"
git -C "$W/host" apply --directory=node-rs "$W/first.patch"
python3 -B bench.py run currentpaths --profile full
python3 -B bench.py audit currentpaths
python3 -B bench.py compare initialpaths currentpaths --json > "$W/comparison.json"
git -C "$O" diff 1ef6739 2b7e3ac -- src/cognition > "$W/indexed.patch"
git -C "$W/host" apply --directory=node-rs "$W/indexed.patch"
python3 -B bench.py run indexedpaths --profile full
python3 -B bench.py audit indexedpaths
python3 -B bench.py compare initialpaths indexedpaths --json > "$W/indexed-comparison.json"
cd "$O"
cargo build --locked --example graph
cargo build --locked --manifest-path "$W/first/Cargo.toml" --example graph
for name in control final-control; do
  mkdir -p "$W/$name/legacy/target/debug"
  ln -s "$W/legacy/target/debug/examples/graph" "$W/$name/legacy/target/debug/graph"
  for file in host cl model.onnx tokenizer.json; do
    ln -s "$W/$file" "$W/$name/$file"
  done
  graph_root="$O"
  if [ "$name" = control ]; then graph_root="$W/first"; fi
  BENCH_ROOT="$W/$name" "$SQL_PYTHON" "$graph_root/docs/experiments/breadth/database.py"
done
```

两次数据库重放均用 145aac0 产物对比。首次用 aa831b1 构建，该版本认知源码与 1ef6739 相同。最后一次用 2b7e3ac 的内核。核对的是逐题顺序和图复核摘要。数据库没有重新生成 SQL。比较时须读原生输出的 `gate` 和 `critical`，不能以命令成功结束代替产品验收。

### 事实有效性和自动取值

[predict.py](predict.py) 仅在本机回环地址启动独立临时模型，运行结束会回收该进程。使用 32,768 总上下文与 8 个槽，温度 0，种子 42。短答上限 20 Token，百科上限 32。不要同时运行宿主推理。所有批次拒绝覆盖旧输出，同一批中只发送一次相同输入。

```sh
cd "$F"
python recheck.py prepare
python predict.py fresh live after literal shuffled priority focused length
python meaning.py prepare
python "$W/mab/utils/audit_factconsolidation.py" "$W/Conflict_Resolution.parquet" "$W/mquake/datasets" > "$W/gold-audit.private.jsonl"
python grade.py "$OUT"
python upkeep.py "$OUT"
python upkeep.py "$OUT" --batches
python residual.py grade "$OUT"
python meaning.py grade "$OUT"
for name in repeat final; do
  mkdir "$W/$name"
  for file in host mab gold-audit.private.jsonl Conflict_Resolution.parquet; do
    ln -s "$W/$file" "$W/$name/$file"
  done
  BENCH_ROOT="$W/$name" python recheck.py prepare
done
BENCH_ROOT="$W/repeat" python predict.py recheck closed loose
BENCH_ROOT="$W/repeat" python recheck.py grade "$OUT"
BENCH_ROOT="$W/final" python project.py "$W/final"
BENCH_ROOT="$W/final" python project.py "$W/final" --publish
(cd "$O" && cargo run --locked --example current_paths) > "$W/final/example.jsonl"
python final_checks.py inputs "$OUT"
python final_checks.py host "$OUT"
```

[整理时机复验](upkeep-plan.md)使用当前版实验程序。它读取前面生成的 walks 归档，原状态和延后整理组分别建独立库。两次固定来源，前台核验时点一致。若切换了旧版实验二进制，先恢复当前版再运行这两条 upkeep 命令。

首次试验用首版内核进行检索、实答和复跑，再由最终版复算输入。上述命令在当前内核重跑三次。若需逐步还原，先在 `$W/first` 的实验 Cargo 构建全部二进制，设置 `LIVE_BIN`、`CONCEPT_BIN`、`PROJECT_BIN` 指向其 `live-paths`、`bridge`、`project`。在创建 final 目录前取消这三个变量，单独用当前版重建 final。所有输入和决策应相同，耗时会变。分析阶段只用上游审计和参考列计算分数。

### 百科迁移、完整开发集与学习排序

```sh
cd "$F"
python transfer_check.py prepare
python predict.py natural p-independent p-linked p-route p-residual p-senses
python transfer_check.py grade "$OUT"
python validation.py prepare
python pairs.py fit
python pairs.py prepare
python support_first.py prepare
python novelty.py prepare
python starts.py prepare
python predict.py validation dev-independent dev-linked dev-route dev-pair
python validation.py locate
python grade_validation.py "$OUT"
python predict.py extra extra
python grade_pairs.py locate
python grade_pairs.py grade "$OUT"
python support_first.py grade "$OUT"
python novelty.py grade "$OUT"
python starts.py grade "$OUT"
```

[原四组](validation-plan.md)、[学习排序](pairing-plan.md)和[答前支撑句](support-plan.md)按顺序对照。冻结输入分别见 [validation-inputs](validation-inputs.json)、[pairing-inputs](pairing-inputs.json) 和 [support-inputs](support-inputs.json)。[陌生标题分组](novelty-plan.md)另按[冻结摘要](novelty-inputs.json)核对训练题目顺序、标题集合和关闭连接的选择。[多个入口](starts-plan.md)另按[入口摘要](starts-inputs.json)核对题位、初始顺序和最终组合。更换上游、训练顺序、模型和数值环境可能改变摘要。若变化，应另立批次和同条件对照，不能覆盖本轮记录。脚本的 `locate` 阶段不读开发集答案，计分时才把应答与开发集标注接上。

### 新问题与原文交接

[阅读预案](read-plan.md)的五组使用相同问题和模型。只有模型接收的材料发生改变。[引用预案](pointers-plan.md)固定完整两篇组实答再改变定位原句的方法。两组都在同一个私有工作区顺序运行。后一组还要读取上一步完整开发集的本机预测，只有摘要不能重做引用。

```sh
cd "$F"
python reader.py prepare
python predict.py reading reading
python grade_reader.py "$OUT"
python pointers.py prepare
python pointers.py grade "$OUT"
```

[阅读输入](read-inputs.json)在实答前冻结，包含规范化问句集合的摘要和两种选择器的权重文件摘要。前 500 个位置和后续抽取的 1,000 个题位均按规范化问句排除。未训练部分的选题前缀见 [reader.py](reader.py)。[引用输入](pointers-inputs.json)依赖那次的真实短答。若另一次推理结果不同，不能把新旧引用混配。先保存差异，再在独立副本中以新批次的输入和回答冻结引用，重新判定所有组。原先三次开发集评分在接入留出题后用相同预测重新计算，六份评分文件逐字节相同。

### 检查新证据

确认 `$OUT` 仅含预期的匿名文件后生成自己批次的清单。不要覆盖本仓库的旧摘要或携带私有工作区。若离线核对失败，先看提示中的题位和字段，对照匿名记录或同一私有工作区的原始输入。计分器变更和模型漂移应单独说明。

```sh
cd "$F"
python - "$OUT" <<'PY'
from pathlib import Path
import hashlib, sys
root=Path(sys.argv[1])
files=sorted(root.iterdir())
assert all(p.is_file() and not p.is_symlink() for p in files)
with (root/"SHA256SUMS").open("x") as f:
    for p in files:
        print(hashlib.sha256(p.read_bytes()).hexdigest(), p.name, sep="  ", file=f)
PY
python -S report.py "$OUT"
```
