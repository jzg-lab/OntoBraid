# 如何复核这轮结果

本页面向开发者。只复算[本次评估](README.md)使用 Python 3.11+ 标准库即可。在仓库根目录运行下列命令，无需密钥、模型或网络。

```sh
python3 docs/experiments/breadth/report.py
```

程序验证 [SHA256SUMS](results/SHA256SUMS)、逐题汇总、检索是否包含全部证据、五轮奖励、配对进退和列表一致性。摘要无法重新判读模型原文，重新推理需要自行取得数据与模型。私有输入和输出不得提交。换批次用新的 BENCH_ROOT，避免混用断点续跑记录。不要禁用 Python 断言。

## 重新运行

本轮的 Cargo 依赖名和宿主补丁固定为改名前的版本。完整重跑时，先用 `git worktree add --detach ../ontobraid-breadth dff86b06` 创建独立检出，在该目录按下面的步骤操作并沿用原始版本要求。离线复算可直接使用当前分支。

在隔离目录建立以下检出，使用各上游的授权与安装说明。固定输入见 [inputs.json](results/inputs.json)。以下名称相对 BENCH_ROOT。

| 目录 | 来源 | 输入 |
|---|---|---|
| host | [ClusterPilot](https://github.com/jzg-lab/ClusterPilot/tree/314c49648334b24bbf0da8e8444c761fe8e99122) | 保留原始 benchmark 与 ascent/roundchallenge |
| cl | [Continual Learning Bench](https://github.com/pgasawa/continual-learning-bench/tree/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26) | 默认数据与依赖锁 |
| long | [LongMemEval](https://github.com/xiaowu0162/LongMemEval/tree/9e0b455f4ef0e2ab8f2e582289761153549043fc) | [清洗集](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/tree/98d7416c24c778c2fee6e6f3006e7a073259d48f) 放到根下 long-s-mirror.json 和 long-m.json |
| loco | [LoCoMo](https://github.com/snap-research/locomo/tree/3eb6f2c585f5e1699204e3c3bdf7adc5c28cb376) | data/locomo10.json |
| mab | [MemoryAgentBench](https://github.com/HUST-AI-HYZ/MemoryAgentBench/tree/477003a471ba343a0ca54058c5dff2545656aae0) | [四份 parquet](https://huggingface.co/datasets/ai-hyz/MemoryAgentBench/tree/7ea066982b140a19337e17e60d45d4076e042faf) 放根下，entity2id.json 放根下并复制到 processed_data/Recsys_Redial/ |

从本库根目录开始，准备旧版对照和独立版。要求原版 host 未应用接入补丁。Rust 1.89，默认本地 target 路径。

```sh
export BENCH_ROOT="${BENCH_ROOT:?请先指定隔离工作区的绝对路径}"
export PYTHONHASHSEED=0 LITELLM_LOCAL_MODEL_COST_MAP=True
W="$BENCH_ROOT"
D="$PWD/docs/experiments/breadth"
cargo build --locked --examples
mkdir -p "$W/legacy/src/bin"
cp examples/*.rs "$W/legacy/src/bin/"
cp "$W/host/node-rs/Cargo.lock" "$W/legacy/"
cat > "$W/legacy/Cargo.toml" <<'TOML'
[package]
name="legacy-check"
version="0.0.0"
edition="2024"
[dependencies]
oh-my-brain={package="clusterpilot-node",path="../host/node-rs"}
serde={version="1",features=["derive"]}
serde_json="1"
TOML
cargo build --manifest-path "$W/legacy/Cargo.toml" --bins
(
  cd "$W/cl"
  .venv/bin/python "$D/streams.py"
  .venv/bin/python "$D/studies.py" cards
  .venv/bin/python "$D/studies.py" studies
  .venv/bin/python "$D/lists.py"
)
```

数据库重放用单独 Python 3.13 环境、numpy 2.4.2、tokenizers 0.22.2、onnxruntime 1.32.0。按 host 的 docs/experiments/benchmark/official/plan.json 下载对应 MiniLM 的 tokenizer.json 与 model.onnx 到根下，运行 `python "$D/database.py"`。历史评分取自 ascent/summary.json 的 challenge，保留所有轮次。

文字实验使用 Python 3.12、numpy 1.26.4、pyarrow 18.1.0、ijson 3.6.0、rank-bm25 0.2.2、nltk 3.10.4、regex、tiktoken、rouge-score 和 editdistance。LoCoMo 跳过未用的 bert_score 导入，调用上游 eval_question_answering。MemoryAgentBench 调用上游 post_process。准备本机 llama-server d2413cefa，Qwen2.5 1.5B 权重摘要见输入清单，启动参数为 `--offline -c 32768 -np 8 --host 127.0.0.1 --no-webui -a qwen2.5-1.5b-local` 并指定模型及空闲端口，将端口号写入 BENCH_ROOT/port。每个请求 4096 上下文，温度 0，种子 42。并行批处理和硬件差异可能影响重跑。

```sh
python "$D/long.py" "$W/long-s-mirror.json" "$W/small.jsonl"
python "$D/long.py" "$W/long-m.json" "$W/medium.jsonl"
python "$D/flat.py"
python "$D/answer.py"
python "$D/memory.py"
python "$D/targeted.py"
for subset in loco mab targeted; do
  python "$D/score_answers.py" "$subset"
done
```

## 408 题宿主复验

仅在临时 host 按其 benchmark/README.md 准备本地实验室依赖、模型与样本。保存原库构建产物。为复现三次试跑，在临时 host 上用 `git apply --unidiff-zero` 应用[本轮改动](host.patch)。本库的 Cargo.toml 和 src 复制到 host/node-rs/vendor/oh-my-brain。依次运行下列配置，每次在 host/docs/experiments/benchmark 下执行 `python3 bench.py run 批次名 --profile full` 与 `python3 bench.py audit 批次名`。

1. extracted01 使用独立库的绝对路径，保留补丁中的两个重导出。
2. embedded01 使用相同绝对依赖和锁，将 node-rs/src/lib.rs 还原为固定版本中的两个内嵌模块。
3. vendored01 使用补丁的相对依赖与两个重导出，确认 src 与独立版本一致。

分别执行 `python3 bench.py compare embedded01 extracted01 --json` 和 `python3 bench.py compare embedded01 vendored01 --json`，输出保存为根下 paired-408.json 与 paired-vendor.json。前者因指纹不完整返回 2，后者因关键异常返回 1。不要绕过失败。宿主复验的模型配置见 results 下的 protocol 压缩记录，与文字实验不同。

完整归档还需要冻结的 cl-board.json。设 LOCAL_GGUF 为模型路径，EVIDENCE_OUT 为不存在的输出目录，运行 archive.py。复核压缩内容没有原文、个人信息、密钥或本机路径后，再用 `python report.py 输出目录` 复算。公开归档仅含摘要、索引和分数。不要用当天的榜单替换旧快照。
