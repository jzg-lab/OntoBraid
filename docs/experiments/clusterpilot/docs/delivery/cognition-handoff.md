# 认知内核开发交接

> **历史资料，限复核实验。** 摘自 [ClusterPilot f37bbe76](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/delivery/cognition-handoff.md)。以下项目路径和运行说明属于当时的完整宿主。先读[复验范围](../../README.md)。当前内核以 [oh-my-brain](../../../../../README.md) 为准。

给接手第二层认知内核的开发 Agent。先看[真实主工作树](#查看真实工作树)。复现实验时运行[本机资源任务](#本机资源任务)，对照[实验记录](../experiments/pilot/README.md)和[验收标准](acceptance.md#资源管理试点验收)。下方保留[早期只读对照](#前台-agent-只读接入)与[独立双网工作区](#启动双网工作区)。文末有[新窗口提示词](#新窗口提示词)。

**当前进度。** 单个本机 Git 项目已打通查图、获准实读、回执、改图、复核和新会话接手。前台只读示例可接本机模型，终端另可授予精确的改图权限。先前[双网、共性发现与使用统计](results.md#局部图模式与使用统计回放)继续保留。生产中枢、跨机隔离及不同外部 Harness 仍需单独验证。

**正式站的图只读。** [用户展示与交互页](https://cluster.aglearn.ai/)从地球进入[数字空间](https://cluster.aglearn.ai/?view=cognition)。A 上的[读取程序](../../node-rs/src/bin/clusterpilot-cognition.rs)导入[本次快照](../experiments/self-project/spaces/project.json)后撤下写权。两边按设备编号关联目录，按直接部署关系列出已登记程序。「全部关系」可继续查依赖。巡查只按需读取容量。线上图版本 1、[网页发布批次](results.md#从地球进入同一个项目)与本机工作区版本分别核对。接手先读[双空间阶段小结](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/product/roadmap.md#双空间阶段小结)。

**开发接手。** 主工作树直读从 `550ec53` 开始，前端集成见 `72411ad`。 [外接助手通用写入](#自主组织工具)已接到独立身份，按两份日志局部复核，后任可从空会话查图。先看[条件误读与接手实测](results.md#自主组织和条件读取)，再读[实施顺序](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/product/roadmap.md#自主组织与检索实验)和[验收方法](acceptance.md#自主组织与新助手接手)。不要让题目或工具提前给出对象应该归入哪个概念。语义搜索尚未实装，扫描和返回上限保留现值，后续单独做实验。

## 改动认知网络前的对照

2026-12-23，开发 Agent 复验时区分三件事。前台可以在获准范围内整理知识。后台数据管理员根据操作日志、执行轨迹与当前登记做局部核对。实际派发仍由执行方重新验权。知识里记得某个副本，也不能代替当前读取授权。

1. **先核对当前事实。** [六组日志试验](results.md#事实日志与局部核验)中，优先保留 S 组交接。当前对象和通用规则先给，其他对象只作旁证，原话可回查。遇到会变化的职责，程序按对象与关系核对来源、版本和时间，过期或缺证时保留未知。原始日志留底，索引可重建。不要让后一次摘要覆盖原始观察。
2. **再检查历史是否值得带入。** [旧公开库对照](results.md#与公开运行逐题核对)显示，扩充参考资料后正确数从 99 降到 59。新版从[官方框架的固定实验](../experiments/benchmark/official/README.md)开始，固定前台、题序和查询预算。每次只换一项，例如概念匹配、失效范围或后台交接。先查有没有多答对，再看查了几次、用量和耗时。
3. **两类证据分开验收。** 公开库有明确的迁移通知，适合测学习和遗忘。真实项目还要测没有通知的换版、撤销、默认规则的例外，以及该停时是否停住。S 组动作正确 135/144、全项 101/144、漏读 8 次，24 次应判未知只判对 8 次。多条件分组仍属实验，先在陌生项目复查缺证被误写成否定的情况，再决定产品改动。

**本轮已验证。** [最初五组](results.md#官方框架下的数据库迁移)之后，开发 Agent 用 [29 组和三批新数据](results.md#数据库探索单项与公开榜首复核)检查前台如何用好已有网络。[逐题看差异](../experiments/benchmark/ascent/comparison.html)时先对照公开单项榜首，再选逐题重查。字段用法组独立复验得 33.573 分、答对 184/200，逐题重查得 25.840 分、答对 179/200。共同答对的 173 次少查 498 次。收益主要来自复用已核实的证据。公开题上附三条范例与全部成功范例只差几次，不能断定某种排序普遍最优。

**本机已接入。** 所有者确认将已测组合中的短说明、真实核验、有限用法与两份日志复核接入当前网络。双网和授权边界保持不变。先看[生成条件和失效规则](../architecture/resource-model.md#新助手怎样复用查法)，再看[本机同题与连续接手复测](results.md#核验用法接入本机认知网络)。使用本仓库的 `cognition_world pilot` 时默认生效。外接助手通过 `inspect_registry.usage` 取得提示，本机助手也消费该返回。没有将 SQL 实验的题目、查询模板、模型网关或数据库装进资源工具。正式站与生产设备未变更。

**验证顺序。** 按[复跑说明](../experiments/benchmark/verified_use/README.md)核对版本，再用新的短期身份读取同项目。只推进 HEAD 时查法仍可用，回执和提交必须重新取得。发布角色 A → B → A 不得恢复旧角色的查法。若用户只要登记，按 `lookup_only` 收尾。多目标或条件有歧义时优先让前台澄清，本机有限中文示例遇到不支持的条件直接停止。

**下一步。** [简单 Git 读取对照](../experiments/benchmark/verified_use/README.md#单独比较方法提示)没有测到范例提分。换一个没参与调试的项目，让助手从多个可行工具里判断先核对什么。先计误操作、遗漏和实际交付，再看重复查询和用量。本机单项目的登记拒绝重名副本。跨设备同名标签、复杂条件与多方同意仍需单独验证。公开题 7、112、119 仅作开发回归。再次改变产品架构前先向用户说明方案和影响。

## 先确认拿到了什么

**修改引擎、工具或助手前。** 查看[测试实验室](../experiments/benchmark/README.md)的固定题组，在隔离工作区保存对照基线。管理员点[开发版右上角「测试实验室」](../frontend/resource-graph.md#开发版测试实验室入口)或从[本机独立启动器](../experiments/benchmark/测试实验室.command)查原件，受测助手只看到本次任务及获准工具结果。现有[实验结论](results.md#认知测试实验室)揭示了有权限却没有执行意图时的误动作。先用成对请求复查这些问题，保留中断和漏交付。

**接手知识工具分支。** 在包含新批次的工作树启动实验室，进入「批次对比」。无模型题选 `before-learning-01` 和 `after-learning-01`，全量选 `reference-v3` 和 `growth-reference-01`。对照[回归结果](results.md#接入知识工具后的同题回归)。单独打开[24 题逐轮对照](../experiments/growth/comparison.md)复查条件判断，避免混入旧题得分。两种客户端的接手步骤见[四个会话](../experiments/growth/interop-01/summary.json)。

从[仓库入口](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/README.md)和[工作约定](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/AGENTS.md)开始。先在仓库根目录核对版本与文件，保留其他窗口正在进行的工作。

```sh
git status --short --branch
git log -1 --oneline -- docs/delivery/cognition-handoff.md
git ls-files --error-unmatch node-rs/src/cognition/mod.rs node-rs/examples/cognition_world.rs \
  node-rs/src/cognition/patterns.rs node-rs/src/cognition/interpret.rs \
  node-rs/src/cognition/usage.rs node-rs/src/cognition/pattern_scenarios.rs \
  ui/cognition/build.mjs ui/cognition/patterns.js tests/check_cognition.cjs pi/governance/curate.mjs
```

本轮在 macOS 上用 Rust 1.89.0、Node.js 26.10.0 和 npm 11.19.1 复建。若 rustup 已安装该工具链但没有默认版本，在当前终端执行 `export RUSTUP_TOOLCHAIN=1.89.0`。浏览器回归需要本机已安装 Chrome。首次运行或依赖锁文件变化时，用下列第一条命令安装页面依赖。只核对内核时可跳过它。

```sh
npm ci --prefix ui
cargo test --locked --manifest-path node-rs/Cargo.toml --lib cognition::
cargo run --locked --manifest-path node-rs/Cargo.toml --example cognition -- demo
```

[内核入口](../../node-rs/src/cognition/mod.rs)、[终端演示](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/examples/cognition.rs)和[性能样本](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/examples/cognition_probe.rs)可分别复查。本轮接手结果见[本机资源任务与新助手接手](results.md#本机资源任务与新助手接手)，早期结果见[局部图模式与使用统计回放](results.md#局部图模式与使用统计回放)。上一轮的独立复建见[全景与分层三维回放](results.md#全景与分层三维回放)。

早期[复验记录](results.md#认知内核本地原型)包含 26 项内核测试。旧命令 `cognition demo` 应能从官网沿两份副本找到同一台东京机和两个概念。21 移交以后，20 和新增的 22 仍归运维团队。q2 留下更正和原始轨迹，重开版本 5 仍能看到移交结果。演示退出时清理临时库。需要逐条问图时用[本地回放的 stdio 示例](acceptance.md#认知内核本地回放)。

## 查看真实工作树

用户想先看 ClusterPilot 自己。按上节准备依赖，打开[查看本项目.command](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/ui/cognition/查看本项目.command)。从独立开发工作树启动也会定位同一仓库的主工作树。要在终端选择已获准的本机独立 Git 目录，用 `bash scripts/resource_pilot.sh --local "/规范绝对路径"`。末尾可加 `--no-open`，一次性入口的使用见下节。只读范围针对 Git，认知、图层和审计记录保存在本机私有目录。启动器不向任何模型发送数据。

- **第一次登记。** 终端运行 `cognition_world pilot local DIR ABSOLUTE_CHECKOUT`，只接受带独立 `.git` 目录的工作树。项目名来自目录名。只建项目、工作树、设备和中枢，未指定中继、发布副本、负责人和默认概念。项目知识来自后续独立授权的助手。不要把本轮的[实际资料](../experiments/self-project/README.md)当作其他项目的初始化模板。
- **再次打开。** 启动器按路径摘要选取 `~/Library/Application Support/ClusterPilot/LocalProjects/` 下的工作区，终端输出目录。重开核对工作树和 `.git` 的设备号、文件号，身份变化则停止。替换目录时保留旧库，重新确认授权和目录后可指定新的 `CLUSTERPILOT_CHECKOUT_HOME`。工作区不随代码迁移，路径和授权不进入前台工具。
- **核对。** 人通过[本机用户展示与交互页](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/frontend/resource-graph.md#本机资源任务入口)查图，点「读取本机版本」才读取 Git。目标仅取分支、提交和采样时间。要让前台使用工具，以终端显示的目录为 `ws`，按[接自选前台助手](#接自选前台助手)单独签发 `view`、`copy-101`、`learn`、`recall` 或 `recall+copy-101`。发布角色、变更维护方和演示登记变更均不可用。新知识经[自主组织工具](#自主组织工具)写入。核对时分别看两份日志是否一致、是否有独立证据。
- **下一次。** [线上设备管理](https://cluster.aglearn.ai/?view=devices)是已部署的独立入口，已有项目登记。先按[连接排查](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/network/peer-trial.md#原网冷启动的排查顺序)的相关说明核对 A 到 Mac 的路径，再从现有项目发起一次获准查询。没有当次回执时保留未知，不重建项目或重签身份。服务器发版和网络变更另行安排。

## 本机资源任务

用户问「按登记 ClusterPilot 是否依赖 SQLite，再只读当前发布副本的版本」。开发 Agent 在所有者批准的本机隔离范围里启动中枢。人从用户展示与交互页发起，或给前台助手单独授权。Rust 目标子进程只读本机副本的 Git 引用。双方按同一请求编号核对。后台复核者能改限定的认知记录，没有业务执行权限。整个过程不使用 A 上旧管理 Pi，也不借用持有引导凭据的执行服务。

### 在 Mac 上试用

先按上节准备 Rust、Node 和页面依赖，另需 Git、Python 3.9 或更高版本。双击[资源任务.command](../../ui/cognition/资源任务.command)，或运行下面第一行。按 Control+C 关闭本次服务。重开可获得新会话。

**开发版入口。** 真实项目、两个隔离启动器和[双网预览](../../ui/cognition/预览.command)都经由[本机启动程序](../../scripts/cognition_dev.py)打开。用 `--no-open` 时，在三分钟内打开终端提示的一次性 HTML 文件，才能从右上角进实验室。另列的地址仅用于工作区。文件和资源任务地址含临时凭据，不发给助手、不写进文档或截图。工作区页面授权最长 8 小时，实验室独立会话最长 4 小时。直接运行内核 `serve` 或 `pilot serve` 只开工作区。

```sh
bash scripts/resource_pilot.sh
# 另一种启动方式，需本机已有模型
ui/cognition/资源任务与本机助手.command
```

- **第一次启动。** [启动脚本](../../scripts/resource_pilot.sh)把仓库已提交的 HEAD 克隆到 `artifacts/resource-pilot/local/a` 和 `b`，核对两个副本的 `node-rs/Cargo.toml` 中有 rusqlite 的 bundled 依赖。此后复用本机副本和工作区，不自动刷新源码。要从新 HEAD 重建，设置 `CLUSTERPILOT_PILOT_HOME` 指向未占用的新目录。不要删除原库来重试。设备名、维护分工、香港中继和发布角色是隔离登记。分支、提交号和请求编号来自实际读取。它们无法证明生产环境部署了哪版。
- **手动。** 先选「只读 副本 B」并核对依赖与版本。也可从「在图中查看」点副本，再点「选中这份副本」。核对目标后才会读取。查看「结果与依据」「执行轨迹」「后台复核」。变更维护方会写本机认知网络，不改变设备权限。详见[页面操作](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/frontend/resource-graph.md#本机资源任务入口)。
- **本机助手。** [带模型启动器](../../scripts/resource_pilot_local.py)使用 `artifacts/resource-pilot/runtime/bin/llama-server` 与 `artifacts/resource-pilot/runtime/model.gguf`，可通过 `CLUSTERPILOT_LLAMA_SERVER` 和 `CLUSTERPILOT_MODEL_FILE` 指定本机文件。模型和运行时都不入库。它仅启动一次本机回环服务并随启动器退出。已有兼容服务可改用 `CLUSTERPILOT_LOCAL_PORT=49573 CLUSTERPILOT_LOCAL_MODEL=qwen2.5-1.5b-local bash scripts/resource_pilot.sh`。该入口不会停止已有服务。只选可信本地进程，问题与获准可见结果会发给它。
- **每次独立授权。** 点「问本机助手」，默认仅查关系。选「还可读取当前发布版本」或只读一份具体副本，核对题目，点「交给本机助手」。每次是空会话和独立临时身份，只在父授权内签发，结束撤回。只支持[示例助手](../../scripts/resource_assistant.py)能明确处理的中文任务，不承诺任意表达都能理解。只看图和手动读取不依赖模型。
- **怎样判断完成。** 页面显示「工具已完成」只代表宿主接受了结束请求。看到「本机助手已交付」才说明宿主收到这次答复。外部 Harness 的最终文字由它自己交付，须另行核对。中断按失败处理，查看已有记录，不补答、不重发。复核是结束后在同一进程以独立身份和事务执行的程序步骤。未完成复核可用 `drain`。没有常驻治理进程。
- **再试两个容易混淆的问题。** 只读副本 B 时问「读一下副本 B的 Git 版本，再看这份副本是否依赖 SQLite」。核对实际回执与路径都来自 B。换为仅查关系，问「SQLite 依赖 ClusterPilot 吗？」核对方向。在仅查关系时要求实读应看到范围不符和未交付。见[中文组合问题](../experiments/pilot/README.md#一条中文请求里同时问几件事)。

### 接自选前台助手

以下由本机工作区所有者在仓库根目录操作。先跑过上面的任一启动器，或用 `bash scripts/resource_pilot.sh init "$PWD/artifacts/resource-pilot/my-trial"` 建新目录。示例默认用 `local`。换目录时同步修改 `home`。一个授权名只用一次，另一次试验换新名。名称不以 `local-` 或 `page-` 开头。有效期 1 至 86400 秒。

```sh
umask 077
world="$PWD/node-rs/target/debug/examples/cognition_world"
home="$PWD/artifacts/resource-pilot/local"
ws="$home/workspace"
"$world" pilot list "$ws"
"$world" pilot grant "$ws" reader-01 release 600 "$home/reader-01.grant"
```

在可信 Harness 里将 stdio MCP 命令设为 `$world` 的绝对路径，参数依次为 `pilot`、`mcp`、工作区绝对路径和授权文件绝对路径。配置不展开 shell 变量时用真实路径。[独立 MCP 客户端](../experiments/pilot/README.md#用独立-mcp-客户端核对同一份登记)已验证查图、点名和按角色读取。服务是[本机 MCP 适配](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/examples/world/pilot/mcp.rs)，只把工具交给模型。不得让模型取得终端、授权文件或目录访问能力。不要把授权值写进指令或参数。文件独占创建，权限 0600。也可在相同本机模型已就绪时运行下列示例。运行后另在终端查记录。

```sh
python3 -B scripts/resource_assistant.py "$ws" "$home/reader-01.grant" \
  '请查 ClusterPilot 的当前发布版本，给出提交号和请求编号。' \
  --port 49573 --model qwen2.5-1.5b-local
"$world" pilot list "$ws"
"$world" pilot revoke "$ws" reader-01
```

| 授权 | 前台最多能做什么 |
|---|---|
| `view` | 查本项目登记和可见关系，含概览、全名、依赖路径、按页续查、维护分工与副本登记。禁止读版本 |
| `release` | 增加 `read_release`，普通请求按实际读取时的角色选择已授权的副本。已查证条件的任务固定核验时的发布对象。角色切到授权外即停 |
| `copy-102` | 增加 `read_copy`，只读登记号 102，角色变化不替换。先用 `list` 查真实编号 |
| `maintain` | 增加 `assign_self`，只允许将登记设备日常维护交给本人，不给版本读取权限 |
| `builder` | 限定项目与中继的局部读取及单条 `record_builder`。用于核对误记、缺证及纠错。不开放任意构建操作 |
| `learn` | 可查详情和多次调用 `write_knowledge`。仅维护 AI 整理的知识，无版本实读和分工登记权 |
| `recall` | 可查对象详情、Wiki、属性定义与值，禁止改图和实读版本 |
| `recall+release` 或 `recall+copy-102` | 在 `recall` 基础上分别增加按角色或固定登记号实读一次的能力。只有终端所有者可签发。前者如已调用 `inspect_registry`，派发前若发现发布对象已偏离最近一次核对，停止本次任务 |

一次授权可在期限内建立多次任务，每次任务至多发起一次版本读取。工具会话先用 `overview` 或 `resolve_name` 取得本任务引用。沿 `explore`、`dependency_route` 和 `dependencies` 查证，按 `next` 调 `resume`。用 `inspect_registry` 核对角色。用户明确排除发布副本时，点名读取另传 `exclude_release: true`。其登记核对编号不能当版本回执。读取可加 `dependency`，按实际副本核对登记路径。改图后旧引用立即失效。已读版本须将本任务回执的原始 `request` 传给 `finish`，`outcome` 取 `complete`。只有查询时可用 `lookup_only: true`。未完成用 `incomplete`，可选填工具列出的 `reason`。停止原因只记入执行轨迹，不作为资源判断依据。任务结束或引用过期后按新请求重新取证。

### 前台现在能查什么

以[本机 MCP 菜单](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/examples/world/pilot/mcp.rs)及[调用实现](../../node-rs/examples/world/pilot/session.rs)为准。`view` 在多副本样本提供下列 12 个查询和 `finish`。每次任务限在一个隔离项目及其可见资源内，按当前身份、有效期和版本取证。`builder` 只给前八个查询，图上只见项目、中继及二者的构建关系。指定只读副本 B 限定实际版本读取，仍能查同一项目内其他可见副本的登记。

| 工具 | 实际范围与边界 |
|---|---|
| `overview` | 上层可见对象，通常收起组员和项目副本，保留有特殊分工的对象。概念不在开场概览内。点名授权的副本另列为 `selected_copy`，限定变更维护分工时另给 `maintainable_device` |
| `search` | 按名称或别名做不分大小写的子串匹配，数字保留。可跨实体、集合、概念，在可见目录中找入口，不限当前节点周围 |
| `resolve_name` | 限指定类型，匹配完整名称或完整别名。可以传 `entity: "concept"` 查概念。同名仍可能多解 |
| `explore` | 从本任务已见对象沿入边或出边查一跳，可限制关系类型。`concept_of` 出边从实体到概念，入边从概念回到已有归属的实例。可以换点再查 |
| `dependencies` | 多跳查 `requires`、`has_copy`、`hosted_on`。`shared: true` 从资源反查使用方，从项目出发则先找资源再反查。只对承载机同时设 `shared` 和 `registered` 可直接列目标登记，返回的 `display_only` 引用仅供展示 |
| `dependency_route` | 核对两点间一条有向最短依赖路径。`reverse` 只改变核对起点。预算耗尽时保留未知，可换端或改用 `dependencies` |
| `resume` | 仅续 `explore` 或 `dependencies` 返回的 `next`。沿用同一任务和版本，一次性游标 |
| `relation` | 按本任务已见关系引用核对两端与方向。登记不能证明当前运行状态 |
| `owner` | 针对一个对象核对直接分工、默认分工及例外。冲突与未知单列 |
| `maintained_by` | 从维护人或团队反查，逐项核对，最多 64 项。有未知或截断时不能报完整名单 |
| `verify_fact` | 本机多副本试点。传本任务的 `project` 和 `device` 引用，`topic=owner` 查承载机维护人，`topic=builder` 查中继当前构建登记。返回来源、版本、观测秒、核验编号与值，`null` 保留未知。单份真实工作树和仅能登记构建的身份没有这个工具 |
| `inspect_registry` | 用项目引用查目标端当前全部副本登记、发布角色和可读标记。能看到尚未入图的副本。检查 `usage.status`、目标和版本，至多三条用法仅供参考。核对编号不能充当读版本的回执 |

**读多大。** [内核](../../node-rs/src/cognition/query.rs)按对象编号遍历可见目录，名称检索可能查看许多行。前三个工具每页最多 64 个对象。`learn` 和三种 `recall` 授权可把返回的 `after` 传给原工具继续查，同名仍需核对。旧身份菜单不变。返回 `truncated: true` 时不能断定唯一或完整。关系遍历每次预算为扫描 2,048 项、输出 16 条关系，路径中段可以省略。16 是返回量，不限制为 16 跳。每个任务最多 128 次非结束调用。实读须另获 `read_copy` 或 `read_release` 授权。

**三个入口的差别。** [本机示例助手](../../scripts/resource_assistant.py)先取概览，程序按中文表达和已知名称挑选动作，必要时核对全名或登记，模型最多选九轮。模型不能随意调用上述全部工具。[开发页](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/ui/cognition/dialogs.js)的「查找概念」空输入只列概念，输入文字后先取最多 80 项混合结果再筛概念，可能遗漏后面的命中。内核另有按网分层、候选筛选、影响分析和模式发现能力。MCP 仅在独立知识权限下开放 `details`，不提供正文搜索、原始证据或向量搜索。

**哪些知识会留下。** 两份副本的隔离[资源任务](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/examples/world/pilot/catalog.rs)初建时预置「设备」「版本库」等样本。网页助手只有查询和获准实读。外接助手分别取得 `maintain` 或 `builder` 后，能直接写对应的一条分工，单任务最多改一次。独立的 `learn` 可以多次组织知识。查到新副本时，[后台补录的内容](results.md#补录一个副本会同步增加抽象网成员吗)与[旧的双网整理试验](../architecture/resource-model.md#双网怎样按变化整理)分开看。

### 自主组织工具

所有者在独立本机认知工作区使用上述 `pilot grant` 和 `pilot mcp`。为前台签发 `learn`，为后任另签 `recall` 或带指定读取权的组合，不转交上一份授权。工具按[本机菜单](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/examples/world/pilot/mcp.rs)动态列出。旧的网页助手、管理员和 `builder` 不会自动获得新权限。项目内原有完整拓扑读权能看到新对象的名称与边。Wiki 与属性需要额外授权，本机试点按整个项目授予，不能用于跨团队保密分区。

| 请求 | 如何使用 |
|---|---|
| 先查已有对象 | `resolve_name` 支持自定实体类型。`details(object)` 返回该对象说明、字段、定义、归属和冲突。`source: agent` 表明由助手整理。`unknown` 或 `conflict` 为真时保留未知。`explore` 可以用 `predicate` 限制自定义关系，和 `kind` 二选一 |
| 写入 | `write_knowledge(evidence,changes)` 给出短来源和理由。每批 1 至 32 项，可多次提交。`entity`、`group`、`concept` 用 `$` 开头的临时名，同批可跨项引用。旧对象只传本任务工具给的引用。整批通过才落库，旧引用与游标立即失效。用 `refs` 中的新引用读回 |
| 组织与修正 | `note` 留说明，`attribute` 留具体值，`define` 定义属性。`rename` 更正 AI 创建的对象名，省略 `aliases` 沿用原别名，传列表则替换。`relate` 表达同一张网内的自定义联系，`member` 表达自建集合成员，`concept_of` 由实体指向概念。`unlink`、`clear_note`、`clear_attribute` 撤回 AI 整理的对应内容。新概念的 `basis` 记录 2 至 32 个不同的实体引用，归属另写。见[归纳与归属](../architecture/resource-model.md#ai-自行组织的知识) |
| 核对 | `finish` 后由独立复核身份检查本次改动。用 `pilot log DIR TASK` 读 `entry.review.knowledge`。`paired` 核对两份日志，`current` 和 `superseded` 区分当前与后来的改动，`concepts` 是归纳依据。`missing_evidence` 保留为缺独立证据。复查用 `pilot review DIR TASK` |
| 可选 Pi | 对尚未核实的新概念，从管理员记录取得概念号。所有者执行 `pilot explain DIR TASK LOCAL_PORT MODEL CONCEPT_ID`，使用本机治理进程。只发名称、理由、样本总数及至多八个样本的名称、类型与当前归属状态。只可留下一条待查问题或等待。用 `pilot log` 看 `concept_notes`。不传任务全文，不执行资源操作，不自动连边。同版本已有结论可复用 |

终端运行[可复现实验](../experiments/README.md#自主组织和条件读取)。[授权入口](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/kernel.rs)保留普通策略只读，只有[专用事务](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/knowledge.rs)允许写入。不能用通用工具更改业务登记、责任、授权、观测和回执。AI 整理的内容不能覆盖人工登记或移除。写入有效不代表判断已核实。

### 查看和演化工作区

- 在所有者终端用 `"$world" pilot log "$ws" TASK` 看两份日志和复核结果，`"$world" pilot receipt "$ws" REQUEST` 对原始回执。替换示例中的大写编号。任务编号与每次目标调用编号用途不同。进程突然消失时，下次 `serve`、`mcp` 或 `pilot drain "$ws"` 只收尾已失去进程锁的任务。若复核未存成，按任务执行 `pilot review "$ws" TASK`。
- 在**隔离库**里用 `pilot switch "$ws" 102` 改发布角色。用 `pilot turnover "$ws" 101` 模拟同一台设备换代，整机副本旧读取授权失效。用 `pilot add "$ws" COPY.json` 登记一个新的本机副本，文件只给 `name` 和规范的绝对目录 `path`。核对副本登记后后台只补证实的副本、项目与承载关系。新副本须另获授权。所有者重开页面可获得当前目录的新授权。
- 要试“如果「雾岛机」现在仍由运维团队维护，读取「雾岛展览」当前发布副本的 Git 版本”，用[隔离样本和本机助手](../experiments/benchmark/grounding/README.md#本机验证)。终端所有者可用 `pilot checks "$ws" owner` 或 `pilot checks "$ws" builder` 找最近八次单关系核验，再按 `pilot log "$ws" TASK` 查原始轨迹和派发。核验后发生角色切换或构建登记换版，不能沿用旧决定。下一轮先换陌生项目，复测[缺证与默认例外](results.md#事实日志与局部核验)。
- 用 `pilot builder "$ws" yes`、`no` 或 `unknown` 更新独立的构建职责登记。缺证不清除关系。新依据优先复核最近未明修改，已确认分工发生变化则另记任务。同来源版本可排定同秒的先后，同版本矛盾保留争议。确有未核实的构建职责时，可在准备好 `pi/governance` 依赖后显式调用 `pilot explain "$ws" TASK LOCAL_PORT MODEL`，只让本机治理 Pi 选择补查来源。结论与[实际限制](../experiments/pilot/README.md#后台复核能做什么)分开核对。
- 复建多副本隔离对照时参考[样本清单](../../scripts/resource_pilot.sh)，用 `pilot init NEW_WORKSPACE MANIFEST.json` 指定一个项目、一个承载设备、一个中继、一项共同依赖、2 至 32 个不同 Git 目录和唯一的发布角色。仅用独立副本，必须有独立的 `.git` 目录。清单中的共同依赖会登记给所有初始副本，需事先核实。不要用它指向生产路径。以 `pilot serve NEW_WORKSPACE 0` 启动。上述命令省略的可执行文件前缀均为 `"$world"`。

## 启动双网工作区

单独复查图时运行[双网回放](acceptance.md#双网工作区回放)，核对[全景与分层三维回放](results.md#全景与分层三维回放)和[本机治理的实测与未完成项](results.md#双网工作区与本机治理)。[本机宿主](../../node-rs/examples/cognition_world.rs)与[用户展示与交互页的开发版](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/ui/cognition/app.js)独立于已发布页面和旧 Pi 扩展。开发 Agent 只在本机运行，不需要设备引导凭据。

在已装好项目依赖及 Python 3.9 或更高版本的 macOS 上，可双击[预览.command](../../ui/cognition/预览.command)，先打开[全景](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/frontend/figures/cognition-atlas-2026-12-20.jpg)。点「立体」看按登记分开的点群，再点「查看周围」，拖动核对两台渲染机的前后位置。详见[从全景进入局部](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/frontend/resource-graph.md#从全景进入局部)。终端执行 `ui/cognition/预览.command --no-open` 时按[开发版入口](#在-mac-上试用)选择一次性文件或普通地址。图数据来自临时演示，实验室独立读取已有档案。也可按下列命令分别构建和运行。

```sh
node ui/cognition/build.mjs
cargo build --locked --manifest-path node-rs/Cargo.toml --example cognition_world
world="$PWD/node-rs/target/debug/examples/cognition_world"
"$world" demo
node tests/check_cognition.cjs
"$world" serve 0
```

浏览器脚本会自行启动和关闭隔离的临时服务，手动预览可以跳过这一步。直接运行 `serve` 时，打开不带参数的回环地址进入东京机 21。若从预览脚本进入，可在全景查找「东京机 21」再点「查看周围」。切换直连和四跳，核对工作室官网、两份副本、页面服务和内容库。打开「属性」检查缺值，再从抽象网的「服务器」反查五台设备。回到东京机 21，预览移交、确认、查看记录、撤销。打开「分层管理」增加一个位置，确认列表仍只有一个对象。按 Ctrl+C 正常关闭后清理演示库。样例使用预先给定的工作室词表和登记，启动页面不调用模型。

在 `serve` 打印的地址末尾加下列参数，或在页面点「示例」。[操作说明](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/frontend/resource-graph.md#按问题生成画面)和[本轮实测](results.md#双网映射与查询投影)区分三维层、二维概念、投影和已存事实。宿主启动时载入整份页面，修改前端后须重新构建并重启演示。

| 临时样本入口 | 核对重点 |
| --- | --- |
| `?view=atlas`、`?view=atlas&layout=sphere`、`?view=atlas&layout=layers` | 分别打开平面、完整球体、分层展开。选中素材库，拖到 40% 看[半球剖面](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/frontend/resource-graph.md#从全景进入局部)，点「只看直连」核对服务、项目和设备 |
| `?view=studio` | 直接进入素材库的[局部透视模型](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/frontend/figures/cognition-studio-devices-2026-12-22.jpg)，核对渲染服务所在的两台机器，隐藏某一层，再缩小返回全景 |
| `?view=mapping` 或 `?view=concept` | 立体物件与概念的映射，或抽象网上的反向定位 |
| `?view=patterns` | [发现共性](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/frontend/resource-graph.md#从抽象网发现共性)。点「客户审片」与「素材库」之间的连线，推演忽略 #1005，再恢复原图 |
| `?example=impact&view=mapping` | 从东京机 21 回查官网，核对两条路径和未查全的范围 |
| `?example=dependencies` | 从财务对账往下找两台机器，试按设备重排 |
| `?example=shared&layout=flow` | 同一订单库由两个业务共用 |
| `?example=route&layout=flow` | 官网到东京机 21 的单向最短路径 |

本机资源任务和持久工作区也支持表中的三种全景地址。保留本次启动链接的片段，在 `#` 前加入全景参数。页面按本工作区的登记和权限打开，不载入工作室样本。不加参数启动资源任务时，仍先显示任务面板。按[本机资源任务入口](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/frontend/resource-graph.md#本机资源任务入口)核对副本所在设备和读取目标。

### 新建可保留的工作区

```sh
world="$PWD/node-rs/target/debug/examples/cognition_world"
parent="$(mktemp -d)"
workspace="$parent/world"
"$world" create "$workspace"
"$world" sample | "$world" ingest "$workspace"
printf '%s\n' '{"read":{"op":"search","term":"东京机","limit":8}}' | "$world" query "$workspace"
"$world" open "$workspace" 0
```

选择长期目录时将 `workspace` 换成自己控制的新目录。不要传入现有节点数据库。终端展示的完整链接带本次进程的临时访问凭据，私下打开，勿发给他人、勿写入验收记录。关闭后在同一目录重跑 `open` 取新链接。页面使用本机工作区的受信编辑身份，限改层级与对象位置，不能上传资料、配置模型或给设备下指令。页面修改立即落库。另一个进程改变图后，点击「同步内核」重新取当前版本。终端 `query` 为只读身份，不能用页面的引用或授权。

### 用本机模型整理

```sh
npm ci --ignore-scripts --prefix pi/governance
npm test --prefix pi/governance
# 由宿主指定本机兼容服务的端口及已装载模型标识
"$world" govern "$workspace" "$LOCAL_PORT" "$LOCAL_MODEL"
```

[Pi 治理进程](../../pi/governance/curate.mjs)通过回环地址 `127.0.0.1` 上的 `/v1/chat/completions` 取流式结构化回复。使用兼容 JSON Schema 的本机服务和本机模型，先核实服务不会转发资料。仓库不携带模型权重，不读取外部 API 密钥。生产资料需要独立授权。两段治理提示直接从[资源模型](../architecture/resource-model.md#内置治理-pi-基础提示词草案)加载。

新登记到达时可用 `"$world" cycle "$workspace" "$LOCAL_PORT" "$LOCAL_MODEL" < inventory.json` 顺序登记和整理。若后半段失败，前半段的有效登记已落库，修复模型服务后重跑 `govern`。一次输入为一个不超过 8 MiB 的 JSON 对象，字段与[样本生成器](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/examples/world/fixture.rs)一致。来源序号递增，`observed` 与 `until` 用 Unix 秒。单个资产本次提供的属性清单替换其分类线索，读数明确为空时传 `null`。省略一项资产不表示它已下线。如有独立类别声明，用 `categories` 传递。[省略、替换与撤回](../architecture/resource-model.md#双网怎样按变化整理)含义不同。普通 `sample` 只提供字段线索，不能仅凭五个设备都有月费就把它们归为月租资源。模型不参与普通查询。

## 已确认的设计

- **目的。** 让个人、OPC、小团队和小企业换一个助手也能认清资源、选对对象、按授权办事。用户只提设想时，AI 仍要从底层设备、服务和副本查到执行条件。见[愿景](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/product/vision.md)和[已确认的取舍](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/product/roadmap.md#认知框架阶段小结)。
- **两张网。** 实体网允许分层、跨层直连和多重放置。抽象网先按一个平面组织概念。跨网用实体归属概念，允许多对多，继承字段定义，实际值各自维护。集合负责组织成员。用户展示与交互页的三维坐标不参与身份或授权。见[双网设计](../architecture/cognition-kernel.md#实体网与抽象网)。
- **抽象网演化。** [认知演化图](../architecture/resource-model.md#认知怎样生长和精简)是长期目标。演示已有两个预设概念，另可从原始关系[发现共性](#接手抽象网)。程序能汇总显式用途，治理 Pi 可受限解释。Wiki 提炼和精简仍待验证，FCA 暂缓。
- **按问题展开。** 首次看获准概览，保留独立对象和关键例外。已知对象直接沿线索走，必要时可深查。普通特征可以只作属性或说明。影响决策的概括要能下查依据，未知与冲突要保留。已发现风险和是否查全分别回答。见[探索尺度](../architecture/resource-model.md#外部-ai-探索资源的三个尺度)。
- **谁维护。** 前台助手有权直接改图，当前指令有关键歧义时才问用户。后台按任务对照改图日志、执行轨迹和独立事实，程序先核对，语义整理留给治理 Pi。日常缺项等新证据，不让用户维护审核队列。见[局部复核](../architecture/resource-model.md#任务结束后如何对照两份日志)。

## 工作从哪里接

[五块实施顺序](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/product/roadmap.md#认知引擎实施顺序)中的程序部分已有样本。[选型依据](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/architecture/references.md#认知内核的存储取舍)解释为什么从轻量本地实现起步。SQLite 主库配自研双向 CSR，A 默认在内存查，B 经 `checkpoint` 生成只读映射快照后启用。这里的 A、B 是索引方式，文档中承担管理职责的机器 A 是另一个概念。

| 要核对的问题 | 从哪里看 | 容易误解的边界 |
| --- | --- | --- |
| 事实在哪里，改图后怎样重开 | [主库与增量](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/storage.rs) · [快照](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/snapshot.rs) · [存储测试](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/tests.rs) | 主库是恢复依据。快照可以重建。切勿把内存索引、演示库或快照当作完整备份 |
| 一个对象如何跨层、跨网 | [类型与规则](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/model.rs) · [层级](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/levels.rs) · [局部投影](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/projection.rs) · [查询](../../node-rs/src/cognition/query.rs) | `plane` 取本页投影，`explore` 逐步展开，`route` 查已知两端之间的最短路径。具体限制见[调用边界](../architecture/cognition-formalism.md#内核调用边界) |
| 全景、三维局部和查询投影怎样切换 | [分页](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/atlas.rs) · [点图](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/ui/cognition/network.js) · [布局](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/ui/cognition/layout.js) · [分层](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/ui/cognition/strata.js) · [局部模型](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/ui/cognition/space.js) · [切换](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/ui/cognition/canvas.js) · [投影](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/ui/cognition/projection.js) | `atlas` 给人按页看全景。助手从受限概览或指定对象起查。画面省略的关系仍需查证，位置变化不等于事实变化。见[回放](results.md#全景与分层三维回放) |
| 新助手能读写什么 | [JSON 入口](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/tool.rs) · [授权与提交](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/kernel.rs) | 本地接口是 `stamp`、`levels`、`atlas`、`project`、`read`、`map`、`patterns`、`patterns_without`、`preview`、`simulate`、`apply`。宿主绑定身份、时钟和任务。演示身份可写。[资源任务助手](#本机资源任务)用独立授权和专用工具 |
| 改错、漏改与重复回执 | [日志与复核](../../node-rs/src/cognition/journal.rs) · [场景测试](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/scenarios.rs) | 已有按任务复核和有限规则的纠正。治理 Pi 的[提示词草案](../architecture/resource-model.md#内置治理-pi-基础提示词草案)与这里的开发交接提示词用途不同 |
| 怎样交给目标执行 | [副本预检](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/handoff.rs) · [本机目标](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/examples/world/pilot/target.rs) · [任务与复核](../../node-rs/examples/world/pilot/session.rs) | 本机私有管道已打通，跨机使用的[原有读取服务](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/architecture/access.md#已登记项目的版本读取)仍需单独接入 |

## 接手抽象网

用户问「迁移订单库之前还要找谁核对？」先用[工作区演示](#启动双网工作区)打开 `?view=patterns`。核对两组原始依赖，切到服务、推演忽略一条关系、恢复后查使用方。再从独立空工作区重放，验证没有预设概念也能找到这两种结构。所有命令只用于本机合成资料。仓库根目录执行下列命令，先按上文构建工作区和页面。

```sh
cargo test --locked --manifest-path node-rs/Cargo.toml --example cognition_world -- --nocapture
cargo test --locked --manifest-path node-rs/Cargo.toml --lib pattern_scenarios
COGNITION_PATTERNS_ONLY=1 node tests/check_cognition.cjs
world="$PWD/node-rs/target/debug/examples/cognition_world"
parent="$(mktemp -d)"
workspace="$parent/world"
"$world" create "$workspace"
"$world" pattern-sample | "$world" ingest "$workspace"
"$world" patterns "$workspace"
"$world" patterns "$workspace" 53 105 106
printf '%s\n' '{"read":{"op":"search","term":"素材库","limit":4}}' | "$world" query "$workspace" migration
"$world" usage "$workspace" migration migration missing
```

`ingest` 或 `cycle` 在含关系的登记生效后附带 `discovery`。摘要失败时返回 `available=false`，已经提交的登记保留。`patterns` 省略编号由 `reviewer` 取最近改线的端点，检查 `scope_truncated`。指定编号改用 `viewer`，只读给出的中心和它们的直接邻居。两次都应返回两种结构、八条引用。命令各自重开数据库，进程内缓存效果用上面的 Rust 示例检查。`query` 的任务名由宿主指定，省略时统一为 `local`。`usage` 由 `reviewer` 汇总指定的 `viewer` 任务。两次传入同一个任务只计一次，搜索没有使用概念，`missing` 应列为未知。两个正例见[内核测试](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/pattern_scenarios.rs)。

**仅在已备妥[本机模型](#用本机模型整理)时**，用 `"$world" interpret "$workspace" "$LOCAL_PORT" "$LOCAL_MODEL" 53 105 106` 复验受限解释。省略中心时沿用近期范围。每次最多调用四次，只记建议。同一份证据立即重跑应复用记录。先核对 `calls`、`reused`、`pending` 和 `usage`，再看建议能否帮助下一次查询。更换模型做对照时要用新工作区，避免重用上一轮的复核记录。`govern` 和 `cycle` 不包含这次显式解释。

**三组只读对照已完成。** 核对[迁库实验](../experiments/front-agent/README.md)与[工具说明的对照](../experiments/README.md#哪些做法有实验依据)。未看到给每题都附加 Pi 解释的稳定收益。保留语义短说明及按需查证。

## 前台 Agent 只读接入

**以下用于重放早期对照。** [首次实验](../experiments/front-agent/README.md)已完成，真正接入资源请改用[本机资源任务](#本机资源任务)的 MCP 入口。

| 谁 | 负责什么 | 从哪里核对 |
| --- | --- | --- |
| 开发 Agent | 在本机准备两份隔离的合成登记，接入用户选定的 Harness，记录结果 | [交付范围](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/delivery/mvp.md#资源管理首个试点)与[验收判据](acceptance.md#陌生项目的助手对照) |
| 受信宿主 | 固定工作区、调用者、任务编号、时钟和预算。只把当前授权的只读工具交给助手 | [受控入口](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/tool.rs)、[调用边界](../architecture/cognition-formalism.md#内核调用边界)与[身份授权](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/architecture/system.md#外部-agent-从哪里接入) |
| 被测前台助手 | 从新会话独立决定先查什么、如何沿图补查，说明依据、范围与未知项 | 宿主记录实际工具请求、返回引用与最终回答，和 Rust 回放分开核对 |

### 准备两份独立登记

在仓库根目录先构建 `cognition_world`。下面的命令用现有 Node.js 生成与[第三组场景](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/pattern_scenarios.rs)相同的关系，给对象加了中文名。练习库用于提取结构，验收库只放新项目。样本登记时限一小时，重做试验时可以重新建库。只让被测助手通过受控工具查验收库，建库命令、编号和判据留给开发 Agent。

```sh
world="$PWD/node-rs/target/debug/examples/cognition_world"
trial="$(mktemp -d)"
"$world" create "$trial/examples"
"$world" pattern-sample | "$world" ingest "$trial/examples"
"$world" patterns "$trial/examples" 53 105 106 > "$trial/shapes.json"

"$world" create "$trial/target"
node <<'JS' | "$world" ingest "$trial/target"
const assets = [
  [21,"project","春季画册"], [22,"project","展厅预览"], [23,"database","归档库"],
  [24,"replica","内审副本"], [25,"project","刊物排版"], [26,"project","门店盘点"],
  [27,"database","库存库"], [28,"service","格式转换"]
].map(([id,kind,name]) => ({id,kind,name}))
const links = [
  [31,21,"requires",23], [32,22,"requires",23], [33,25,"has_copy",24],
  [34,24,"requires",23], [35,26,"requires",27], [36,28,"requires",23]
].map(([id,source,kind,target]) => ({id,type:"link",source,kind,target,until:null}))
const observed = Math.floor(Date.now()/1000)
console.log(JSON.stringify({source:"独立项目登记",sequence:1,observed,until:observed+3600,assets,links}))
JS
printf '%s\n' '"stamp"' | "$world" query "$trial/target" fixture-check
printf '%s\n' '{"read":{"op":"search","term":"归档库","limit":4}}' | "$world" query "$trial/target" fixture-check
```

**适配顺序。** 先运行 `"$world" query "$trial/target" migration-a`。标准输入每行一个 JSON 请求，标准输出每行一份回复。首行可发 `"stamp"`，随后发 `{"read":{"op":"search","term":"归档库","limit":4}}`。引用取当前回复的 `at` 和选中节点的 `id`，不同工作区或主体间不能互用。一次任务保持一个进程，便于沿用游标。新一轮分配新任务号。查询进程由宿主启动，不把终端或数据库路径交给被测助手。

- 适配器先开放定位、按方向展开与续查、依赖和单条关系核对。宿主按任务提供同一组工具，不能提前替助手选定查询路径。每次限制扫描和返回量，保留截断与未知。遇到 `stale` 或 `denied` 停用旧引用，按当前身份重新核对。
- `query` 使用开发用的 `viewer`，在本机样本内可见完整拓扑。受限身份试验需由宿主用独立的 `Policy::reader` 和 `Context` 调用 `Kernel::dispatch`，或者给演示宿主增加独立受限身份。只做本机合成试验，无需把通用写入口、治理工具、整份审计日志或网页凭据交给助手。
- `shapes.json` 仅供宿主选择可披露的结构。跨样本只传 `shape` 中的类型、方向和关系，不能把另一工作区的对象、证据、授权或结论搬进来。可选的治理说明取自练习库的 `interpret`，另存原始回答用于比较。没有可用解释时如实记录。
- 改换模型或 Harness 时重新确认授权、资料去向与独立身份。将实验留在 [docs/experiments](../experiments/README.md)，主线文档只链接结论。

## 建议的下一次验证

**先验证能否留下有用的新知识。** 从[输出上限对照](../experiments/growth/headroom-01/summary.json)和[读错例外](../experiments/growth/comparison.md)选择失败样本，另备未见说法，换一个已获准的模型复查。用同一个工作区和不同任务身份，先添加一个新实例，再提供若干确有共性和几项例外的观察。由前台自己选择留下什么，允许不建概念。核对真实写入、更正、两份日志、后台复查、重启后的可见性以及另一位助手的任务结果。独立登记和实读回执仍由原来的服务负责。见[本机补录样本](results.md#补录一个副本会同步增加抽象网成员吗)。

**资源执行方面另行验证。**

用户问「这个项目的发布副本现在是什么版本，上次预览用了哪次提交，线上正在跑哪版？」先复核[本轮结果与边界](results.md#本机资源任务与新助手接手)。已有工具能实读本机副本的 HEAD。后两问需要独立的构建输入和运行采样，没有依据就明确说明。隔离样本的发布角色不代表线上部署。

1. 所有者指定新项目、独立副本、调用者、可用动作与期限。没有新增授权时用另一份合成登记。给未参与调试的新助手一套独立 Harness，通过 [stdio MCP](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/examples/world/pilot/mcp.rs) 查图和读取，记录是否需要提示、实际调用和最终答复。
2. 先验证按角色选定和点名固定、同一提交、撤权、换代、不应执行的请求。另用独立的写入授权，移交维护方或故意写错职责。改变独立登记后，核对两份日志和下一位获准助手的答案。不要把上一个助手的旧会话交给它。
3. 在[测试实验室](../experiments/benchmark/README.md#修改前后怎么比)保存新批次。正确交付、错读、漏读、保留未知和中断分开记。先看任务完成和实际目标，再看成本。按[验收标准](acceptance.md#资源管理试点验收)注明仍未覆盖的权限和来源。生产中枢、异机服务、常驻治理和正式页面需另行验证。

## 新窗口提示词

以下交给开发 Agent。前台助手只看本次用户问题、获准工具和实际返回。

```text
请在 ClusterPilot 接手本机资源任务 MVP。用户已指定本项目主工作树作为第一份真实项目。线上已有登记，开发版独立运行。先看 git status、AGENTS.md、README.md、docs/delivery/cognition-handoff.md 的「查看真实工作树」和「本机资源任务」、docs/experiments/self-project/README.md 及 docs/delivery/acceptance.md 的「资源管理试点验收」。保留并行窗口改动，先检查内核、示例、前端和实验原件是否齐全。

先运行 python3 -B docs/experiments/pilot/audit.py，再按交接复建本机入口。已能从获准 Git 副本真实读版本、按回执交付、用独立身份改图、按两份日志和当前登记复核并让新会话接手。带模型入口是受限中文助手。对照自由调用的已有失败，别把工具完成计作用户已得到答复。中断记失败，不自动重发或补答。

按 docs/product/roadmap.md 的「自主组织与检索实验」和 docs/delivery/acceptance.md 的「自主组织与新助手接手」继续。先运行 python3 -B docs/experiments/growth/audit.py，读本页「自主组织工具」和 docs/delivery/results.md 中的「自主组织和条件读取」。前台已能独立写入，后台按任务复核。下一步验证后任怎样区分有权限、条件成立和缺依据，尤其是撤销、同名和例外。不要预设分类答案。单例补录、已有概念复用、多实例归纳分开测试。语义搜索和查询预算后续另测。不要把答案、核对脚本、整张图、所有者的命令行或凭据交给被测助手。结果和失败单独归档，先核对准确性和实际交付，再看工具数、耗时与 Token。

没有外部 Harness 或新项目授权时先做隔离样本，记录未测条件。不要使用真实设备、部署、借用管理 Pi 或引导凭据。新增难题和复测按 docs/experiments/benchmark/README.md 归档。
```
