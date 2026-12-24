# OntoBraid

**An embeddable Rust cognition engine for AI agents.** Give a new assistant a map of your resources, the concepts you use to describe them, and the evidence behind each connection. It can follow a request from “daily backups” to a specific replica without reading your previous chats.

[简体中文](README.zh-CN.md) · [Core](src/cognition/mod.rs) · [Integration](docs/embedding.md) · [Studio](studio/README.md) · [Bench](bench/README.md) · [Research](research/README.md) · [Results](#benchmark-results) · [ClusterPilot](https://github.com/jzg-lab/ClusterPilot)

[![OntoBraid Studio showing the links between a project, its replicas and their hosts](studio/figures/studio.png)](studio/README.md)

**Try it locally.** [Run the Rust example](#run-the-example) or launch Studio and the read-only lab with `bash studio/start.command`. [Bench](bench/README.md) connects 408 cases to 122 recorded batches. [Research](research/README.md) links the graph model to its experiments and open questions.

> **Where are the daily archives?** Two machines are both called Tokyo. A registry update disputes one location. The engine returns the other machine by ID and flags the disputed link for review. The host still checks permission before reading anything.

## What do connections buy us?

On **7,405 HotpotQA questions**, adding explicit links between articles yielded **251 more exact answers** with the same local Qwen 1.5B reader. We held the training questions, text budget and scoring method fixed and changed the features available to the CatBoost article-pair ranker.

| HotpotQA Distractor · development set | Baseline | With links | Net |
| --- | ---: | ---: | ---: |
| Both supporting articles retrieved | 6,107 | 6,828 | **+721** |
| Exact answers on bridge questions | 2,660 | 2,912 | **+252** |
| Exact answers on comparison questions | 783 | 782 | −1 |
| All exact answers | 3,443 | 3,694 | **+251** |

The gain came from questions where one article identifies the next. **327 answers improved and 76 regressed.** A single feature indicating that one article mentions the other’s title accounted for a net gain of 187 in a separate run. This experiment tests the value of relationship information. The graph storage format was never varied.

[Paired results](docs/experiments/standings/README.md#连接本身有多大作用) · [Experimental design](docs/experiments/standings/paths-plan.md) · [Ranking code](docs/experiments/standings/paths.py)

## Benchmark results

These are **local research results** from five suites. Each row measures a specific pipeline. The last column shows the best result in a selected public comparison, with that comparison’s scope documented [here](docs/experiments/standings/sources.md). We have made no official leaderboard submissions. Public questions were reused during development, and model budgets and protocols differ.

| Task and metric | Our result | How we got it | Best in reference |
| --- | ---: | --- | ---: |
| [CL-Bench](https://continual-learning-bench.com/leaderboard.html) · database reward | **33.57333** | DeepSeek, 184/200 successful attempts | 22.05333 |
| [MemoryAgentBench](https://arxiv.org/html/2612.13756v1#A4.T2) · 262K multi-hop conflict resolution | **56/100** | Path lookup on 12, Qwen on 88 | 39% |
| MemoryAgentBench · 262K single-hop conflict resolution | **96/100** | Path lookup on 63, Qwen on 37 | 95.3% |
| [LongMemEval-S](docs/experiments/standings/sources.md#longmemeval) · all required sessions in the top five, both speakers | **94.04%** | MiniLM retrieval and reranking, 442/470 | 97.87% |
| [HotpotQA](https://arxiv.org/html/2308.08973v2#S5.T3) · both articles retrieved | **92.21%** | CatBoost, 6,828/7,405 | 97.52% |
| [LoCoMo](docs/experiments/standings/sources.md#locomo) · mixed score | **45.03** | MiniLM and Qwen, indexed from dialogue | 51.6 |

<details>
<summary><strong>Models, reference systems and scoring limits</strong></summary>

- **DeepSeek** means `deepseek-v4.1-flash-1214` in a historical database run. It saw 40 tasks in five orders. The best database reward among 12 systems in the 2026-07-18 CL-Bench snapshot came from Claude Code with Sonnet 4.6. The independent engine review checked example selection offline. [Historical runs](docs/experiments/standings/README.md#历史数据库任务换模型差多少)
- **Qwen** means local `Qwen2.5-1.5B-Instruct` at Q4_K_M. The MemoryAgentBench rows use the upstream substring scoring rule. The 18 configurations in SeaMem Table D.2 include SeaMem with GPT-5-mini at 39 and GPT-5.4-mini at 95.3. Other published configurations also reach 96. On multi-document questions we scored 60 against a reference high of 82. [Other tasks and rescored answers](docs/experiments/standings/sources.md#公开回复复算)
- **Retrieval and answering** are scored separately. Papr retrieved all required sessions on 460/470 LongMemEval-S questions. Beam Retrieval found both articles on 97.52% of HotpotQA development questions. Our Qwen reader answered 49.89% exactly. Across evaluations, 1,400 outputs await the specified judges and carry no score.
- **LoCoMo** includes 446 adversarial questions in the mixed metric. Our ordinary-question F1 was 36.38. GPT-4 Turbo with 128K context scored 51.6 on the mixed metric.

</details>

<details>
<summary><strong>Three more CL-Bench tasks solved with specialized programs</strong></summary>

| Task · mean reward | Local program | Best in the July snapshot |
| --- | ---: | ---: |
| Blind spectrum monitoring | 51.24586 | 46.19798 · ICL with GPT-5.4 |
| Cohort studies | 1.43218 | −0.05181 · ACE with GPT-5.4 |
| Exploitable poker | 917.80 | 343.02 · Claude Code with Sonnet 4.6 |

These solvers use task-specific observations, statistics or opponent models without text generation. They live in the research archive. We have no single configuration covering all six tasks and report no overall CL-Bench score. [Reference data](docs/experiments/standings/results/references.json)

</details>

[Full comparisons and models](docs/experiments/standings/README.md) · [Machine-readable scores](docs/experiments/standings/results/summary.json) · [Model usage](docs/experiments/standings/results/inventory.json)

## Run the example

The Rust package is now `ontobraid`. Existing Cargo users can keep `use oh_my_brain::...` by naming the dependency `oh-my-brain` and setting `package = "ontobraid"` in its dependency entry. Earlier commits retain the original package name.

From a checkout with Rust 1.89+ and a C toolchain, run the in-memory [archive example](examples/current_paths.rs). It needs no model, credentials or devices.

```sh
cargo run --locked --example current_paths
```

```text
Archives → Daily backups ← Briefing project ┬→ Replica A → Tokyo #21
                                           └→ Replica B → Tokyo #22
```

The demo asks the same question four times. The registered graph stays at **revision 1**. Only the evidence for replica A’s location changes.

| Evidence | Confirmed device IDs | Link sent for review |
| --- | --- | --- |
| Both locations confirmed | `[21,22]` | None |
| Conflicting report | `[22]` | 14 · disputed |
| Newer observation confirms A | `[21,22]` | None |
| Confirmation expires | `[22]` | 14 · expired |

Compare your JSON lines with the [recorded output](docs/experiments/live-paths/results/example.jsonl). For a smaller example, [notebook.rs](examples/notebook.rs) adds two observations to one concept and reads back its neighbors.

```sh
printf '%s\n' '{"topic":"Tokyo","value":"v1"}' '{"topic":"Tokyo","value":"v2"}' | cargo run --locked --example notebook
```

## Embedding the engine

1. **Scope the task.** The trusted host sets identity, task, time and access policy. Expose the [kernel](src/cognition/kernel.rs) through scoped tools. Keep raw storage, graph access and policy installation inside the host.
2. **Follow the relevant links.** Concepts connect to entities across layers. SQLite persists facts and logs. A bidirectional compressed sparse row index supports local traversal with a budget and continuation. Memory-mapped snapshots are optional.
3. **Check the evidence.** `Kernel::query` reads registrations. [`Kernel::query_current`](src/cognition/current.rs) with `RequireObserved` requires current matching evidence at every hop. `WhenObserved` also admits never-observed links and counts them separately. A missing path can mean insufficient evidence. The host rechecks the source and authorization before acting.
4. **Review what changed.** An authorized assistant can edit the graph. The operation log records edits and the execution trace records what the task encountered. A host can [review flagged links](src/cognition/journal.rs) against current sources. Review alone commits no changes.

[Use the pinned source export](docs/embedding.md) to build without downloading benchmark history. The optional `resources` feature adds handoff, access checks and atomic updates to host-owned rows. [ClusterPilot](https://github.com/jzg-lab/ClusterPilot) consumes the library directly and uses Studio in development. It owns device connections, credentials, execution and the product UI. The library starts no background agent.

### Does the host still behave the same?

The [historical ClusterPilot comparison](docs/experiments/host-split/README.md) covered revisions `f37bbe76` and `2be4760f`. Both passed the same **390 of 408** checks. The historical suite combined program checks with local Qwen tasks. The assistant passed **178/196** tasks using the default registration query. The optional evidence policy was outside this comparison. We checked builds, database behavior and browsers for the [current integration](docs/embedding.md#本次接入记录) without rerunning the model.

**The main failure was conditional execution across sessions.** In 12 cases the assistant attempted a read when it should have stopped. These tests used isolated Git copies. The host acceptance threshold remains unmet. [Per-case comparison](docs/experiments/host-split/comparison.json)

## Find the source and evidence

| Task | Where to start |
| --- | --- |
| Develop the engine | [Core](src/cognition/mod.rs) · [Examples](examples/) · [Embedding and source versions](docs/embedding.md) |
| Explore a graph in a browser | [Studio](studio/README.md) · [Shared views](studio/ui/cognition/) · [Loopback host](studio/src/server.rs) |
| Reproduce an experiment | [Bench](bench/README.md) · [Graph scenarios](bench/graph.md) · [Historical source versions](bench/editions/README.md) |
| Trace a result back to its assumptions | [Experiment records](docs/experiments/README.md) · [Research](research/README.md) · [Early drafts](docs/origins/README.md) |

## Verify the numbers

Run the Rust tests from the root. To independently recompute the tables from tracked evidence and check the interactive report, use Python 3.12 with the standard library.

```sh
cargo test --locked --all-targets
cargo test --locked --all-features --all-targets

cd docs/experiments/standings
unset STANDINGS_OUT
python3 -B -S report.py
python3 -B -S -m unittest -q test_report.py
python3 -B -S exhibit.py
```

Open `docs/experiments/standings/comparison.html` locally to explore the results. These checks verify recorded scores without replaying model calls. Some reruns require private inputs. The detailed experiment notes are in Chinese.

[Reproduction guide](docs/experiments/standings/reproduce.md) · [Milestones and pinned versions](docs/experiments/README.md) · [Host traces](docs/experiments/clusterpilot/README.md) · [Design history](docs/origins/README.md)
