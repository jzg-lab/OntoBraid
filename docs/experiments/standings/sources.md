# 公开对照怎么读

供接手开发者核查来源。2026 年 12 月 23 日读取公开结果，日期按 UTC。开发 Agent 只在本机对照，没有替用户向任何评测方提交。数值所在列见 [references.json](results/references.json)，抓取摘要和计算见 [references.py](references.py)、[origins.json](results/origins.json)。每个位置只对所列的公开配置有效。多次调参使用同一批公开问题，模型、推理预算和索引构建不同。公开对照的名次不能代表全球实时总排名。

## CL-Bench

[官网](https://continual-learning-bench.com/leaderboard.html)的[数据快照](https://continual-learning-bench.com/leaderboard_data.json)标注 2026-07-18。12 个系统各含六项，逐项共 72 行，340 条轮次记录。[执行框架](https://github.com/pgasawa/continual-learning-bench/tree/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26)的任务总奖励与跨任务归一分不同。总榜最高 ICL Claude Sonnet 4.6 得 0.196006。项目没有一个系统的完整六任务结果，SQL、合成任务和销售采用不同策略，不取均值。单项与 12 个系统的同列奖励均值比。部分任务有一个系统只跑一轮，复算也保留仅五轮系统的结果。

| 所看策略 | 主要借鉴 | 本地验证入口 |
|---|---|---|
| [ICL](https://github.com/pgasawa/continual-learning-bench/tree/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26/src/systems/icl)，总体最高搭配 Claude Sonnet 4.6，频谱最高搭配 GPT-5.4 | 累积可见交互，跨时段保留观测 | [重复观测与反例](streams-plan.md) |
| [ACE](https://github.com/pgasawa/continual-learning-bench/tree/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26/src/systems/ace)，队列统计与代码适应最高 | 分开执行、复盘和整理，下一题使用已验证经验 | [统计与扑克策略](../breadth/studies.py)只测可复用统计，未复现 ACE 的多角色推理 |
| [Claude Code](https://github.com/pgasawa/continual-learning-bench/tree/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26/src/systems/claude)，数据库与扑克最高 | 保持会话，利用环境反馈和文件 | [历史选择重放](../breadth/database.py) |
| [ICL Notepad](https://github.com/pgasawa/continual-learning-bench/tree/5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26/src/systems/icl_notepad)，销售最高 | 有界记录跨实例携带，观察到实际值才修正 | [同商品变化](growth.py)，文件适配代替官方容器，单独诊断 |

### 历史数据库模型

[固定宿主的归档说明](https://github.com/jzg-lab/ClusterPilot/tree/314c49648334b24bbf0da8e8444c761fe8e99122/docs/experiments/benchmark/ascent)及[模型编号和策略](https://github.com/jzg-lab/ClusterPilot/blob/314c49648334b24bbf0da8e8444c761fe8e99122/docs/experiments/benchmark/ascent/roundchallenge/protocol.json)记录的是模型网关标签，无法由此认证远程权重。旧版调用端核对响应中的型号，失败的调用仍按请求的型号计。直接读取 `round6/notes`、`roundchallenge/challenge` 以及 `round7` 的三组记录。[复核方法](inventory.py)按每个批次的协议映射全部调用，同时检查字段提示与调用代码指纹、每轮 40 个任务位置和计分。复验目录里的 `summary.json` 用于交叉核对，不把这些调用加进本机 Qwen 的用量。

本机生成模型由 [GGUF 权重摘要与量化格式](https://github.com/jzg-lab/ClusterPilot/blob/314c49648334b24bbf0da8e8444c761fe8e99122/docs/experiments/limits/README.md)、模型头与[本轮清单](results/inventory.json)相互核对。语义编码器由[实验配置](https://github.com/jzg-lab/ClusterPilot/blob/314c49648334b24bbf0da8e8444c761fe8e99122/docs/experiments/benchmark/official/plan.json)与权重摘要核对。用于会话重排的交叉编码器单独[锁定权重和顺序](pair-rank-lock.json)。

## HotpotQA

[官方 Distractor 盲测](https://hotpotqa.github.io/)首行 Beam Retrieval，答案 EM/F1 为 72.69/85.04，支撑句 66.25/90.09，联合 50.53/77.54。本项目仅有公开开发集和训练文件结果。可看[论文表 3](https://arxiv.org/html/2308.08973v2#S5.T3)中 HotpotQA 的 7 个开发集文章检索配置，最高 EM 为 97.52。插入只对两篇文章恰好找对的比例。不同配置可能共享训练方法。

论文对问题和整条候选路径联合评分，保留多个候选直到下一次扩展。我们把这个想法缩小到已有的局部材料内，最多 10 篇，枚举最多 45 个组合，同一训练器改变关系线索。具体见[选材方案](paths-plan.md)。此实验不涉及开放域查找，也不证明某种内存图数据结构更好。

Beam Retrieval 的[选材阶段](https://arxiv.org/html/2308.08973v2#S4.SS2.SSS1.p1)采用 DeBERTa 编码器。论文另有[监督阅读器](https://arxiv.org/html/2308.08973v2#S4.SS2.SSS2.p2)，不能把阅读器的型号当成 97.52% 这项检索结果的生成模型。

## LongMemEval

[作者代码](https://github.com/xiaowu0162/longmemeval/tree/9e0b455f4ef0e2ab8f2e582289761153549043fc/src/retrieval)将只出现助手侧证据的会话从用户侧标记里剔除。计算用户会话检索跳过拒答题和无用户侧证据的题。[论文表 9](https://arxiv.org/html/2410.10813v2#A5.T9)按会话有 12 个配置，前五、前十的 Recall 最高为 0.762、0.862。代码同时输出任一命中与全部命中，表头只写 Recall。核对 BM25 时保留任一、全部与 nDCG。比较位置取全部命中，清洗版与初版分列，不报官网名次。S/M 是同一批问题的两档历史，不能合为 1,000 道独立题。作答覆盖全部题位。

[第三方索引](https://aimemorybenchmark.com/benchmarks/longmemeval)用于追溯原始报告。领先文章不能直接用同一把尺子量。

- [Supermemory](https://supermemory.ai/research/longmembench/) 的 97 标作 Recall@20 with aggregation，使用原文块、原子事实、时间信息与版本关联。检索时间、发生时间和有效状态需要分别理解。
- [Exabase](https://exabase.io/research/exabase-achieves-state-of-the-art-on-longmemeval-benchmark) 的 96.4 使用前 50 条和 Gemini 3 Flash。不同判题和材料预算会改变位置。
- [Mastra](https://mastra.ai/research/observational-memory) 的 94.87 是六类等权。记录日、提及日和相对日期分开保留。这个做法启发了日期和角色提示，本轮没有复刻其完整观察和反思系统。
- [Honcho](https://plasticlabs.ai/blog/research/Benchmarking-Honcho) 明确说明 M 版 88.8 来自 98 题。不能替代 500 题成绩。

核对版本后发现[2024 年检索脚本](https://github.com/xiaowu0162/LongMemEval/blob/6a92d1ab7a7f8815525e43048f752f59e1d711a9/src/retrieval/run_retrieval.py#L388)和[现有打印脚本](https://github.com/xiaowu0162/LongMemEval/blob/9e0b455f4ef0e2ab8f2e582289761153549043fc/src/evaluation/print_retrieval_metrics.py)只去掉 30 道拒答，输出 recall_all。[现有主脚本](https://github.com/xiaowu0162/LongMemEval/blob/9e0b455f4ef0e2ab8f2e582289761153549043fc/src/retrieval/run_retrieval.py#L395)又去掉 51 道没有用户目标的题。[原版 M](https://huggingface.co/datasets/xiaowu0162/longmemeval/tree/2ec2a557f339b6c0369619b1ed5793734cc87533)和[清洗版 M](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/tree/98d7416c24c778c2fee6e6f3006e7a073259d48f)逐题核对，500 个问题和参考答案相同，500 份会话历史均发生变化。[复核记录](results/releases.json)保留打印脚本的结果。空集合满足全部命中，旧版 470 分母有 51 次这种命中。该数字只作误差诊断。

## LoCoMo

[作者正式版](https://snap-research.github.io/locomo/static/paper/locomo.pdf)第 7 页表 2 和 3 共 21 个不同配置，排除人工和重复的 None 行。最高为 GPT-4-turbo 的 51.6，检索组最高为五条观察的 43.3。表 3 观察第四行的 k 印作 5，保持原表标注。[上游评分器](https://github.com/snap-research/locomo/blob/3eb6f2c585f5e1699204e3c3bdf7adc5c28cb376/task_eval/evaluation.py)把普通题的词级 F1 和对抗题拒答得分合计。四道无出处的题在上游召回记 1，实际原话覆盖排除这四题。作者 [GPT 适配](https://github.com/snap-research/locomo/blob/3eb6f2c585f5e1699204e3c3bdf7adc5c28cb376/task_eval/gpt_utils.py)按题型给时间提示或对抗二选一。我们所有试验都不把题型给前台。论文同列位置只是数字对照。

[第三方索引](https://aimemorybenchmark.com/benchmarks/locomo)列出的 [ByteRover](https://arxiv.org/html/2604.01599v1) 自报 96.1，论文列出 1,982 个题位，树状分层、按需深入。[Zep](https://www.getzep.com/research/memory-benchmarks/) 自报 94.7，读取 20 条边、10 个节点、10 个片段、5 条线程摘要和 5 条观察后重排，使用 GPT-5.4 评审。两者的模型裁判正确率与本地 F1 混合值不能放在一列。[本地试验](conversations-plan.md)分开测观察、原话、邻接与日期。

[REMem 的检索工具](https://arxiv.org/html/2602.13530#S3.SS2)把带日期的事件梗概和事实连起来，允许初次查找、沿图补读、判断是否还要继续。它在 SeaMem 对照表中用 GPT-5-mini 获得多文档列最高 82。[拒答分析](https://arxiv.org/html/2602.13530#S6.SS2)还分别计精确率和召回，适合发现“少答就能少错”的偏差。表 6 标注 446 道不可回答，REMem 拒答 344 次，精确率 73.3%，召回 56.8%。按微平均，精确率对应 252 次正确拒答，252/446 为 56.5%。仅据已发布的取整数字无法复原表内召回。我们按上游认可的两个固定短语计数，另列空输出，不用该表排位。

## MemoryAgentBench

[作者论文表 2、3](https://arxiv.org/html/2507.05257v4#S4.T3)保留 22 个不同配置，删除重复展示的 GPT-4o-mini。表 3 最高综合 60.6，GPT-5-mini。最长版每类的原始指标依[作者说明](https://github.com/HUST-AI-HYZ/MemoryAgentBench/tree/477003a471ba343a0ca54058c5dff2545656aae0#-clarification-on-evaluation-metrics)取值。事件、文档和冲突用 substring_exact_match，侦探和分类用 exact_match，电影用 Recall@5。两项裁判任务空缺时不合成总分。[第三方索引](https://aimemorybenchmark.com/benchmarks/memoryagentbench)仍未列出统一排名。

[SeaMem 表 D.2](https://arxiv.org/html/2612.13756v1#A4.T2)为另一组 18 个配置，综合最高 63.3。基础模型与轮次不同。分别对照两张表，不能把它们拼成更大的榜。SeaMem 按原始来源组织证据，将精确查找、跟随连接、全局覆盖分开。我们借鉴的是原始来源边界、增量补读和对不同任务单独测量。[试验记录](transfer-plan.md)区分专项策略与通用能力。仅在可见语料上离线建索引，没有完整模拟增量交互或计入所有前处理成本。

[独立路径研究](https://arxiv.org/html/2610.09193v1#S3.T1)的 262K 单跳、多跳为 88、36，也报告了部分参考值与最新可达关系不一致。[过期事实研究](https://arxiv.org/html/2610.36308v1)区分召回与被过期材料干扰。我们单列事后审计分组，所有原始错题仍计错。

在 [SeaMem 表 D.2](https://arxiv.org/html/2612.13756v1#A4.T2) 中，单文档、会话与多跳冲突最高列来自 GPT-5-mini 配 SeaMem，多文档最高来自同底座 REMem。事件、分类、推荐与单跳冲突最高来自 GPT-5.4-mini 配 SeaMem。侦探和摘要最高来自 GPT-5.4-mini 的长上下文。摘出局部回答线索与覆盖长故事需要区别对待。

**原第一名的波动和成本。** [试验轮次](https://arxiv.org/html/2612.13756v1#A4.p1)说明 GPT-5-mini 每格只做一轮，包含多跳的 39。GPT-5.4-mini 每格三轮，[表 2](https://arxiv.org/html/2612.13756v1#S4.T2)和 D.2 给出均值及样本标准差。SeaMem 综合 63.3 ± 0.6、单跳 95.3 ± 0.6、事件 87.4 ± 0.5。[模型用量](https://arxiv.org/html/2612.13756v1#A4.p3)三轮分别为 235.2、227.7 和 227.3 百万 Token，排除裁判。[波动分析](https://arxiv.org/html/2612.13756v1#A4.p4)在他们更早的配置上估计，比较两次单轮，单跳、多跳和事件约需相差 7、11 和 5 分才容易辨别。这是他们的经验值。不能当成跨模型的置信区间，也不能据此判定本机显著领先。

[表 6](https://arxiv.org/html/2612.13756v1#S5.T6)和[表 D.11](https://arxiv.org/html/2612.13756v1#A4.T11)会将命中拆成两步。先检查证据是否真的含有参考短语，再看证据到达时答对多少题。按[同一规则统计](visibility-plan.md)时，引用各行中的错误总数、没送到的错题数和条件命中率，逐项复算。候选来源在建库时由会话、文档等结构决定。已知道线索时可继续读相关对象，没有查找入口时给每个来源保留空间。论文多跳 100 题，去掉规划器后参考短语出现数从 50 降到 11，单跳同一对照仍为 99。说明多轮补读的价值与任务有关。未按这张单轮表给出名次。

### 公开回复复算

[复算脚本](published.py)在本机读取第三方已发布的文本，调用与本轮相同的上游计分器。没有运行第三方在线代码、调用外部裁判或把对照的回答交给本机作答模型。[输入指纹](results/published-files.json)与[逐项复算](results/published.jsonl.gz)只保留核对所需的摘要和数字。第三方给出了来源和顺序，缺乏逐题问题文本指纹。按子集、题号及已公开的上下文 ID 对齐。没有通过尝试不同排列挑选最高得分。只作为额外证据，不插进两张论文表。

| 来源与计分条件 | 单跳 262K | 多跳 262K | 单文档 | 多文档 | 全长事件 |
|---|---:|---:|---:|---:|---:|
| [LongMemOS](https://github.com/HUST-AI-HYZ/MemoryAgentBench/issues/26) 的[公开文件](https://github.com/LongmemOS/longmemos-benchmarks/tree/7d0c4aa2474e70ca8c6d804bbd9e65b428905ef9/public-audit-kit/memoryagentbench)按原输出复算 | 91 | 10 | 95 | 80 | 84.2 |
| [Loom](https://github.com/HUST-AI-HYZ/MemoryAgentBench/issues/28) 的[公开文件](https://github.com/ClickHouse/loom/tree/10b3a86907e62269fc9a399007dc30c71b72c41f/bench/results)去方括号内引用后复算 | 89 | 46 | 96 | — | — |
| [Omega 的补充说明](https://github.com/HUST-AI-HYZ/MemoryAgentBench/issues/29#issuecomment-7979969516)，作者自报，未见逐题文件 | 96 | 7 | 97 | 83 | 95.6 |

- LongMemOS 在摄取时不调用大模型，检索后交给 DeepSeek 阅读。按其清单验证三个原件，对 1,671 道可直接计分题复核。表内五项共 900 道，与自报逐题一致。分类把整行 `label: 数字` 交给上游精确匹配为 0/500，提取唯一数字为 457/500。侦探题整段 JSON 为 0/71，取 `answer` 字段为 61/71，按首字母展开用户可见选项为 67/71。最后一种和提取数字都逐题复现自报。电影推荐公布的是前十 23%，同一输出按前五重算为 14.0833%，和其问题帖中的补充数值吻合。400 份需要裁判的材料没有复判。
- Loom 按片段写入，生成带有原始出处的回答。按[其脚本](https://github.com/ClickHouse/loom/blob/10b3a86907e62269fc9a399007dc30c71b72c41f/bench/memoryagentbench.py)去引用后，表内三项共 300 道与其自报逐题相符，保留引用也不变。其 77.2% 统计四种长度，99% 事件分仅针对 65,536 档。另 100 道 Banking77 按其“标签出现在全文”得 95，按上游首行包含为 75，按上游精确匹配为 0。[作者已指出口径差异](https://github.com/HUST-AI-HYZ/MemoryAgentBench/issues/28#issuecomment-7930090398)。这反映了协议差异，无法据此认定模型不懂分类。
- Omega 这份表只覆盖 11/14 个子集、1,471/2,071 道题。侦探题整串匹配为 0，改用包含为 90.14%。[其余三项](https://github.com/HUST-AI-HYZ/MemoryAgentBench/issues/29#issuecomment-7986369684)采用了不同模型与生成上限。不能拼出完整排名。另有 [SeaMem 表 D.5](https://arxiv.org/html/2612.13756v1#A4.T5) 单轮消融，单跳最高 96、多跳 40、推荐 19.9。故单跳 96 在更广范围有并列，事件 88.2 存在更高自报值。
- [问题 27](https://github.com/HUST-AI-HYZ/MemoryAgentBench/issues/27)与[上游讨论 30](https://github.com/HUST-AI-HYZ/MemoryAgentBench/pull/30)独立报告可见材料的新旧值冲突。在 262K 多跳中，25 个终点变化、11 个下一步缺失，和本地逐条复核数量相同。不能把这些题删掉重排名次。

## LongMemEval 的其他公开材料

### 检索口径的补充核查

[SelRoute](https://arxiv.org/html/2604.02431v1)报告 M 的 Ra@5 最高 0.800，使用问题类别和按类别选择检索策略。其六类表有 470 个目标，指标说明按 500 题，另含拒答。我们给出 470 题同时含用户与助手的结果，再以拒答全失败报告 500 题下界。放回全局任务时无法预知题型，故另外试了只凭问题文本的路由。详见[预案](conversations-plan.md)。维持 419 题用户侧检索为主口径。

[Memoreal 的公开页面](https://stasars.github.io/longmemeval-memoreal-benchmark/)自报 500/500。[配套脚本](https://github.com/kolivritech/longmemeval-memoreal-benchmark/blob/main/evaluate_memoreal.py)分开记录非拒答题的任一命中、全部命中和材料含答案，并输出供上游评审的回复。脚本提供协议，不能自行证明该项满分。未向服务上传，未将其放入检索列。

### 同一批问题能直接对照谁

作者在[问题 7](https://github.com/xiaowu0162/LongMemEval/issues/7#issuecomment-2832887367)解释了用户侧索引对助手证据的处理，在[问题 16](https://github.com/xiaowu0162/LongMemEval/issues/16#issuecomment-3378021550)说明若系统同时记录双方，可以保留仅有助手证据的题。主张用双方材料时，S 和 M 都有 470 道确有目标的问题、共 890 个目标会话。只使用用户索引的 419 和这里的 470 分开报告。社区也在[问题 27](https://github.com/xiaowu0162/LongMemEval/issues/27)提出过表 9 复现问题。以作者当前代码为判断依据。

在[这组实验](chunks-plan.md)中，开发 Agent 按问题 ID 将两份公开的 S 版前五会话清单与本地清洗数据核对，未使用外部模型。500 个问题逐个匹配，返回会话 ID 都存在于本地。13 份历史有重复 ID，计数只按所需会话 ID 去重，不让重复返回增加命中。两份材料都没有本地这份输入的完整原文指纹，故只能确认题位与会话 ID 层面对齐。原始榜单、论文和这两份自报材料互不混排。

| 来源 | 可核实内容与借鉴 |
|---|---|
| [ContextFit](https://github.com/ContextFit/cf/blob/contextfit-lockin-20260518/benchmarks/longmemeval_fusion_claim_966_987_20260519.md) 的[原始结果](https://github.com/ContextFit/cf/blob/contextfit-lockin-20260518/benchmarks/longmemeval_fusion_claim_966_987_20260519.json) | 原件摘要与作者给出的 SHA-256 完全一致。原文切块、父会话归组、覆盖重排、时间筛选和外部向量融合。前五任一 454，全部 393。 |
| [Papr](https://github.com/Papr-ai/papr-longmemeval/tree/493efa2a593d920f4e9c43740dbdb5d391bfd433) 的[公开会话 ID](https://github.com/Papr-ai/papr-longmemeval/blob/493efa2a593d920f4e9c43740dbdb5d391bfd433/retrieval/top5_sessions.jsonl) | 先按轮次查相似度，取各会话中最高相似度做初排。再一次把二十场会话的材料交给 Gemini 2.5 Flash 分级，细节和代码见[整组试验](joint-plan.md)。前五任一 470，全部 460。前二十全部 467。已发布的两份列表都经过重排，不能单凭这一组数据把成绩归于重排。 |
| [QMG](https://github.com/Dustin-a11y/quantum-memory-graph/blob/22f7e28936ac8ba9b411e231e2e0adea96956227/benchmarks/run_longmemeval_chunked_staged.py) 的[结果](https://github.com/Dustin-a11y/quantum-memory-graph/blob/22f7e28936ac8ba9b411e231e2e0adea96956227/benchmarks/longmemeval_chunked_staged_results.json) | 前 120 字符、顺序、会话数和目标数全部一致。仅有任一命中值，没有足以重算所有目标的列表。含拒答时分块后 493/500，去掉 30 题后，前五任一从 448 升到 464。不同编码模型下重试分块。 |
| [SAWM 与 Basira](https://github.com/SAWM-io/basira-longmemeval/tree/b6c391b24e86ee104126491ef465e1ac07b51b19) 的两轮公开判词 | V3 深度召回至多 320 条，Claude Opus 5.5，中位上下文约 62,600 Token。对相同 500 份回答，标作 gpt-4o-2024-08-06 的两份结果分别 492、493 道通过，1 道发生变化。这只核对第三方公布的判词，不能替代自己系统的裁判。 |
| [OpenDB](https://github.com/wuwangzhang1216/openDB/blob/9914efff3057d04b1d4774543f8d060e8d541780/benchmark/longmemeval_bench.py) 的[检索输出](https://github.com/wuwangzhang1216/openDB/blob/9914efff3057d04b1d4774543f8d060e8d541780/benchmark/longmemeval_results.json) | 该检索脚本默认使用 oracle，任一命中记为成功。输出最多六个会话，440/470 题返回的 ID 集合恰好等于目标集合。没有材料确认使用了完整 S 历史，故 100% 不放入同一列。 |

复核见[对齐程序](aligned.py)、[逐题数值](results/aligned.jsonl.gz)和[外部材料摘要](results/external.json)。这里只核对各家已发布的输出，未运行它们的在线脚本。本地另试[公开的小型排序器](pair-rank-plan.md)，用量和结果单列。其他自报结果如果只给出 R@5、按块而非独立会话截取、未明确材料范围或未公开足以完整复算的记录，均不用于这次位置对照。

[跨套核对](overlap.py)在初始生成完成后，按 `question_id`、完整问句后缀和会话内角色与正文，核对 MemoryAgentBench 的 `longmemeval_s*` 是否复用同一批内容。初次按行号核对 S 和 M 时断言失败，两版 500 个位置全部错开。改用 ID 和问句指纹，逐题匹配 500/500。聊天时刻去掉 `Chat Time: `，提问时刻去掉 `Current Date: ` 后按年月日、时分核对。两个测试用的提问日、历史选段、提示、检索策略、上下文与输出上限不同。300 个相同问句分别与 S、M 比较，255 和 258 份回答的摘要不同。没有指定裁判时不能推断正误，也不能单独归因于日期。见[核对结果](results/overlap.jsonl.gz)。

## 另一个值得借鉴的榜

[LongMemEval-V2 小档](https://xiaowu0162.github.io/longmemeval-v2/#leaderboard)用 Agent 的操作轨迹检验五类经验，451 道题，与上述聊天任务不同。榜单同时考虑延迟和准确率。[三份提交](https://xiaowu0162.github.io/longmemeval-v2/static/data/leaderboard.json)中 AgentRunbook-C v2 Online 的 LAFS Gain 为 2.8231，按公布点[重算](results/related.json)约 2.8229，最高单点正确率 75.61%。最高单点正确率属于另一系统 OPS-Agentic-Memory-v1，81.37%。本地未按该榜的多模态协议、固定阅读器和指定裁判实测，无相应分数。

[AgentRunbook 团队](https://xiaowu0162.github.io/longmemeval-v2/agentrunbook-c-v2/)缩短查找流程，把成功的查找方式、文件位置等沉淀成下次可读的建议。我们在[交接实验](handover-plan.md)中检验同一权限下哪些过往查询痕迹能减少重新读取。该试验只统计本机调用数，未复现上游 Agent、计时曲线或分数。
