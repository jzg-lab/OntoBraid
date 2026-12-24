# Embedding OntoBraid

Use this guide to integrate the Rust library or update an existing host. The engine runs inside the application process. A host supplies authenticated identities, a clock, policy, workspace and actual resource access. The kernel has no browser, local server, product launcher, benchmark data or background agent.

## Use a fixed source version

Add one dependency. The [kernel export](https://github.com/jzg-lab/OntoBraid/tree/source-2887e870edf6) comes from [`2887e870`](https://github.com/jzg-lab/OntoBraid/tree/2887e870edf6dbc0c6d11b2105b70aa604e99252). Cargo fetches the pinned revision at build time. The application needs no OntoBraid checkout or service at runtime.

```toml
[dependencies]
ontobraid = { git = "https://github.com/jzg-lab/OntoBraid.git", rev = "0090095a4210c3e6af22c36f4016ad4aa1c08ece" }
```

- **Graph only.** Use the default features. Start with [a concept and two observations](../examples/notebook.rs) or [the path verifier](../examples/current_paths.rs).
- **Resource host.** Add `features = ["resources"]` to the same dependency for [registration handoff](../src/cognition/handoff.rs), [access rules](../src/access.rs) and optional host bookkeeping. The host independently verifies the target, grant, generation and expiry at execution time.
- **Lab and research.** Run [headless trials](../bench/graph.md) and [archive checks](../bench/README.md) from a development checkout of this repository. Keep questions, graders, traces and [paper materials](../research/README.md#论文与原始材料) there. These tools are outside the library.

Commit the lockfile. Run `cargo tree --locked -i ontobraid` and verify one revision. Preload the required dependencies before an offline build. A version update is explicit. The package is not published to a registry.

## Keep the host boundary

1. The trusted host opens a dedicated database and installs scoped policies. Keep raw graph access, `Kernel::install`, confirmation and the clock outside agent-controlled tools. Let the assistant work through scoped [requests](../src/cognition/tool.rs).
2. Follow local links and keep truncation and unknowns visible. `Kernel::query` reads registrations. `Kernel::query_current` can check independent observations. Neither operation grants permission to act.
3. A host with its own tables in the same SQLite file can use [`Kernel::commit_with`](../src/cognition/kernel.rs). Policy, freshness and confirmation checks run before the callback. It may write only host-owned rows and must return errors. The database commits before the in-memory graph is published. The callback is trusted application code with SQL access. Do not accept SQL, a confirmation flag or callback logic from the assistant.
4. Capture the actual target receipt. Review changed facts against the task's edit log, execution trace and current sources. A link, a successful query or an attempted operation cannot substitute for a delivered result.

[ClusterPilot](https://github.com/jzg-lab/ClusterPilot/blob/main/docs/experiments/README.md) is one host. It owns its [graph visualization](https://github.com/jzg-lab/ClusterPilot/blob/main/docs/frontend/resource-graph.md), local workspace, device connections, owner sessions, governance prompts, execution and packaging. Another application can embed the same Rust library with different data, policy and presentation.

## Verify or prepare a source export

From an OntoBraid Git checkout, replay the export without network access. [The export script](../scripts/source.sh) uses a temporary Git index and creates a parentless object. It leaves the worktree and all refs alone. The commit message identifies the original revision.

```sh
base=2887e870edf6dbc0c6d11b2105b70aa604e99252
snapshot=$(bash scripts/source.sh "$base")
test "$snapshot" = 0090095a4210c3e6af22c36f4016ad4aa1c08ece
git diff --exit-code "$base" "$snapshot" -- src Cargo.toml Cargo.lock
git ls-tree --name-only "$snapshot"
```

For a new version, review a committed revision and run `bash bench/check.sh`. Inspect the export tree and build it in isolation with both feature sets. A maintainer can publish the new object under a fresh `source-<first 12 characters of the original commit>` tag. Keep earlier tags immutable. Update the host manifest to the full export commit, refresh its lockfiles and test the complete application. Updating this repository alone does not change a deployed host.

## 本次接入记录

2026-12-25，ClusterPilot 的节点与 Web 使用同一份 `0090095a`。本次内核导出共 33 个文件、504,181 字节，顶层只有 `Cargo.toml`、`Cargo.lock` 和 `src/`。在独立目录解出并运行测试，默认内核 86 项通过，启用 `resources` 后 89 项通过。完整研发仓库另有[命令行样本](../examples/workspace/main.rs)、治理实验、回归题库和研究资料。产品可视化、工作区服务、桌面启动和交付归 [ClusterPilot](https://github.com/jzg-lab/ClusterPilot/blob/main/docs/delivery/results.md#接入独立引擎)。

[首次拆分](https://github.com/jzg-lab/ClusterPilot/tree/fa875beceaa5da7a1f8f618456cc4a3b8ab818dd)使用的[原导出](https://github.com/jzg-lab/OntoBraid/tree/source-c49132e5669d)曾附带开发界面。重放旧版本时使用[当时的导出脚本](https://github.com/jzg-lab/OntoBraid/blob/4d7fcbe24d97987154bc431ba1acd99d9b001e9d/scripts/source.sh)和[旧页面摘要](../bench/results/clusterpilot-4d144edd.sha256)。[408 题对照](experiments/host-split/README.md)对应更早的两个宿主版本，未在本轮重新运行模型。
