# OntoBraid Research

This directory collects the design, mathematical model, prior work and experiments behind the engine. The documents below are working notes and evidence for future papers. No peer-reviewed publication is claimed.

[从合成图到陌生项目的实验判据](../bench/graph.md) · [历史版本与原件](../bench/editions/README.md) · [宿主接入边界](../docs/embedding.md)

## 研究资料

| 从哪个问题开始 | 资料 | 可以复核的内容 |
| --- | --- | --- |
| 如何把概念与真实对象连接起来 | [双网设计与创新研究](cognition-kernel.md) · [数学模型](cognition-formalism.md) | 实体、集合、角色、概念归属、局部投影与反例 |
| 哪些事实值得保留 | [资源模型和治理规则](resource-model.md) · [最早的设计草稿](../docs/origins/README.md) | 前台编辑、两份日志、后台复核、有效期和独立来源 |
| 哪些思路已有先例 | [本体、多层网络、存储选型与记忆](references.md) · [论文与公开计分协议](../docs/experiments/standings/sources.md) | 区分已引用的方法、实际复验的方法和未测的设计 |
| 哪些步骤值得放进通用库 | [关系实验](../docs/experiments/relations/README.md) · [核验和多跳](../docs/experiments/live-paths/README.md) · [五套测评](../docs/experiments/standings/README.md) | 找到候选、核验当前路径、生成回答和执行判权分别计量 |

## 可继续的论文选题

### 读对了内容，是否也用对了资源？

设置两份内容完全相同的副本，只改变当前归属、委托或截止时间。比较只看答案和核对目标回执两种判据。先复查[配对任务与角色](cognition-kernel.md#值得研究的三个问题)及[跨会话反例](../docs/experiments/host-split/README.md)。拆分前后 390/408 相同，仍有 12 次不应尝试的读取。下一步在未见项目上固定题目后比较默认查询和逐跳核验，分别记录误读、漏读和未交付。

### 多跳收益来自哪些连接？

[同一阅读器、不同排序特征](../docs/experiments/standings/README.md#连接本身有多大作用)的开发集对照中，桥接题多答对 252 道，比较题少答对 1 道。这个结果支持显式关系在桥接题上的价值。它没有分离 CSR、SQLite 或语言模型自身的贡献。后续先固定未知来源、候选数、文本预算和判分，再比较显式提及、方向和完整关系。

### 怎样交接经验才能少犯同一种错？

从[日志呈现与依据回查](../docs/experiments/clusterpilot/docs/experiments/benchmark/grounding/README.md)追溯到[成功经验在宿主上的复验](../docs/experiments/clusterpilot/docs/experiments/benchmark/verified_use/README.md)。固定同一请求和预算，只更换历史材料或助手。优先核对是否选对目标、应停止时是否停止，再报告调用次数、Token 和耗时。

## 论文与原始材料

新研究从本仓库的 `docs/experiments/<study>/` 开始。保留预先约定的问题、数据来源和授权、代码版本、模型及裁判、运行命令、逐次记录、失败样本与分析。需要发布时，在 `research/` 保存论文草稿、图表源文件和生成方法，从每项结论链接到固定的批次及判据。原始数据不能再分发时只登记来源、获取步骤与校验摘要。私有材料、凭据及未脱敏的业务日志留在受控存储中。

[真实宿主的验收](https://github.com/jzg-lab/ClusterPilot/blob/main/docs/delivery/results.md#接入独立引擎)只说明相应构建与任务的表现。论文中报告模型能力时另列数据集、读者模型、裁判和缺失结果。

## Verify or extend

Run `rustdoc --edition 2021 --test research/cognition-formalism.md` to check the three executable examples. The policy quotations in [resource-model.md](resource-model.md#内置治理-pi-基础提示词草案) are inputs to the optional local lab worker. After editing them, run its [local tests](../bench/graph.md#可选的本机治理实验).

These notes moved from [ClusterPilot 8954d839](https://github.com/jzg-lab/ClusterPilot/tree/8954d839/docs/architecture). References to that product are pinned for provenance. Host-specific policy, deployments and device receipts stay there. For new experiments, add a separate study under [docs/experiments](../docs/experiments/README.md) with a dated plan, model, protocol, per-case evidence, invalid runs and reproduction steps. Link the study from [Bench](../bench/README.md). Keep private data and credentials outside Git.
