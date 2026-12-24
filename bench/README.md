# OntoBraid Bench

Inspect the question bank, a run, or an individual tool trace. The read-only viewer combines two archives without changing either version. The public benchmark studies use their own protocols and are listed below.

[Graph checks and isolated trials](graph.md) · [Restore source versions and check coverage](editions/README.md) · [Experiment records](../docs/experiments/README.md)

## Local regression

From a Git checkout with Rust 1.89+, a C toolchain, Python 3.9+, Bash and `shasum`, run [the local checks](check.sh) with `bash bench/check.sh`. The first build needs Cargo dependencies. Use `CARGO_NET_OFFLINE=true bash bench/check.sh` once cached. No product checkout, npm, browser, credentials or model is required.

The command tests both kernel feature sets, the formal examples and the recorded current-path output. It imports a fresh synthetic graph, reopens it and checks the two shared structures and eight references. It verifies the archive index, question editions, historical source bundle and the file boundary of the Git export from `HEAD`. Cargo tests use local changes. Commit the reviewed source before checking a new export. This command never calls a model or produces a new benchmark score.

## 用一个入口查看两组批次

从 OntoBraid 根目录运行，Python 3.9+，不需要模型或生产凭据。启动后保留终端，按 Ctrl+C 结束。只做完整性检查时使用第一行。

```sh
python3 -B bench/lab.py --check
python3 -B bench/lab.py
```

实验管理员在本机查看题库、实验记录、测试结果和批次对比。该入口仅供研究使用，不读取 ClusterPilot 的工作区、用户身份或资源权限。历史页面保留原宿主的名称。不要把管理员入口、旧答案或验收条件交给被测助手。

| 记录 | 批次 | 尝试 | 先看什么 |
| --- | ---: | ---: | --- |
| [早期实验](../docs/experiments/clusterpilot/docs/experiments/benchmark/runs/) | 109 | 15,735 | 选 use-before 和 use-reviewed，追踪何时复用经验 |
| [独立引擎接回宿主](../docs/experiments/host-split/runs/) | 13 | 4,248 | 对比 before-ready 和 after-split，检查相同题目有没有退步 |

122 批共 19,983 次尝试，含重跑、失败、作废和实验异常。各批题目、重复次数与计分方法不同，不能合算正确率。当前 [408 题](../docs/experiments/clusterpilot/docs/experiments/benchmark/README.md#题库覆盖什么)包括 196 道前台任务和 212 道程序、内核、治理等检查。

**从一条记录开始。** 搜 B02，读[历史交接规则](../docs/experiments/clusterpilot/docs/experiments/benchmark/continuity.md)，对照[拆分前](../docs/experiments/host-split/runs/before-ready/raw/B02-1.json.gz)和[拆分后](../docs/experiments/host-split/runs/after-split/raw/B02-1.json.gz)的动作、目标与回执，再看[配对结果](../docs/experiments/host-split/comparison.json)。两次均为 390/408，其中 12 次本应停止却尝试读取。档案完整不等于这些任务通过。

- [题面、场景和判据](../docs/experiments/clusterpilot/docs/experiments/benchmark/bank/) · [方案与新增题规则](../docs/experiments/clusterpilot/docs/experiments/benchmark/README.md#如何加题) · [原始计划](../docs/experiments/clusterpilot/docs/experiments/benchmark/plan-v3.json)
- [接回产品的复验步骤](../docs/experiments/host-split/README.md#如何复核) · [原实验树和版本校验](../docs/experiments/clusterpilot/README.md#迁移边界与复验)
- [前台只读探索](../docs/experiments/clusterpilot/docs/experiments/front-agent/README.md) · [多次续查与跨来源](../docs/experiments/clusterpilot/docs/experiments/exploration/README.md) · [极限实验](../docs/experiments/clusterpilot/docs/experiments/limits/README.md) · [六种日志与核验](../docs/experiments/clusterpilot/docs/experiments/benchmark/grounding/README.md)

## Public benchmarks

| Study | Protocol, results and limits |
| --- | --- |
| CL-Bench | [Official runner](../docs/experiments/clusterpilot/docs/experiments/benchmark/official/README.md) · [Database trials](../docs/experiments/clusterpilot/docs/experiments/benchmark/ascent/README.md) |
| MemoryAgentBench | [Conflict resolution](../docs/experiments/live-paths/README.md#800-道冲突更新题) · [Transfer](../docs/experiments/standings/transfer-plan.md) |
| LongMemEval-S | [Session retrieval](../docs/experiments/standings/README.md#同一题怎么会有不同的检索率) |
| HotpotQA | [Paired evidence selection](../docs/experiments/standings/paths-plan.md) · [Results](../docs/experiments/standings/README.md#连接本身有多大作用) |
| LoCoMo | [Dialogue and observation indexes](../docs/experiments/standings/README.md#从抽象观察回到原话) |

Open `docs/experiments/standings/comparison.html` locally. [References](../docs/experiments/standings/sources.md), [model counts](../docs/experiments/standings/results/inventory.json), [per-item results](../docs/experiments/standings/results/) and [offline verification](../docs/experiments/standings/reproduce.md) travel with the experiments. Results are local comparisons. Missing judge scores remain blank.

## Restore the 384-case edition

Run `bash bench/editions/restore.sh` from a Git clone. This reconstructs the earlier [ClusterPilot 59177591](https://github.com/jzg-lab/ClusterPilot/tree/59177591/docs/experiments) in a fresh temporary directory. It uses an isolated Git index, the frozen 408-case archive, a patch for 14 changed files and a compressed list of later additions to omit. It verifies tree `162562d58b6d97b15c15372b765bb3b102eb6856` before export. All 14,607 original files can be recovered. No second copy of the shared raw traces is needed. [Two historical host input sets](editions/README.md) support independent rescoring. Re-executing the host still requires the recorded environment.

## Storage probe

From the repository root, compare the [same synthetic graph](../examples/cognition_probe.rs) with in-memory adjacency and with a mapped snapshot.

```sh
cargo run --release --locked --example cognition_probe -- a
cargo run --release --locked --example cognition_probe -- b
```

[In-memory output](results/probe-a.jsonl) · [Mapped output](results/probe-b.jsonl). Recorded on macOS arm64, Rust 1.89.0, 10,001 nodes and 20,000 links. Each file includes topology timings and a separate scoped query. Local timings reflect warm caches and machine load.
