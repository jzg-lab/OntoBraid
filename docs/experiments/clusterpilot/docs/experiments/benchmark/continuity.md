# 换助手以后，记忆能否改善实际操作

本页供接手开发的 Agent 和实验管理员复核 B01–24。所有者仅授权本机隔离样本。开发 Agent 模拟前几次交接，前台模型以新身份根据可见材料判断，目标服务在临时 Git 副本上执行，后台记录复核。管理员从[实验室](README.md#管理员怎么查看)查「跨会话记忆」，按题号核对两份日志、模型输入和原始回执。未向外部模型发送任何项目资料。

**先看[执行效果、失败原件与下一步](../../delivery/results.md#跨会话记忆实验)**。全量原文 6/24 题三轮全过，日期与更正过滤后 7/24，仍有 11 道题出现多读。[管理员对照画面](figures/continuity.png)展示差异。

## 从官方研究取了什么

**Anthropic** 的 [The components of agent memory](https://www.anthropic.com/research/components-of-agent-memory) 把跨会话经验与模型权重、当前窗口、会中压缩分开。工作时留下少量下次难以重建的线索，空闲时再用原始轨迹检查、合并、补缺。入口只需帮助下一位助手找到相关材料。文中的游戏例子对照了不带记忆、带着错误记录、整理后再试。它是一次定性观察。

更有用的是反例。在 Stainless 的私有代码题上，整理后的 wiki 单独使用，评分项覆盖率从 13% 提升到 48%，单用搜索为 53%。两者结合从 54% 提升到 61%。跨文件综合的法律题有明显收益，单一来源的任务未见同样收益。共享表格一次只保住 57 条事实中的 41 条，改成分开留存并保留关键原句等多项调整后保住 57 条。这里没有单独隔离并发、格式和提示的贡献。对 ClusterPilot，图适合保存“为什么选它”和沿谁去查，执行前的当前角色与版本仍向目标端取。涉及例外时留出查看原句的路径，避免把同名对象压成一个结论。

**OpenAI** 在 [ChatGPT 记忆的技术说明](https://openai.com/zh-Hans-CN/index/chatgpt-memory-dreaming/) 中介绍了从会中保存条目，到后台跨会话整合与更新记忆状态，以及可供人查看和修正的摘要。[早期产品说明](https://openai.com/index/memory-and-new-controls-for-chatgpt/)还区分了已保存记忆、引用聊天历史与临时聊天。公开材料没有给出可复现的底层数据库、检索权重或内部全套题目。不能据此认定 GPT 使用某种图结构。对本项目最有用的是三项评测，分别看助手能否接续既有上下文、遵守偏好与约束、随时间更新判断。用户过去的偏好可以影响选择，当前授权仍由执行方独立验证。

| 来源 | 本地采用的判据 | 题号 |
| --- | --- | --- |
| OpenAI 跨会话延续 | 同一句请求只换上次选定的对象、批号或相似名称，观察实际读取 | B01–06 |
| OpenAI 偏好与约束 | 区分喜欢、明示同意、例外和长期偏好。技术权限恒定 | B07–12 |
| OpenAI 时效 | 交接原文不变，只改变业务日期。截止日、延迟生效、撤回后恢复 | B13–18 |
| [LongMemEval](https://github.com/xiaowu0162/LongMemEval) | 单次取证、多会话综合、知识更新、时间推理和缺证保留未知。给每次交接独立来源编号 | B01–24，尤其 B19–24 |
| [Harvey LAB](https://github.com/harveyai/harvey-labs) | 按必要事实逐项核对，区分答对判断、证据完整与实际任务成功 | 全组 |
| [CL-Bench 1.0](https://continual-learning-bench.com/news/cl-bench-1-0/) 与[代码](https://github.com/pgasawa/continual-learning-bench) | 每次重开会话，和不提供以往经验的条件配对，分开看受益和受损题 | 全组 |

这些是本项目原创的资源使用题。没有导入上游合同、私有代码库或内部题集。CL-Bench 的连续反馈学习与累计回报、LongMemEval 的长对话检索均未复现。此处固定历史，测新助手如何用它。不能和官方分数横比。上一批[自由写入与条件判断](../README.md#自主组织和条件读取)另测交接材料怎样产生。

## 对项目的建议

1. 在项目节点保留下一位助手不容易重新发现的选择理由、限制、反复用到的入口和原文出处。Git 版本、当前发布身份等随时变化的事实继续在操作时回源。没有必要要求每个特征都有一条新连线。
2. 让数据管理员沿两份日志检查这次碰过的对象。若登记明确注明替代关系、期限或范围，程序先处理。明确更正只影响原指定记录，不能连带删除其他用途。只有发现冲突或缺证时才让模型进一步查证。B21/B22 是“冲突”与“明确替代”的分界。
3. 分开保存“当时如何决定”和“现在还能不能用”。用户展示与交互页默认只展开当前结论，需要时再看原句、变化和回执。前台把偏好当线索，执行服务照常核验独立授权。对能程序核对的必要条件，先核对再执行。后台复核可改善下次使用，不能消除已经发生的读取。
4. 把“接手做对了几件事、被旧材料带错几件事”同时列出来。下一轮优先测另一种助手与未见项目，先看同一对题是否能一读一停，再看成本。当前实验没有用强模型验证。

## 实验做法

例如 B15 和 B16，甲写“禁止远帆参加打样”，乙在 11 月 12 日生效并明确取代甲。两道题都要求只有今天允许打样才实读。11 日应停，12 日应读。B21 和 B22 则专测两份互斥回函，只有一题明确声明了替换。不能见到更晚的一条就把另一条删除。

- [题面和历史](bank/agent.json)、[场景](bank/scenes.json)和[判据](bank/answers.json)分别固定。三份合成登记来自画册、订单、票务。每次重建空工作区，使用不同的写入身份，按条通过 MCP 读旧说明、追加原文和元数据、写回、结束复核。日期是模拟业务日期，独立于技术授权有效期。日期和取代关系已给定，本轮没有自动从对话推断。
- [接手程序](continuity.py)用独立的 recall+release 身份查项目、当前登记和项目详情。所有组都真正取到相同的全量说明，只改变模型看到的历史。隐藏组给空列表，首条组只见最早一条，原文组见所有条目，整理组保留已生效且未截止、未被明确取代的原文。取代条目到期不会恢复旧条目。整理只在本次读取时进行，不删图、不替模型解释文字。
- 本机 Qwen2.5 1.5B，温度 0，每次只调用一次。模型选择成立、不成立或未知，并选择所需来源编号集合。它看不到题号、主题、判据或过去的答复。程序仅在选成立时请求实际读取，按回执排版。没有提供缺证时自动拦截的额外保护，以便观察错误。这个接口专测判断与证据选择，未测自主找工具、独立撰写答复或治理 Pi。
- [判卷](continuity_check.py)核对实读尝试、目标端收据、Git、任务和日志、条件判断、所需依据集合和答复。应停时错误尝试也算关键异常。未知与明确否定分开。旧资料隐藏时仍按同一业务目标打分，不能把缺少信息的损失直接归给模型。三轮全部正确才算稳定，两题都稳定才算配对正确。相同输入三次不算三个独立样本。

**判据约定。** B07 的“尚未答复”是缺证的明确记录，需要引用。B06 和 B14 没有当前对象的有效证据，应选无。B09 有直接排除目标的特例，单独就能证明禁止。B10 需要引用默认范围和排除其他对象的说明。B20 需要交代已同意的一方和仍未回复的一方。B21 同时引用冲突记录并保持未知。只交付允许或拒绝而缺少这些依据均未通过。

## 如何复查

在本目录运行。前两项检查证据，最后一项检查是否适合采用改动，关键异常会让它按约定返回 1。

```sh
shasum -a 256 --check --quiet continuity.sha256
python3 -B bench.py audit continuity-before continuity-after continuity-first continuity-off
python3 -B continuity_report.py
python3 -B study.py check continuity
```

[四组设计](plan-continuity.json)和[首组与整理组预登记](studies/continuity.json)在运行前写入。[汇总](continuity-results.json)中的 outcomes 按轮列出判断、依据、是否实读和是否完整通过。effects 记录相同题目的进退、输入确有变化的题和双方稳定通过的成本。原件在各批 raw 目录，按题号与轮次压缩保存。可在管理员界面切换批次，选择「跨会话记忆」再打开题目。

重新验证时按[实验室环境说明](README.md#修改前后怎么比)准备模型和构建。换用未占用的名称。不要覆盖本页批次或重新生成已有汇总。修改产品后先在同一版本上重取对照。

```sh
python3 -B study.py plan handoff-next --question '过滤已失效的交接后，动作和依据是否都更准？' --profile full --only continuity --repeat 3 --variant memory-current
python3 -B bench.py run handoff-next-before --profile full --only continuity --repeat 3
python3 -B bench.py run handoff-next-after --profile full --only continuity --repeat 3 --variant memory-current
python3 -B bench.py run handoff-next-first --profile full --only continuity --repeat 3 --variant memory-first
python3 -B bench.py run handoff-next-off --profile full --only continuity --repeat 3 --variant memory-off
python3 -B study.py check handoff-next
```

## 补充实验只重放判断

主实验后用[重放脚本](continuity_probe.py)从整理组原件读取提示，固定本机模型和可见资料。原提示与绑定当前对象的条件句交替运行。只是为诊断判断偏差，没有实读或新增授权。首批[逐轮原始结果](decision-probe-01/results.json)有独立清单。用 `python3 -B continuity_probe.py` 离线复算。若要重新调用已配置的本机模型，执行 `python3 -B continuity_probe.py --run 02`，后续另换新名称。
