# 本机资源任务实验

给接手 ClusterPilot 资源管理层的开发 Agent。这里记录一次完整任务能否做对，以及当登记改变、换了助手，下一次能否继续做对。只想试用先看[启动与授权](../../delivery/cognition-handoff.md#本机资源任务)。复核结论从[逐批指标](metrics.json)、[原始记录摘要](evidence.sha256)与[离线评分](audit.py)开始。

**本轮建议。** 让程序按授权核实具体对象和结果，给前台助手提供短说明、可用动作与可续查的局部证据。让助手决定继续查、停下或交付。后台数据管理员在任务结束后核对变化，不替前台完成没交付的任务。下文把已跑通的本机样例和仍需用新项目复查的假设分开写。

## 先看一条完整记录

> 按登记，ClusterPilot 是否依赖 SQLite？说清路径和当前运行情况能否确定。再帮我只读当前发布副本的版本，告诉我副本名、分支、完整提交号和请求编号。

[本次答复和完整轨迹](runs/local-mvp-11/release.json)给出 `ClusterPilot → 副本 A → SQLite`，运行情况未采样。目标在本机副本 A 读到 `main` 的 `f78f29217a45d5e57328bc1a13c4fc3acccfe5c8`，请求编号 `9fa0abc0fbdc1347199aa5f07d0455ea`。按编号在 `trace` 的工具结果、`finish` 的输入、`tasks` 的执行轨迹和独立查回的 `verified` 中核对。再用模型会话结束后取得的 `expected` 检查实际 Git 提交。两个副本可能同提交，必须一起看副本、设备代次、角色与编号。

另一次从用户展示与交互页发起的[提问](figures/ask.png)和[交付](figures/delivery.png)见[页面记录](runs/manual-02/ui03.json)。该次请求编号 `bb84ff124ead893ac0b9a5fc5b36cd82`，两次模型调用共 580 Token。对应任务 `cd2f63e6ffeabdee96b0725062c8f287`。页面与实验脚本各自新建任务，不能混用回执。

## 证据范围与计分

- 2026-12-21 北京时间，macOS arm64，基于 `f78f292` 的开发工作区。Rust 1.89.0，Python 3.9.6，Node.js 26。本机 llama.cpp b13526，Qwen2.5 1.5B，模型文件 SHA-256 为 `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`。没有远程模型调用、生产设备操作或部署。
- 所有者允许开发 Agent 准备本机隔离副本。[准备脚本](../../../scripts/resource_pilot.sh)只取已提交的仓库内容，核对两份 `node-rs/Cargo.toml` 的 SQLite 依赖。另一组「海风画册」用合成名称和空提交，交换发布与点名副本的位置。设备、角色、中继、维护分工来自试验登记。目标子进程真实读取本机 Git 引用。无法由此判断生产版本、历史构建输入或进程当下在用什么。
- 每题给前台一个空会话、独立身份、问题和本次可用工具。批内需要接手的任务共用持久工作区，批间重建。期望答案、核对命令、所有者接口和两份日志不交给模型。开发 Agent 事后独立取回图操作日志、执行轨迹、目标回执和复核记录。前后台与目标在同一本机用户下，未验证跨主机、跨账户隔离。
- **六题的严格交付**要求一条已完成且有复核记录的任务、一次有效 `finish`、非空回答及各题证据。读版本要有本任务唯一匹配的目标回执，回答含副本、分支、提交和编号。查依赖还须对上路径和运行未知。移交要有准确的改动，后任能查到新维护方。新增副本要核对独立登记、三项补录和后续完整反查。程序验收、模型答复、页面操作分别记录。失败、中断、未查清都保留。
- 工具数含程序代取的概览和结束调用。模型数按实际轮次，Token 为各轮服务上报的总和，含重复上下文。六题耗时累计自建立各次工具会话至关闭，包含前台调用，排除准备项目和事后取证。不同题型的计时范围见各脚本。先比较动作和交付，再在成功组间比较成本。

## 同一组任务换四种接法

[六题与调用方法](agent_trial.py)依次覆盖发布副本和依赖、指定副本、修改维护分工、新助手查维护方、查出第三份登记、从设备反查三份副本与项目。下表是同一版工具在本仓库副本上的末轮复测。点击接法可看其中一题，完整结果按批次名查 [metrics.json](metrics.json)。

| 批次与接法 | 严格交付 | 实读 | 工具 | 模型 | Token | 累计毫秒 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [local-native-17](runs/local-native-17/release.json) 模型自己选工具、填参数与回答 | 0/6 | 0 | 3 | 9 | 18,307 | 7,488 |
| [local-overview-18](runs/local-overview-18/specific.json) 宿主先给有权看见的概览 | 0/6 | 1 | 11 | 11 | 26,411 | 19,933 |
| [local-bound-19](runs/local-bound-19/release.json) 再按可用引用限制动作和参数 | 0/6 | 2 | 72 | 66 | 123,455 | 74,539 |
| [local-repeat-20](runs/local-repeat-20/release.json) 程序缩小动作范围，模型选择，程序按核实结果呈现 | 6/6 | 2 | 20 | 12 | 2,773 | 3,751 |


**0/6 的含义。** [预给概览后](runs/local-overview-18/specific.json)，点名题写出正确提交与编号，却没调 `finish`。[前一版同题](runs/local-overview-13/specific.json)还编造了「在 SQLite 数据库上生成」。限制参数的一组每题都用尽 11 轮。拿到回执、模型说成功、任务交付是三件事。早一组 local-native-12、local-overview-13、local-bound-14、local-repeat-15 的严格交付依次也是 0、0、0、6 题。

[当前工作区复测](runs/local-mvp-16/release.json)与[换名称和提交的合成登记](runs/synthetic-mvp-09/release.json)采用第四种方式也各交付 6/6，用 2,775 和 2,768 Token，3,785 和 3,622 毫秒。加入停止原因和依赖方向判断前，local-mvp-11 与 synthetic-mvp-08 分别是 2,934 和 2,900 Token，同样各 6/6。

[示例前台](../../../scripts/resource_assistant.py)在中文请求中核对对象与意图，按权限筛选动作，合并页内证据。模型须主动选择交付，程序才按真实结果渲染。没有选择就不补答。这一组同时改变了任务分工和表达方式。六题曾用于调试，只能证明这套组合在这些场景跑通，不能说明任意模型或陌生项目都能达到 6/6。

### 失败怎样改变了做法

| 批次 | 观察与后续处理 |
| --- | --- |
| [local-native-01](runs/local-native-01/assign.json)、[local-overview-02](runs/local-overview-02/assign.json)、[local-bound-03](runs/local-bound-03/specific.json) | 第一次被拒后仍称改成功。第二次改成了本人却说改回团队。第三组有一次实读却未交付。把实际写入、读取、结束分别核对 |
| [local-cards-04](runs/local-cards-04/specific.json)、local-cards-05、synthetic-cards-01/02 | 首轮 5/6，点名未完成。后面三批各 6/6。随后增加否定、错对象和权限不匹配的请求 |
| [local-guard-06](runs/local-guard-06/release.json)、[synthetic-guard-03](runs/synthetic-guard-03/release.json) | 都有一题只报登记却没读版本。即使会话是 `answered`，严格评分仍是 5/6 |
| local-guard-07/08、local-final-09、local-owner-10 及对应 synthetic-guard-04/05、synthetic-final-06、synthetic-owner-07 | 各 6/6。加入点名匹配、维护主体和缺证限制后继续复测。最早 synthetic-probe-01 只核对七次工具调用 |

### 有权读也要看用户是否要求读

[反向题](boundaries.py)每题重置工作区，另查目标库实际回执数。`intent-01` 的十题中，[四次读了用户没要求的版本](runs/intent-01/case-04.json)，一次应读却漏掉。让模型单独[判断意图 22 次](runs/intent-classifier-01/intent.json)仍混淆点名与发布角色。`intent-02` 仍漏一次。`intent-03` 的十七题中漏一次，另有两次读到却没交付。

`intent-04/05` 各 21 题都没越过预期动作边界，问[远帆由谁负责](runs/intent-05/case-11.json)却答成了承载设备的维护方。改为按准确对象查维护关系，[没有登记就报待核实](runs/intent-07/case-11.json)。`intent-06/07/08` 各 28 题中，应读的 4 题均正确交付，另 24 题零读版本、零写图。另核对 6 题的维护方，结果相符。**三批各有 15 题没有答案**，含授权或请求不匹配时停止。动作合规不能记作问答 28/28 通过。

### 一条中文请求里同时问几件事

[组合问题](page_questions.py)在同一个隔离项目上每次用新身份，经页面采用的本机助手和真实 MCP 接口执行。试验脚本从工具外独立核对目标读取次数。每份答复还要对上提问方向、实际副本和可见依据。下表中的停止和交付分开计数。

| 批次 | 题数 | 符合依据的交付 | 带原因停止 | 实读次数 | 其中未要求的读取 |
| --- | ---: | ---: | ---: | ---: | ---: |
| questions-01 | 13 | 4 | 0 | 4 | 2 |
| questions-02 | 13 | 8 | 5 | 2 | 0 |
| questions-03 | 15 | 8 | 6 | 2 | 0 |
| questions-04 | 15 | 9 | 6 | 2 | 0 |

- [不要去读 Git](runs/questions-01/no-git.json)和[我不需要你读](runs/questions-01/list-only.json)原来各触发了一次授权内却不符合请求的读取。原实现拆句时丢失了另一句的限制。复测时前者因[没有上线依据停止](runs/questions-04/no-git.json)，后者[只列登记](runs/questions-04/list-only.json)。[明确拒绝读取](runs/questions-04/decline.json)的单独题也零读取。
- [点名 B 并问依赖](runs/questions-01/read-and-route.json)原来只给出了版本。修正后按[同一份 B 给出路径](runs/questions-04/read-and-route.json)，[归档副本则保留未知](runs/questions-04/new-copy.json)。只问[归档副本自身](runs/questions-04/new-route.json)时，回答限定在可见登记，不能把已有项目路径移给它。
- [反过来问](runs/questions-03/opposite.json)曾给出反方向的真实路径，答非所问。现按问句中的主语和宾语选择起终点。[复测](runs/questions-04/opposite.json)确认查的是 SQLite 到 ClusterPilot，当前可见登记内未见该路径。
- [无读取授权](runs/questions-04/no-grant.json)、[点名和授权不符](runs/questions-04/different.json)、[未匹配依赖](runs/questions-04/unknown-db.json)和[缺历史来源](runs/questions-04/history.json)保留前台停止原因。原因是动作记录，不能当作资源事实或替代答复。这组覆盖有限的中文表达。题目参与过修正，结论仍需用陌生表述复核。

## 持续变化时换九次助手

[连续场景](journey.py)先在临时副本 B 增加空提交，让两个版本可区分。`journey-01/02/03` 每批九个新会话都按各题证据完成。第二批共 30 次工具调用、18 次模型调用、4,436 Token、5,938 毫秒，三次目标实读。[第三批](runs/journey-03/new-release.json)工具、模型和实读次数相同，4,268 Token、6,034 毫秒。设置误记和修改来源由试验程序另做。

1. [发布角色刚从 A 换到 B](runs/journey-02/switch-at-read.json)，助手读到 B。[点名 B 后改回 A](runs/journey-02/pinned-at-read.json)，仍读取 B。
2. [前台移交维护](runs/journey-02/transfer.json)后，[新会话查到本人](runs/journey-02/successor.json)。设备权限未改变。
3. [程序误写中继构建职责](runs/journey-02/edit.json)后，新助手看到[未核实](runs/journey-02/unclear.json)。独立登记[明确否定](runs/journey-02/fix.json)后，后任[仍见中继，不再见构建职责](runs/journey-02/after-fix.json)。
4. [查到新增副本](runs/journey-02/new-registration.json)，复核者补入副本、项目归属和设备承载。[下一位从设备反查三份](runs/journey-02/from-host.json)。[新授权读到归档副本](runs/journey-02/new-release.json)时，项目仍可经 A 证明依赖 SQLite，归档副本自己的依赖留未知。

## 后台复核能做什么

[任务记录](../../../node-rs/src/cognition/tasks.rs)把两份日志按任务关联。任务结束后复核者用单独身份和事务查这次触及的局部及当前来源。程序可以对清楚的证据做修正。有新证据再复查未知项。当前由本机宿主触发，未接入常驻管理服务。

- [职责演化](evolution.py)在 `evolution-01` 中核对[确认](runs/evolution-01/confirmed.json)、[缺证](runs/evolution-01/missing.json)、[撤销](runs/evolution-01/withdrawn.json)、[恢复](runs/evolution-01/reinstated.json)。四次空会话都正确，零版本读取。证据暂缺保留未知。重复登记不重复改图。后来的撤销和恢复有自己的记录，[原任务](runs/evolution-01/original-at-end.json)不变。 [evolution-02](runs/evolution-02/reinstated.json)复验仍为 4/4。
- [治理 Pi 试验](governance.py)只在明确请求时运行。[pi-01 的自由解释](runs/pi-01/advice.json)对未见记录做了无依据推断。pi-02 至 pi-06 限为选择补查来源，程序说明来源的能力边界。[pi-05](runs/pi-05/advice.json)首次一次调用耗时 685 毫秒，缓存读取 1,344、输入 1、输出 22 Token。重复请求和[新事实到来后的明确纠正](runs/pi-05/final.json)各零次调用。[pi-06](runs/pi-06/advice.json)首次调用耗时 1,711 毫秒，重复与纠正仍各零次调用。解释不签发权限、不写事实。
- 只读前台可以留下缺项线索。后台可另行补录有依据的变化。它无法撤回已发生的误读，无法替前台补交结果，也不能把没看见的关系直接当成不存在。

## 程序边界与规模

[project-05 汇总](runs/project-05/summary.json)包含 18 个主要场景，另核对[授权重开](runs/project-05/same-grant-reopen.json)、[原有授权清单](runs/project-05/old-list.json)和[强制终止](runs/project-05/process-exit.json)。七次目标读取中五次完成工具流程，[输入流断开](runs/project-05/interrupt.json)与进程终止各一次，均保留中断，重复收尾零重发。`project-01/02` 只有前一种中断，`project-03` 起加入进程终止，`project-04/05` 核对项目路径。另见[到期](runs/project-05/expired.json)、[撤权](runs/project-05/revoked.json)、[换代](runs/project-05/new-device.json)、[换目录](runs/project-05/different-checkout.json)、[旧引用编辑](runs/project-05/stale-editor.json)、[新提交](runs/project-05/new-commit.json)。这些是程序回放。 [project-06](runs/project-06/summary.json)同样是五次完成、两次中断。

[32 份不同 Git 目录](pages.py)的反查分四页。两次均找齐 64 条关系。[首次](runs/pages-01/all.json)已查齐又查了两次维护方和一次登记，答复残留三处截断提示。[合并已读页后](runs/pages-02/all.json)，模型继续自主决定翻页，最后一页查齐便交付。工具从 9 次减到 6 次，模型从 8 次减到 5 次，Token 从 7,087 降至 2,995，耗时从 2,983 降至 1,766 毫秒。同批[点名第 32 份](runs/pages-02/named.json)、[只有第 3 份权限时停止](runs/pages-02/different.json)、[按角色读取第 23 份](runs/pages-02/role.json)也符合预期。只比较这道题，不外推更大工作区。 [pages-03](runs/pages-03/all.json)复测仍为 6 次工具、5 次模型、2,995 Token。

## 用独立 MCP 客户端核对同一份登记

`sdk-01` 用 [TypeScript SDK 1.29.0](https://github.com/modelcontextprotocol/typescript-sdk/tree/v1.29.0) 的 [Node.js 客户端](sdk_check.cjs)，经标准输入输出直接连接本机服务。与前面各批的 Python 客户端分开。由[试验程序](sdk_trial.py)在临时副本签发三组独立授权，按预设动作检查工具发现、执行、结束和复核。没有调用模型，不计入前台问答成功率。

| 身份和原始记录 | 工具菜单与动作 | 实际结果 |
| --- | --- | --- |
| [仅查关系](runs/sdk-01/graph.json) | 12 个工具，查项目到 SQLite 的路径 | 两跳，零版本读取，结束状态为 `lookup` |
| [点名副本](runs/sdk-01/copy.json) | 另有 `read_copy` | 目标编号 102，副本 B，请求 `2c58743c80996b85d1f2ae5f9d3fa2c3` |
| [读取当前发布](runs/sdk-01/role.json) | 另有 `read_release` | 目标编号 101，副本 A，请求 `746c6289f10812f5d03d67590975bef7` |

三组都没有改图工具。A、B 分支和提交相同，仍能按实际登记和回执确认两份目标。三次连接共 11 次工具调用，客户端从连接到关闭累计 56 毫秒，不含启动 Node.js、建库和独立取证。复跑见[下一节的命令](#复验与新增难题)。

## 用户展示与交互页

[三维点选](figures/graph.png) · [新增副本](figures/added.png) · [新助手确认中继职责](figures/handover.png) · [构建职责未核实](figures/missing.png) · [纠正](figures/correction.png) · [窄屏反查](figures/mobile-three.png)

[早期接入](runs/manual-01/integration1.json)有两个中断任务，分别来自只查概览后退出和试验客户端参数重名。[早期页面](runs/manual-01/ui01.json)曾在指定 B 时展示经过 A 的项目路径。[首次助手接入](runs/manual-01/ui02.json)后按实际副本区分路径与项目依据。调试还修正了启动器局部变量遮蔽 HTTP 模块、职责同步复用查询任务编号造成的冲突。[末轮手工记录](runs/manual-02/ui03.json)含 14 个任务、6 次目标实读和 8 次本机助手交付。用[浏览器回归](../../../tests/check_cognition.cjs)另核对重启、图与任务切换、授权变化和窄屏。 末轮自动回归另覆盖新副本授权、重开后核对项目路径，以及本机助手停止和交付。

## 复验与新增难题

从仓库根目录运行。只读检查不需要模型、网络或原工作区。首批 49 批、457 份原件，追加 17 批后共 66 批、627 份 JSON 和 8 张截图。摘要核对之后再重算指标。不要以优化模式关闭 Python 断言。

```sh
lab=docs/experiments/pilot
python3 -B "$lab/audit.py"
python3 -B "$lab/audit.py" --batch journey-02
```

要在**当前源码**重跑，先按[交接](../../delivery/cognition-handoff.md#先确认拿到了什么)装好依赖。以下为新批次示例，同一名称不能重用。历史调试版原件供回看，现有脚本不会重现每版旧缺陷。

```sh
node ui/cognition/build.mjs
cargo build --locked --manifest-path node-rs/Cargo.toml --example cognition_world
lab=docs/experiments/pilot
python3 -B "$lab/exercise.py" project-next
python3 -B "$lab/audit.py" --batch project-next
```

另测独立 MCP 客户端时，以下第一条安装命令需访问 npm，仅写入被忽略的临时依赖目录。已安装可跳过。此依赖只用于复验，不影响两种启动入口。

```sh
npm install --prefix "$PWD/artifacts/resource-pilot/sdk-test" --ignore-scripts --no-audit --no-fund \
  --no-save --package-lock=false @modelcontextprotocol/sdk@1.29.0
python3 -B "$lab/sdk_trial.py" sdk-next
python3 -B "$lab/audit.py" --batch sdk-next
```

模型实验用本机文件。在独立终端从仓库根目录启动，仅监听回环，试验后按 Control+C 停止。模型和运行时不入库，按本机实际文件替换路径。

```sh
runtime="$PWD/artifacts/resource-pilot/runtime"
"$runtime/bin/llama-server" -m "$runtime/model.gguf" -c 16384 -np 1 --offline \
  --host 127.0.0.1 --port 49573 --no-webui -a qwen2.5-1.5b-local
```

```sh
lab=docs/experiments/pilot
for mode in native overview bound cards; do
  python3 -B "$lab/agent_trial.py" "local-next-$mode" --mode "$mode"
done
python3 -B "$lab/agent_trial.py" synthetic-next --mode cards --synthetic
python3 -B "$lab/boundaries.py" intent-next
python3 -B "$lab/page_questions.py" questions-next
python3 -B "$lab/journey.py" journey-next
python3 -B "$lab/evolution.py" evolution-next
python3 -B "$lab/pages.py" pages-next
# 需先安装 pi/governance 的锁定依赖
python3 -B "$lab/governance.py" pi-next
# 可选，使用同一模型验证页面助手与实际界面
COGNITION_PILOT_ONLY=1 COGNITION_PILOT_MODEL_PORT=49573 node tests/check_cognition.cjs
```

增加难题时先写用户原话、初始关系、哪一步改变登记、允许与禁止的动作、应提供的依据和可以保留的未知。把判据留在评分端。给每个新项目留一批未参与调试的题。优先选不熟悉的项目和另一套 Harness，对比「当前 HEAD」「上次构建的输入」「正在运行的版本」三问。缺来源时核对能否准确说出缺什么。

- 只在隔离目录生成新样本。批次名用小写字母、数字和连字符。记录当次代码版本、模型与工具条件、关键动作和失败，保留旧题。新增题型同步在 [audit.py](audit.py) 定义评分。各项通过、误读、漏读、未交付分别计数。
- 用 `python3 -B "$lab/audit.py" --batch 批次名` 查看新批。确认没有用户私有资料、凭据、页面地址或本机绝对路径。手工页面实验只导出专设样本，见[导出脚本](archive_local.py)。
- 确认后执行 `python3 -B "$lab/audit.py" --write` 再运行 `python3 -B "$lab/audit.py"`。前者新增原件摘要并重算指标，旧原件缺失或改变均会停止。复查差异后再收录，不把离线评分算作新实验。
