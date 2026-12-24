# OntoBraid

**可嵌入应用的本地 Rust 认知引擎。** 把现实中的对象、事实和抽象概念连接起来，让一个刚接入、没有旧聊天的助手也能从用户说的概念找到具体资源，核实当下的情况，再由宿主执行获准任务。跨会话记忆是其中一个用途。这个仓库面向接入引擎和复验结果的开发者。

[English](README.md) · [内核](src/cognition/mod.rs) · [接入与升级](docs/embedding.md) · [双网工作台](studio/README.md) · [题库与轨迹](bench/README.md) · [研究与论文选题](research/README.md) · [阶段记录](docs/experiments/README.md) · [ClusterPilot](https://github.com/jzg-lab/ClusterPilot)

[![OntoBraid Studio 中的素材库、项目副本与设备关系](studio/figures/studio.png)](studio/README.md)

在仓库根目录运行 `bash studio/start.command`，即可打开合成样本和只读实验室。只想复查 408 道题与 122 个历史批次，可运行 `python3 -B bench/lab.py`。另见[五套公开测评](docs/experiments/standings/README.md)和[宿主拆分前后逐题复验](docs/experiments/host-split/README.md)。

## 连接信息带来了多少收益

在 HotpotQA 的 7,405 道公开开发题上，我们固定训练问题、阅读模型、原文预算和判分方法，让 CatBoost 在文章配对时多看一组线索，包括文章是否提及对方标题、提及方向和邻近的关键词。

| 同题对照 | 基线 | 加入连接 | 净变化 |
| --- | ---: | ---: | ---: |
| 找齐两篇支撑文章 | 6,107 | 6,828 | **+721** |
| 桥接题整答正确 | 2,660 | 2,912 | **+252** |
| 比较题整答正确 | 783 | 782 | −1 |
| 全部整答正确 | 3,443 | 3,694 | **+251** |

**需要从一个对象找到另一个对象时，连接最有用。** 同一阅读模型有 327 题从错变对，76 题从对变错。单独加入“文中提到另一篇文章的标题”这一个特征，已经净增 187 题。[这组对照](docs/experiments/standings/README.md#连接本身有多大作用)验证了关系信息的价值，未比较图存储实现。

## 五套测评的代表成绩

各行使用各自的任务策略。参照最高值取自[选定的公开表格和结果清单](docs/experiments/standings/sources.md)。我们多次用公开题调整过方案，模型、预算和流程也有差异。**尚未提交官方榜单，没有官方名次或跨任务总分。**

| 测评与指标 | 本项目 | 模型与分工 | 参照最高值 |
| --- | ---: | --- | ---: |
| CL-Bench 数据库奖励 | **33.57333** | DeepSeek 历史实答，184/200 | 22.05333 |
| MemoryAgentBench 262K 多跳冲突 | **56/100** | 路径直答 12 题，Qwen 答 88 题 | 39% |
| MemoryAgentBench 262K 单跳冲突 | **96/100** | 路径直答 63 题，Qwen 答 37 题 | 95.3% |
| LongMemEval-S 双方证据前五全中 | **94.04%** | MiniLM 检索与重排，442/470 | 97.87% |
| HotpotQA 开发集找齐两篇 | **92.21%** | CatBoost 配对，6,828/7,405 | 97.52% |
| LoCoMo 混合分 | **45.03** | MiniLM 选材，Qwen 整理及作答 | 51.6 |

- 数据库使用 `deepseek-v4.1-flash-1214`，40 题按五种顺序运行。参照为 2026 年 7 月 18 日 CL-Bench 快照的 12 个系统。另有频谱、队列和扑克三项使用专项程序，均未调用生成模型。
- 本机生成使用 `Qwen2.5-1.5B-Instruct` Q4_K_M。冲突题按上游子串规则计分，参照 SeaMem 表 D.2 的 18 个配置。扩大范围后单跳另有 96 分。多文档题本机为 60，参照最高为 82。
- 找齐证据和答对问题分开计分。HotpotQA 整答正确率为 49.89%。LoCoMo 混合分含 446 道对抗题，普通题 F1 为 36.38。各组共 1,400 份回答缺指定裁判，保留空分。

[逐项分数与模型](docs/experiments/standings/README.md) · [机器可读数据](docs/experiments/standings/results/summary.json) · [离线复算](docs/experiments/standings/reproduce.md)

## 在 ClusterPilot 里表现如何

[历史对照](docs/experiments/host-split/README.md)在 ClusterPilot `f37bbe76` 和 `2be4760f` 上都通过 **390/408**，[逐题结果](docs/experiments/host-split/comparison.json)完全一致。这里包含程序检查，单看前台助手任务为 **178/196**。标准前台查询登记，未启用可选的当前关系核验。仍有 12 次本应停止却尝试读取，集中在跨会话条件判断。测试只读写隔离副本，产品验收尚未通过。

[当前 Git 依赖版本](docs/embedding.md#本次接入记录)已复验构建、数据库和浏览器行为，本轮未重新调用模型。

## 一个例子

用户说“东京 21 以后由我维护”，助手先定位设备，读它周围的团队、集合和例外，再更新负责人。旧记录可用于追溯。其他海外机器仍按原来的规则处理。哪些关系只能有一个当前值、谁有权修改、什么算最新，由接入方明确。引擎不会把任何新说法自动当成真相。

## 本地试用

Rust 包名现为 `ontobraid`。旧项目可以保留依赖键 `oh-my-brain`，在该依赖中加上 `package = "ontobraid"`，沿用原有的 `oh_my_brain` 导入。历史提交仍使用原包名。

需要 Rust 1.89 或更新版本及本地 C 编译工具。两个示例只开内存库，退出即清空。第一个把两个观察写到同一概念下。第二个从“归档”沿概念、项目和副本找到两台同名设备。

```sh
printf '%s\n' '{"topic":"Tokyo","value":"v1"}' '{"topic":"Tokyo","value":"v2"}' | cargo run --locked --example notebook
cargo run --locked --example current_paths
cargo test --locked --all-targets
cargo test --locked --all-features --all-targets
```

第一个示例依次得到 `["v1"]` 和 `["v1","v2"]`。从 [notebook.rs](examples/notebook.rs) 看写入、邻域查询和详情读取，从 [kernel.rs](src/cognition/kernel.rs) 看权限、版本与日志，从 [工具定义](src/cognition/read-tools.zh.json) 看助手可用的只读入口。

从 [current_paths.rs](examples/current_paths.rs) 看如何接入带核验的局部探索。第二个示例的设备编号依次为 `[21,22]`、`[22]`、`[21,22]`、`[22]`。托管登记一直没变，证据先发生冲突，随后澄清，最后到期。管理员每次只复核有疑点的关系。

## 接入边界

[ClusterPilot 已按版本依赖本仓库](docs/embedding.md#本次接入记录)。[构建用源码](docs/embedding.md#use-a-fixed-source-version)包含核心库和开发工作台所需代码，免下载试验历史。查运行逻辑从 [src](src/cognition/mod.rs) 和 [examples](examples/) 开始。独立可视化在 [Studio](studio/README.md)，合成场景与评分方法在 [Bench](bench/graph.md)，历史源码在[版本归档](bench/editions/README.md)，逐次结果见[实验记录](docs/experiments/README.md)，论文依据见[研究资料](research/README.md)。

- 默认库从 [ClusterPilot 314c4964](https://github.com/jzg-lab/ClusterPilot/tree/314c49648334b24bbf0da8e8444c761fe8e99122/node-rs/src/cognition) 提取。SQLite 保存事实和日志，双向 CSR 支持局部探索，可选映射快照。实体有层次，概念可跨层连接。仍保留部分原项目的类型和经验查询语义。
- 可信宿主根据用户授权安装策略，绑定身份、任务和时间，通过 Kernel 限制查询与变更。前台获准后可直改，后台按操作日志和执行轨迹局部复核。原始 Store、Graph、安装策略的入口和实验程序只给可信宿主。库本身不运行后台 Agent。
- 查登记用 `Kernel::query`。需要核验关系时，可信宿主可选 [Kernel::query_current](src/cognition/current.rs)。`RequireObserved` 要求沿途每一条关系有相符且未过期的观测。`WhenObserved` 另允许尚无观测的登记，并单列数量。证据只核对关系。查询所得不代表资料已登记齐全，未走通时保留未知，行动前向来源及执行服务重查。详见[接入和复核](docs/experiments/live-paths/README.md#宿主接入)。
- `resources` 功能提供资源交接、访问判定与宿主事务。真实设备连接、凭据、执行与用户展示与交互页由 ClusterPilot 管理。这里没有部署服务，未发布软件包。
- [早期设想](docs/origins/README.md) 保留原有历史。继续采用“不同岗位长成不同专家”、重复不提高事实可信度、整理索引不能制造新事实、知识可随模型迁移的原则。早期的分仓和逐条人工审核设想不作为接入要求。

## 如何判断升级是否值得

先看[当前关系与多跳探索](docs/experiments/live-paths/README.md)，从[交互报告](docs/experiments/live-paths/comparison.html)查看证据如何改变路径。重跑和检查输出完整性按[复验步骤](docs/experiments/live-paths/reproduce.md)操作。该目录保留实验协议、实现、脱敏数据和限制。接入新项目时先确认来源、对象标识与关系的替换规则，查实后再判断是否应迁移选路策略。

要判断收益是否来自连接，先看[相同训练条件下的对照](docs/experiments/live-paths/README.md#公开开发集的三次测量)和[未见标题](docs/experiments/live-paths/README.md#陌生资料和错误连接)。交给新助手的材料按[原文交接](docs/experiments/live-paths/README.md#给新助手看多少原文)复验。接入实际宿主前，先核对[尚未解决的跨会话条件误读](docs/experiments/live-paths/README.md#旧能力保住了吗)。

追溯方向选择时看[关系与有效事实实验](docs/experiments/relations/README.md)，用[交互报告](docs/experiments/relations/comparison.html)逐题核对进退，重跑时按[复验说明](docs/experiments/relations/reproduce.md)操作。第一轮四套基准和拆分检验见[跨任务实验](docs/experiments/breadth/README.md)。数据库助手的 184/200 来自[历史 `deepseek-v4.1-flash-1214` 专项实答](docs/experiments/standings/README.md#历史数据库任务换模型差多少)，40 道题按五种顺序运行。每次扩展通用库，保留原专项策略，逐题检查有没有丢掉已经做对的任务，单独列出关键错误。下一步在新项目验证有歧义的交接材料、同名实体和多值关系。实验规则尚不能直接授权实际操作。

评估新方法前先看[五套测评和参考位置](docs/experiments/standings/README.md)。本轮生成用本机 `Qwen2.5-1.5B-Instruct`，检索、程序直答与历史成绩分列。用[交互对照](docs/experiments/standings/comparison.html)切换方法、题组和对照表。想判断哪些分数可比、哪些领先做法值得借鉴时，核对[论文、公开清单与协议差异](docs/experiments/standings/sources.md)。要复算或换模型再跑，按[离线复核与重跑步骤](docs/experiments/standings/reproduce.md)操作。
