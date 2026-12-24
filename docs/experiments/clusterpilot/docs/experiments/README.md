# 认知引擎隔离实验结论与接手方向

开发 Agent 接手前台工具和后台复核时先读本页。各轮隔离实验都围绕一个问题展开。换一个没有旧会话的助手，它能否独立认清资源、用对获准的那一份，并把结果交给用户？

**首个真实项目。** 查 [ClusterPilot 本机和线上版本记录](self-project/README.md)。保留远程读取失败和本机两份实读回执。此轮独立于隔离模型对照和题库得分。

**更换记忆方式后能否适应数据库迁移。** 用[官方运行框架与五组对照](benchmark/official/README.md)核对真实 Rust 内核、程序复核和同模型对照。原始适配器成绩单列。

**数据库探索得分能否复现。** [公开榜首与本地逐题对比](benchmark/ascent/comparison.html)可切换四款模型、逐题重查、当前事实和成功范例。按[复跑说明](benchmark/ascent/README.md)核对正式单项、独立复验与三批新生成的数据，另看[同名类别引起的错误和修正](../delivery/results.md#数据库探索单项与公开榜首复核)。

**日志如何连到认知网络。** [六种交接方式](benchmark/grounding/README.md)沿用下一项的 24 题，另加三种 SQLite 查证方式、同秒撤回、本机助手与公开数据库对照。[切换模型看每次交付](benchmark/grounding/comparison.html)，再按[实测结论](../delivery/results.md#事实日志与局部核验)检查未知、例外和漏读。

**资源变化后怎样接手。** [原有网络、后台整理、再加局部核验三组对照](benchmark/refresh/README.md)核对移交维护人、撤销构建职责和切换发布副本。可[逐题看真实动作](benchmark/refresh/comparison.html)，另查[同秒冲突和实际效果](../delivery/results.md#环境变化后的三组交接)。

**比较四个 DeepSeek 版本。** 用[本地对照页](benchmark/transfer/comparison.html)查询全量记录、时效过滤、短交接和后台标注，另看 CL-Bench 数据库迁移前后表现。[实验协议与复核](benchmark/transfer/README.md)和[实际结果](../delivery/results.md#跨模型与公开基准)说明哪些分数能比较。

**换过助手，旧记忆还管用吗？** [跨会话记忆实验](benchmark/continuity.md)把 Anthropic、OpenAI 和公开题集的评估思路改成 12 对本地任务。查 [B01–24 的实际效果](../delivery/results.md#跨会话记忆实验)，区分没拿到资料、拿到却没读懂、判断正确但没交付依据。

**比较修改前后的表现。** [测试实验室](benchmark/README.md)收录 408 道可重跑的题和按轮归档的证据。管理员从[开发版右上角](../frontend/resource-graph.md#开发版测试实验室入口)或[本机独立入口](benchmark/测试实验室.command)查看题库、历次作答、关键异常与同题对照。题库与判据留在开发环境。不给用户展示与交互页、受测助手或后台治理 Pi 提供应试答案。

**前台按需查证并交付，程序当场核验，后台数据管理员在任务结束后修正共享认知。** [本机资源任务](pilot/README.md)已用本仓库的隔离 Git 副本走完一次完整过程。在[九个连续的新会话](pilot/README.md#持续变化时换九次助手)中，发布角色变了、分工移交了、登记补录了，后来的助手仍能核对依据。

[一次读取怎么做](#以一次版本读取为例) · [后台能修什么](#哪些问题交给数据管理员) · [关键对照](#哪些做法有实验依据) · [分轮证据与复验](#分轮证据与复验)

## 以一次版本读取为例

> 在用户展示与交互页选中「画册」后，用户问「它依赖图册库吗？再帮我读一下当前发布版本。只查，别发布。」

1. **先认准对象。** 前台沿用选中项目的引用，按类型和全名定位库。只取与问题有关的邻居。同名仍有歧义、会影响选择时才请用户指明。
2. **按问题取证。** 一条有效路径能证实登记依赖。没查完可从另一端或已见副本继续查，也可以改用可翻页的依赖查询。查完相关范围仍无路径，才能说「可见登记内未见」。如果问的是「现在还在用吗」，再核对运行记录和生效变更。
3. **当场核对读取。** 用户要的是当前发布版本，程序在执行时按登记确定唯一目标，目标端独立验权。前台核对回执里的项目、设备、副本和版本，分别交代两问的结果、依据与未知。用户若指定某一份，条件变化时也不能自行替换。
4. **尊重只读范围。** 这次前台不写图。若轨迹显示当前登记与图有出入，后台按自己的权限核实。用户另行授权改图的任务里，前台可直接改，程序校验并留痕，无需等后台逐项批准。

工具按问题组合。范围明确时让程序一次取齐需要的材料。下一步取决于刚查到的内容时，允许助手多次调用、换来源核实。每个工具就近说明关系含义、还缺什么和能否继续查，前台自行决定步骤。

## 哪些问题交给数据管理员

**核对新知识到底写入了哪里。** [三次只读会话](../delivery/results.md#补录一个副本会同步增加抽象网成员吗)分别查项目、概念和独立登记。按[本机开发交接](../delivery/cognition-handoff.md#本机资源任务)准备 `cognition_world` 示例后，从根目录运行 `python3 -B docs/experiments/growth/observe.py membership-02`。每次用新名字，[脚本](growth/observe.py)只建临时合成工作区，保存[逐次结果与复核日志](growth/membership-01.json)。这里验证工具和程序能提供哪些事实，不给模型规定组织方式，也不混入题库成绩。

沿用[两份日志与局部复核](../architecture/resource-model.md#任务结束后如何对照两份日志)。认知网络操作日志说明「图改了什么」，前台 Agent 执行轨迹说明「实际查了什么、做了什么」。**即使图没改，轨迹也可能暴露遗漏。** 中枢按任务核对重要变化及其附近的当前事实。程序能判定的直接处理，需要理解含义时再交给后台数据管理员（治理 Pi）。更正另留记录，原始日志保留，迟到的旧记录不能覆盖用户后来的决定。

| 看到的现象 | 应该怎么处理 |
|---|---|
| 香港这次只做中继，却被写成长期构建机 | 一次中继不能证明它从不构建。后台查独立服务登记，明确否定才撤回，确认则保留，过期或缺证就留未知。[四种条件共 12/12 符合预期](cognition/README.md#建图与后台复核)，实际修正由内核规则执行 |
| 分类没出现在答案里，或者经常被点开 | 看相关任务有没有使用机会、是否沿它核实了正确对象。正确和过时分类都展开了 8 次，随后命中目标分别为 [8 次和 0 次](resource-use/README.md#一条线索能帮忙即使答案里没有它)。优先核对出错的归属，不能凭频率或答案没提到就合并、删除 |
| 图和登记都对，助手却把方向查反、漏交结果或中断 | 在工具里讲清[换端时谁依赖谁保持不变](limits/README.md#放回完整任务说明还有用吗)。缺交或中断记失败，下次从头做。后台不替前台补答，也不因一次错误回答去改正确的图 |

用户平时只需看整理好的结果。日常缺项保留在相关对象上，有新证据再核实。意图有歧义或关键决定确实需要人判断时再询问。

## 自主组织和条件读取

用 `growth/` 下的[独立回放与复核脚本](growth/audit.py)检验「整理这段资料，以后别人能直接用吗」。所有者授权本机合成样本。开发 Agent 建临时 Git 副本和独立授权。前台只收本次问题、获准工具说明或其投影和局部返回。目标进程实读临时 Git 库，后台按任务复核，开发 Agent 查原件。禁止使用生产设备和真实私有资料。先读[结果与局限](../delivery/results.md#自主组织和条件读取)。

| 复核哪一件事 | 从哪里进入 |
|---|---|
| 改图和复核接口是否可用 | [程序回放](growth/replay.py)按固定步骤查两个副本，在同一工作区切换身份。前台由脚本驱动，只有显式指定 `--pi` 才调用本机治理模型。[10 个会话](growth/replay-01/summary.json)与[治理请求和复用记录](growth/replay-01/pi.json) |
| 换客户端能否沿用同一张图 | [Node 客户端](growth/interop.cjs)写入，[Python 客户端](growth/interop.py)用别名找回并更正，Node 两次用相同范围的新授权核对稿件。对照[四个会话](growth/interop-01/summary.json)与[原计划](growth/interop-01/plan.json)。均按固定步骤，无模型 |
| 同一任务里的登记修复会不会算到前台头上，发布目标中途换了会不会继续读 | [切换回放](growth/transitions.py)对照[原行为](growth/transitions-before/summary.json)、[修改后](growth/transitions-after/summary.json)和[最终复验](growth/transitions-final/summary.json)。只改临时登记。实际调用见各批 `observations.json` |
| 前台自己怎样记录材料，后任能否找回 | [同一套材料](growth/handoff.py)和七种试验。按顺序看[完整工具菜单](growth/native-01/summary.json)、[结构化生成](growth/structured-01/summary.json)、[自选原句或改图](growth/excerpt-01/summary.json)、[选择留存位置](growth/anchor-01/summary.json)、[聚焦对象](growth/focus-01/summary.json)、[原文取名和条件词](growth/witness-01/summary.json)、[单独核对条件句](growth/clause-01/summary.json)。最后一批只跑两组有条件读取的任务。每个目录的 `plan.json` 对照材料、`*-writer.json` 查写入、`*-reader.json` 查新助手、`*-action.json` 查动作。`answered` 只表示产生了答复，不代表内容正确 |
| 给自由写入的助手更多输出空间，能否解决交接失败 | [输出上限对照](growth/headroom.py)在每次写入的首轮用完全相同的输入，分别允许 450 和 1,536 Token，交替调换顺序。短组只生成，不执行，见 `first_only_control`。长组的工具请求按原流程执行。后任仍用 450。用[原计划](growth/headroom-01/plan.json)及各份原件复查，不能拿两组比较全程成功率。汇总的模型次数和 Token 只含实际任务分支，首轮对照的开销另记，任务耗时包括两边 |
| 工具和输入都正确时还会不会误读 | [24 题](growth/conditions.json)仅供管理员。用[独立脚本](growth/conditions.py)给项目挂上固定原句，每题 3 种方法各 3 轮，每次独立助手，从同一有效授权范围重新查登记。只有当前助手收到自己需要的问题和资料。看[预存计划](growth/conditions-01/plan.json)、[逐题评分](growth/conditions-01/summary.json)及同目录原件。与原来的 384 题独立，不合计通过率 |

**只核对原件**，在仓库根目录运行 `python3 -B docs/experiments/growth/audit.py`。检验每批文件摘要、来源脚本、调用次数、写入与回执，并离线重算条件题。直接查看[24 题逐轮对照](growth/comparison.md)，用 `python3 -B docs/experiments/growth/report.py` 重算表格。短答是否忠于原意需另读原件。只用标准库，无需模型。原始材料和每批结果独立保存，禁止覆盖。修改旧实验方法时另存新版本并保留原判据。

**重新跑一批**，按[本机交接](../delivery/cognition-handoff.md#本机资源任务)构建示例。需要模型时使用与[实验室相同的本机模型配置](benchmark/README.md#修改前后怎么比)，可用 `CLUSTERPILOT_LLAMA_SERVER` 和 `CLUSTERPILOT_MODEL_FILE` 指定绝对路径。`--pi` 另需 `npm ci --ignore-scripts --prefix pi/governance`。以下命令每次使用未占用的短名称。替换脚本名可以运行 `structured.py`、`excerpt.py`、`anchor.py`、`focus.py`、`witness.py` 或 `clause.py`。仓库不打包模型。

```sh
cargo build --locked --manifest-path node-rs/Cargo.toml --example cognition_world
python3 -B docs/experiments/growth/transitions.py transitions-10
python3 -B docs/experiments/growth/replay.py replay-10 --pi
python3 -B docs/experiments/growth/handoff.py native-10
python3 -B docs/experiments/growth/headroom.py headroom-10
python3 -B docs/experiments/growth/conditions.py conditions-10 --repeat 3
python3 -B docs/experiments/growth/audit.py
```

另测两个客户端交接时，按[独立客户端的安装方法](pilot/README.md#复验与新增难题)准备本机 TypeScript SDK 1.29.0，再从根目录运行 `python3 -B docs/experiments/growth/interop.py interop-10`。默认从 `artifacts/resource-pilot/sdk-test` 读取依赖，已有独立安装时可将 `CLUSTERPILOT_SDK_HOME` 设为包含 `node_modules` 的目录。只核对归档无需安装 SDK。

## 哪些做法有实验依据

| 建议 | 实际观察与边界 |
|---|---|
| 先分清是否要求现在执行，再核对目标、授权和回执 | [第三版 384 道回归题](../delivery/results.md#认知测试实验室)中，前台应交付 315 次，正确交付 288 次。201 次应停止的请求中仍有 75 次多读、30 次误改。增加意图选项后 T13 正确处理了取消，T23 却从停错原因变成实际改图。按题核对副作用，不能只比总分 |
| 稳定的项目、副本和设备关系入图，易变的用途按需核实 | [读取当前发布版本](limits/README.md#用户要读哪一份副本)时，应该读的 8 次中，先选副本再读成功 4 次，执行时按角色选成功 8 次。差在角色互换的 4 次。另有 16 次应当停止，两组均正确停止 |
| 把关系含义写在对应工具旁 | [两批迁库题](exploration/README.md#让助手知道经副本连接也算依赖)中，只给原图答对 21/32，附路径 30/32，解释「经副本也算间接依赖」32/32。[首次三组对照](front-agent/README.md#2026-12-21-实测结论)没显示每题都附治理解释有稳定收益。该对照只测了前台提示，没测事后纠错 |
| 同时保留多次自主查询和程序批量取证 | [允许远程助手从副本继续查](limits/README.md#让新助手自己决定要不要从副本查)后，实际查明从 18/48 增到 29/48。后者另有 16 次正确保留未知，3 次本可查明却没查明。另做[程序对照](limits/README.md#两端都没查完要再问一遍吗)，重复问两端查明 0/37，改用每页 8 或 16 条的依赖续查均为 37/37。更大图仍可能查不完 |
| 列全和排除要有范围依据 | [双网交集](limits/README.md#概念和实体各给出一个条件时)可先列全一侧，再核对另一条件。限 8 次读取时，程序边查边选完成 144/264，另有 51 份名单碰巧正确却无法排除遗漏。未查完须明确标出 |
| 先确保答对、答全，再比较成本 | [660 次逐项任务](limits/results.md#前台交付完整项目清单)中 605 次通过。[55 次失败](limits/results.md#清单任务的所有失败)里，22 次资料没取全，29 次取齐图和台账后超时，4 次没交齐路径。对[同题全对的 16 组迁库题](exploration/README.md#同一问题五种查法)，助手逐页查和程序一次取齐分别用了 354,799 和 51,934 Token |

**如何读这些数字。** 用户授权开发 Agent 在本机隔离工作区发起实验。宿主按前台请求读取合成登记、台账或临时副本，评分程序按轨迹与回执离线核对。[压力实验及两次补充](limits/README.md)共 18,198 个模型会话，包含单步题、重复和换序。远程两个标签来自同一服务。本机 1.5B 的稳定错误可用来[找出值得复查的题](limits/README.md#小模型反复做错的事换模型还会出现吗)。各组任务不同，不计算统一准确率，也不能推断任意助手在真实设备上的表现。

## 下一步怎么接

[只读对照](../delivery/cognition-handoff.md#前台-agent-只读接入)和[本机资源任务](../delivery/cognition-handoff.md#本机资源任务)都已完成首轮。只读与改图身份分开，中枢按任务记日志，目标端在本机独立验权。需要核对哪些结果可以依赖，先读[四种前台接法](pilot/README.md#同一组任务换四种接法)和[后台复核能做什么](pilot/README.md#后台复核能做什么)。

1. 用一份没有参与调试的隔离登记和另一套前台 Harness。换名称和顺序，保留同名、反向关系、角色切换、无权读取和不应执行的请求。核对新助手得到什么、实际动作、遗漏与是否交付。
2. 用同一项目分开问「当前提交」「上次构建用的输入」「现在实际运行哪版」。从合成的历史记录开始，缺证时看能否保留未知。再改变来源，核对下一位助手能否用上已确认的修正。
3. [单独保存每批证据](benchmark/README.md#修改前后怎么比)。在任务完成和动作正确的前提下比较成本。真实项目、真实设备和外部模型的资料范围由所有者另行授权。


## 分轮证据与复验

| 想核对的问题 | 入口 |
|---|---|
| 同一句话是在请助手执行、转述工单还是只想学方法？修改后哪一题进步、哪一题退步？ | [持续回归与管理员后台](benchmark/README.md) · [同题实验结果](../delivery/results.md#认知测试实验室) |
| 从获准的本机 Git 副本读版本，改图后换助手，如何证明初次交付、复核效果和失败边界 | [本机资源任务](pilot/README.md) · [逐批指标](pilot/metrics.json) · [离线评分](pilot/audit.py) |
| 什么时候从另一端查、怎样处理同名与证据省略、项目和路径同时增长会怎样、哪些错误跨模型复现 | [前台工具压力实验](limits/README.md) · [对照条件](limits/protocol.md) · [分组记录](limits/results.md) · [可筛选报告](limits/report.html) |
| 两端均未查完时，小模型能否继续取证、在证据充分时交付、在证据不足时保留未知 | [本机补充](limits/README.md#两端查过之后小模型自己会选哪一步) · [菜单换序](limits/README.md#菜单换序后还会选对吗) · [字段与说明](limits/README.md#单独给字段或者说明够不够) · [多轮指标](limits/next-read/metrics.json) · [复查指标](limits/controls/metrics.json) |
| 让助手自行翻页、分开查、成批查、一次取齐或自由选择，有哪些实测差异 | [多来源查证](exploration/README.md) · [实验设计](exploration/protocol.md) · [逐次记录](exploration/results.md) |
| 深度续查、分类线索和独立读取能否减少新助手的工作，换成本地小模型又如何 | [续查、线索与交付](resource-use/README.md) · [实验设计](resource-use/protocol.md) · [422 次尝试](resource-use/results.md) |
| 新助手能否自主查到直接与间接使用方，额外的图模式和治理 Pi 解释有没有帮助 | [前台只读接入](front-agent/README.md) · [逐次结果](front-agent/results.md) |
| 应提前登记哪些资源，如何证明读对了同一台机器上的副本 | [副本选择、建图与复核](cognition/README.md) · [逐次结果](cognition/results.md) |

各轮的「下一步」仅说明当时还缺哪些证据，当前顺序以[下一步怎么接](#下一步怎么接)为准。[早期报告](resource-use/report.html)里的自动补答和浏览器签收只作历史对照。各组 README 给出离线回放步骤。重跑用新批次名，保留失败，不把回放计为新会话。

从仓库根目录执行下列命令，可以离线核对 107 份早期 JSON 与后续六组存档的文件摘要。

```sh
cd docs/experiments
shasum -a 256 --check --quiet .archive.sha256 || exit 1
for dir in resource-use exploration limits limits/next-read limits/controls pilot; do
  (cd "$dir" && shasum -a 256 --check --quiet evidence.sha256) || exit 1
done
```

测试实验室另有题目快照、逐次证据及离线复核记录。从仓库根目录执行以下命令。不需要模型、生产连接或资源授权。核对通过只说明记录可复算，具体未通过项见[本轮结果](../delivery/results.md#认知测试实验室)。

```sh
cd docs/experiments/benchmark
python3 -B bench.py audit reference-v3 growth-reference-01
python3 -B transfer/verify.py
python3 -B analysis_report.py --check
python3 -B continuity_report.py
python3 -B continuity_probe.py
```

第三版的源码清单在[原版本复核](benchmark/README.md#离线复查)。

远程前台复用 [cognition/provider.py](cognition/provider.py) 的固定接口，只在明确授权下通过终端隐藏输入提供凭据。每个助手从空会话独立工作。没有连接生产设备、部署服务或向模型发送工作区文件。本地生成的临时库、凭据文件与编译缓存不收录。
