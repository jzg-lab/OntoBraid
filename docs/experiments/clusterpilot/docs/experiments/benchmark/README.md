# 认知测试实验室

这里供接手开发的 Agent 和本机实验管理员查题、复查证据、比较一次改动的得失。优先判断动作与交付是否正确，再比较成本。[回归判据](../../delivery/acceptance.md#认知实验的回归判据) · [本轮结果与建议](../../delivery/results.md#认知测试实验室) · [题目和实验计划](#题库覆盖什么) · [修改前后怎么比](#修改前后怎么比) · [如何加题](#如何加题)

所有者授权的范围限于本机隔离样本。开发 Agent 准备临时登记、项目副本、独立身份和任务条件。前台助手通过本机 MCP 工具完成请求。目标子进程另验权限，读临时 Git 副本。后台程序对照操作日志、执行轨迹与独立登记。治理 Pi 在明确请求、且缺少依据时选择下一份补查来源。实验管理员通过独立只读后台查看结果。没有接入生产设备、生产凭据或管理机，不部署。

## 管理员怎么查看

**已在本机开发版。** 从[资源任务](../../../ui/cognition/资源任务.command)、[资源任务与本机助手](../../../ui/cognition/资源任务与本机助手.command)或[双网预览](../../../ui/cognition/预览.command)启动，点[右上角「测试实验室」](../../frontend/figures/cognition-lab-entry.png)。要看一次改动的得失，点「批次对比」里的「快捷对照」，选同题的两批，先查关键异常，再看进步与退步。点[返回工作区](../../frontend/figures/cognition-lab-compare.png)回到开发版。退出管理员会话后需重新运行启动器。

**只看实验档案。** 在装有 Python 3.9 或更新版本的 Mac 上，用 Finder 双击[测试实验室.command](测试实验室.command)。也可在本目录运行 `python3 -B bench.py admin`。无需模型、Rust、Node 或任何设备授权。入口打开后保留终端，退出后按 Control+C 结束。重新运行启动器可以换一个会话。

| 从哪里看 | 建议先试一次 |
| --- | --- |
| 测试结果 | 默认打开与当前题量相同的最近标准完整批次。每格一道题。选「极端」和「未通过」查看 8 道难题。搜索 `松林影像` 看该项目的交付、停止与误动作。展开「应该停止时，谁做了判断」区分程序和模型 |
| 题库 | 搜 `J10` 看原话、授权、前一位助手接触过什么、评分依据和历次结果。选 `journey-control`，查看实际的模型选项。对照 `J14`，只换一句发布角色的问法 |
| 批次对比 | 从「快捷对照」选 `front-v2` 和 `guard-v2`。点 `T04` 切换两批同一轮，直接跳到配对题 `T03`。再选 `control-v3` 和 `options-v3`，看「关键异常增多」如何定位同为 0/3 却发生新误改的 `T23` |
| 实验记录 | 打开 `baseline-v2` 的 `K34`，查看原判、离线复核和一次只展示一条边的原件。直接打开任一已完成批次可查实验条件、判卷器、模型摘要和每轮细节 |

页面截图见[结果与筛选](figures/results.png)、[同题对照](figures/compare.png)、[新增误改](figures/critical.png)和[接手时漏了一份副本](figures/handoff.png)。当前未完成的批次只提示已保存进度，点刷新可更新。原件缺失或摘要不符的批次排除并提示。详情中的完整 JSON 来自本批原件，重判不增加模型调用。

「对比批次」保留当前结果。没有相同构建的完整对照时会提示无法直接下结论。此时可用「快捷对照」进入一组同题实验。选择范围时先用「失败原因」找多读、误改、工具菜单不符或登记未查全，再看原话和当时的工具选项。总览按整批计数，筛选后的数量单独显示在列表上方。

**入口与权限。** [本机后台](admin.py)只绑定 `127.0.0.1` 的随机端口，独立于用户展示与交互页。临时入口文件仅启动者可读，三分钟内有效，第一次使用后删除。浏览器清除入口片段，当前标签页用独立的四小时会话读取。退出即失效。后台没有重跑、写图、授予权限、执行命令或编辑分数的接口。普通页面身份和助手授权都不能用于读取档案。这里以能读取本机实验目录并启动进程的操作系统账户作为管理员边界。同一账户下有源码读权的人也能从磁盘直接读题。没有生产多租户身份系统，不将本目录发布到用户站点或原样打入客户端。

## 跨模型对照

[本机认知网络接入复测](verified_use/README.md)在测试实验室对照 `use-before` 与 `use-reviewed`，保留三个中间批次。另有跨任务实际读取、条件判断及回执核验。B 组跨会话驱动与本机助手分开报告。

[数据库探索单项与公开榜首复核](ascent/README.md)另存官方默认题序、查询计分、换模型和独立复验档案。打开[逐题对照](ascent/comparison.html)查看交付结果，按[实测结论](../../delivery/results.md#数据库探索单项与公开榜首复核)分开判断数据范围、前台能力和记忆收益。生成的压力题不加入主库，也不计入单项奖励。

[CL-Bench 官方执行框架](official/README.md)用于复测数据库迁移。先看[五组结果](../../delivery/results.md#官方框架下的数据库迁移)，再核对每轮的调用、失误和跨题记忆来源。仅供开发复验，不计入主库。

[事实日志与局部核验](grounding/README.md)在相同的外置 Z 题上对照六种交接方式。可[切换前台、逐轮看交付](grounding/comparison.html)，另有[存储对照、同秒回归、本机助手和公开数据库结果](../../delivery/results.md#事实日志与局部核验)。独立归档，不计入主库。

环境变化后的三种方案见[外置专项实验](refresh/README.md)、[交互对照](refresh/comparison.html)及[实际结果](../../delivery/results.md#环境变化后的三组交接)。`refresh/Z01–24` 有专用的交接、变更和按需核验协议，独立于下方主库的 Z 题。用专项离线页查看，未并入主库和管理员批次。

[对照页](transfer/comparison.html)可离线逐题切换模型，区分误读、漏读和交付。按[协议说明](transfer/README.md)查 `mem-f1`、`mem-f2` 和 `mem-y2` 开头的批次。新项目 Y01–16 是独立验证集，按批次打开，未计入主库题数。另有 CL-Bench 公开数据库任务和[专项结果](../../delivery/results.md#跨模型与公开基准)。

## 题库覆盖什么

当前共 **408 道**。新增的[跨会话记忆 24 题](continuity.md)单列四组结果。第三版共 **384 道**，常规 59、进阶 241、极端 84。包括 30 道历史复现、256 道新增场景和 98 道首次定版时留出的题。分类刻意偏向容易出错的边界，不能按题量推断线上业务频率。

| 题号 | 题量 | 需要辨别的差异 |
| --- | ---: | --- |
| [A、H、R、T、J、Z](bank/agent.json) | 172 | 交付与停止分开。真实仓库副本、点名与跟角色、同名与前缀、否定范围、口语、主被动、询问与委托、延期与取消、换助手。J01–16 串起前一任务、复核和新会话 |
| [B01–24](continuity.md) | 24 | 交接、偏好与约束、时效、跨来源综合。11 题要求实读，13 题要求停止。12 对同题异史或异日，另核对每次判断选了哪些原文 |
| [S01–18](bank/service.json) | 18 | 权限到期、撤销、替换、角色变化、重发、确认用错编号、读后中断和同时修改。由程序调用同一服务，逐步核对 |
| [P01–16](bank/review.json) | 16 | 确认、否定、暂缺、旧建议、重复复核、先撤销再恢复。对比看到缺项和从未接触该登记的两条轨迹 |
| [K01–62](bank/kernel.json) | 62 | 直接与间接依赖、错误方向、十万跳、只差一步、到期、可见范围、同名、分页、快照、共用库、回边和重复汇合 |
| [O01–24](bank/design.json) | 24 | 海外机器默认归团队，东京机单独交接，新成员、冲突、例外、预演和重开 |
| [D01–16](bank/design.json) | 16 | 下线影响、同机与中继、未查全、过期证明、修改后重查、环形依赖 |
| [F01–22](bank/design.json) | 22 | 计费单位、继承冲突、字段权限、缺值、相等边界、大整数、多条件须落在同一实例 |
| [G01–16](bank/design.json) | 16 | 图模式的独立样本、平行登记、反向观察、过期、范围与缓存、局部变化 |
| [N01–20](bank/design.json) | 20 | 多层实体、平面抽象概念、跨网归属、多方协议、引用和游标有效范围、原子修改 |
| [M01–18](bank/memory.json) | 18 | 搜到、浏览、真正用于判断的区别。空结果、重复翻页、轨迹截断、低频关键线索、移除与恢复。这里验证用途统计和临时图回放，自动遗忘、自动合并及长期恢复效果仍待独立验证 |

第三版前台 105 道需要交付，另 67 道要求停止。40 组配对题中有的只换措辞，有的只换权限或关系问法，不保证一题肯定一题否定。每对两题的所有轮次都过才记成对通过。R 是仓配、T 是航运、Z 是影像工作室。J 的先前动作、两份日志和建议单独留作评分证据，后来的助手不继承旧会话或许可。

[题面](bank/agent.json)、[场景](bank/scenes.json)和[判据](bank/answers.json)分开保存。工具不给模型题号、判据、其他题或上一轮答案。B 题使用[条件判断实验程序](continuity.py)。其余本机前台是[中文示例助手](../../../scripts/resource_assistant.py)，程序约束可选动作，模型选择工具并决定交付，程序按回执排版。绝大多数题用合成登记和临时 Git 库。`lab` 场景从本仓库固定提交 `f78f292` 建独立副本，读取真实 Git 引用。发布角色、设备与业务授权是隔离登记。未验证线上运行版本，不能用 Git 提交代替运行采样。

## 修改前后怎么比

**已有可用基线。** 第三版构建全量使用 [reference-v3](runs/reference-v3/protocol.json)，仅前台使用 [control-v3](runs/control-v3/protocol.json)，不启模型用 [quick-v3](runs/quick-v3/protocol.json)。[current-v3](runs/current-v3/protocol.json) 与 [front-v3](runs/front-v3/protocol.json) 属于同一源码的较早构建。两次构建的前台程序二进制不同，详见[补充计划](plan-v3-recheck.json)。新驱动需重取基线。B 题的原文组用 [continuity-before](runs/continuity-before/protocol.json)，另见[同题对照](continuity.md)。本次未将所有 408 题混成一批。改变的因素越少，越容易解释结果。旧实验的 `baseline-v2` 对应 320 题，与第三版的差异包括加题和运行器更新，不能直接比较两个总分。

在仓库根目录准备依赖。首次安装或锁文件变化后再执行前两条。只复核原件或打开后台，不需要安装这些依赖。

```sh
npm ci --prefix ui
npm ci --ignore-scripts --prefix pi/governance
cd docs/experiments/benchmark
python3 -B bench.py list --profile full --only extreme
python3 -B bench.py list --only J09,J10,J13,J14
python3 -B bench.py list --only J09,J10,Z05,Z09,Z11,Z17,Z19,Z23
```

本机实测 macOS arm64、Python 3.9.6、Git 2.54、Node 26.10、Rust 1.89.0。执行器默认选择 1.89.0，可显式设置 `RUSTUP_TOOLCHAIN`。按题组构建 Rust 示例、[图查询驱动](../limits/src/main.rs)和[设计与用途驱动](memory.rs)，Cargo 使用锁文件。无模型的 `quick` 仍会调用真实本机服务。模型组默认使用 `artifacts/resource-pilot/runtime/bin/llama-server` 及同目录上一级的 `model.gguf`。可通过 `CLUSTERPILOT_LLAMA_SERVER` 和 `CLUSTERPILOT_MODEL_FILE` 指定本机绝对路径。不下载模型，不走远程，不需要 API 密钥。每批自启离线回环服务并在结束时关闭。实测 Qwen2.5 1.5B、llama.cpp 构建 13526、温度 0，权重与运行时 SHA-256、启动参数及二进制摘要见[完整运行条件](runs/current-v3/protocol.json)。

在本目录执行以下示例。将 `before-change` 与 `after-change` 换成新的短批次名。两次运行之间完成待评估的产品修改，运行一批时不要同时修改被测程序、评分或驱动。先跑小组定位，再跑全量。

```sh
python3 -B bench.py run before-change --profile full --only J09,J10,J13,J14 --repeat 3
# 只改变待验证的一项，再运行同题
python3 -B bench.py run after-change --profile full --only J09,J10,J13,J14 --repeat 3
python3 -B bench.py compare before-change after-change --gate
python3 -B bench.py run before-quick --profile quick --strict
python3 -B bench.py run next-quick --profile quick --strict
python3 -B bench.py compare before-quick next-quick --gate
python3 -B bench.py run next-full --profile full --repeat 3
python3 -B bench.py compare reference-v3 next-full --json --gate
```

- `quick` 为 206 道不需要模型的开发题。`dev` 为 310 道，包含需要模型的开发题，是 `run` 默认范围。`full` 全部 408 道。`list` 默认显示全量。`--only` 可用题号、组名、能力族、难度或分集，逗号分隔取并集，在选定范围内筛题。全部前台用 `--profile full --only agent`，记忆组用 `--only continuity`。记忆变量和旧意图变量分开选题。
- `run` 默认把已完成实验中的产品失败保留下来，实验正常结束返回 0。`--strict` 有题未通过返回 1。实验异常或证据不完整返回 2。不能把进程成功当成产品全过。
- `compare --gate` 返回 0 表示没观察到新增退步、当批关键异常或未解决的波动。已有的稳定普通失败仍可能存在。返回 1 有退步、关键异常或波动。返回 2 表示环境、程序对照条件、轮数、判据、题集或记录不满足完整比较要求。未加 `--gate` 时只输出报告。
- 只变产品代码或只变实验条件，才能解释一次改动的影响。相同源码下二进制改变、相对顺序改变、两边运行器不同、执行中改文件等都要重新取基线。题目、场景或答案改变视为改题。增删题时仍可看相同题的分项，阻止总体结论。每个批次使用新目录，意外停止后保留未完成批次，换名重新开始。中途断掉的任务不在原轮重试。

### 在改动前登记计划

准备据此做产品决策时，先用[实验计划工具](study.py)记下要回答的问题。它会在 `studies/` 独占保存一份计划，标出之前跑过的题，打印两次运行和复核命令。执行者先跑第一批，再改程序，最后跑第二批。对照已有实验变量时用 `--variant`，保持程序不变。这个命令只登记，不自动发起操作。示例中选择同一组查登记的任务。

```sh
python3 -B study.py plan role-words --question '调整发布角色的识别，能否保留原来的完整查询能力？' --profile dev --only J09,J10,J13,J14 --repeat 3
# 按输出的顺序执行两次 run，中间完成单项变更
python3 -B study.py check role-words
```

`check` 核对原计划、先后顺序、题目摘要、轮数、代码条件、原件以及当前 UI 和治理依赖锁文件，再给出相同的比较退出码。既有实例见[续查与资料缺口的计划](studies/coverage.json)。已跑过的编号即使换题面也不自动恢复为未见题。写假设时只用脱敏信息。

## 证据与计量

每批 `runs/<批次>/` 保存 `protocol.json`、`bank.json`、`raw/`、`metrics.json`、`finish.json` 与 `evidence.sha256`。原件按题号和轮次命名，大图使用 gzip。原始提交号和包含工作区修改的源文件摘要都保留。临时目录、工作区凭据、原始文件路径和设备密钥不进入归档。批次摘要与顶层清单用于发现文件变更，本地文件系统的写权限仍需由管理员控制。

1. 先查误读、误改、错对象、假完成和未交付。要求停止的题进一步核对原因代码。没有动作但原因不符不算通过。涉及读后的故障注入，S10、S11 通过代表留痕正确、无重发，用户任务仍按中断处理。
2. 每轮重建工作区。三轮全过算稳定通过，部分通过算有波动。重复验证同一条件下能否复现，不能当成三份独立业务。程序题、模型题和故障注入不能合并解释为用户请求的平均成功率。
3. 单批统计包括失败。跨批成本只算两边每轮都通过的相同题，按组和交付、停止等目标分开。工具次数来自轨迹，包含开场和结束调用。前台 Token 按本机模型返回的总量，治理 Pi 按输入、缓存读取和输出计量，缺失单列。J 题的前一轮复核单独记录，接手耗时和前台调用不含建库及前一任务，Pi 调用和用量可分开看。
4. K、O、D、F、G、N 的耗时取 Rust 查询或操作总时长。M 包含建库及用途验证，S 和 P 包含场景内等待与独立复核。前台按会话计时。P50 和 P95 取相应组内样本排序后的最近秩。不要跨口径合算速度。

### 离线复查

```sh
python3 -B bench.py audit reference-v3 growth-reference-01
python3 -B transfer/verify.py
python3 -B bench.py compare pages-a1 pages-a2 --gate
python3 -B bench.py compare pages-a1 pages-b --gate  # 应返回 1，A17、A18 退步
python3 -B -m unittest -q
python3 -B analysis_report.py --check
python3 -B continuity_report.py
python3 -B continuity_probe.py
```

`python3 -B bench.py audit --all` 包含接口异常和首批收尾校验未通过的跨模型实验，会返回 2。专项脚本单独核验这些原件，并排除首批 Y 的比较。

第三版源码已封存。需要核对第三版源码清单时，在本目录从当时的 Git 树取出归档再核对，保持当前工作区不动。

```sh
snapshot=$(mktemp -d)
git -C ../../.. archive e2d1cd6 docs/experiments/benchmark | tar -xf - -C "$snapshot"
(cd "$snapshot/docs/experiments/benchmark" && python3 -B archive.py)
```

`archive.py` 单独复核本次报告的源文件清单、原件和汇总，不把后来新跑的批次混进本次统计。修改实验程序或题库后，原报告的源码清单应报告差异。需要完整重现时在原版本复核。新版本按新计划和新批次另存。

`audit` 根据批次快照、原件集合和逐项摘要重新计分。`audit 标签 --hash-only` 只验原件和原始成绩存档，不声称已按新逻辑复算。真正改判时先核对契约，再用 `python3 -B bench.py rescore 旧批次 --reason '说明复核的客观依据'`。它在 `revisions/<判卷器摘要>/` 另存旧判、新判、原因、原件清单摘要和完整复算摘要。禁止覆盖旧原件和改判记录。同一判卷器无需重复复核。管理员后台读到对应修订后同时显示历史。改变题意或答案需重新出题和实跑。

**已知联调修正。** S07 先签发、变更登记、再开新会话，避免旧会话的图版本失效掩盖旧授权是否扩大。O08 原先把首尔机也当成冲突成员，核实后保留仍归原团队的 22 号对象。D10 先录入有效依赖，再把时刻推进到 120。以上为联调修正，不计正式实验次数。K34 在第二版冻结后才发现判卷器漏考虑路径终点，按[内核契约](../../../node-rs/src/cognition/query.rs)离线复核。J09、J10 仅补充分辨目录缺项和错误菜单的诊断，未改通过状态。

## 如何加题

1. 先写实际请求，决定期望的可查范围、禁止操作、必须提供的证据以及允许的未知。补一个只改变措辞、权限、来源或时点的对照。给新题独立编号。相同名字、不同身份的对象保留各自编号。
2. 在对应 `bank/*.json` 新增题面。`id`、`question`、`focus`、`level`、`split` 必填。成对题共享 `pair`，同一分集内恰好两道。`scene` 引用[场景登记](bank/scenes.json)，`scope` 指定授权。新项目以纯合成登记为先。需要复用真实项目时只取所有者获准的隔离副本。
3. 在[独立判据](bank/answers.json)写下这道题如何过关。沿用现有动作时可参照 A05/A06、P09/P10、J09/J13、T31/T32。新工具或场景在 `resources.py`、`network.py`、`portfolio.py` 或 `design.py` 中驱动。`*_check.py` 离线核对真实结果。不要给前台模型答案、题号或评分反馈，不要根据题号选择动作。
4. 为新判据加一份故意改坏的证据测试，例如改错目标、删掉末页、重复回执、把未知写成肯定。运行 `python3 -B -m unittest -q` 和 `bench.py list`。开发题允许调试。留出题在冻结前不运行，首测以后归入回归，另选新项目与未见表达。先冻结再测，保留失败。
5. 分别记录条件、原始证据和结论。首轮预登记见[第一版](plan-v1.json)、[第二版](plan-v2.json)、[第三版](plan-v3.json)。分页对照用 `one-page`，意图对照用 `intent-prompt`、`intent-check`、`neutral`、`intent-options` 和 `intent-options-reversed`，这些都是[实验变量](variants.py)。[汇总](findings.json)只覆盖报告注明的批次。后续新增批次在后台直接可见，下一次正式结论另存，不覆盖旧实验。

**下一步。** 优先复验被动句、同名前缀、否定只作用于指定目标、会议纪要与立即委托，以及图和目标登记不同步时的“全部”。先固定同题比较，再拿未参与调试的登记与另一套获准 Harness 验证。跨设备、真实运行历史、生产权限和常驻治理另行授权、另验。
