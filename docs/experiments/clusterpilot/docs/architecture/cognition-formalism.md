# 认知内核的数学模型与计算机表示

> **历史资料，限复核实验。** 摘自 [ClusterPilot f37bbe76](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/architecture/cognition-formalism.md)。以下项目路径和运行说明属于当时的完整宿主。先读[复验范围](../../README.md)。当前内核以 [oh-my-brain](../../../../../README.md) 为准。

供接手图引擎、检索和治理的开发 Agent 对照自然语言、数学对象与 Rust 实现。先读[认知内核设计](cognition-kernel.md)，再用本页检验一个问题——「刚接入的东京机 21 归谁维护？」

**方向已定。** 同一套图引擎承载多层实体网和独立抽象网。用户自选的外部 AI Harness 从问题出发，选定入口后局部展开。[获准的前台助手可直接改图](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/architecture/system.md#前台助手如何直接修改认知)，中枢程序与治理 Pi 在后台核对变化、整理层次。程序生成获准投影，影响行动的判断按需核对依据。当前目标是让新助手认清资源，并对获准资源如臂使指。

**区分设计和实现。** 下文的数学模型与短例用于推导规则。可运行的代码见[内存图与持久化](#内存图与持久化)和[内核调用边界](#内核调用边界)。[认知内核本地原型](../delivery/results.md#认知内核本地原型)与[旧只读试点](../delivery/results.md#资源管理试点的已有基线)分别验收。生产服务协议、长期落盘格式和成本阈值仍可调整。

## 两张网与一个引擎

在固定组织、已提交图版本 $v$ 和有效时刻 $t$ 上，令 $E,S,C$ 分别为具体实体、可引用集合和抽象概念的有限标识集，三者两两不交。记实体网顶点集为 $V=E\cup S$。临时结果可以没有永久标识。省略下标时均指同一快照。

$$
\mathcal G_{v,t}=(G_E,G_C,B,M,H,\mathcal D,\mathcal A,\mathcal P)
$$

| 符号 | 含义 | 对应的计算机表示 |
| --- | --- | --- |
| $G_E=(V,R_E)$ | 实体、集合及同层或跨层的持续关系 | 对象记录、关系记录、参与者索引 |
| $G_C=(C,R_C)$ | 概念及其联系，先按单层自由图组织 | 同一套记录，单独校验标识空间 |
| $B\subseteq S\times V$ | 集合直接包含哪些成员 | 直接引用和反向索引，或已核实的成员规则 |
| $M\subseteq E\times C$ | 哪些实体归属哪些概念 | 多对多引用，正查字段，反查成员 |
| $H\subseteq V\times L$ | 长期组织中节点出现在哪些层，$L$ 是层的集合 | 可维护的层次与放置记录，允许同一身份出现多次 |
| $\mathcal D,\mathcal A$ | 字段定义与有依据的具体值 | 基础定义、概念定义、对象自有字段、各自的迷你 Wiki |
| $\mathcal P$ | 成员、定义、断言或值的依据 | 引用获准的日志编号、来源版本、有效范围和时间，原始日志独立保存 |

### 关系与身份

在任一网中，令 $X$ 为该网的顶点集。一条关系的候选表示为

$$
r=(i,\tau,((\rho_j,x_j))_{j=1}^{k},a,\phi,p),\qquad x_j\in X,\quad k\ge 2.
$$

$i$ 区分同一批对象之间的不同联系，$\tau$ 表示含义，$\rho_j$ 是角色，$a$ 为必要属性，$\phi$ 为适用条件，$p$ 引用依据。角色序列用于存储，顺序本身不决定语义。普通联系可以省略无关的附加信息。反查保留原角色。约束写在它实际约束的范围内，不能把模型生成的文字直接当成可执行条件。

成员关系与字段继承独立。记 $B^+$ 为非空成员路径，$C(e)$ 为实体直接归属的概念。以下成员集合按快照定义，实际返回还要经过授权。

$$
\mathrm{members}(s)=\{e\in E\mid(s,e)\in B^+\},\qquad
C(e)=\{c\in C\mid(e,c)\in M\}.
$$

$$
D(e)=\mathrm{merge}\left(D_0,D_e,\{D_c\mid c\in C(e)\}\right).
$$

建议禁止集合循环包含，普通联系允许成环。合并字段前核对含义、类型和单位。冲突未解时保留未知，不按名字覆盖。缺少实际值时不填默认事实。团队的成员不能通过 $B$ 继承操作许可，概念之间的普通联系也不自动传递字段。

### 长期层次和查询投影

**Pi 维护的是可持续使用的组织。** 前台助手可以直接更正获准范围内的归属。后台 Pi 根据个人或组织的意图、成员事实和使用反馈，决定哪些集合值得保留、怎样分层、哪些联系需要校正。Rust 校验差异、来源和权限。有权的人可以调整，影响重大时按[分级治理](resource-model.md#自动发现与分级治理)复核。$H$ 可稀疏保存，也可由已维护的组织规则导出。层号没有全局业务含义。归入同一层不证明互属。

**查询只改变本次看到什么。** 对主体 $u$、问题 $q$ 和本轮线索 $F$，程序生成

$$
Y=\pi_{q,F}\bigl(\mathrm{visible}_u(\mathcal G_{v,t})\bigr).
$$

$Y$ 可以折叠、展开、从设备反查项目、临时按地域重排。显示坐标与临时分组都不回写 $H$ 或 $B$。只读查询前后共享图版本不变。权限过滤作用于字段、关系、成员、来源及其衍生摘要。上式给出语义，实现不必每次复制或扫描全图。

## 首次接入与分层返回

**约定。** 新助手首次接入就收到它能看见的最上层。以主体 $u$ 为例，先按组织、授权和时间得到可见图 $G_u$。在其中选取适合整体展示的集合 $S_u$，覆盖不到的具体实体记为 $D_u$。$E_u$ 为可见实体，$\mathrm{cover}_u(s)$ 只沿允许披露的成员联系表达覆盖。$X_u$ 是需要单列的可见例外。

$$
D_u=E_u\setminus\bigcup_{s\in S_u}\mathrm{cover}_u(s),
\qquad
Y_{\mathrm{init}}=\pi_{\mathrm{top},\,S_u\cup D_u\cup X_u}(G_u).
$$

$Y_{\mathrm{init}}$ 包含相应的可见联系、适用范围和可展开引用。若 $S_u$ 为空，可从独立对象开始。若只有一个获准的副本，直接从它开始。无权看上层分组时不得借折叠位置暴露它。组织层次允许交叠，「最上层」取决于当前可见范围，不能用全图最大层号代替。

例如海外服务器含东京机 21，另有一台未分组的 Mac。团队维护整个集合，唯独东京机 21 另有安排。首次给出海外服务器、维护团队及联系，同时列出独立的 Mac 和例外东京机 21。东京机 21 仍用同一个标识。此后问 Mac 可以直接查它，无需重复概览。

**实现假设。** 上式定义要保留的内容，不要求遍历所有成员再做差集。可试用受权限和版本约束的成员索引与例外记录，按需分页。未能核对全部例外或返回量受限时，要说明范围、未完成项与继续入口，不能将局部结果写成无例外的总括。不同分支可停在不同层。

## 从问题定位入口，再决定是否展开

> **联想负责发现线索，关系负责组织认知，确定性核验负责保障关键决策。**

**已有明确对象。** 设 $x$ 是上下文中的引用，$\mathrm{resolve}_u(x)$ 核对主体、组织、身份、代次及当前有效范围。成功时直接取 $F_0=\{\mathrm{resolve}_u(x)\}$。失败时不给出替代目标，保持未确定。助手可要求重新选择。自然语言问句本身不触发搜索。

**主动选择搜索。** 设 $q$ 为线索，$I_u$ 为获准索引内容。仅在调用者选择搜索时，按所选方法集合 $J$ 召回候选。$J$ 可以只含关键词或只含语义，也可组合。名称和别名可以作为词项处理。

$$
K_u(q,J)=\mathrm{select}_k\left(
\bigcup_{j\in J}\mathrm{retrieve}_j(q,I_u)
\right).
$$

候选按原图引用去重，保留命中原因。返回前按当前权限和版本再次核对，旧索引不得泄露已撤回的内容。从「境外那批机器」联想到「海外服务器」只确定了可能的入口。助手选择引用，再查图中已核实的整体分工。没有命中时仍可换线索或询问用户。候选集 $K_u$ 不等于事实集合，也不构成授权。

**沿图探索。** 入口可以来自首次投影、已有上下文、前一次查询或选中的候选。每一轮重新校验引用与可见图。外部助手决定下一步，程序只围绕本次范围返回内容。

$$
Y_i=\pi_{q,F_i}(\mathrm{visible}_u(\mathcal G_i)),\qquad
a_i=\mathrm{Harness}(q,Y_0,\ldots,Y_i).
$$

$a_i$ 可表示停下、展开成员、正查反查、筛选、核对依据或另找线索。图版本变化时重新核实相关事实，不能混拼旧关系与新成员。上式描述调用者的选择，不要求第二层保存助手历史。返回内容可含原图引用、事实、适用范围、未知项、证据入口、继续方向与截断标记。

### 排除影响需要什么证据

[停机问题](resource-model.md#从已知对象核对停机影响)中，设 $W$ 是已核实、允许向主体披露的受影响业务集合。$\mathrm{covered}$ 表示对所问范围的覆盖已证实，包括间接依赖、在途任务、网络职责、替代条件和时效。$\mathrm{covered}$ 的成立必须有独立于检索结果的依据。完整性未知、观察冲突或权限不足以确认时，不能把 $\mathrm{covered}$ 当作成立。

$$
\mathrm{impact}=
\begin{cases}
\text{有影响} & W\ne\varnothing \\
\text{核验范围内未发现影响} & W=\varnothing \land \mathrm{covered} \\
\text{尚无法排除影响} & \text{其他情况}
\end{cases}
$$

已知一项影响且未查全时，仍需说明其余未核清。结果只对所述范围和时刻有效。如何证明覆盖取决于真实登记和观测能力，当前试点尚无任意业务的覆盖保证。范围外的信息不能通过提示反推。三种结果都不发起操作，也不签发许可。

## 从日志确认成员，从约定推导职责

**认知的形成可以自下而上，认知的应用可以自上而下。** 维护时，程序把设备登记、实际观察和生效的组织约定分别留在可核对的日志中，Pi 查获准日志判断设备放在哪里。查询时，沿已确认的成员和仍有效的上层规则求得职责。用户的原话决定约定的范围，程序记录谁有权作出约定、何时生效及适用例外。仅根据旧维护记录汇总出的现象不产生覆盖未来成员的规则。

以组织指定「以后所有海外服务器都由运维团队负责」为例，令 $s$ 为海外服务器集合，$g$ 为运维团队，$e$ 为东京机 21。以下规则只适用于明确约定覆盖每个符合条件的成员，包括后续新增成员的情形。

$$
\frac{
\mathrm{member}(e,s,t)\quad
\mathrm{rule}(g,s,t)\quad
\mathrm{scopeOK}(e,g,s,t)
}{
\mathrm{responsible}(g,e,t)
}
$$

前提必须有依据。`scopeOK` 要求适用条件成立、例外核对充分且没有未解决的冲突。缺少证据或看不到例外时保留未知。明确排除时只说明本规则不适用。即使规则已确认，也不能推出某个人值班、某个 Agent 有重启权或团队实际执行过维护。其他类型的集合关系不自动使用这条推导。

| 样本日志或查询 | 可确认的结论 | 不应产生的变化 |
| --- | --- | --- |
| 有权负责人确认面向未来的维护约定，记作 L1 | 一条有生效范围的团队职责 | 不枚举个人与机器的全部配对 |
| 登记日志 L2 记录东京机 21 的身份和实际机房，符合该组织的海外定义 | 核实后加入集合，可沿 L2、L1 和例外核验得出团队职责 | 名称带「东京」或向量相似本身不够 |
| 只问这批机器由谁负责 | 返回上层团队和约定 | 不自动展开团队和设备名单 |
| L3 记录单机移交或规则撤销 | 新查询依据生效时间和范围重新核实 | 迟到的 L2 不能恢复旧约定 |
| 只有过去 20 台的维护回执 | 可以核对已有记录，新机职责仍未知 | 不自动生成 L1 |

上述编号为合成示例。建议优先保存规则和成员，在查询时计算适用结论。若缓存，须能追溯规则、成员、例外、有效时间与授权版本。日志分别证明发生过什么，过期、互相矛盾或来源不明时不能证明当前状态。实际调用由具体主体向登记服务请求，目标独立验权，双方按请求编号核对回执。

### 单机移交与新增成员

[东京机 21 单独移交](cognition-kernel.md#东京机-21-单独移交)的实际讨论采用团队默认维护，另用固定名单作逻辑对照。两种前提由样本给定，无需让用户逐次选择。下例只查已核实的海外成员。每次传入同一时刻有效的分工，`checked` 表示该机适用的约定、例外与冲突已核清。单机接手同时明确排除原团队并指定本人。只知道原团队退出时，接手人仍待核实。

```rust
#[derive(Clone, Copy)]
enum Scope { AllMembers, Listed(&'static [u8]), Revoked }
#[derive(Debug, PartialEq)]
enum Owner { Team, Me, Unknown }
use Scope::*;
use Owner::*;

fn owner(id: u8, scope: Scope, taken_over: Option<u8>, checked: bool) -> Owner {
    if !checked { return Unknown; }
    if taken_over == Some(id) { return Me; }
    match scope {
        AllMembers => Team,
        Listed(ids) if ids.contains(&id) => Team,
        _ => Unknown,
    }
}

for initial in [AllMembers, Listed(&[20, 21])] {
    assert_eq!(owner(21, initial, None, true), Team);
}
// 移交后，持续约定保留，固定名单则移除 21。
for (scope, team_ids) in [(AllMembers, vec![20, 22]), (Listed(&[20]), vec![20])] {
    assert_eq!(owner(21, scope, Some(21), true), Me);
    let team: Vec<_> = [20, 21, 22].into_iter()
        .filter(|&id| owner(id, scope, Some(21), true) == Team).collect();
    assert_eq!(team, team_ids);
}
assert_eq!(owner(22, Listed(&[20]), Some(21), true), Unknown);
assert_eq!(owner(22, AllMembers, Some(21), false), Unknown);
// 本人结束接手后按现行约定重算，旧名单和已撤销的约定都不能自动恢复。
assert_eq!(owner(21, AllMembers, None, true), Team);
assert_eq!(owner(21, Listed(&[20]), None, true), Unknown);
assert_eq!(owner(21, Revoked, None, true), Unknown);
```

这里只验证给定快照里的职责。团队反查复用同一判断，示例枚举三台机器以对照预期结果。如何从自然语言取得明确指示、核对同名对象、发现跨集合冲突与更新缓存，仍需独立验证。

## 内存图与持久化

[本地原型](../delivery/results.md#认知内核本地原型)用 SQLite 保存事实和日志。A 将连接编为按对象、关系类型排序的正反两组邻接数组。用整数编号和偏移量定位区间。稀疏对象编号和稠密数组下标分开，重建后不向外复用旧下标。遍历拓扑不加载日志、属性正文或 Wiki。二元连接是遍历输入，多方关系保留独立身份和角色，不把同一关系中的每一对参与者都视为业务依赖。

[数组](../../node-rs/src/cognition/mod.rs)中，每个方向的邻接记录有关系类型、对端编号、关系编号三个 32 位整数。按每条记录 12 字节计算，N 个对象、E 条有向连接的编号与双向索引约占 `4N + 8(N+1) + 24E` 字节。估算不含 SQLite、增量、有效期、查询队列、去重集合和分配开销。查询不复制整张图。[写入](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/storage.rs)只替换受影响的邻接行，删空后保留空行遮盖旧数据。A 首次建图或增量行数与本轮触及行数之和超过 `max(512, N/4)` 时重建。阈值是原型选择。已取得的底层拓扑副本保留旧版本，不能绕过当前授权继续查询业务事实。

底层 `Graph::reachable` 只回答路径条件固定时的可达性。按节点去重不能证明业务可用、授权成立或所有路径均已查清。业务查询由 `Kernel` 先限定可见范围，多步遍历再区分同一对象所处的步骤。禁止直接向助手开放底层索引。

[快照 B](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/snapshot.rs)由宿主显式调用 `checkpoint` 合并。每 256 条邻接记录打成一个小端字节块，装入同目录的独立 SQLite 文件。只读连接请求 256 MiB 的 mmap 上限，进程常驻对象编号和偏移表，每个方向只缓存最近解码的一块。SQLite 负责映射和读取，仍有解码及复制成本。主库原子更新快照文件名、版本、摘要与变更行清单。再次打开时先做整文件摘要、布局、偏移和块长度检查，再回源补齐变更行。缺失、损坏或映射不可用时从主库构建 A。已经打开的读取错误须上报。快照只加速查询，长期备份必须保留主库，勿原地截断活动文件。

## 内核调用边界

先跑[临时工作空间](../delivery/acceptance.md#认知内核本地回放)。每个组织使用独立的本地数据库，宿主持有文件和 [Kernel](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/kernel.rs)。演示用固定时钟和临时身份。正式接入时由中枢认证主体、绑定任务、提供可信当前时间和递增版本的 [Policy](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/model.rs)。读写按对象、关系编号、字段、Wiki 和证据分开，写入还可限特定记录。多进程修改后旧句柄返回 `Stale`，须重开。不要向外分发原始库句柄。

| 调用者 | 入口 | 核对要点 |
| --- | --- | --- |
| 前台助手和用户展示与交互页的适配器 | [请求与返回](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/tool.rs) | 只接收 `stamp`、`levels`、`atlas`、`project`、`read`、`map`、`patterns`、`patterns_without`、`preview`、`simulate`、`apply`。引用由回复中的 `at` 和对象 `id` 组成。重新核对工作空间、主体、授权版本、图版本和有效时间 |
| 本机外接助手的 [MCP 适配](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/examples/world/pilot/mcp.rs) | [工具范围](../delivery/cognition-handoff.md#自主组织工具)与[写入事务](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/knowledge.rs) | 宿主签发 `learn` 时只为当前授权版本登记知识写权，普通策略保持只读。宿主解析会话引用，内核核对活跃任务、原作者类型和版本，只把已验证的知识变更交给同一图事务。MCP 不接收原始 `apply`、用户确认、授权、观测和回执写入 |
| [发现共性](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/frontend/resource-graph.md#从抽象网发现共性) | [一跳挖掘](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/patterns.rs) | `read` 的 `centers` 按 `at`、`after` 和 `limit` 取具体实体目录，省略层和内部连线。`patterns` 接收 `at`、`centers` 和 `budget`。`read` 的 `relation` 用 `at` 和关系 `id` 回取两端与授权依据。`patterns_without` 用 `request` 和 `relation` 暂时忽略一条可见、有效且接触本批中心的关系 |
| 整理与审计宿主 | [解释](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/interpret.rs)及[用途汇总](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/usage.rs) | `recent_centers` 与 `concept_usage` 需要全工作区复核权。`interpret_patterns` 还要治理写权限，只记建议，前台通用请求不能调用这些入口 |
| 用户展示与交互页的[全景](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/frontend/resource-graph.md#从全景进入局部) | [`atlas`](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/atlas.rs) 接受 `at`、`after` 和 `limit` | 按对象编号顺序返回当前页的身份、类别和名称，保留孤点。`arcs` 为页内可见的源、目标和关系编号。`boundary` 只标记查到有效跨页连接的本页端点。下页沿用版本及上页返回的 `after`。变更或过期须重新读取 |
| 按问题绘图 | `map` 接受与 `read` 相同的查询 | 在同一读事务内给出 `mapped.view` 和 `mapped.levels`。层级只取返回对象用到的层，有全拓扑权限才补齐层名和下层链。续查按同一版本的对象、关系和层标识合并。只要查询答案时继续使用 `read` |
| 资源与共用关系 | `dependencies` | 从已选对象沿 `requires`、`has_copy`、`hosted_on` 正向遍历。`shared` 为真时，从资源反向查使用者。以项目起查时先按正向结果选资源，再反查。两段共用预算，页面按资源和不同的项目身份归并。不能用此查询排除停机影响 |
| 立体分层和局部画面 | [层级](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/levels.rs)与[投影](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/projection.rs) | `Level` 定义层名、说明、下层引用和同高顺序。`Layer` 只放置一个对象，允许同一对象多次放置。按整批最终状态检查环、缺失下层及仍有对象的删除。完整层级目录要求能查全部拓扑。受限主体只见获准对象的位置标识 |
| 变更预演 | `preview` 与 `simulate` | 前者列差异与确认要求。后者在同一事务用原主体对照修改前后的 `owner` 或 `impact`，回滚试算。假设结果不能沿用原覆盖证明。实际提交仍需基于当前版本验权 |
| 登记与整理宿主 | [增量登记与分类](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/governance.rs) | `discover`、`govern`、`decisions`、`finish_task` 和 `reversal` 由宿主调用。模型建议、原始登记、审计、撤销和确认权限不由通用请求授予 |
| 探索者 | [查询](../../node-rs/src/cognition/query.rs) | `overview`、`search`、`plane` 用 `after` 翻页。已有引用直接 `explore`，按方向和类型组合多步，可重复。按对象及所处步骤去重。截断后同一任务用 `resume` 继续。游标单次有效，最多保留 64 个，重启丢弃。已知两端用 `route` 查最短路径，长路径仅返首尾和省略数量 |
| 按层查看和筛选 | `plane`、`filter` | 分别取实体网、概念网或指定层。只连本页可见对象，跨页和跨网关系按引用另查。筛选接收同一版本的 1 到 128 个候选编号和最多 8 个条件。全部符合才进入 `nodes`，无明确不符但缺值、单位不一致或定义冲突的进入 `unknown` |
| 需要依据时 | `details`、`owner`、`maintained_by`、`impact` | Wiki 按需取。概念归属带入字段定义，集合成员关系不带入。多方关系保留角色与条件。职责只按明确约定推导，无法核对全部例外时保留未知。影响只沿明确的依赖和承载关系反查，排除影响另需独立覆盖证明 |
| 读取前的宿主 | [副本交接](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/handoff.rs) | 提供受信的项目、副本、宿主机、设备代次、目标登记名和版本。复核 `select` 与 `recheck_read`，再由实际目标独立验权。本地检查不会发起读取 |
| 后台复核者 | [两份日志](../../node-rs/src/cognition/journal.rs) | 宿主送入回执和独立登记。按任务查改动及实际观察。只自动补有依据的副本、承载、构建登记或删除已证伪的构建职责。过期、迟到、同一时刻冲突和缺证均不自动改图。完整日志只开放给获准查全工作空间的复核者 |

全景每页最多 4,096 个对象和 16,384 条双方关系。最多检查 65,536 条可见且有效的邻接记录，达到关系或扫描上限而未查完时返回 `truncated`。仅拥有完整拓扑权限时附上本页的层名、深度和位置对应的对象编号。超过 16,384 个放置或 256 个层标识时整组省略。全景不传递属性、别名、正文、依据和多方关系。点选后按同一身份另查局部及详情。全景记录查阅的对象，不增加图版本。

[局部画面](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/cognition/projection.rs)以一个带版本的焦点为起点，双向展开 0 到 64 跳，包含最外圈已入图对象间的联系，多方约定整体保留。折叠时保留焦点、明确例外和归属歧义。汇总连接返回在 `bundles`，没有事实身份，不能据其授权。层高取到根的最长路径，允许并列和多个下层。旧工作区里未独立登记的层名按根位置读取。

探索、依赖、路径和影响查询每次的 `scans` 上限为 100,000 条可见且生效的匹配关系，`output` 上限为 512 条返回关系。隐藏记录的过滤仍有成本，预算不代表耗时上限。`explore` 和 `dependencies` 截断时可用 `resume` 续查。同一任务按顺序合并各页的对象和关系，后页可能引用前页对象。共享依赖反查时，已返回的关系仍计扫描，不重复返回。即使一页没有新关系，也要看 `truncated` 和游标。身份、策略或图版本变化、已用关系过期后，需重新查询。路径中段压缩用 `omitted` 表示，搜索尚未查完用 `truncated` 表示。影响查询的 `coverage_complete` 单独报告核验范围，和已发现的影响可以同时返回。过期、截断、权限受限或没有宿主证明时均不得排除影响。

**一跳挖掘预算。** 每次传入 1 至 512 个中心编号。扫描量按可见、有效的邻接项计算，同一关系在两个中心各读一次就计两项。每个中心最多 4,096 项，整批最多 100,000 项，`scanned` 与 `reused_scans` 共用预算。`output` 最多 512 条原始关系引用。每种结构先保留两个中心各两个不同邻居，放不下这四条依据就不返回该结构。每种最多 6 例，每例最多 4 个邻居。`incomplete` 列出没查完的中心，`sampled` 表示结构或例子有省略。两者都要与中心目录本身的翻页范围分开看。

原型保留稳定对象身份，允许修改名称和删除位置、属性及关系，暂未开放对象销毁。替换或移除已有依赖、承载、默认分工和字段定义需要宿主从独立确认入口提交。用户输入、Wiki 和回执正文不作为可执行规则。查询不触发模型或设备调用。

## 计算机中的表示

**存储草案。** 两张网复用对象、关系和参与者记录。按图和标识区分范围，引用稳定身份。下表给出逻辑模型。当前原型的持久化格式与调用方式见[内核调用边界](#内核调用边界)，尚未承诺跨版本兼容。

| 逻辑记录 | 建议保留的最小内容 | 常用访问 |
| --- | --- | --- |
| Object | 组织、标识、种类、名称、按需读取的属性和 Wiki 引用 | 按标识提取，按名称、别名和语义索引定位 |
| Relation / Participant | 关系标识、含义、条件、依据，另存参与者标识与角色 | 按关系查参与者，按参与者反查关系，避免多方拆成两两组合 |
| Member / ConceptOf | 集合与成员、实体与概念分别存直接引用或可核对的规则 | 从集合展开、从实体反查、按概念找实体 |
| Placement | 组织层次、对象引用或层次规则及版本 | 获准主体提交变更，查询只读。画面坐标单独计算 |
| EvidenceRef | 记录标识、来源、有效时间、接收时间、修订版本 | 按需查日志，迟到观察不能直接覆盖新事实 |
| Index | 词项或向量到获准原记录的引用、内容与权限版本 | 按变更增量重建，失效时回源核对 |

**空间上界。** 对定宽记录和稀疏索引，令 $N$ 为所有顶点数，$b,m,h$ 为显式保存的成员、跨网归属和层次位置数，$r,p$ 为关系和参与位置数。结构部分为 $O(N+b+m+h+r+p)$。若把每个顶点都放到每一层，$h$ 可达 $N$ 乘层数。向量、字段内容、规则、日志与缓存按实际字节另计。参见[重叠集合的反例](../delivery/results.md#重叠集合的遍历对照)。

**可独立验证的 Rust 片段。** 示例只演示如何保持两网内的端点类型、区分整体约定和历史汇总，以及哪些前提足够推出职责。输入已由上游验证，省略存储、身份核验、真实检索和网络。`Unknown` 和 `NotApplicable` 都不能当成已获授权。

```rust
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
struct Entity(u64);
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
struct Group(u64);
struct Concept(u64);

enum Resource { Individual(Entity), Collection(Group) }
struct Relation<T> {
    meaning: String,
    participants: Vec<(String, T)>,
}
type ResourceRelation = Relation<Resource>;
type ConceptRelation = Relation<Concept>;
struct Member(Group, Resource);
struct ConceptOf(Entity, Concept);

#[derive(Clone, Copy)]
enum Basis { OngoingRule, PastSummary }
#[derive(Clone, Copy)]
enum Check { Yes, No, Unknown }
#[derive(Debug, PartialEq, Eq)]
enum Decision { Responsible(Group), NotApplicable, Unknown }

fn apply_rule(team: Group, basis: Basis, active: Check,
              member: Check, scope_ok: Check) -> Decision {
    use Check::{Yes, No};
    match (basis, active, member, scope_ok) {
        (Basis::PastSummary, _, _, _) => Decision::Unknown,
        (_, No, _, _) | (_, _, No, _) | (_, _, _, No) => Decision::NotApplicable,
        (_, Yes, Yes, Yes) => Decision::Responsible(team),
        _ => Decision::Unknown,
    }
}

use Basis::{OngoingRule, PastSummary};
use Check::{Yes, No, Unknown};
let team = Group(7);
assert_eq!(apply_rule(team, OngoingRule, Yes, Yes, Yes), Decision::Responsible(team));
assert_eq!(apply_rule(team, PastSummary, Yes, Yes, Yes), Decision::Unknown);
assert_eq!(apply_rule(team, OngoingRule, Yes, Unknown, Yes), Decision::Unknown);
assert_eq!(apply_rule(team, OngoingRule, Yes, Yes, Unknown), Decision::Unknown);
assert_eq!(apply_rule(team, OngoingRule, Yes, Yes, No), Decision::NotApplicable);
assert_eq!(apply_rule(team, OngoingRule, No, Yes, Yes), Decision::NotApplicable);
```

上面的片段仅复核一个规则的局部判断。多个约定冲突需要先查适用范围和有效版本。不能按遍历顺序选择第一个结果。

### 折叠和影响判断的最小反例

下面的输入均已按权限过滤。只检查[初始投影](#首次接入与分层返回)中哪些具体实体要额外露出，以及排除影响所需的逻辑条件。假定选中的集合本身已经展示。这里不计算授权、选择集合、发现依赖或证明覆盖。

```rust
fn show_individual(covered_by_group: bool, exception: bool) -> bool {
    !covered_by_group || exception
}

assert!(!show_individual(true, false)); // 普通成员
assert!(show_individual(true, true));   // 单独移交的东京机
assert!(show_individual(false, false)); // 独立 Mac

#[derive(Debug, PartialEq)]
enum Impact { Affected, NoneInScope, Unknown }

fn impact(verified_hit: bool, verified_coverage: bool) -> Impact {
    match (verified_hit, verified_coverage) {
        (true, _) => Impact::Affected,
        (false, true) => Impact::NoneInScope,
        (false, false) => Impact::Unknown,
    }
}

assert_eq!(impact(true, false), Impact::Affected);
assert_eq!(impact(true, true), Impact::Affected);
assert_eq!(impact(false, false), Impact::Unknown);
assert_eq!(impact(false, true), Impact::NoneInScope);
```

在仓库根目录运行 `rustdoc --edition 2021 --test docs/architecture/cognition-formalism.md`。各示例只检验给定前提下的规则，外部助手和真实来源仍需[独立验收](../delivery/acceptance.md#从上下文到影响判断)。

## 复杂度与可证伪的预期

令 $T_0$ 为首次接入投影的成本，单独计算后续查询时不重复计入。第 $j$ 轮访问 $n_j$ 个顶点，扫描 $p_j$ 条成员或参与者引用，筛选、解析、验权、核验与读取开销为 $c_j$，输出量为 $o_j$。$L_j$ 为本轮实际选择的搜索及候选融合成本。邻接已索引且按查询状态查重均摊常数时，含首次接入和 $h$ 轮查询的工作量为

$$
O\left(T_0+\sum_{j=1}^{h}(L_j+n_j+p_j+c_j+o_j)\right).
$$

已知对象直接沿图查时 $L_j=0$，身份解析和依赖核验仍有成本。并行召回的墙钟时间另测。该式不含外部助手的推理和实际业务操作。输出前 $k$ 项不能保证只检查 $k$ 个候选。精确向量扫描可达 $O(nd)$，其中 $n$ 是候选向量数，$d$ 是向量维度。集合高度重叠、要求全部路径或追查完整影响范围时，仍可能触及全图或付出更高的路径枚举成本。

**首轮对照。** 使用相同授权、事实快照与问题。已知对象先测停用搜索后的直接展开。缺少入口时比较关键词、语义、二者联合、联合后按需展开。另对照固定深度自动展开。记录首轮入口命中率、漏掉的关键例外、选对目标或正确停止的比例、总扫描量、交互轮数、总输入和延迟。分别看「问团队」「查单机」「排除所有影响」三类任务。若首轮变短却漏掉例外，或总开销增加，就修正方案。先用[隔离对照](../delivery/acceptance.md#信息与资源组织的对照试验)验证，再按[已有研究](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/architecture/references.md#多层网络与集合)比较实际实现。

**下一步。** 准备包含同名集合、设备别名、权限收窄和成员例外的小样本，先替换候选列表验证展开与停止逻辑，再接真实索引评估召回。图存储选型和对其他项目的代码级比较单独记录，不以这份数学定义预选实现。
