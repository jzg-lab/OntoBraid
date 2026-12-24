# 上游项目设计参考

> 本文从 [ClusterPilot 的设计记录](https://github.com/jzg-lab/ClusterPilot/blob/8954d83952afdc743ac571fa211a974eac196849/docs/architecture/references.md) 迁入。通用实现以 [OntoBraid 内核](../src/cognition/mod.rs)为准，产品命令与验收条件属于当时的宿主。

本页供开发 Agent 核对上游能力与本项目的取舍。EasyTier 已用于真机组网。其余产品仅作设计参考，未在本项目真机集成。项目采用的职责边界见 [总架构](https://github.com/jzg-lab/ClusterPilot/blob/8954d83952afdc743ac571fa211a974eac196849/docs/architecture/system.md)，证据见 [验收记录](https://github.com/jzg-lab/ClusterPilot/blob/8954d83952afdc743ac571fa211a974eac196849/docs/delivery/results.md)。

## 跨会话记忆

[Anthropic 的工作中记录与会后整理](https://www.anthropic.com/research/components-of-agent-memory)和 [OpenAI 的 ChatGPT 后台记忆更新](https://openai.com/index/chatgpt-memory-dreaming/)可用于对照交接、约束和时效。公开说明没有给出可直接复现的内部存储方案。映射到项目的依据、公开题集和复核方法见[跨会话记忆实验](../docs/experiments/clusterpilot/docs/experiments/benchmark/continuity.md)。

## 本体设计与多方关系

供[第六项研究](https://github.com/jzg-lab/ClusterPilot/blob/8954d83952afdc743ac571fa211a974eac196849/docs/product/roadmap.md#第六项研究的起点)比较语义和表示方法。2026-12-18 核对公开文档、模型文件与部分源码，尚未运行上游引擎。下面先保留设计参考，原型的实现选择见[认知内核的存储取舍](#认知内核的存储取舍)。

### Palantir 的设计取舍

- [Ontology design: Best practices](https://www.palantir.com/docs/foundry/ontology/ontology-best-practices/) 按优先级列出领域驱动、减少重复、保护核心并允许扩展、组合优于深层继承。先明确使用者要做的决定，再把来源字段映射到熟悉的概念。「重复三次再重构」可作提示，不能作为 Pi 创建类别的硬门槛。
- [Structural guidance](https://www.palantir.com/docs/foundry/ontology/ontology-structural-guidance/) 区分结构化值、可复用的能力接口、直接连接和由对象承载细节的连接。例如一名员工在两个项目中担任不同角色，角色随具体任职关系变化。其平台将日期、角色、投入比例放到关联对象上，日常仍可直接从员工查项目。自研引擎可比较直接把信息放在关系或参与位置上的做法。
- [共享属性](https://www.palantir.com/docs/foundry/object-link-types/use-shared-property/)展示了怎样让类型引用公共定义。[Anti-patterns](https://www.palantir.com/docs/foundry/ontology/ontology-anti-patterns/) 中的 Time Machine 提醒不要为同一对象的每次历史变化复制一整套实体与关系。

### 开源模型和可直接阅读的文件

| 参考 | 到哪里看 | 可借鉴的能力和边界 |
| --- | --- | --- |
| TypeDB | [多元关系与部分匹配](https://typedb.com/docs/academy/7-understanding-query-patterns/7.2-relation-patterns/) | 一条配送关系同时写配送者、订单和目的地。可只凭部分角色查出其他参与者。省略某个角色不证明它不存在 |
| OpenCog AtomSpace | [Link.h](https://github.com/opencog/atomspace/blob/master/opencog/atoms/base/Link.h) 的 `HandleSeq _outgoing` | 一条连接保存一组引用，可连接多个节点甚至其他连接。引用序列本身没有解释谁是主机、谁是备机，仍需定义语义 |
| LinkML 与 Biolink | [属性定义](https://linkml.io/linkml/schemas/slots.html)与[实际 YAML](https://github.com/biolink/biolink-model/blob/master/biolink-model.yaml) | 查找 `named thing` 引用的 `synonym`，再看外层的值类型与多值约定。定义可以共享，每个对象的值各自保存。Biolink 的 `association` 另用主语、谓词、宾语和证据表达断言 |
| Wikibase | [Wikidata 声明](https://www.wikidata.org/wiki/Help:Statements)与[JSON 表示](https://doc.wikimedia.org/Wikibase/master/php/docs_topics_json.html) | 把限定条件和来源附在具体声明上。借鉴按需展开的做法，不引入全局证据评级 |
| Schema.org 与 W3C | [Turtle 文件](https://schema.org/version/latest/schemaorg-current-https.ttl)、[OWL 属性限制](https://www.w3.org/TR/owl2-primer/#Property_Restrictions)、[多元关系工作组说明](https://www.w3.org/TR/swbp-n-aryRelations/) | 在文件中查找 `schema:Person` 和 `schema:knows` 可对照类别与关系定义。OWL 可以用条件定义概念。用中间节点在二元表达中保存多方联系是一种编码选择 |

### 给自研引擎的对照题

1. **同类多条与多方一条。** 甲分别与乙、丙是朋友，可以一次查询或批量编辑，不能推断乙和丙互为朋友。对照「甲、乙、丙中任两人共同确认」这一条规则，拆成两两关系后必须仍能表达“任两人”。
2. **共享定义与实际取值。** 区分「显存」的单位定义、设备登记的总显存、当前可用显存。可按条件找出一组设备。当前值缺失时保留未知，不能因为设备支持这个字段就宣称够用。
3. **绑定对象与动态选取。** 「这两台机器」固定指向已选身份，「所有满足条件的机器」随实际状况改变。新增机器可以成为查询候选，能否使用仍由授权与目标验权决定。
4. **多方角色与条件作用范围。** 同一项目的主机、备用机和数据集要能一起查到，明确哪些限制属于整项安排、哪些只适用于某个参与者。验证部分匹配、反查、撤销、条件失效和权限收窄，检查是否丢失组合含义或泄露其他参与者。

### 形式概念分析和图模式的取舍

**已决定暂缓形式概念分析（FCA）。** FCA 可以对一批对象和当时已确认的特征计算共性。特征可由治理 Pi 随使用提炼，无需开发者事先列完。计算时仍要明确各项含义和哪些对象具备它们。若「显存」混用了整机总量和单卡容量，或未上报被当作没有，得到的分组会误导归类。先用[实际问题与 Wiki](resource-model.md#概念怎样逐渐丰富)核对定义。即使多台设备有相同内存字段，也不能据此把它们都归为服务器。当前[单字段复用](../src/cognition/governance.rs)尚缺独立的成员判据。

**本地采用一跳图模式挖掘。** 从已登记的有向联系中找重复结构，在属性稀疏时也有线索。[首轮实现](../src/cognition/patterns.rs)复用 Rust 双向索引，在局部统计[多个项目共用一个库](resource-model.md#怎样从几条关系中发现共性)等结构，[实测](https://github.com/jzg-lab/ClusterPilot/blob/8954d83952afdc743ac571fa211a974eac196849/docs/delivery/results.md#局部图模式与使用统计回放)已核对更新范围与回查依据。只有具体任务需要更长的路径或更复杂的条件时，再比较多跳挖掘算法。演示中的许多对象由同一模板生成，重复次数不能证明这种结构值得长期保存。

### 多层网络与集合

**第六项研究的候选表示，未选型。** 这里的字母只用于说明文献中的位置。项目采用的[两张网与一个引擎](cognition-formalism.md#两张网与一个引擎)另行区分长期层次、成员归属和临时投影。 参考 [Kivelä 等的 Multilayer Networks](https://arxiv.org/abs/1309.7233) 图 1。设对象为 V，当前投影的层为 L，图上实际出现的位置为 P ⊆ V × L。二元连线可写作 E ⊆ P × P，两端的层相同就是层内连接，反之为跨层连接。多方联系可保留一组带角色的参与对象引用，投影时再定位各参与者。避免为画线拆散共同条件。

对象集合 S ⊆ V 在图上圈出 P ∩ (S × L)。只想选中对象在某一层的出现位置时，可直接选 P 的子集。一个对象可属于多个集合，无需添加第四个坐标。试着区分概念的含义和当前符合它的对象。「我的办公设备」与「支持本地推理的设备」今天都可能只有一台 Mac，明天新增一台推理服务器，两组就可能不同。不能按当前成员相同合并概念。一次筛选的结果也无需自动成为长期概念。

### 关联矩阵的适用边界

[HyperNetX 源码](https://hypernetx.readthedocs.io/en/latest/_modules/classes/hypergraph.html#Hypergraph.incidence_matrix) 从参与记录构造稀疏关联矩阵。[XGI 源码](https://github.com/xgi-org/xgi/blob/main/xgi/linalg/hypergraph_matrix.py) 用矩阵与转置的乘积统计共同参与。这些是分析用例，不能证明适合持续写入的主存储。

用行表示设备、列表示项目，已核实的使用记 1。矩阵转置乘原矩阵可以统计项目两两共用的设备数。注意以下反例。

- 主机与备机互换，普通二值参与表完全相同。还原角色要额外编码。缺少记录也不等于已确认未参与。
- 一万个对象同属一个大类，展开全部无序对象对会得到 49,995,000 对。共属不能证明业务联系，查一台机器也不必生成全体配对。
- 连续压缩稀疏数组增删成员时可能需要重排。先比较直接查双向索引与按需批量计算，计入构建、维护和授权过滤成本。见[合成数组对照](../docs/experiments/clusterpilot/docs/delivery/results.md#集合归属的数组空间对照)。

## 认知内核的存储取舍

2026-12-20 整理，供维护[内核原型](cognition-formalism.md#内存图与持久化)时追溯选择。以下记录讨论中各方案回答的问题。只对自研 A 和 B 做过[同机合成测试](https://github.com/jzg-lab/ClusterPilot/blob/8954d83952afdc743ac571fa211a974eac196849/docs/delivery/results.md#认知内核本地原型)，没有证据给这些数据库做性能排名。

**从一次任务推导。** 一人公司可能很少同时发起查询，但一次排查会沿依赖走很远，也会穿过关联数特别多的设备。这个负载假设还要用实际任务验证。每走一跳都把属性、Wiki 和日志送给模型，会放大往返和上下文成本。内核先在本地查编号和连接，按需载入正文。已知两端可压缩长路径，探索未知范围时留游标。改动需要和操作记录一起提交，失败后能恢复。

| 讨论过的路线 | 对这次设计的启发 | 此版取舍与重评条件 |
| --- | --- | --- |
| [SQLite](https://www.sqlite.org/) | 本地事务、索引和现有 Rust 工程的接入成本 | 用一份主库保存事实、变更记录和可重建的拓扑数据。先让程序走邻接数组。若写锁等待或大批提交成为瓶颈，记录并发和延迟再比较 |
| [RocksDB](https://github.com/facebook/rocksdb) 和 [redb](https://github.com/cberner/redb) | 两种嵌入式键值存储候选。可按起点、类型、终点分别组织正反索引 | 换底层后，仍要实现图语义、两向一致性、权限和日志。出现明确写入压力或依赖约束时，再用同一套数据测写入、重开和恢复。redb 只是候选，工程未引入 |
| [LadybugDB](https://github.com/LadybugDB/ladybug) | 借鉴按邻接区间访问连接的思路。拓扑遍历和属性读取可以分开计量 | 本版自研双向 CSR，直接提供按任务收敛的工具。若复杂模式匹配或大规模分析占主要成本，再对照现成属性图库。本版没有实现通用 Cypher、列式引擎或 OWL、SHACL 推理 |
| [Meta TAO](https://www.usenix.org/conference/atc13/technical-sessions/presentation/bronson) | 从已知对象按关联类型取局部结果。关注调用方需要什么接口 | 借鉴访问方式。分布式缓存和大规模复制暂未引入。是否需要分布式读服务要另测并发、时效和撤权传播 |

**A 与 B 如何共存。** 两者共用同一份事实、同一个查询入口、相同的邻接顺序和局部更新规则。A 将基础连接留在内存。B 把基础连接存成可重建的只读快照，保留内存中的编号、偏移与变化行，由 SQLite 请求文件映射。两者都能表达多层实体、单独的概念平面和跨网归属。三维坐标属于展示，不能决定身份、依赖或权限。

**下一次选型要补的证据。** 用真实规模和分支分布测稳定驻留内存、冷启动、深查尾延迟、高度数节点修改以及合并快照的耗时。将纯 SQL 查询也放进同负载对照，再判断默认方式是否应改变。现有数据只能说明这个样本里 A 深查更快、B 重开更快。
