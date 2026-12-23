# Oh My Brain

> **Less is more：Agent 记忆的目标不是堆更多组件，而是让最少的组件各守边界，只保存真正值得长期记住的知识。**

> **同一套空白记忆架构，进入不同岗位，经过真实实践，长成不同的专家。**

```mermaid
%%{init: {"flowchart": {"curve": "basis", "nodeSpacing": 30, "rankSpacing": 38}}}%%
flowchart TB
    X["🌍 外界<br/>用户 · 任务 · 资料"] --> WM
    HUMAN["👤 知识管理者<br/>浏览 · 纠错 · 审核"] --> API

    subgraph WORKING["⚡ 工作记忆"]
        WM["当前任务<br/>有界上下文 · 推理"]
    end

    API["🔌 最小 Agent 接口<br/>查询与候选严格分路"]

    subgraph HIPPO["🌱 海马体"]
        direction TB
        HC["原子化候选"] --> HR["重放 · 去重 · 核验"]
    end

    subgraph GRAPH["🕸️ Graph Wiki · 长期语义记忆"]
        direction TB
        RULE{{"① 核心不变量"}}
        LOW["② 下层知识 Wiki"]
        LINK["③ 链接与反向链接"]
        UP["④ 上层索引 Wiki"]
        READ["⑤ 读取与检索"]
        MAINT["⑥ 自组织与维护"]
        MVP["⑦ MVP 与验收"]

        RULE -. "守护" .-> LOW
        RULE -. "守护" .-> UP
        LOW -->|"正文链接"| LINK
        LINK -->|"稳定结构"| UP
        LOW --> READ
        UP --> READ
        MAINT -. "修复 / 重组" .-> LINK
        MAINT -. "修复 / 重组" .-> UP
        MVP -. "验收" .-> RULE
        MVP -. "验收" .-> READ
    end

    subgraph PROCEDURE["🛠️ 程序性记忆"]
        HARNESS["Harness · Skills · Code<br/>权限 · 预算 · 审批"]
    end

    WM -->|"问题 / 知识缺口"| API
    API -->|"候选"| HC
    HR -->|"核验后的最小补丁"| LOW
    API -->|"只读查询"| READ
    HARNESS -. "约束" .-> API
    READ --> OUT["💬 回答 / 行动"]
```

实线表示知识和任务的实际流动，虚线表示约束、维护与验收。**Graph Wiki 是知识中心，也是当前唯一展开内部结构的脑区；其他脑区只固定职责和接口，不抢先制造复杂度。**

## 为什么做这件事

Agent Loop 正在趋于统一，但记忆系统仍然经常按任务重复定制。本项目希望所有 Agent 出厂时拥有同一套空白记忆架构，在不同工作环境中通过实践形成不同的专家 Graph Wiki；这份专业记忆不依赖某个模型或 Agent 外壳，可以迁移、移植、沉淀和复用。完整定义见[项目初衷](00-整体架构/00-项目初衷.md)。

## 项目家族

| 项目 | 唯一职责 | 当前状态 |
|---|---|---|
| [oh-my-brain](https://github.com/jzg-lab/oh-my-brain) | 总体愿景、全脑区地图、跨区边界与协议 | 总项目 |
| [oh-my-brain-wiki](https://github.com/jzg-lab/oh-my-brain-wiki) | Graph Wiki 长期语义记忆 | 已创建，下一阶段迁入详细设计 |
| [oh-my-brain-hippo](https://github.com/jzg-lab/oh-my-brain-hippo) | 候选、重放、核验与巩固 | 已创建，暂保留最小边界 |
| [oh-my-brain-work](https://github.com/jzg-lab/oh-my-brain-work) | 有界工作记忆与当前任务状态 | 已创建，暂保留最小边界 |
| [oh-my-brain-skills](https://github.com/jzg-lab/oh-my-brain-skills) | Harness、Skills、权限与程序性记忆 | 已创建，暂保留最小边界 |

总项目只定义各脑区共同遵守的架构和接口；每个脑区的详细设计与实现最终只属于自己的仓库，避免产生多份事实源。

## 从这里开始

按顺序阅读即可：

1. [项目初衷](00-整体架构/00-项目初衷.md)：为什么统一 Agent 的长期记忆。
2. [系统总图](00-整体架构/01-系统总图.md)：整套系统由哪些脑区组成。
3. [脑区协作边界](00-整体架构/02-脑区协作边界.md)：每块拥有什么、禁止拥有什么。
4. [脑区目录](01-脑区/README.md)：四个脑区的状态和入口。
5. [Graph Wiki](01-脑区/03-Graph-Wiki/README.md)：当前主设计区。
6. [最小 Agent 接口](02-接口/01-最小Agent架构.md)：Agent、Harness 与各脑区如何连接。

## 目录

```text
oh-my-brain/
├─ README.md
├─ 00-整体架构/
│  ├─ 00-项目初衷.md
│  ├─ 01-系统总图.md
│  └─ 02-脑区协作边界.md
├─ 01-脑区/
│  ├─ README.md
│  ├─ 01-工作记忆.md
│  ├─ 02-海马体.md
│  ├─ 03-Graph-Wiki/
│  │  ├─ README.md
│  │  ├─ 01-核心不变量.md
│  │  ├─ 02-下层知识-Wiki.md
│  │  ├─ 03-链接与反向链接.md
│  │  ├─ 04-上层索引-Wiki.md
│  │  ├─ 05-读取与检索.md
│  │  ├─ 06-自组织与维护.md
│  │  └─ 07-MVP与验收.md
│  └─ 04-程序性记忆.md
└─ 02-接口/
   └─ 01-最小Agent架构.md
```

## 文档纪律

- **一个区块只由一篇文档定义。** 其他文档只链接它，不复制它的规则。
- 每个脑区必须写清楚：负责、不负责、输入、输出和协作对象。
- 跨脑区变更先修改接口契约，再修改脑区内部设计。
- 图只解释当前文档的局部问题，不在每篇文档重复整张系统图。
- 任何实现都不能制造隐藏的第二事实源或第二写入路径。

当前状态：整体架构和边界已建立；Graph Wiki 进入详细设计；海马体、工作记忆和程序性记忆只保留最小契约。
