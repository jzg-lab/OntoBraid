# 最小 Agent 架构

```mermaid
flowchart LR
    U["用户 / 任务"] --> A["Agent<br/>工作记忆"]
    A <--> G["Graph Wiki<br/>长期语义记忆"]
    A --> H["海马体<br/>候选"]
    P["Harness<br/>程序性记忆"] -. "权限、预算、审批" .-> A
    P -. "发布门禁" .-> H
```

> **接口目标：Agent 负责当下思考，Graph Wiki 负责长期知道，海马体负责暂存候选，Harness 负责允许做什么。**

## 组件边界

| 组件 | 拥有 | 不拥有 |
|---|---|---|
| Agent / 工作记忆 | 当前任务、短期上下文、规划、推理和表达 | 长期领域事实、无限聊天历史 |
| Graph Wiki | 已巩固知识、显式连接、来源和版本 | 原始材料、工具权限、未核验候选 |
| 海马体 | 候选、证据、冲突和最小补丁 | 正式知识、普通回答依据 |
| Harness / 程序性记忆 | 工具、角色、预算、审批和审计 | 领域百科、事实真值 |

详细所有权由[脑区协作边界](../00-整体架构/02-脑区协作边界.md)统一定义，本页只规定 Agent 如何调用它们。

## 读取流程

```text
用户问题
→ Agent 提取意图
→ Harness 固定知识视图、权限和预算
→ Graph Wiki 找少量入口并返回页面与显式邻域
→ Agent 区分页面事实、来源和自身推断
→ 回答并引用页面与修订号
```

用户不能通过问题修改知识视图、选择任意 Wiki、提高遍历预算或触发写入。Graph Wiki 不可用时，Agent 明确无法核验，不退回海马体候选或模型记忆猜测。

## 学习流程

```text
Agent 发现知识缺口
→ Harness 判断是否允许提交候选
→ 海马体保存原子化候选与来源
→ 重放、去重、核验、冲突处理
→ Curator 审批最小下层页面补丁
→ Graph Wiki 产生新修订
→ Indexer 随后重算上层索引
```

不存在通用的 `remember(text)` 或普通 Agent 直写 Wiki。读取和学习必须是两条权限不同、失败行为不同的路径。

## 最小 Graph Wiki 接口

```text
search_entries(query, view, limit)
get_page(page_id, revision?)
get_neighbors(page_id, direction, budget)
get_backlinks(page_id, budget)
propose_candidate(page_id?, diff, evidence_refs)
get_candidate_status(candidate_id)
```

- Reader 只能使用前四项；
- Proposer 可以再提交和查看候选；
- Curator 通过独立审核界面发布下层知识；
- Indexer 只能维护上层索引。

接口返回页面标识、标题、修订号、正文、链接锚点和来源。向量、缓存和内部存储标识不成为对外事实。

## 为什么暂时不重写 Agent 内核

先给现有 Agent 增加一个小型 Graph Wiki 适配层。只有现有内核无法满足以下硬条件，才考虑替换：

- 无法关闭或隔离隐藏长期记忆；
- 无法在工具层强制权限；
- 无法限制上下文、图遍历和资源预算；
- 无法区分只读查询与持久写入；
- 无法记录读取的页面版本和提交的候选；
- 失败时会把候选或模型猜测当正式事实。

内核是否自研由验收结果决定，而不是由“更像大脑”决定。

## 通用性

场景差异只来自两项配置：

- **知识视图**：Agent 可以从哪些索引入口开始、读取哪些页面；
- **能力配置**：可以调用哪些工具、是否能提交候选、预算和审批要求。

因此：

```text
客服 Agent = Agent + 客服知识视图 + 客服 Harness
研究 Agent = Agent + 研究知识视图 + 研究 Harness
运维 Agent = Agent + 运维知识视图 + 运维 Harness
```

它们可以共享同一个 Graph Wiki 核心和少量稀疏跨域连接，不需要为每个场景复制 Agent 内核或长期记忆系统。
