# Embedding OntoBraid

Use this guide to integrate the Rust library or update an existing host. The engine runs inside the application process. A host supplies authenticated identities, a clock, policy, workspace and actual resource access. A separate Studio process is optional during development.

## Use a fixed source version

From the consuming project's `Cargo.toml` use the Git revision below. It is a source export of [`c49132e5`](https://github.com/jzg-lab/OntoBraid/tree/c49132e5669d92feaa1f15e6406a635617abd5dd). The export is [tagged](https://github.com/jzg-lab/OntoBraid/tree/source-c49132e5669d) so a new build can fetch the exact commit without experiment history, figures or benchmark answers. A checkout of this repository is only needed to develop the engine or explore the evidence.

```toml
[dependencies]
ontobraid = { git = "https://github.com/jzg-lab/OntoBraid.git", rev = "71946670f571978e7c3b6fb146ada6dcd5c0e28c" }
```

- **Graph only.** Use the default features. Start with [a concept and two observations](../examples/notebook.rs) or [the path verifier](../examples/current_paths.rs).
- **Resource host.** Add `features = ["resources"]` to the same dependency for [registration handoff](../src/cognition/handoff.rs), [access rules](../src/access.rs) and optional host bookkeeping. The host independently verifies the target, grant, generation and expiry at execution time.
- **Local workbench.** Add `ontobraid-studio` under `[dev-dependencies]` with the same Git URL and revision when embedding [the development CLI](../studio/src/lib.rs). The standalone [Studio launcher](../studio/README.md), [Bench](../bench/README.md) and [research notes](../research/README.md) live on the main branch.

Commit the lockfile. Run `cargo tree --locked -i ontobraid` and verify one revision. Preload the required dependencies before an offline build. A version update is explicit. The package is not published to a registry.

## Keep the host boundary

1. The trusted host opens a dedicated database and installs scoped policies. Keep raw graph access, `Kernel::install`, confirmation and the clock outside agent-controlled tools. Let the assistant work through scoped [requests](../src/cognition/tool.rs).
2. Follow local links and keep truncation and unknowns visible. `Kernel::query` reads registrations. `Kernel::query_current` can check independent observations. Neither operation grants permission to act.
3. A host with its own tables in the same SQLite file can use [`Kernel::commit_with`](../src/cognition/kernel.rs). Policy, freshness and confirmation checks run before the callback. It may write only host-owned rows and must return errors. The database commits before the in-memory graph is published. The callback is trusted application code with SQL access. Do not accept SQL, a confirmation flag or callback logic from the assistant.
4. Capture the actual target receipt. Review changed facts against the task's edit log, execution trace and current sources. A link, a successful query or an attempted operation cannot substitute for a delivered result.

[ClusterPilot](https://github.com/jzg-lab/ClusterPilot/blob/main/docs/experiments/README.md) is the first host. It owns device connections, execution, the owner session, its governance prompts and deployment records. Studio supplies the shared graph views. ClusterPilot supplies its own authenticated view adapter. Neither product operation nor the default engine needs the historical lab.

## Verify or prepare a source export

From an OntoBraid Git checkout on `main`, verify the original export without contacting a remote or changing your branch. [The export script](../scripts/source.sh) reads tracked files from one commit through a temporary index. It creates a parentless Git object with the source commit in its message. No branch, tag, working file or package registry is updated by this script.

```sh
base=c49132e5669d92feaa1f15e6406a635617abd5dd
snapshot=$(bash scripts/source.sh "$base")
test "$snapshot" = 71946670f571978e7c3b6fb146ada6dcd5c0e28c
git diff --exit-code "$base" "$snapshot" -- src examples Cargo.toml Cargo.lock \
  studio/src studio/ui studio/pi studio/Cargo.toml studio/Cargo.lock research/resource-model.md
git ls-tree --name-only "$snapshot"
```

For an update, start with a reviewed commit, run both core feature sets and the Studio checks, then generate the snapshot from the full new commit ID. Inspect the selected file list and any new build inputs. Verify the host with that snapshot. The maintainer can publish it under a **new** `source-<first 12 characters of the original commit>` tag. Pin the resulting export commit in consuming manifests and refresh the lockfiles. Leave earlier tags intact for reproducibility. If no export is desired, an ordinary main-branch commit also works as the Git revision and includes the full research history.

## 本次接入记录

2026-12-25，[ClusterPilot `fa875bec`](https://github.com/jzg-lab/ClusterPilot/tree/fa875beceaa5da7a1f8f618456cc4a3b8ab818dd) 从一份本地内核改用固定 Git 依赖。开发工作区复用 Studio 的演示数据、图命令、回环服务和 15 个通用界面文件。产品保留设备身份、助手授权、真实执行、产品界面和本地治理入口。`resources` 增加服务摘要的独立动作许可。登记来源不带别名时保留已有名称，清单和图可以同时提交。

本次导出 75 个文件，合计 1,052,277 字节。macOS arm64、Rust 1.89，从 GitHub 单独拉取源码后 Cargo 的 Git 缓存约 1.8 MiB。拉取含完整实验历史的开发提交时本机检出和 Git 对象共约 564 MiB。两者均不含其他第三方依赖和编译产物。

在同一台机器上对照，原节点 182 项通过的测试都保留了。拆分后节点 94 项、完整引擎 89 项、Studio 1 项，含两项新回归。另有两项节点测试需安装多节点或配置签名集群。网页端、真实副本、重开、提示词和构建产物的验收见[产品记录](https://github.com/jzg-lab/ClusterPilot/blob/main/docs/delivery/results.md#接入独立引擎)。[旧模型对照](experiments/host-split/README.md)使用的是历史版本。

页面基线取自 [ClusterPilot 4d144edd](https://github.com/jzg-lab/ClusterPilot/tree/4d144edd13610feac8e13b130a20788491a7d224)，固定源码接入后八个文件的摘要全部一致。在对应 ClusterPilot 检出目录用 Node.js 26.10.0 及锁定依赖运行以下命令，再从 `ui/` 目录用 `shasum -a 256 -c` 核对本仓库的[原始清单](../bench/results/clusterpilot-4d144edd.sha256)。后续更改页面时以新基线验收。

```sh
npm ci --prefix ui
node ui/cognition/build.mjs
node ui/cognition/build.mjs --service-lab
npm run build:web --prefix ui -- --cognition
```
