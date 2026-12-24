# Oh My Brain

供软件嵌入的本地认知引擎。把现实中的对象、事实和抽象概念连接起来，让一个刚接入、没有旧聊天的助手也能从用户说的概念找到具体资源，核实当下的情况，再由宿主执行获准任务。跨会话记忆是其中一个用途。这个仓库面向接入引擎和复验结果的开发者。

[四项阶段成果与固化版本](docs/experiments/README.md) · [五套测评与每项模型](docs/experiments/standings/README.md) · [拆分前后逐题复验](docs/experiments/host-split/README.md) · [原实验室与探索轨迹](docs/experiments/clusterpilot/README.md) · [产品实现](https://github.com/jzg-lab/ClusterPilot)

举个例子。用户说“东京 21 以后由我维护”，助手先定位设备，读它周围的团队、集合和例外，再更新负责人。旧记录可用于追溯。其他海外机器仍按原来的规则处理。哪些关系只能有一个当前值、谁有权修改、什么算最新，由接入方明确。引擎不会把任何新说法自动当成真相。

## 本地试用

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

- 默认库从 [ClusterPilot 314c4964](https://github.com/jzg-lab/ClusterPilot/tree/314c49648334b24bbf0da8e8444c761fe8e99122/node-rs/src/cognition) 提取。SQLite 保存事实和日志，双向 CSR 支持局部探索，可选映射快照。实体有层次，概念可跨层连接。仍保留部分原项目的类型和经验查询语义。
- 可信宿主根据用户授权安装策略，绑定身份、任务和时间，通过 Kernel 限制查询与变更。前台获准后可直改，后台按操作日志和执行轨迹局部复核。原始 Store、Graph、安装策略的入口和实验程序只给可信宿主。库本身不运行后台 Agent。
- 查登记用 `Kernel::query`。需要核验关系时，可信宿主可选 [Kernel::query_current](src/cognition/current.rs)。`RequireObserved` 要求沿途每一条关系有相符且未过期的观测。`WhenObserved` 另允许尚无观测的登记，并单列数量。证据只核对关系。查询所得不代表资料已登记齐全，未走通时保留未知，行动前向来源及执行服务重查。详见[接入和复核](docs/experiments/live-paths/README.md#宿主接入)。
- `resources` 功能提供资源交接和访问判定。真实设备连接、凭据、执行与用户展示与交互页由 ClusterPilot 管理。这里没有部署服务，未发布软件包。
- [早期设想](docs/origins/README.md) 保留原有历史。继续采用“不同岗位长成不同专家”、重复不提高事实可信度、整理索引不能制造新事实、知识可随模型迁移的原则。早期的分仓和逐条人工审核设想不作为接入要求。

## 如何判断升级是否值得

先看[当前关系与多跳探索](docs/experiments/live-paths/README.md)，从[交互报告](docs/experiments/live-paths/comparison.html)查看证据如何改变路径。重跑和检查输出完整性按[复验步骤](docs/experiments/live-paths/reproduce.md)操作。该目录保留实验协议、实现、脱敏数据和限制。接入新项目时先确认来源、对象标识与关系的替换规则，查实后再判断是否应迁移选路策略。

要判断收益是否来自连接，先看[相同训练条件下的对照](docs/experiments/live-paths/README.md#公开开发集的三次测量)和[未见标题](docs/experiments/live-paths/README.md#陌生资料和错误连接)。交给新助手的材料按[原文交接](docs/experiments/live-paths/README.md#给新助手看多少原文)复验。接入实际宿主前，先核对[尚未解决的跨会话条件误读](docs/experiments/live-paths/README.md#旧能力保住了吗)。

追溯方向选择时看[关系与有效事实实验](docs/experiments/relations/README.md)，用[交互报告](docs/experiments/relations/comparison.html)逐题核对进退，重跑时按[复验说明](docs/experiments/relations/reproduce.md)操作。第一轮四套基准和拆分检验见[跨任务实验](docs/experiments/breadth/README.md)。数据库助手的 184/200 来自[历史 `deepseek-v4.1-flash-1214` 专项实答](docs/experiments/standings/README.md#历史数据库任务换模型差多少)，40 道题按五种顺序运行。每次扩展通用库，保留原专项策略，逐题检查有没有丢掉已经做对的任务，单独列出关键错误。下一步在新项目验证有歧义的交接材料、同名实体和多值关系。实验规则尚不能直接授权实际操作。

评估新方法前先看[五套测评和参考位置](docs/experiments/standings/README.md)。本轮生成用本机 `Qwen2.5-1.5B-Instruct`，检索、程序直答与历史成绩分列。用[交互对照](docs/experiments/standings/comparison.html)切换方法、题组和对照表。想判断哪些分数可比、哪些领先做法值得借鉴时，核对[论文、公开清单与协议差异](docs/experiments/standings/sources.md)。要复算或换模型再跑，按[离线复核与重跑步骤](docs/experiments/standings/reproduce.md)操作。
