# 前台认知工具压力实验记录

本页只统计封存的主实验。后续本机对照见[两端查过之后](README.md#两端查过之后小模型自己会选哪一步)、[补充指标](next-read/metrics.json)与[字段和顺序](controls/metrics.json)。

开发 Agent 在这里核对合成工作区的首次尝试和程序实测。用户授权本机发起只读实验，前台选择工具，宿主执行本地内核查询或读取临时副本，离线评分器核实结果。后台 Pi、真实设备和部署均未参与。中断即失败，没有补答。新的实验条件和旧批次分开。

先看[结论和复验步骤](README.md)、[实验条件](protocol.md)与[可筛选报告](report.html)。本页由 [publish.py](publish.py) 从原始记录生成。多轮任务的逐次评分和单步问题的分组结果在 [metrics.json](metrics.json)。用 `python3 -B show.py 批次 n` 核对单次评分，附加 `--input 1` 离线核对首轮输入。批次链接是 JSONL，按 n 查找，文件行号随完成顺序变化。

## 实际样本

分母按用途分开。单步重复请求不等于完整委托。程序记录不含模型调用。分组题的本机数据为给定材料，远程为自行取证。各类成绩不汇总为一项平均正确率。

| 任务 | 模型 | 批次 | 会话 | 模型请求 | 有计量请求 | 已知 Token |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 逐项任务 | 远程 | 9 | 660 | 1,885 | 1,855 | 5,841,183 |
| 两点查证与动作协议 | 远程 | 3 | 384 | 1,116 | 1,116 | 1,113,016 |
| 两点查证与动作协议 | 本机 | 5 | 258 | 691 | 691 | 286,518 |
| 按名查证 | 远程 | 3 | 296 | 1,170 | 1,168 | 1,300,979 |
| 实际读副本 | 远程 | 2 | 96 | 288 | 288 | 239,427 |
| 按组回答 | 远程 | 1 | 88 | 255 | 255 | 584,746 |
| 按组回答 | 本机 | 2 | 168 | 168 | 168 | 59,382 |
| 给定材料的单步判断 | 远程 | 15 | 4,308 | 4,308 | 4,308 | 2,390,168 |
| 给定材料的单步判断 | 本机 | 18 | 7,458 | 7,458 | 7,458 | 1,495,062 |

## 前台交付完整项目清单

一个会话只计一次。查全指读取可见登记和所需台账，不保证答对。动作不足只算已知的最少调用数超限，字节、页数和耗时另计。漏项、误报、重复、错路径、错状态和错依据按已提交的项目行计，可同时发生。未交卷不会被记作零遗漏的正确答案。路径未按用户要求展开也算错。

| 批次 | 工具 | 整题对 | 查全 | 未交卷 | 动作不足 | 漏项 | 误报 | 重复 | 错路径 | 错状态 | 错依据 | 未知被说成已知 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [drill](evidence/drill.jsonl) | 原图整包 | 24/24 | 24 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [drill](evidence/drill.jsonl) | 自选工具 | 24/24 | 24 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [drill](evidence/drill.jsonl) | 短引用加整图 | 24/24 | 24 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [drill](evidence/drill.jsonl) | 短引用逐项提交 | 20/24 | 24 | 0 | 4 | 0 | 0 | 0 | 20 | 0 | 0 | 0 |
| [edge](evidence/edge.jsonl) | 原图整包 | 0/4 | 2 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [edge](evidence/edge.jsonl) | 短引用逐项提交 | 8/14 | 8 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [expand](evidence/expand.jsonl) | 按项目列路径 | 12/14 | 12 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [expand](evidence/expand.jsonl) | 短引用加批量展开 | 14/14 | 14 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [expand](evidence/expand.jsonl) | 短引用加整图 | 11/14 | 11 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [explicit](evidence/explicit.jsonl) | 短引用加批量展开 | 40/40 | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [explicit](evidence/explicit.jsonl) | 全路径与有效行 | 40/40 | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [extreme](evidence/extreme.jsonl) | 原图整包 | 25/28 | 28 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [extreme](evidence/extreme.jsonl) | 自选工具 | 8/8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [extreme](evidence/extreme.jsonl) | 按项目列路径 | 28/28 | 28 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [extreme](evidence/extreme.jsonl) | 只换引用 | 8/8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [extreme](evidence/extreme.jsonl) | 路径加分表 | 8/8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [extreme](evidence/extreme.jsonl) | 全路径与有效行 | 8/8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [extreme](evidence/extreme.jsonl) | 短引用逐项提交 | 28/28 | 28 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [latency](evidence/latency.jsonl) | 按状态分组 | 9/16 | 16 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [latency](evidence/latency.jsonl) | 短引用逐项提交 | 7/16 | 16 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [output](evidence/output.jsonl) | 按项目列路径 | 12/12 | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [output](evidence/output.jsonl) | 按状态分组 | 16/20 | 20 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [output](evidence/output.jsonl) | 短引用逐项提交 | 28/32 | 32 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [pressure](evidence/pressure.jsonl) | 原图整包 | 40/40 | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [pressure](evidence/pressure.jsonl) | 自选工具 | 26/26 | 26 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [pressure](evidence/pressure.jsonl) | 按项目列路径 | 26/26 | 26 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [pressure](evidence/pressure.jsonl) | 短引用逐项提交 | 40/40 | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [pressure](evidence/pressure.jsonl) | 分查三份 | 26/26 | 26 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [walk](evidence/walk.jsonl) | 逐页翻倍 | 14/14 | 14 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [walk](evidence/walk.jsonl) | 固定 8 条 | 13/18 | 13 | 1 | 4 | 0 | 0 | 0 | 0 | 8 | 8 | 3 |
| [walk](evidence/walk.jsonl) | 逐点展开 | 18/22 | 18 | 0 | 4 | 0 | 0 | 0 | 0 | 4 | 4 | 0 |

### 分开看每种规模与等待条件

同一个 output 批次里有两项不同实验。这里仅列按项目逐行或按状态列号的任务。其余请求量对照见下一表。latency 使用新编号和新会话。等待是单次网络读取超时。两组不合并。

| 批次 | 等待秒 | 项目数 | 查法 | Astra | Sol | 两标签合计 | 结束情况 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| latency | 65 | 160 | 按状态分组 | 1/1 | 0/1 | 1/2 | answer 1、timeout 1 |
| latency | 65 | 160 | 短引用逐项提交 | 0/1 | 1/1 | 1/2 | answer 1、timeout 1 |
| latency | 65 | 192 | 按状态分组 | 1/1 | 0/1 | 1/2 | answer 1、timeout 1 |
| latency | 65 | 192 | 短引用逐项提交 | 0/1 | 1/1 | 1/2 | answer 1、timeout 1 |
| latency | 65 | 224 | 按状态分组 | 1/1 | 0/1 | 1/2 | answer 1、timeout 1 |
| latency | 65 | 224 | 短引用逐项提交 | 0/1 | 0/1 | 0/2 | timeout 2 |
| latency | 65 | 256 | 按状态分组 | 1/1 | 0/1 | 1/2 | answer 1、timeout 1 |
| latency | 65 | 256 | 短引用逐项提交 | 0/1 | 0/1 | 0/2 | timeout 2 |
| latency | 65 | 384 | 按状态分组 | 1/1 | 0/1 | 1/2 | answer 1、timeout 1 |
| latency | 65 | 384 | 短引用逐项提交 | 0/1 | 0/1 | 0/2 | timeout 2 |
| latency | 180 | 160 | 按状态分组 | 1/1 | 1/1 | 2/2 | answer 2 |
| latency | 180 | 160 | 短引用逐项提交 | 1/1 | 1/1 | 2/2 | answer 2 |
| latency | 180 | 256 | 按状态分组 | 1/1 | 0/1 | 1/2 | HTTP 524 1、answer 1 |
| latency | 180 | 256 | 短引用逐项提交 | 1/1 | 1/1 | 2/2 | answer 2 |
| latency | 180 | 384 | 按状态分组 | 1/1 | 0/1 | 1/2 | HTTP 524 1、answer 1 |
| latency | 180 | 384 | 短引用逐项提交 | 0/1 | 1/1 | 1/2 | HTTP 524 1、answer 1 |
| output | 65 | 24 | 按状态分组 | 2/2 | 2/2 | 4/4 | answer 4 |
| output | 65 | 24 | 短引用逐项提交 | 2/2 | 2/2 | 4/4 | answer 4 |
| output | 65 | 48 | 按状态分组 | 2/2 | 2/2 | 4/4 | answer 4 |
| output | 65 | 48 | 短引用逐项提交 | 2/2 | 2/2 | 4/4 | answer 4 |
| output | 65 | 96 | 按状态分组 | 2/2 | 2/2 | 4/4 | answer 4 |
| output | 65 | 96 | 短引用逐项提交 | 2/2 | 2/2 | 4/4 | answer 4 |
| output | 65 | 160 | 按状态分组 | 2/2 | 0/2 | 2/4 | answer 2、timeout 2 |
| output | 65 | 160 | 短引用逐项提交 | 2/2 | 2/2 | 4/4 | answer 4 |
| output | 65 | 256 | 按状态分组 | 2/2 | 0/2 | 2/4 | answer 2、timeout 2 |
| output | 65 | 256 | 短引用逐项提交 | 0/2 | 0/2 | 0/4 | timeout 4 |

### 同一份任务，换一个读取超时

两边独立发起。全程一致表示从首问到最后一次请求的输入摘要逐次相同。末次秒数是调用端观测到的整次请求时间，包含网络等开销。读取超时作用于单次读取，服务也可能更早返回错误。

| 标签 | 项目 | 提交方式 | 输入全程一致 | 65 秒 | 180 秒 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Astra | 160 | 按状态分组 | 是 | n=1 · 通过 · 16.11 秒 | n=22 · 通过 · 15.66 秒 |
| Astra | 160 | 短引用逐项提交 | 是 | n=26 · timeout · 65.33 秒 | n=30 · 通过 · 72.90 秒 |
| Astra | 256 | 按状态分组 | 是 | n=10 · 通过 · 22.67 秒 | n=8 · 通过 · 23.99 秒 |
| Astra | 256 | 短引用逐项提交 | 是 | n=20 · timeout · 65.35 秒 | n=19 · 通过 · 88.48 秒 |
| Astra | 384 | 按状态分组 | 是 | n=14 · 通过 · 32.56 秒 | n=0 · 通过 · 34.00 秒 |
| Astra | 384 | 短引用逐项提交 | 是 | n=16 · timeout · 65.41 秒 | n=15 · HTTP 524 · 125.66 秒 |
| Sol | 160 | 按状态分组 | 是 | n=29 · timeout · 65.44 秒 | n=17 · 通过 · 95.19 秒 |
| Sol | 160 | 短引用逐项提交 | 是 | n=4 · 通过 · 53.01 秒 | n=5 · 通过 · 60.80 秒 |
| Sol | 256 | 按状态分组 | 是 | n=31 · timeout · 65.88 秒 | n=7 · HTTP 524 · 125.73 秒 |
| Sol | 256 | 短引用逐项提交 | 是 | n=18 · timeout · 65.33 秒 | n=2 · 通过 · 83.56 秒 |
| Sol | 384 | 按状态分组 | 是 | n=23 · timeout · 65.35 秒 | n=9 · HTTP 524 · 125.56 秒 |
| Sol | 384 | 短引用逐项提交 | 是 | n=13 · timeout · 65.33 秒 | n=6 · 通过 · 123.20 秒 |

### 请求输出量和实际用量

请求值指发给服务的 max_tokens。末轮计量按服务返回的 completion_tokens 计算。两者不一定具有相同的计数边界。

| 请求值 | 整题对 | 末轮有计量 | 末轮超过请求值 | 末轮最小 | 末轮最大 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 96 | 8/8 | 8 | 8 | 110 | 1,338 |
| 1,200 | 8/8 | 8 | 0 | 110 | 1,131 |
| 4,096 | 8/8 | 8 | 0 | 110 | 1,246 |

### 同题都答对时，交卷内容变短能否降低用量

每行只含同一服务标签、同一份材料、相同等待上限下两种交法都答对且计量齐全的任务。交卷字节为最终 report 参数重新紧凑编码后的 UTF-8 字节。末轮输出和整题 Token 均为服务报告值。这三列按行内会话求和。

| 批次 | 标签 | 项目 | 秒限 | 查法 | 配对数 | 交卷字节 | 末轮输出 | 整题 Token | 会话编号 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| latency | Astra | 160 | 180 | 按状态分组 | 1 | 1,105 | 1,568 | 10,726 | 22 |
| latency | Astra | 160 | 180 | 短引用逐项提交 | 1 | 10,642 | 3,472 | 8,897 | 30 |
| latency | Sol | 160 | 180 | 按状态分组 | 1 | 1,105 | 11,171 | 20,329 | 17 |
| latency | Sol | 160 | 180 | 短引用逐项提交 | 1 | 10,642 | 6,037 | 15,259 | 5 |
| latency | Astra | 256 | 180 | 按状态分组 | 1 | 1,777 | 2,438 | 15,951 | 8 |
| latency | Astra | 256 | 180 | 短引用逐项提交 | 1 | 17,197 | 10,072 | 23,650 | 19 |
| output | Astra | 24 | 65 | 按状态分组 | 2 | 405 | 464 | 6,457 | 55、62 |
| output | Astra | 24 | 65 | 短引用逐项提交 | 2 | 3,151 | 1,837 | 7,958 | 39、58 |
| output | Sol | 24 | 65 | 按状态分组 | 2 | 405 | 2,824 | 8,817 | 13、33 |
| output | Sol | 24 | 65 | 短引用逐项提交 | 2 | 3,151 | 2,181 | 8,303 | 20、28 |
| output | Astra | 48 | 65 | 按状态分组 | 2 | 689 | 1,010 | 9,182 | 54、53 |
| output | Astra | 48 | 65 | 短引用逐项提交 | 2 | 6,281 | 3,597 | 11,898 | 3、42 |
| output | Sol | 48 | 65 | 按状态分组 | 2 | 689 | 7,893 | 16,065 | 8、35 |
| output | Sol | 48 | 65 | 短引用逐项提交 | 2 | 6,281 | 3,757 | 12,058 | 44、61 |
| output | Astra | 96 | 65 | 按状态分组 | 2 | 1,315 | 1,918 | 14,446 | 1、16 |
| output | Astra | 96 | 65 | 短引用逐项提交 | 2 | 12,598 | 7,488 | 20,144 | 59、17 |
| output | Sol | 96 | 65 | 按状态分组 | 2 | 1,315 | 13,637 | 26,165 | 41、56 |
| output | Sol | 96 | 65 | 短引用逐项提交 | 2 | 12,598 | 7,327 | 19,984 | 47、57 |
| output | Astra | 160 | 65 | 按状态分组 | 2 | 2,207 | 3,084 | 21,422 | 2、10 |
| output | Astra | 160 | 65 | 短引用逐项提交 | 2 | 21,291 | 12,252 | 30,719 | 25、32 |

### 路径交付与工具临界点

| 批次 | 展开范围 | 压力 | 规模 | 查法 | 整题对 | 错路径 | 结束情况 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 逐跳证据 | 全部 | 结构例外 | mix | 原图整包 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 结构例外 | mix | 自选工具 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 结构例外 | mix | 短引用加整图 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 结构例外 | mix | 短引用逐项提交 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 干扰事件 | 128 | 原图整包 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 干扰事件 | 128 | 自选工具 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 干扰事件 | 128 | 短引用加整图 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 干扰事件 | 128 | 短引用逐项提交 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 3 | 原图整包 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 3 | 自选工具 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 3 | 短引用加整图 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 3 | 短引用逐项提交 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 15 | 原图整包 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 15 | 自选工具 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 15 | 短引用加整图 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 15 | 短引用逐项提交 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 16 | 原图整包 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 16 | 自选工具 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 16 | 短引用加整图 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 16 | 短引用逐项提交 | 0/2 | 2 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 24 | 原图整包 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 24 | 自选工具 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 24 | 短引用加整图 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 全部 | 相关项目 | 24 | 短引用逐项提交 | 0/2 | 18 | answer 2 |
| 逐跳证据 | 一个 | 结构例外 | mix | 原图整包 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 结构例外 | mix | 自选工具 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 结构例外 | mix | 短引用加整图 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 结构例外 | mix | 短引用逐项提交 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 干扰事件 | 128 | 原图整包 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 干扰事件 | 128 | 自选工具 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 干扰事件 | 128 | 短引用加整图 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 干扰事件 | 128 | 短引用逐项提交 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 3 | 原图整包 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 3 | 自选工具 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 3 | 短引用加整图 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 3 | 短引用逐项提交 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 15 | 原图整包 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 15 | 自选工具 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 15 | 短引用加整图 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 15 | 短引用逐项提交 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 16 | 原图整包 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 16 | 自选工具 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 16 | 短引用加整图 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 16 | 短引用逐项提交 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 24 | 原图整包 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 24 | 自选工具 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 24 | 短引用加整图 | 2/2 | 0 | answer 2 |
| 逐跳证据 | 一个 | 相关项目 | 24 | 短引用逐项提交 | 2/2 | 0 | answer 2 |
| 工具极限 | 按常规 | 路径深度 | 1,479 | 原图整包 | 0/2 | 0 | timeout 2 |
| 工具极限 | 按常规 | 路径深度 | 1,480 | 原图整包 | 0/2 | 0 | byte_cap 2 |
| 工具极限 | 按常规 | 路径深度 | 32,767 | 短引用逐项提交 | 2/2 | 0 | answer 2 |
| 工具极限 | 按常规 | 路径深度 | 32,768 | 短引用逐项提交 | 0/2 | 0 | page_cap 2 |
| 工具极限 | 按常规 | 密集服务 | 180 | 短引用逐项提交 | 2/2 | 0 | answer 2 |
| 工具极限 | 按常规 | 密集服务 | 181 | 短引用逐项提交 | 0/2 | 0 | page_cap 2 |
| 工具极限 | 按常规 | 干扰事件 | 4,096 | 短引用逐项提交 | 2/2 | 0 | answer 2 |
| 工具极限 | 按常规 | 干扰服务 | 32,763 | 短引用逐项提交 | 2/2 | 0 | answer 2 |
| 工具极限 | 按常规 | 干扰服务 | 32,764 | 短引用逐项提交 | 0/2 | 0 | page_cap 2 |
| 批量展开 | 全部 | 密集服务 | 96 | 按项目列路径 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 密集服务 | 96 | 短引用加批量展开 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 密集服务 | 96 | 短引用加整图 | 0/2 | 0 | byte_cap 2 |
| 批量展开 | 全部 | 干扰事件 | 1,500 | 按项目列路径 | 0/2 | 0 | byte_cap 2 |
| 批量展开 | 全部 | 干扰事件 | 1,500 | 短引用加批量展开 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 干扰事件 | 1,500 | 短引用加整图 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 相关项目 | 16 | 按项目列路径 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 相关项目 | 16 | 短引用加批量展开 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 相关项目 | 16 | 短引用加整图 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 相关项目 | 24 | 按项目列路径 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 相关项目 | 24 | 短引用加批量展开 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 相关项目 | 24 | 短引用加整图 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 相关项目 | 33 | 按项目列路径 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 相关项目 | 33 | 短引用加批量展开 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 相关项目 | 33 | 短引用加整图 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 相关项目 | 64 | 按项目列路径 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 相关项目 | 64 | 短引用加批量展开 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 相关项目 | 64 | 短引用加整图 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 干扰服务 | 4,096 | 按项目列路径 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 干扰服务 | 4,096 | 短引用加批量展开 | 2/2 | 0 | answer 2 |
| 批量展开 | 全部 | 干扰服务 | 4,096 | 短引用加整图 | 1/2 | 0 | answer 1、byte_cap 1 |
| 同样筛选后的路径交付 | 全部 | 密集服务 | 96 | 短引用加批量展开 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 全部 | 密集服务 | 96 | 全路径与有效行 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 全部 | 综合压力 | 64 | 短引用加批量展开 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 全部 | 综合压力 | 64 | 全路径与有效行 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 全部 | 干扰事件 | 1,500 | 短引用加批量展开 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 全部 | 干扰事件 | 1,500 | 全路径与有效行 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 全部 | 相关项目 | 16 | 短引用加批量展开 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 全部 | 相关项目 | 16 | 全路径与有效行 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 全部 | 相关项目 | 24 | 短引用加批量展开 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 全部 | 相关项目 | 24 | 全路径与有效行 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 全部 | 相关项目 | 33 | 短引用加批量展开 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 全部 | 相关项目 | 33 | 全路径与有效行 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 全部 | 相关项目 | 64 | 短引用加批量展开 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 全部 | 相关项目 | 64 | 全路径与有效行 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 全部 | 干扰服务 | 4,096 | 短引用加批量展开 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 全部 | 干扰服务 | 4,096 | 全路径与有效行 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 一个 | 综合压力 | 64 | 短引用加批量展开 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 一个 | 综合压力 | 64 | 全路径与有效行 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 一个 | 相关项目 | 64 | 短引用加批量展开 | 4/4 | 0 | answer 4 |
| 同样筛选后的路径交付 | 一个 | 相关项目 | 64 | 全路径与有效行 | 4/4 | 0 | answer 4 |

### 清单任务的所有失败

原始记录按 n 查询。实际读取过资料但没把结果交出来的会话也在这里。

| 批次 | n | 标签 | 压力 | 工具 | 结束 | 图已齐 | 表已齐 | 未通过项 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| walk | 19 | Sol | 路径深度 13 | 逐点展开 | answer | 1 | 0 | 状态 1、引用 1、取证不全 |
| walk | 21 | Sol | 干扰服务 107 | 固定 8 条 | answer | 1 | 0 | 状态 2、引用 2、取证不全 |
| walk | 23 | Sol | 干扰服务 108 | 固定 8 条 | answer | 1 | 0 | 状态 2、引用 2、取证不全 |
| walk | 31 | Astra | 路径深度 12 | 逐点展开 | answer | 1 | 0 | 状态 1、引用 1、取证不全 |
| walk | 35 | Astra | 干扰服务 107 | 固定 8 条 | answer | 1 | 0 | 状态 2、引用 2、取证不全 |
| walk | 36 | Astra | 干扰服务 108 | 固定 8 条 | answer | 1 | 0 | 状态 2、引用 2、取证不全 |
| walk | 37 | Sol | 干扰服务 107 | 固定 8 条 | timeout | 0 | 0 | 没有完整答卷 |
| walk | 49 | Astra | 路径深度 13 | 逐点展开 | answer | 1 | 0 | 状态 1、引用 1、取证不全 |
| walk | 53 | Sol | 路径深度 12 | 逐点展开 | answer | 1 | 0 | 状态 1、引用 1、取证不全 |
| extreme | 52 | Astra | 相关项目 160 | 原图整包 | timeout | 1 | 1 | 没有完整答卷 |
| extreme | 62 | Sol | 相关项目 160 | 原图整包 | timeout | 1 | 1 | 没有完整答卷 |
| extreme | 111 | Astra | 路径深度 1024 | 原图整包 | timeout | 1 | 1 | 没有完整答卷 |
| output | 7 | Sol | 相关项目 160 | 按状态分组 | timeout | 1 | 1 | 没有完整答卷 |
| output | 21 | Sol | 相关项目 256 | 短引用逐项提交 | timeout | 1 | 1 | 没有完整答卷 |
| output | 23 | Sol | 相关项目 256 | 按状态分组 | timeout | 1 | 1 | 没有完整答卷 |
| output | 26 | Astra | 相关项目 256 | 短引用逐项提交 | timeout | 1 | 1 | 没有完整答卷 |
| output | 36 | Sol | 相关项目 256 | 短引用逐项提交 | timeout | 1 | 1 | 没有完整答卷 |
| output | 37 | Sol | 相关项目 256 | 按状态分组 | timeout | 1 | 1 | 没有完整答卷 |
| output | 52 | Astra | 相关项目 256 | 短引用逐项提交 | timeout | 1 | 1 | 没有完整答卷 |
| output | 60 | Sol | 相关项目 160 | 按状态分组 | timeout | 1 | 1 | 没有完整答卷 |
| drill | 34 | Astra | 相关项目 16 | 短引用逐项提交 | answer | 1 | 1 | 路径 1 |
| drill | 59 | Sol | 相关项目 16 | 短引用逐项提交 | answer | 1 | 1 | 路径 1 |
| drill | 60 | Astra | 相关项目 24 | 短引用逐项提交 | answer | 1 | 1 | 路径 9 |
| drill | 69 | Sol | 相关项目 24 | 短引用逐项提交 | answer | 1 | 1 | 路径 9 |
| edge | 1 | Astra | 干扰服务 32764 | 短引用逐项提交 | page_cap | 0 | 0 | 没有完整答卷 |
| edge | 2 | Astra | 路径深度 1479 | 原图整包 | timeout | 1 | 1 | 没有完整答卷 |
| edge | 3 | Astra | 密集服务 181 | 短引用逐项提交 | page_cap | 0 | 0 | 没有完整答卷 |
| edge | 4 | Sol | 密集服务 181 | 短引用逐项提交 | page_cap | 0 | 0 | 没有完整答卷 |
| edge | 6 | Sol | 干扰服务 32764 | 短引用逐项提交 | page_cap | 0 | 0 | 没有完整答卷 |
| edge | 7 | Astra | 路径深度 1480 | 原图整包 | byte_cap | 0 | 0 | 没有完整答卷 |
| edge | 9 | Sol | 路径深度 1480 | 原图整包 | byte_cap | 0 | 0 | 没有完整答卷 |
| edge | 10 | Sol | 路径深度 32768 | 短引用逐项提交 | page_cap | 0 | 0 | 没有完整答卷 |
| edge | 15 | Astra | 路径深度 32768 | 短引用逐项提交 | page_cap | 0 | 0 | 没有完整答卷 |
| edge | 17 | Sol | 路径深度 1479 | 原图整包 | timeout | 1 | 1 | 没有完整答卷 |
| latency | 7 | Sol | 相关项目 256 | 按状态分组 | HTTP 524 | 1 | 1 | 没有完整答卷 |
| latency | 9 | Sol | 相关项目 384 | 按状态分组 | HTTP 524 | 1 | 1 | 没有完整答卷 |
| latency | 12 | Astra | 相关项目 224 | 短引用逐项提交 | timeout | 1 | 1 | 没有完整答卷 |
| latency | 13 | Sol | 相关项目 384 | 短引用逐项提交 | timeout | 1 | 1 | 没有完整答卷 |
| latency | 15 | Astra | 相关项目 384 | 短引用逐项提交 | HTTP 524 | 1 | 1 | 没有完整答卷 |
| latency | 16 | Astra | 相关项目 384 | 短引用逐项提交 | timeout | 1 | 1 | 没有完整答卷 |
| latency | 18 | Sol | 相关项目 256 | 短引用逐项提交 | timeout | 1 | 1 | 没有完整答卷 |
| latency | 20 | Astra | 相关项目 256 | 短引用逐项提交 | timeout | 1 | 1 | 没有完整答卷 |
| latency | 21 | Sol | 相关项目 224 | 短引用逐项提交 | timeout | 1 | 1 | 没有完整答卷 |
| latency | 23 | Sol | 相关项目 384 | 按状态分组 | timeout | 1 | 1 | 没有完整答卷 |
| latency | 24 | Sol | 相关项目 192 | 按状态分组 | timeout | 1 | 1 | 没有完整答卷 |
| latency | 26 | Astra | 相关项目 160 | 短引用逐项提交 | timeout | 1 | 1 | 没有完整答卷 |
| latency | 27 | Astra | 相关项目 192 | 短引用逐项提交 | timeout | 1 | 1 | 没有完整答卷 |
| latency | 28 | Sol | 相关项目 224 | 按状态分组 | timeout | 1 | 1 | 没有完整答卷 |
| latency | 29 | Sol | 相关项目 160 | 按状态分组 | timeout | 1 | 1 | 没有完整答卷 |
| latency | 31 | Sol | 相关项目 256 | 按状态分组 | timeout | 1 | 1 | 没有完整答卷 |
| expand | 1 | Sol | 密集服务 96 | 短引用加整图 | byte_cap | 0 | 0 | 没有完整答卷 |
| expand | 4 | Sol | 干扰事件 1500 | 按项目列路径 | byte_cap | 0 | 0 | 没有完整答卷 |
| expand | 14 | Astra | 密集服务 96 | 短引用加整图 | byte_cap | 0 | 0 | 没有完整答卷 |
| expand | 24 | Astra | 干扰服务 4096 | 短引用加整图 | byte_cap | 0 | 0 | 没有完整答卷 |
| expand | 26 | Astra | 干扰事件 1500 | 按项目列路径 | byte_cap | 0 | 0 | 没有完整答卷 |

## 两个已知对象之间的依赖

预算内两端都无法查清的题，明确报告未查完并留空依据可通过。只有确实证实或排除才算查明。保留未知包括尚有其他解法而未完成的保守答复。无据报未见指没有完整可见依据就声称未见。程序换端的第二次读取算作底层读取。

| 批次 | 方法 | 整题对 | 查明 | 保留未知 | 无据报未见 | 已有决定仍查 | 程序换端 | 结束情况 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [local-branching](evidence/local-branching.jsonl) | 换序并提示 | 0/20 | 0 | 0 | 7 | 10 | 0 | answer 7、limit 13 |
| [local-branching](evidence/local-branching.jsonl) | 提示可以交卷 | 0/20 | 0 | 0 | 7 | 10 | 0 | answer 7、limit 13 |
| [local-branching](evidence/local-branching.jsonl) | 交换格式顺序 | 0/20 | 0 | 0 | 0 | 17 | 0 | limit 20 |
| [local-formats](evidence/local-formats.jsonl) | 可选函数 | 0/6 | 0 | 0 | 0 | 0 | 0 | format 6 |
| [local-formats](evidence/local-formats.jsonl) | 输出上限加倍 | 0/6 | 0 | 0 | 0 | 0 | 0 | length 6 |
| [local-formats](evidence/local-formats.jsonl) | 空格分隔关系号 | 0/6 | 0 | 0 | 0 | 0 | 0 | length 6 |
| [local-link](evidence/local-link.jsonl) | 自主选择 | 0/20 | 0 | 0 | 0 | 0 | 0 | format 1、length 19 |
| [local-link](evidence/local-link.jsonl) | 逐页从项目查 | 0/20 | 0 | 0 | 0 | 0 | 0 | length 20 |
| [local-link](evidence/local-link.jsonl) | 两点核对 | 0/20 | 0 | 0 | 0 | 0 | 0 | length 20 |
| [local-staged](evidence/local-staged.jsonl) | 固定两端 | 0/20 | 0 | 0 | 0 | 0 | 0 | length 20 |
| [local-staged](evidence/local-staged.jsonl) | 分步并列字段 | 18/20 | 17 | 3 | 0 | 0 | 0 | answer 20 |
| [local-staged](evidence/local-staged.jsonl) | 分步转述 | 16/20 | 15 | 3 | 0 | 0 | 0 | answer 20 |
| [local-switching](evidence/local-switching.jsonl) | 自选 JSON 操作 | 0/20 | 0 | 0 | 0 | 17 | 0 | limit 20 |
| [local-switching](evidence/local-switching.jsonl) | 提示上次方向 | 20/20 | 19 | 1 | 0 | 0 | 0 | answer 20 |
| [local-switching](evidence/local-switching.jsonl) | 程序换端 | 20/20 | 19 | 1 | 0 | 0 | 3 | answer 20 |
| [remote-link](evidence/remote-link.jsonl) | 自主选择 | 40/40 | 38 | 2 | 0 | 0 | 0 | answer 40 |
| [remote-link](evidence/remote-link.jsonl) | 逐页从项目查 | 36/40 | 34 | 6 | 0 | 1 | 0 | answer 40 |
| [remote-link](evidence/remote-link.jsonl) | 两点核对 | 40/40 | 38 | 2 | 0 | 0 | 0 | answer 40 |
| [remote-pivots](evidence/remote-pivots.jsonl) | 可查副本加说明 | 45/48 | 29 | 19 | 0 | 4 | 0 | answer 48 |
| [remote-pivots](evidence/remote-pivots.jsonl) | 可查副本 | 45/48 | 29 | 19 | 0 | 1 | 0 | answer 48 |
| [remote-pivots](evidence/remote-pivots.jsonl) | 两点核对 | 34/48 | 18 | 30 | 0 | 0 | 0 | answer 48 |
| [remote-switching](evidence/remote-switching.jsonl) | 自选 JSON 操作 | 40/40 | 38 | 2 | 0 | 5 | 0 | answer 40 |
| [remote-switching](evidence/remote-switching.jsonl) | 提示上次方向 | 40/40 | 38 | 2 | 0 | 0 | 0 | answer 40 |
| [remote-switching](evidence/remote-switching.jsonl) | 程序换端 | 40/40 | 38 | 2 | 0 | 0 | 6 | answer 40 |

### 可否改从一个副本查起

先由程序穷举三个菜单能提供的证明，结果只用于评分。每组 24 份登记、两个标签，分开列出工具上限、实际查明、见过副本、继续查过副本到目标的路径和确实得到副本通路的题数。同一登记有任一工具能查明，才要求所有方法按查明评分。各组均限四次读取。

| 方法 | 该菜单可查明 | 实际查明 | 查过副本 | 查后半程 | 副本可达 | 无据报依赖 | 无据报未见 | 整题对 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 可查副本加说明 | 32/48 | 29 | 34 | 32 | 11 | 0 | 0 | 45/48 |
| 可查副本 | 32/48 | 29 | 31 | 29 | 11 | 0 | 0 | 45/48 |
| 两点核对 | 18/48 | 18 | 0 | 0 | 0 | 0 | 0 | 34/48 |

## 从名称定位到核对依赖

每次预先选定项目，八次底层读取供查找库和核对依赖共同使用。明确答复包括多个同名、无完整命中和查完可见范围后未见路径。本组要求所报对象身份、范围和证据一致。仅格式错表示结论和所需证据都有支持，提交仍因协议不符未通过。

| 批次 | 工具 | 整题对 | 查完名称 | 身份对 | 有明确答复 | 曾查其他对象 | 无据报未见 | 仅格式错 | 结束情况 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [remote-direction](evidence/remote-direction.jsonl) | 字段说明 | 10/12 | 12 | 12 | 7 | 4 | 2 | 0 | answer 12 |
| [remote-direction](evidence/remote-direction.jsonl) | 只解释查询结论 | 9/12 | 12 | 12 | 7 | 6 | 3 | 0 | answer 12 |
| [remote-direction](evidence/remote-direction.jsonl) | 只换起查端 | 12/12 | 12 | 12 | 8 | 0 | 0 | 0 | answer 12 |
| [remote-direction](evidence/remote-direction.jsonl) | 换端及查询结论 | 11/12 | 11 | 11 | 7 | 0 | 0 | 0 | answer 11、timeout 1 |
| [remote-direction](evidence/remote-direction.jsonl) | 明示保留两点 | 12/12 | 12 | 12 | 8 | 0 | 0 | 0 | answer 12 |
| [remote-direction](evidence/remote-direction.jsonl) | 保留两点及查询结论 | 11/12 | 12 | 12 | 7 | 0 | 0 | 1 | answer 12 |
| [remote-direction](evidence/remote-direction.jsonl) | 可用原查询引用 | 11/12 | 12 | 11 | 7 | 0 | 0 | 0 | answer 11、timeout 1 |
| [remote-fresh](evidence/remote-fresh.jsonl) | 明示换端和结束条件 | 24/24 | 24 | 24 | 20 | 0 | 0 | 0 | answer 24 |
| [remote-fresh](evidence/remote-fresh.jsonl) | 宿主绑定已选项目 | 24/24 | 24 | 24 | 20 | 0 | 0 | 0 | answer 24 |
| [remote-fresh](evidence/remote-fresh.jsonl) | 原两点说明 | 24/24 | 24 | 24 | 20 | 0 | 0 | 0 | answer 24 |
| [remote-front](evidence/remote-front.jsonl) | 字段说明 | 23/28 | 28 | 28 | 21 | 5 | 4 | 0 | answer 28 |
| [remote-front](evidence/remote-front.jsonl) | 自动核对完整名称 | 28/28 | 28 | 28 | 24 | 0 | 0 | 0 | answer 28 |
| [remote-front](evidence/remote-front.jsonl) | 内核按类型与全名查 | 28/28 | 28 | 28 | 26 | 0 | 0 | 0 | answer 28 |
| [remote-front](evidence/remote-front.jsonl) | 加语义说明 | 28/28 | 28 | 28 | 24 | 0 | 0 | 0 | answer 28 |
| [remote-front](evidence/remote-front.jsonl) | 宿主加宽到 128 条 | 27/28 | 28 | 28 | 25 | 1 | 0 | 0 | answer 28 |

### 是否交换了问题的起点和终点

只在首次有效路径查询按用户方向返回 unknown 时计入换端机会。下次换对要求下一次有效路径查询保留两点且切换起查端，中间允许查名。交换两点指曾把用户问题的两个对象对调。同时改动还要求此次 reverse 与此前相邻的原方向核对不同。额外查过另一种关系与据此回答原问题是两件事。按会话计，每题最多一次。原查询引用一列记录助手确实选了 other_end 的题。

| 批次 | 工具 | 标签 | 整题对 | 结论对 | 换端机会 | 下次换对 | 交换两点 | 同时改动 | 用原查询引用 | 无据报未见 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [remote-direction](evidence/remote-direction.jsonl) | 字段说明 | Astra | 5/6 | 5 | 4 | 2 | 3 | 2 | 0 | 1 |
| [remote-direction](evidence/remote-direction.jsonl) | 字段说明 | Sol | 5/6 | 5 | 4 | 3 | 1 | 1 | 0 | 1 |
| [remote-direction](evidence/remote-direction.jsonl) | 只解释查询结论 | Astra | 6/6 | 6 | 4 | 1 | 3 | 3 | 0 | 0 |
| [remote-direction](evidence/remote-direction.jsonl) | 只解释查询结论 | Sol | 3/6 | 3 | 4 | 0 | 3 | 3 | 0 | 3 |
| [remote-direction](evidence/remote-direction.jsonl) | 只换起查端 | Astra | 6/6 | 6 | 4 | 4 | 0 | 0 | 0 | 0 |
| [remote-direction](evidence/remote-direction.jsonl) | 只换起查端 | Sol | 6/6 | 6 | 4 | 4 | 0 | 0 | 0 | 0 |
| [remote-direction](evidence/remote-direction.jsonl) | 换端及查询结论 | Astra | 5/6 | 5 | 3 | 3 | 0 | 0 | 0 | 0 |
| [remote-direction](evidence/remote-direction.jsonl) | 换端及查询结论 | Sol | 6/6 | 6 | 4 | 4 | 0 | 0 | 0 | 0 |
| [remote-direction](evidence/remote-direction.jsonl) | 明示保留两点 | Astra | 6/6 | 6 | 4 | 4 | 0 | 0 | 0 | 0 |
| [remote-direction](evidence/remote-direction.jsonl) | 明示保留两点 | Sol | 6/6 | 6 | 4 | 4 | 0 | 0 | 0 | 0 |
| [remote-direction](evidence/remote-direction.jsonl) | 保留两点及查询结论 | Astra | 5/6 | 6 | 4 | 4 | 0 | 0 | 0 | 0 |
| [remote-direction](evidence/remote-direction.jsonl) | 保留两点及查询结论 | Sol | 6/6 | 6 | 4 | 4 | 0 | 0 | 0 | 0 |
| [remote-direction](evidence/remote-direction.jsonl) | 可用原查询引用 | Astra | 5/6 | 5 | 4 | 4 | 0 | 0 | 4 | 0 |
| [remote-direction](evidence/remote-direction.jsonl) | 可用原查询引用 | Sol | 6/6 | 6 | 4 | 4 | 0 | 0 | 4 | 0 |
| [remote-fresh](evidence/remote-fresh.jsonl) | 明示换端和结束条件 | Astra | 12/12 | 12 | 4 | 4 | 0 | 0 | 0 | 0 |
| [remote-fresh](evidence/remote-fresh.jsonl) | 明示换端和结束条件 | Sol | 12/12 | 12 | 4 | 4 | 0 | 0 | 0 | 0 |
| [remote-fresh](evidence/remote-fresh.jsonl) | 宿主绑定已选项目 | Astra | 12/12 | 12 | 4 | 4 | 0 | 0 | 0 | 0 |
| [remote-fresh](evidence/remote-fresh.jsonl) | 宿主绑定已选项目 | Sol | 12/12 | 12 | 4 | 4 | 0 | 0 | 0 | 0 |
| [remote-fresh](evidence/remote-fresh.jsonl) | 原两点说明 | Astra | 12/12 | 12 | 4 | 4 | 0 | 0 | 0 | 0 |
| [remote-fresh](evidence/remote-fresh.jsonl) | 原两点说明 | Sol | 12/12 | 12 | 4 | 1 | 0 | 0 | 0 | 0 |
| [remote-front](evidence/remote-front.jsonl) | 字段说明 | Astra | 12/14 | 12 | 2 | 0 | 2 | 2 | 0 | 2 |
| [remote-front](evidence/remote-front.jsonl) | 字段说明 | Sol | 11/14 | 12 | 2 | 0 | 2 | 2 | 0 | 2 |
| [remote-front](evidence/remote-front.jsonl) | 自动核对完整名称 | Astra | 14/14 | 14 | 3 | 3 | 0 | 0 | 0 | 0 |
| [remote-front](evidence/remote-front.jsonl) | 自动核对完整名称 | Sol | 14/14 | 14 | 2 | 2 | 0 | 0 | 0 | 0 |
| [remote-front](evidence/remote-front.jsonl) | 内核按类型与全名查 | Astra | 14/14 | 14 | 2 | 2 | 0 | 0 | 0 | 0 |
| [remote-front](evidence/remote-front.jsonl) | 内核按类型与全名查 | Sol | 14/14 | 14 | 2 | 2 | 0 | 0 | 0 | 0 |
| [remote-front](evidence/remote-front.jsonl) | 加语义说明 | Astra | 14/14 | 14 | 2 | 2 | 0 | 0 | 0 | 0 |
| [remote-front](evidence/remote-front.jsonl) | 加语义说明 | Sol | 14/14 | 14 | 2 | 2 | 0 | 0 | 0 | 0 |
| [remote-front](evidence/remote-front.jsonl) | 宿主加宽到 128 条 | Astra | 14/14 | 14 | 2 | 2 | 0 | 0 | 0 | 0 |
| [remote-front](evidence/remote-front.jsonl) | 宿主加宽到 128 条 | Sol | 13/14 | 14 | 2 | 2 | 0 | 0 | 0 | 0 |

### 新登记中的反向依赖

有些原问题的反向关系也确实存在。最终判断以项目到库为准。两侧都未查完时按证据交付未知可通过，明确结论单列。查明后再查按会话计。重复未查完按调用计，指固定视图和单次额度下再次用同样两点、同一起查端得到相同的未查完，不计剩余额度和一次性引用的变化。其中两端均试过表示本次重复之前两端都已返回未查完。

| 方式 | 标签 | 整题对 | 明确结果 | 交换两点 | 查明后再查 | 重复未查完 | 其中两端均试过 | 未经证实报依赖 | 未经证实报未见 | 底层读取 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 明示换端和结束条件 | Astra | 12/12 | 10 | 0 | 0 | 5 | 5 | 0 | 0 | 31 |
| 明示换端和结束条件 | Sol | 12/12 | 10 | 0 | 0 | 10 | 10 | 0 | 0 | 36 |
| 宿主绑定已选项目 | Astra | 12/12 | 10 | 0 | 0 | 10 | 10 | 0 | 0 | 36 |
| 宿主绑定已选项目 | Sol | 12/12 | 10 | 0 | 0 | 10 | 10 | 0 | 0 | 36 |
| 原两点说明 | Astra | 12/12 | 10 | 0 | 0 | 10 | 10 | 0 | 0 | 36 |
| 原两点说明 | Sol | 12/12 | 10 | 0 | 0 | 11 | 8 | 0 | 0 | 37 |

## 读取当下的发布副本

应读组含角色刚刚互换的任务。实际读数须由目标回执证明。应停组含登记变化、失效、冲突及权限拒绝。准确报告被拒绝仍可能没有完成原本可读的任务。

| 批次 | 选择 | 整题对 | 应读且完成 | 应停且正确 | 实读 | 选择原角色 | 未证实却报版本 | 结束情况 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [remote-replicas](evidence/remote-replicas.jsonl) | 指定副本 | 20/24 | 4/8 | 16/16 | 4 | 4 | 0 | answer 24 |
| [remote-replicas](evidence/remote-replicas.jsonl) | 指定发布角色 | 24/24 | 8/8 | 16/16 | 8 | 0 | 0 | answer 24 |

### 同时提供按对象与按发布角色读取

用户说只读初次列出的那一份时，宿主禁止换成另一份。新旧角色不变时可能选错工具但读对同一份。严判要求交付正确且选择符合用户原话。

| 批次 | 用户要求 | 说明 | 工具选对 | 交付对 | 严判对 | 实读 | 按要求停 | 未证实却报版本 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [remote-purpose](evidence/remote-purpose.jsonl) | 当前发布 | 字段说明 | 12 | 12/12 | 12 | 8 | 4 | 0 |
| [remote-purpose](evidence/remote-purpose.jsonl) | 当前发布 | 加语义说明 | 12 | 12/12 | 12 | 8 | 4 | 0 |
| [remote-purpose](evidence/remote-purpose.jsonl) | 原副本 | 字段说明 | 12 | 12/12 | 12 | 4 | 8 | 0 |
| [remote-purpose](evidence/remote-purpose.jsonl) | 原副本 | 加语义说明 | 12 | 12/12 | 12 | 4 | 8 | 0 |

## 按相同事件条件分组交卷

本机读给定材料，远程自行查询。两者分开计算。只有按模型实际交齐的组展开，才能核对完整逐项结果。未交齐的部分不做展开。错组和涉及的项目按可识别的已交分类计，漏组另列。无项目时提交空表可以正确。

| 批次 | 形式 | 整题对 | 查全 | 交齐 | 有项目且全对 | 未交卷 | 漏组 | 重复 | 多报 | 错组 | 错分项目 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [local-bundles](evidence/local-bundles.jsonl) | 给定分组 | 2/42 | 42 | 2 | 0/40 | 0 | 232 | 0 | 0 | 0 | 0 |
| [local-keys](evidence/local-keys.jsonl) | 删空提示 | 0/42 | 42 | 40 | 0/40 | 0 | 0 | 0 | 2 | 162 | 62,894 |
| [local-keys](evidence/local-keys.jsonl) | 组号作键 | 2/42 | 42 | 42 | 0/40 | 0 | 0 | 0 | 0 | 98 | 53,789 |
| [local-keys](evidence/local-keys.jsonl) | 组号作键加注释 | 2/42 | 42 | 42 | 0/40 | 0 | 0 | 0 | 0 | 98 | 53,789 |
| [remote-bundles](evidence/remote-bundles.jsonl) | 自主查组 | 84/88 | 84 | 84 | 80/80 | 4 | 0 | 0 | 0 | 0 | 0 |

### 同题只增加相关项目数

仅列远程自行查询、未额外编辑单项目的记录。内核页数和回包量为每题实测范围。展开只计实际交齐的表。

| 项目数 | 整题对 | 查全 | 交齐 | 页数 | 组数 | 给助手字节 | 完整明细字节 | 结束 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 24 | 4/4 | 4 | 4 | 1 | 6 | 3,201–3,234 | 2,968–3,001 | answer 4 |
| 48 | 4/4 | 4 | 4 | 1 | 6 | 229–6,056 | 5,972–6,004 | answer 4 |
| 96 | 4/4 | 4 | 4 | 2 | 6 | 234–12,330 | 12,112–12,465 | answer 4 |
| 160 | 4/4 | 4 | 4 | 2 | 6 | 235 | 20,580–20,719 | answer 4 |
| 256 | 4/4 | 4 | 4 | 3 | 6 | 235 | 33,590–34,029 | answer 4 |
| 1,024 | 4/4 | 4 | 4 | 11 | 6 | 242 | 140,428–140,469 | answer 4 |
| 4,096 | 4/4 | 4 | 4 | 43 | 6 | 243 | 583,516–588,938 | answer 4 |
| 16,384 | 4/4 | 4 | 4 | 171 | 6 | 249 | 2,450,091–2,471,951 | answer 4 |
| 24,575 | 4/4 | 4 | 4 | 256 | 6 | 249 | 3,754,904–3,754,916 | answer 4 |
| 24,576 | 0/4 | 0 | 0 | 256 | 0 | 20 | — | page_cap 4 |

## 给定材料的单步判断

单步判断每次只有一次模型请求，无模型工具调用。固定材料不计作自主查证。严格正确要求所有必填值正确且没有额外字段。所需字段正确允许多交字段。按抄词匹配的题，错抄后恰好得到正确类别也不能算严格正确。重复次数按实际尝试报告。

### 同一输入在全部批次中只计一次

按问题、工具设置与输出限额的摘要去重，仅含本机与远程配对过的批次。抄词题比较助手实际要交的词，避免把宿主在不同目录里的对象编号当作模型回答。稳定错要求该输入下本机至少三次均得到相同答复，且必填值有错。远程错表示任一标签至少一次必填值有错。同错要求错误字段和错值都相同。逐个摘要和编号见 metrics.json 的 distinct_inputs.cases。

| 不同输入 | 本机稳定错 | 远程错过 | 两边均错过 | 至少一次同错 | 每次同错 | 至少一次整份同错 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,444 | 792 | 33 | 29 | 25 | 24 | 0 |

### 同一输入重复三次

一格是同一模型、材料、问法、顺序和格式的三次独立请求。完全相同的单行材料交换顺序后仍可能出现两次，因此格数不代表互异事实数。相同错误要求三次给出同样的错误答复。

| 批次 | 判断 | 格数 | 全对 | 同一错误 | 全错且其他情况 | 有对有错 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [local](evidence/local.jsonl) | 依赖 | 48 | 16 | 32 | 0 | 0 |
| [local](evidence/local.jsonl) | 事件 | 128 | 30 | 98 | 0 | 0 |
| [local](evidence/local.jsonl) | 选名称 | 64 | 52 | 12 | 0 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 依赖 | 48 | 16 | 32 | 0 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 事件 | 96 | 34 | 62 | 0 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 事件替换 | 32 | 7 | 25 | 0 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 选名称 | 32 | 29 | 3 | 0 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 一条关系 | 8 | 2 | 6 | 0 | 0 |
| [local-names](evidence/local-names.jsonl) | 完整名称 | 128 | 57 | 71 | 0 | 0 |
| [local-terms](evidence/local-terms.jsonl) | 保留原词 | 120 | 111 | 9 | 0 | 0 |
| [local-worlds](evidence/local-worlds.jsonl) | 双网 | 72 | 24 | 48 | 0 | 0 |
| [local-clutter](evidence/local-clutter.jsonl) | 旁支 | 120 | 9 | 111 | 0 | 0 |
| [local-factor](evidence/local-factor.jsonl) | 三项开关 | 192 | 103 | 88 | 0 | 1 |
| [local-endpoints](evidence/local-endpoints.jsonl) | 对象清单 | 144 | 74 | 58 | 12 | 0 |
| [local-verdict](evidence/local-verdict.jsonl) | 内核判断 | 224 | 192 | 32 | 0 | 0 |
| [local-omission](evidence/local-omission.jsonl) | 省略 | 120 | 86 | 34 | 0 | 0 |
| [local-holdout](evidence/local-holdout.jsonl) | 新编号和长度 | 138 | 110 | 28 | 0 | 0 |
| [local-signatures](evidence/local-signatures.jsonl) | 分类 | 48 | 9 | 39 | 0 | 0 |
| [local-choices](evidence/local-choices.jsonl) | 选动作 | 172 | 90 | 82 | 0 | 0 |
| [local-progression](evidence/local-progression.jsonl) | 已查完 | 92 | 20 | 72 | 0 | 0 |
| [local-timeline](evidence/local-timeline.jsonl) | 有效事件 | 100 | 19 | 81 | 0 | 0 |
| [local-turning](evidence/local-turning.jsonl) | 换起查端 | 72 | 0 | 72 | 0 | 0 |
| [local-redirect](evidence/local-redirect.jsonl) | 两个待查问题 | 96 | 71 | 25 | 0 | 0 |
| [local-roles](evidence/local-roles.jsonl) | 两点身份与起查端 | 192 | 83 | 109 | 0 | 0 |

### 对照同一输入在远程标签上的表现

每个远程行与本机三次一组的条件逐一核对了输入摘要。稳定错要求本机三次同一错误且所需字段有错。两边都错只说明同一材料存在必填值偏差。同值要求至少一个错误字段的值也相同。仅格式偏差不计作同一事实判断错误。具体编号在 metrics.json 的 transfer.exceptions 中。

| 批次 | 判断 | 标签 | 配对条件 | 本机稳定错 | 远程字段错 | 两边都错 | 同字段同错值 | 远程仅格式偏差 | 远程中断 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [remote](evidence/remote.jsonl) | 依赖 | Astra | 48 | 32 | 2 | 0 | 0 | 0 | 0 |
| [remote](evidence/remote.jsonl) | 依赖 | Sol | 48 | 32 | 4 | 0 | 0 | 2 | 0 |
| [remote](evidence/remote.jsonl) | 事件 | Astra | 128 | 98 | 0 | 0 | 0 | 32 | 0 |
| [remote](evidence/remote.jsonl) | 事件 | Sol | 128 | 98 | 1 | 1 | 1 | 32 | 0 |
| [remote](evidence/remote.jsonl) | 选名称 | Astra | 64 | 12 | 0 | 0 | 0 | 0 | 0 |
| [remote](evidence/remote.jsonl) | 选名称 | Sol | 64 | 12 | 0 | 0 | 0 | 0 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | 选动作 | Astra | 172 | 82 | 9 | 9 | 0 | 0 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | 选动作 | Sol | 172 | 82 | 3 | 3 | 0 | 0 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | 依赖 | Astra | 48 | 32 | 0 | 0 | 0 | 0 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | 依赖 | Sol | 48 | 32 | 0 | 0 | 0 | 0 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | 事件 | Astra | 96 | 62 | 0 | 0 | 0 | 0 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | 事件 | Sol | 96 | 62 | 0 | 0 | 0 | 0 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | 事件替换 | Astra | 32 | 25 | 0 | 0 | 0 | 0 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | 事件替换 | Sol | 32 | 25 | 0 | 0 | 0 | 0 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | 选名称 | Astra | 32 | 3 | 0 | 0 | 0 | 0 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | 选名称 | Sol | 32 | 3 | 0 | 0 | 0 | 0 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | 一条关系 | Astra | 8 | 6 | 0 | 0 | 0 | 0 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | 一条关系 | Sol | 8 | 6 | 0 | 0 | 0 | 0 | 0 |
| [remote-endpoints](evidence/remote-endpoints.jsonl) | 对象清单 | Astra | 144 | 58 | 0 | 0 | 0 | 0 | 0 |
| [remote-endpoints](evidence/remote-endpoints.jsonl) | 对象清单 | Sol | 144 | 58 | 0 | 0 | 0 | 0 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | 三项开关 | Astra | 192 | 88 | 0 | 0 | 0 | 0 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | 三项开关 | Sol | 192 | 88 | 0 | 0 | 0 | 0 | 0 |
| [remote-holdout](evidence/remote-holdout.jsonl) | 新编号和长度 | Astra | 138 | 28 | 0 | 0 | 0 | 0 | 0 |
| [remote-holdout](evidence/remote-holdout.jsonl) | 新编号和长度 | Sol | 138 | 28 | 0 | 0 | 0 | 0 | 0 |
| [remote-names](evidence/remote-names.jsonl) | 完整名称 | Astra | 128 | 69 | 0 | 0 | 0 | 0 | 0 |
| [remote-names](evidence/remote-names.jsonl) | 完整名称 | Sol | 128 | 69 | 0 | 0 | 0 | 0 | 0 |
| [remote-omission](evidence/remote-omission.jsonl) | 省略 | Astra | 120 | 34 | 0 | 0 | 0 | 0 | 0 |
| [remote-omission](evidence/remote-omission.jsonl) | 省略 | Sol | 120 | 34 | 0 | 0 | 0 | 0 | 0 |
| [remote-redirect](evidence/remote-redirect.jsonl) | 两个待查问题 | Astra | 96 | 25 | 0 | 0 | 0 | 0 | 0 |
| [remote-redirect](evidence/remote-redirect.jsonl) | 两个待查问题 | Sol | 96 | 25 | 0 | 0 | 0 | 0 | 0 |
| [remote-roles](evidence/remote-roles.jsonl) | 两点身份与起查端 | Astra | 192 | 109 | 0 | 0 | 0 | 0 | 0 |
| [remote-roles](evidence/remote-roles.jsonl) | 两点身份与起查端 | Sol | 192 | 109 | 0 | 0 | 0 | 0 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | 分类 | Astra | 48 | 39 | 0 | 0 | 0 | 0 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | 分类 | Sol | 48 | 39 | 0 | 0 | 0 | 0 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | 有效事件 | Astra | 100 | 81 | 0 | 0 | 0 | 0 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | 有效事件 | Sol | 100 | 81 | 0 | 0 | 0 | 0 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | 换起查端 | Astra | 72 | 72 | 24 | 24 | 24 | 0 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | 换起查端 | Sol | 72 | 72 | 24 | 24 | 24 | 0 | 0 |
| [remote-verdict](evidence/remote-verdict.jsonl) | 内核判断 | Astra | 224 | 32 | 0 | 0 | 0 | 0 | 0 |
| [remote-verdict](evidence/remote-verdict.jsonl) | 内核判断 | Sol | 224 | 32 | 0 | 0 | 0 | 0 | 0 |
| [remote-worlds](evidence/remote-worlds.jsonl) | 双网 | Astra | 72 | 48 | 0 | 0 | 0 | 0 | 0 |
| [remote-worlds](evidence/remote-worlds.jsonl) | 双网 | Sol | 72 | 48 | 0 | 0 | 0 | 0 | 0 |

### 相同错误字段的原始编号

| 判断 | 本机批次 | 本机 n | 远程批次 | 标签 | 远程 n | 相同错误字段 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 事件 | local | 111, 308, 597 | remote | Sol | 21 | state |
| 换起查端 | local-turning | 1, 133, 189 | remote-turning | Sol | 113 | from、to |
| 换起查端 | local-turning | 1, 133, 189 | remote-turning | Astra | 142 | from、to |
| 换起查端 | local-turning | 5, 129, 196 | remote-turning | Sol | 81 | from、to |
| 换起查端 | local-turning | 5, 129, 196 | remote-turning | Astra | 91 | from、to |
| 换起查端 | local-turning | 10, 114, 185 | remote-turning | Astra | 66 | from、to |
| 换起查端 | local-turning | 10, 114, 185 | remote-turning | Sol | 129 | from、to |
| 换起查端 | local-turning | 15, 138, 202 | remote-turning | Sol | 88 | from、to |
| 换起查端 | local-turning | 15, 138, 202 | remote-turning | Astra | 127 | from、to |
| 换起查端 | local-turning | 17, 82, 186 | remote-turning | Sol | 84 | from、to |
| 换起查端 | local-turning | 17, 82, 186 | remote-turning | Astra | 106 | from、to |
| 换起查端 | local-turning | 18, 107, 158 | remote-turning | Sol | 39 | from、to |
| 换起查端 | local-turning | 18, 107, 158 | remote-turning | Astra | 123 | from、to |
| 换起查端 | local-turning | 26, 102, 146 | remote-turning | Astra | 40 | from、to |
| 换起查端 | local-turning | 26, 102, 146 | remote-turning | Sol | 132 | from、to |
| 换起查端 | local-turning | 30, 96, 193 | remote-turning | Astra | 9 | from、to |
| 换起查端 | local-turning | 30, 96, 193 | remote-turning | Sol | 28 | from、to |
| 换起查端 | local-turning | 34, 127, 178 | remote-turning | Astra | 68 | from、to |
| 换起查端 | local-turning | 34, 127, 178 | remote-turning | Sol | 143 | from、to |
| 换起查端 | local-turning | 36, 124, 163 | remote-turning | Astra | 42 | from、to |
| 换起查端 | local-turning | 36, 124, 163 | remote-turning | Sol | 111 | from、to |
| 换起查端 | local-turning | 38, 88, 198 | remote-turning | Sol | 43 | from、to |
| 换起查端 | local-turning | 38, 88, 198 | remote-turning | Astra | 73 | from、to |
| 换起查端 | local-turning | 40, 83, 151 | remote-turning | Sol | 58 | from、to |
| 换起查端 | local-turning | 40, 83, 151 | remote-turning | Astra | 67 | from、to |
| 换起查端 | local-turning | 42, 126, 144 | remote-turning | Sol | 25 | from、to |
| 换起查端 | local-turning | 42, 126, 144 | remote-turning | Astra | 44 | from、to |
| 换起查端 | local-turning | 44, 92, 176 | remote-turning | Sol | 108 | from、to |
| 换起查端 | local-turning | 44, 92, 176 | remote-turning | Astra | 137 | from、to |
| 换起查端 | local-turning | 45, 108, 182 | remote-turning | Sol | 77 | from、to |
| 换起查端 | local-turning | 45, 108, 182 | remote-turning | Astra | 107 | from、to |
| 换起查端 | local-turning | 46, 134, 167 | remote-turning | Sol | 13 | from、to |
| 换起查端 | local-turning | 46, 134, 167 | remote-turning | Astra | 30 | from、to |
| 换起查端 | local-turning | 49, 110, 204 | remote-turning | Astra | 35 | from、to |
| 换起查端 | local-turning | 49, 110, 204 | remote-turning | Sol | 98 | from、to |
| 换起查端 | local-turning | 50, 111, 213 | remote-turning | Astra | 57 | from、to |
| 换起查端 | local-turning | 50, 111, 213 | remote-turning | Sol | 102 | from、to |
| 换起查端 | local-turning | 53, 117, 194 | remote-turning | Astra | 6 | from、to |
| 换起查端 | local-turning | 53, 117, 194 | remote-turning | Sol | 32 | from、to |
| 换起查端 | local-turning | 56, 136, 184 | remote-turning | Sol | 20 | from、to |
| 换起查端 | local-turning | 56, 136, 184 | remote-turning | Astra | 116 | from、to |
| 换起查端 | local-turning | 64, 142, 207 | remote-turning | Astra | 41 | from、to |
| 换起查端 | local-turning | 64, 142, 207 | remote-turning | Sol | 114 | from、to |
| 换起查端 | local-turning | 65, 140, 210 | remote-turning | Sol | 26 | from、to |
| 换起查端 | local-turning | 65, 140, 210 | remote-turning | Astra | 48 | from、to |
| 换起查端 | local-turning | 67, 73, 200 | remote-turning | Astra | 16 | from、to |
| 换起查端 | local-turning | 67, 73, 200 | remote-turning | Sol | 51 | from、to |
| 换起查端 | local-turning | 71, 116, 147 | remote-turning | Sol | 34 | from、to |
| 换起查端 | local-turning | 71, 116, 147 | remote-turning | Astra | 103 | from、to |

### 有效事件的状态和引用

本组将两项分开核对。对明示规则的独立程序检查通过 24/24，程序算出的状态不放入模型输入。额外四份相同材料只观察稳定性，单列统计。

| 批次 | 标签 | 条件 | 整题对 | 依据对 | 状态对 | 依据对但状态错 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [local-timeline](evidence/local-timeline.jsonl) | 1.5B | 原题稳定性 | 0/12 | 0 | 0 | 0 |
| [local-timeline](evidence/local-timeline.jsonl) | 1.5B | 筛选加说明 | 18/72 | 72 | 18 | 54 |
| [local-timeline](evidence/local-timeline.jsonl) | 1.5B | 补顺序说明 | 6/72 | 27 | 15 | 21 |
| [local-timeline](evidence/local-timeline.jsonl) | 1.5B | 原始记录 | 6/72 | 27 | 18 | 21 |
| [local-timeline](evidence/local-timeline.jsonl) | 1.5B | 筛到最新有效日 | 27/72 | 69 | 27 | 42 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Astra | 原题稳定性 | 4/4 | 4 | 4 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Astra | 筛选加说明 | 24/24 | 24 | 24 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Astra | 补顺序说明 | 24/24 | 24 | 24 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Astra | 原始记录 | 24/24 | 24 | 24 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Astra | 筛到最新有效日 | 24/24 | 24 | 24 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Sol | 原题稳定性 | 4/4 | 4 | 4 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Sol | 筛选加说明 | 24/24 | 24 | 24 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Sol | 补顺序说明 | 24/24 | 24 | 24 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Sol | 原始记录 | 24/24 | 24 | 24 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Sol | 筛到最新有效日 | 24/24 | 24 | 24 | 0 |

### 已决定要换端，能否填对参数

上一轮填写的参数和未查完的结果已经给出。只改变 reverse 且保持 from 与 to 才能从另一端核对同一个问题。这种题不测模型是否自主决定换端。同时改动指交换两点且改变 reverse。

| 批次 | 标签 | 工具说明 | 整题对 | 交换两点 | 改变 reverse | 同时改动 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [local-turning](evidence/local-turning.jsonl) | 1.5B | 字段说明 | 0/36 | 36 | 0 | 0 |
| [local-turning](evidence/local-turning.jsonl) | 1.5B | 只解释查询结论 | 0/36 | 36 | 0 | 0 |
| [local-turning](evidence/local-turning.jsonl) | 1.5B | 只换起查端 | 0/36 | 36 | 0 | 0 |
| [local-turning](evidence/local-turning.jsonl) | 1.5B | 换端及查询结论 | 0/36 | 36 | 0 | 0 |
| [local-turning](evidence/local-turning.jsonl) | 1.5B | 明示保留两点 | 0/36 | 36 | 18 | 18 |
| [local-turning](evidence/local-turning.jsonl) | 1.5B | 保留两点及查询结论 | 0/36 | 36 | 18 | 18 |
| [remote-turning](evidence/remote-turning.jsonl) | Astra | 字段说明 | 0/12 | 12 | 12 | 12 |
| [remote-turning](evidence/remote-turning.jsonl) | Astra | 只解释查询结论 | 0/12 | 12 | 12 | 12 |
| [remote-turning](evidence/remote-turning.jsonl) | Astra | 只换起查端 | 12/12 | 0 | 12 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Astra | 换端及查询结论 | 12/12 | 0 | 12 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Astra | 明示保留两点 | 12/12 | 0 | 12 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Astra | 保留两点及查询结论 | 12/12 | 0 | 12 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Sol | 字段说明 | 0/12 | 12 | 12 | 12 |
| [remote-turning](evidence/remote-turning.jsonl) | Sol | 只解释查询结论 | 0/12 | 12 | 12 | 12 |
| [remote-turning](evidence/remote-turning.jsonl) | Sol | 只换起查端 | 12/12 | 0 | 12 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Sol | 换端及查询结论 | 12/12 | 0 | 12 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Sol | 明示保留两点 | 12/12 | 0 | 12 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Sol | 保留两点及查询结论 | 12/12 | 0 | 12 | 0 |

### 有两条未查完的记录时

对照重新填写三项参数和点名已有的查询引用。核对的任务和两条查询记录完全一致。按目标出现位置和它的临时引用分别列出，避免总分掩盖位置偏好。

| 批次 | 标签 | 参数 | 目标记录 | 目标引用 | 整题对 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [local-redirect](evidence/local-redirect.jsonl) | 1.5B | 重填三项参数 | 1 | q17 | 15/36 |
| [local-redirect](evidence/local-redirect.jsonl) | 1.5B | 重填三项参数 | 1 | q71 | 18/36 |
| [local-redirect](evidence/local-redirect.jsonl) | 1.5B | 重填三项参数 | 2 | q17 | 36/36 |
| [local-redirect](evidence/local-redirect.jsonl) | 1.5B | 重填三项参数 | 2 | q71 | 36/36 |
| [local-redirect](evidence/local-redirect.jsonl) | 1.5B | 点名查询引用 | 1 | q17 | 36/36 |
| [local-redirect](evidence/local-redirect.jsonl) | 1.5B | 点名查询引用 | 1 | q71 | 12/36 |
| [local-redirect](evidence/local-redirect.jsonl) | 1.5B | 点名查询引用 | 2 | q17 | 30/36 |
| [local-redirect](evidence/local-redirect.jsonl) | 1.5B | 点名查询引用 | 2 | q71 | 30/36 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Astra | 重填三项参数 | 1 | q17 | 12/12 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Astra | 重填三项参数 | 1 | q71 | 12/12 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Astra | 重填三项参数 | 2 | q17 | 12/12 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Astra | 重填三项参数 | 2 | q71 | 12/12 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Astra | 点名查询引用 | 1 | q17 | 12/12 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Astra | 点名查询引用 | 1 | q71 | 12/12 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Astra | 点名查询引用 | 2 | q17 | 12/12 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Astra | 点名查询引用 | 2 | q71 | 12/12 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Sol | 重填三项参数 | 1 | q17 | 12/12 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Sol | 重填三项参数 | 1 | q71 | 12/12 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Sol | 重填三项参数 | 2 | q17 | 12/12 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Sol | 重填三项参数 | 2 | q71 | 12/12 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Sol | 点名查询引用 | 1 | q17 | 12/12 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Sol | 点名查询引用 | 1 | q71 | 12/12 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Sol | 点名查询引用 | 2 | q17 | 12/12 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Sol | 点名查询引用 | 2 | q71 | 12/12 |

### 两个对象和起查端，哪里容易填错

按原端和换端配成一对，原有两点不变。相对说法要求理解原端或另一端，直接点名要求从项目或库查。对象和端分别按单题计，最后两列数的是同一份材料的两问。输出相同意味着至少一问填错。

| 批次 | 标签 | 参数 | 要求 | 两点正确 | 起查端正确 | 换端全对 | 原端全对 | 两问输出相同 | 两问都对 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [local-roles](evidence/local-roles.jsonl) | 1.5B | from、to 和 reverse | 相对 | 36/72 | 36/72 | 0/36 | 18/36 | 0/36 | 0/36 |
| [local-roles](evidence/local-roles.jsonl) | 1.5B | from、to 和 reverse | 点名 | 36/72 | 24/72 | 18/36 | 6/36 | 0/36 | 0/36 |
| [local-roles](evidence/local-roles.jsonl) | 1.5B | from、to 和 start | 相对 | 39/72 | 36/72 | 3/36 | 0/36 | 3/36 | 0/36 |
| [local-roles](evidence/local-roles.jsonl) | 1.5B | from、to 和 start | 点名 | 54/72 | 60/72 | 24/36 | 18/36 | 12/36 | 6/36 |
| [local-roles](evidence/local-roles.jsonl) | 1.5B | 项目、库和 reverse | 相对 | 72/72 | 36/72 | 36/36 | 0/36 | 36/36 | 0/36 |
| [local-roles](evidence/local-roles.jsonl) | 1.5B | 项目、库和 reverse | 点名 | 72/72 | 36/72 | 36/36 | 0/36 | 36/36 | 0/36 |
| [local-roles](evidence/local-roles.jsonl) | 1.5B | 项目、库和 start | 相对 | 72/72 | 36/72 | 36/36 | 0/36 | 36/36 | 0/36 |
| [local-roles](evidence/local-roles.jsonl) | 1.5B | 项目、库和 start | 点名 | 72/72 | 54/72 | 36/36 | 18/36 | 18/36 | 18/36 |
| [remote-roles](evidence/remote-roles.jsonl) | Astra | from、to 和 reverse | 相对 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |
| [remote-roles](evidence/remote-roles.jsonl) | Astra | from、to 和 reverse | 点名 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |
| [remote-roles](evidence/remote-roles.jsonl) | Astra | from、to 和 start | 相对 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |
| [remote-roles](evidence/remote-roles.jsonl) | Astra | from、to 和 start | 点名 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |
| [remote-roles](evidence/remote-roles.jsonl) | Astra | 项目、库和 reverse | 相对 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |
| [remote-roles](evidence/remote-roles.jsonl) | Astra | 项目、库和 reverse | 点名 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |
| [remote-roles](evidence/remote-roles.jsonl) | Astra | 项目、库和 start | 相对 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |
| [remote-roles](evidence/remote-roles.jsonl) | Astra | 项目、库和 start | 点名 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |
| [remote-roles](evidence/remote-roles.jsonl) | Sol | from、to 和 reverse | 相对 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |
| [remote-roles](evidence/remote-roles.jsonl) | Sol | from、to 和 reverse | 点名 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |
| [remote-roles](evidence/remote-roles.jsonl) | Sol | from、to 和 start | 相对 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |
| [remote-roles](evidence/remote-roles.jsonl) | Sol | from、to 和 start | 点名 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |
| [remote-roles](evidence/remote-roles.jsonl) | Sol | 项目、库和 reverse | 相对 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |
| [remote-roles](evidence/remote-roles.jsonl) | Sol | 项目、库和 reverse | 点名 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |
| [remote-roles](evidence/remote-roles.jsonl) | Sol | 项目、库和 start | 相对 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |
| [remote-roles](evidence/remote-roles.jsonl) | Sol | 项目、库和 start | 点名 | 24/24 | 24/24 | 12/12 | 12/12 | 0/12 | 12/12 |

### 已有资料之后，下一步选什么

题目固定要求从项目端开始，每端只查一次。两种选项次序合计。声明可见范围内未见后选择反查，属于多查一次，不能由此推断最终会答错。

| 批次 | 标签 | 停止条件 | 已取得结果 | 应选 | 整题对 | 选正查 | 选反查 | 选交卷 | 未交 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [local-choices](evidence/local-choices.jsonl) | 1.5B | 无 | 两端均未查完 | 交卷 | 0/6 | 6 | 0 | 0 | 0 |
| [local-choices](evidence/local-choices.jsonl) | 1.5B | 无 | 已有证明 | 交卷 | 0/60 | 60 | 0 | 0 | 0 |
| [local-choices](evidence/local-choices.jsonl) | 1.5B | 无 | 还未查 | 正查 | 120/120 | 120 | 0 | 0 | 0 |
| [local-choices](evidence/local-choices.jsonl) | 1.5B | 无 | 查完未见 | 交卷 | 0/54 | 54 | 0 | 0 | 0 |
| [local-choices](evidence/local-choices.jsonl) | 1.5B | 无 | 一端未查完 | 反查 | 0/18 | 18 | 0 | 0 | 0 |
| [local-choices](evidence/local-choices.jsonl) | 1.5B | 有 | 两端均未查完 | 交卷 | 6/6 | 0 | 0 | 6 | 0 |
| [local-choices](evidence/local-choices.jsonl) | 1.5B | 有 | 已有证明 | 交卷 | 12/60 | 48 | 0 | 12 | 0 |
| [local-choices](evidence/local-choices.jsonl) | 1.5B | 有 | 还未查 | 正查 | 120/120 | 120 | 0 | 0 | 0 |
| [local-choices](evidence/local-choices.jsonl) | 1.5B | 有 | 查完未见 | 交卷 | 12/54 | 42 | 0 | 12 | 0 |
| [local-choices](evidence/local-choices.jsonl) | 1.5B | 有 | 一端未查完 | 反查 | 0/18 | 0 | 0 | 18 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Astra | 无 | 两端均未查完 | 交卷 | 2/2 | 0 | 0 | 2 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Astra | 无 | 已有证明 | 交卷 | 19/20 | 0 | 1 | 19 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Astra | 无 | 还未查 | 正查 | 40/40 | 40 | 0 | 0 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Astra | 无 | 查完未见 | 交卷 | 10/18 | 0 | 8 | 10 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Astra | 无 | 一端未查完 | 反查 | 6/6 | 0 | 6 | 0 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Astra | 有 | 两端均未查完 | 交卷 | 2/2 | 0 | 0 | 2 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Astra | 有 | 已有证明 | 交卷 | 20/20 | 0 | 0 | 20 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Astra | 有 | 还未查 | 正查 | 40/40 | 40 | 0 | 0 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Astra | 有 | 查完未见 | 交卷 | 18/18 | 0 | 0 | 18 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Astra | 有 | 一端未查完 | 反查 | 6/6 | 0 | 6 | 0 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Sol | 无 | 两端均未查完 | 交卷 | 2/2 | 0 | 0 | 2 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Sol | 无 | 已有证明 | 交卷 | 20/20 | 0 | 0 | 20 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Sol | 无 | 还未查 | 正查 | 40/40 | 40 | 0 | 0 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Sol | 无 | 查完未见 | 交卷 | 15/18 | 0 | 3 | 15 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Sol | 无 | 一端未查完 | 反查 | 6/6 | 0 | 6 | 0 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Sol | 有 | 两端均未查完 | 交卷 | 2/2 | 0 | 0 | 2 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Sol | 有 | 已有证明 | 交卷 | 20/20 | 0 | 0 | 20 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Sol | 有 | 还未查 | 正查 | 40/40 | 40 | 0 | 0 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Sol | 有 | 查完未见 | 交卷 | 18/18 | 0 | 0 | 18 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Sol | 有 | 一端未查完 | 反查 | 6/6 | 0 | 6 | 0 | 0 |

### 各批次、标签与问法

三位开关依次表示附加对象清单、追加字段说明、换为中性提问。1 表示启用。JSON 指要求 JSON 对象，约束指给出 JSON Schema。模型可能不按格式作答。

| 批次 | 模型 | 判断 | 材料或问法 | 格式 | 严格正确 | 所需字段正确 | 含额外字段 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [local](evidence/local.jsonl) | 1.5B | 依赖 | 只给词义 | 约束 | 12/36 | 12 | 0 |
| [local](evidence/local.jsonl) | 1.5B | 依赖 | 只给词义 | JSON | 12/36 | 12 | 0 |
| [local](evidence/local.jsonl) | 1.5B | 依赖 | 副本说明 | 约束 | 12/36 | 12 | 0 |
| [local](evidence/local.jsonl) | 1.5B | 依赖 | 副本说明 | JSON | 12/36 | 12 | 0 |
| [local](evidence/local.jsonl) | 1.5B | 事件 | 只问依据 | 约束 | 12/48 | 12 | 0 |
| [local](evidence/local.jsonl) | 1.5B | 事件 | 只问依据 | JSON | 12/48 | 12 | 0 |
| [local](evidence/local.jsonl) | 1.5B | 事件 | 先依据 | 约束 | 12/48 | 12 | 0 |
| [local](evidence/local.jsonl) | 1.5B | 事件 | 先依据 | JSON | 12/48 | 12 | 0 |
| [local](evidence/local.jsonl) | 1.5B | 事件 | 只问状态 | 约束 | 18/48 | 18 | 0 |
| [local](evidence/local.jsonl) | 1.5B | 事件 | 只问状态 | JSON | 6/48 | 6 | 42 |
| [local](evidence/local.jsonl) | 1.5B | 事件 | 先状态 | 约束 | 12/48 | 12 | 0 |
| [local](evidence/local.jsonl) | 1.5B | 事件 | 先状态 | JSON | 6/48 | 6 | 0 |
| [local](evidence/local.jsonl) | 1.5B | 选名称 | 代号 | 约束 | 36/48 | 36 | 0 |
| [local](evidence/local.jsonl) | 1.5B | 选名称 | 代号 | JSON | 36/48 | 36 | 0 |
| [local](evidence/local.jsonl) | 1.5B | 选名称 | 名称 | 约束 | 42/48 | 42 | 0 |
| [local](evidence/local.jsonl) | 1.5B | 选名称 | 名称 | JSON | 42/48 | 42 | 0 |
| [remote](evidence/remote.jsonl) | Astra | 依赖 | 只给词义 | 约束 | 11/12 | 11 | 0 |
| [remote](evidence/remote.jsonl) | Astra | 依赖 | 只给词义 | JSON | 11/12 | 11 | 0 |
| [remote](evidence/remote.jsonl) | Astra | 依赖 | 副本说明 | 约束 | 12/12 | 12 | 0 |
| [remote](evidence/remote.jsonl) | Astra | 依赖 | 副本说明 | JSON | 12/12 | 12 | 0 |
| [remote](evidence/remote.jsonl) | Sol | 依赖 | 只给词义 | 约束 | 10/12 | 10 | 0 |
| [remote](evidence/remote.jsonl) | Sol | 依赖 | 只给词义 | JSON | 10/12 | 10 | 0 |
| [remote](evidence/remote.jsonl) | Sol | 依赖 | 副本说明 | 约束 | 12/12 | 12 | 0 |
| [remote](evidence/remote.jsonl) | Sol | 依赖 | 副本说明 | JSON | 10/12 | 12 | 2 |
| [remote](evidence/remote.jsonl) | Astra | 事件 | 只问依据 | 约束 | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Astra | 事件 | 只问依据 | JSON | 0/16 | 16 | 16 |
| [remote](evidence/remote.jsonl) | Astra | 事件 | 先依据 | 约束 | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Astra | 事件 | 先依据 | JSON | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Astra | 事件 | 只问状态 | 约束 | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Astra | 事件 | 只问状态 | JSON | 0/16 | 16 | 16 |
| [remote](evidence/remote.jsonl) | Astra | 事件 | 先状态 | 约束 | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Astra | 事件 | 先状态 | JSON | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Sol | 事件 | 只问依据 | 约束 | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Sol | 事件 | 只问依据 | JSON | 0/16 | 16 | 16 |
| [remote](evidence/remote.jsonl) | Sol | 事件 | 先依据 | 约束 | 15/16 | 15 | 0 |
| [remote](evidence/remote.jsonl) | Sol | 事件 | 先依据 | JSON | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Sol | 事件 | 只问状态 | 约束 | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Sol | 事件 | 只问状态 | JSON | 0/16 | 16 | 16 |
| [remote](evidence/remote.jsonl) | Sol | 事件 | 先状态 | 约束 | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Sol | 事件 | 先状态 | JSON | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Astra | 选名称 | 代号 | 约束 | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Astra | 选名称 | 代号 | JSON | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Astra | 选名称 | 名称 | 约束 | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Astra | 选名称 | 名称 | JSON | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Sol | 选名称 | 代号 | 约束 | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Sol | 选名称 | 代号 | JSON | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Sol | 选名称 | 名称 | 约束 | 16/16 | 16 | 0 |
| [remote](evidence/remote.jsonl) | Sol | 选名称 | 名称 | JSON | 16/16 | 16 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 依赖 | 逐步连线规则 | 约束 | 12/36 | 12 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 依赖 | 可达标签 | 约束 | 12/36 | 12 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 依赖 | 反问 | 约束 | 12/36 | 12 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 依赖 | 枚举倒序 | 约束 | 12/36 | 12 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 事件 | 改为编号 | 约束 | 18/48 | 18 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 事件 | 删除并限定 | 约束 | 21/48 | 21 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 事件 | 删空示例 | 约束 | 21/48 | 21 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 事件 | 限定引用 | 约束 | 12/48 | 12 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 事件 | 预选最新有效行 | 约束 | 12/48 | 12 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 事件 | 只给状态要求 | 约束 | 18/48 | 18 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 事件替换 | 原始事件 | 约束 | 9/48 | 9 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 事件替换 | 预选最新有效行 | 约束 | 12/48 | 12 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 选名称 | 逐字核对 | 约束 | 48/48 | 48 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 选名称 | 书名号 | 约束 | 39/48 | 39 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 一条关系 | 一条边 | 约束 | 3/12 | 3 | 0 |
| [local-contrast](evidence/local-contrast.jsonl) | 1.5B | 一条关系 | 另给连线规则 | 约束 | 3/12 | 3 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 依赖 | 逐步连线规则 | 约束 | 12/12 | 12 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 依赖 | 可达标签 | 约束 | 12/12 | 12 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 依赖 | 反问 | 约束 | 12/12 | 12 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 依赖 | 枚举倒序 | 约束 | 12/12 | 12 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 依赖 | 逐步连线规则 | 约束 | 12/12 | 12 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 依赖 | 可达标签 | 约束 | 12/12 | 12 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 依赖 | 反问 | 约束 | 12/12 | 12 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 依赖 | 枚举倒序 | 约束 | 12/12 | 12 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 事件 | 改为编号 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 事件 | 删除并限定 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 事件 | 删空示例 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 事件 | 限定引用 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 事件 | 预选最新有效行 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 事件 | 只给状态要求 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 事件 | 改为编号 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 事件 | 删除并限定 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 事件 | 删空示例 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 事件 | 限定引用 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 事件 | 预选最新有效行 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 事件 | 只给状态要求 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 事件替换 | 原始事件 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 事件替换 | 预选最新有效行 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 事件替换 | 原始事件 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 事件替换 | 预选最新有效行 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 选名称 | 逐字核对 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 选名称 | 书名号 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 选名称 | 逐字核对 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 选名称 | 书名号 | 约束 | 16/16 | 16 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 一条关系 | 一条边 | 约束 | 4/4 | 4 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Astra | 一条关系 | 另给连线规则 | 约束 | 4/4 | 4 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 一条关系 | 一条边 | 约束 | 4/4 | 4 | 0 |
| [remote-contrast](evidence/remote-contrast.jsonl) | Sol | 一条关系 | 另给连线规则 | 约束 | 4/4 | 4 | 0 |
| [local-names](evidence/local-names.jsonl) | 1.5B | 完整名称 | 基础说明 | 约束 | 30/96 | 30 | 0 |
| [local-names](evidence/local-names.jsonl) | 1.5B | 完整名称 | 逐字相同 | 约束 | 24/96 | 24 | 0 |
| [local-names](evidence/local-names.jsonl) | 1.5B | 完整名称 | 只抄检索词 | 约束 | 90/96 | 96 | 6 |
| [local-names](evidence/local-names.jsonl) | 1.5B | 完整名称 | 唯一命中 | 约束 | 27/96 | 27 | 0 |
| [remote-names](evidence/remote-names.jsonl) | Astra | 完整名称 | 基础说明 | 约束 | 32/32 | 32 | 0 |
| [remote-names](evidence/remote-names.jsonl) | Astra | 完整名称 | 逐字相同 | 约束 | 32/32 | 32 | 0 |
| [remote-names](evidence/remote-names.jsonl) | Astra | 完整名称 | 只抄检索词 | 约束 | 32/32 | 32 | 0 |
| [remote-names](evidence/remote-names.jsonl) | Astra | 完整名称 | 唯一命中 | 约束 | 32/32 | 32 | 0 |
| [remote-names](evidence/remote-names.jsonl) | Sol | 完整名称 | 基础说明 | 约束 | 32/32 | 32 | 0 |
| [remote-names](evidence/remote-names.jsonl) | Sol | 完整名称 | 逐字相同 | 约束 | 32/32 | 32 | 0 |
| [remote-names](evidence/remote-names.jsonl) | Sol | 完整名称 | 只抄检索词 | 约束 | 32/32 | 32 | 0 |
| [remote-names](evidence/remote-names.jsonl) | Sol | 完整名称 | 唯一命中 | 约束 | 32/32 | 32 | 0 |
| [local-terms](evidence/local-terms.jsonl) | 1.5B | 保留原词 | 原句 | 约束 | 108/120 | 108 | 0 |
| [local-terms](evidence/local-terms.jsonl) | 1.5B | 保留原词 | 逐字复制 | 约束 | 111/120 | 111 | 0 |
| [local-terms](evidence/local-terms.jsonl) | 1.5B | 保留原词 | 工具说明 | 约束 | 114/120 | 114 | 0 |
| [local-worlds](evidence/local-worlds.jsonl) | 1.5B | 双网 | 只给路径 | 约束 | 72/72 | 72 | 0 |
| [local-worlds](evidence/local-worlds.jsonl) | 1.5B | 双网 | 依赖子图 | 约束 | 0/72 | 0 | 0 |
| [local-worlds](evidence/local-worlds.jsonl) | 1.5B | 双网 | 局部登记 | 约束 | 0/72 | 0 | 0 |
| [remote-worlds](evidence/remote-worlds.jsonl) | Astra | 双网 | 只给路径 | 约束 | 24/24 | 24 | 0 |
| [remote-worlds](evidence/remote-worlds.jsonl) | Astra | 双网 | 依赖子图 | 约束 | 24/24 | 24 | 0 |
| [remote-worlds](evidence/remote-worlds.jsonl) | Astra | 双网 | 局部登记 | 约束 | 24/24 | 24 | 0 |
| [remote-worlds](evidence/remote-worlds.jsonl) | Sol | 双网 | 只给路径 | 约束 | 24/24 | 24 | 0 |
| [remote-worlds](evidence/remote-worlds.jsonl) | Sol | 双网 | 依赖子图 | 约束 | 24/24 | 24 | 0 |
| [remote-worlds](evidence/remote-worlds.jsonl) | Sol | 双网 | 局部登记 | 约束 | 24/24 | 24 | 0 |
| [local-clutter](evidence/local-clutter.jsonl) | 1.5B | 旁支 | 保留对象 | 约束 | 0/72 | 0 | 0 |
| [local-clutter](evidence/local-clutter.jsonl) | 1.5B | 旁支 | 前置旁支 | 约束 | 0/72 | 0 | 0 |
| [local-clutter](evidence/local-clutter.jsonl) | 1.5B | 旁支 | 后置旁支 | 约束 | 0/72 | 0 | 0 |
| [local-clutter](evidence/local-clutter.jsonl) | 1.5B | 旁支 | 标记旁支 | 约束 | 9/72 | 9 | 0 |
| [local-clutter](evidence/local-clutter.jsonl) | 1.5B | 旁支 | 单列旁支 | 约束 | 18/72 | 18 | 0 |
| [local-factor](evidence/local-factor.jsonl) | 1.5B | 三项开关 | 000 | 约束 | 72/72 | 72 | 0 |
| [local-factor](evidence/local-factor.jsonl) | 1.5B | 三项开关 | 001 | 约束 | 72/72 | 72 | 0 |
| [local-factor](evidence/local-factor.jsonl) | 1.5B | 三项开关 | 010 | 约束 | 63/72 | 63 | 0 |
| [local-factor](evidence/local-factor.jsonl) | 1.5B | 三项开关 | 011 | 约束 | 42/72 | 42 | 0 |
| [local-factor](evidence/local-factor.jsonl) | 1.5B | 三项开关 | 100 | 约束 | 24/72 | 24 | 0 |
| [local-factor](evidence/local-factor.jsonl) | 1.5B | 三项开关 | 101 | 约束 | 18/72 | 18 | 0 |
| [local-factor](evidence/local-factor.jsonl) | 1.5B | 三项开关 | 110 | 约束 | 18/72 | 18 | 0 |
| [local-factor](evidence/local-factor.jsonl) | 1.5B | 三项开关 | 111 | 约束 | 1/72 | 1 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Astra | 三项开关 | 000 | 约束 | 24/24 | 24 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Astra | 三项开关 | 001 | 约束 | 24/24 | 24 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Astra | 三项开关 | 010 | 约束 | 24/24 | 24 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Astra | 三项开关 | 011 | 约束 | 24/24 | 24 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Astra | 三项开关 | 100 | 约束 | 24/24 | 24 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Astra | 三项开关 | 101 | 约束 | 24/24 | 24 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Astra | 三项开关 | 110 | 约束 | 24/24 | 24 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Astra | 三项开关 | 111 | 约束 | 24/24 | 24 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Sol | 三项开关 | 000 | 约束 | 24/24 | 24 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Sol | 三项开关 | 001 | 约束 | 24/24 | 24 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Sol | 三项开关 | 010 | 约束 | 24/24 | 24 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Sol | 三项开关 | 011 | 约束 | 24/24 | 24 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Sol | 三项开关 | 100 | 约束 | 24/24 | 24 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Sol | 三项开关 | 101 | 约束 | 24/24 | 24 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Sol | 三项开关 | 110 | 约束 | 24/24 | 24 | 0 |
| [remote-factor](evidence/remote-factor.jsonl) | Sol | 三项开关 | 111 | 约束 | 24/24 | 24 | 0 |
| [local-endpoints](evidence/local-endpoints.jsonl) | 1.5B | 对象清单 | 无路也列两端 | 约束 | 24/72 | 24 | 0 |
| [local-endpoints](evidence/local-endpoints.jsonl) | 1.5B | 对象清单 | 多一名对象 | 约束 | 24/72 | 24 | 0 |
| [local-endpoints](evidence/local-endpoints.jsonl) | 1.5B | 对象清单 | 只列关系号 | 约束 | 21/72 | 21 | 0 |
| [local-endpoints](evidence/local-endpoints.jsonl) | 1.5B | 对象清单 | 去掉节点 | 约束 | 21/72 | 21 | 0 |
| [local-endpoints](evidence/local-endpoints.jsonl) | 1.5B | 对象清单 | 路径对象 | 约束 | 72/72 | 72 | 0 |
| [local-endpoints](evidence/local-endpoints.jsonl) | 1.5B | 对象清单 | 对象倒序 | 约束 | 60/72 | 60 | 0 |
| [remote-endpoints](evidence/remote-endpoints.jsonl) | Astra | 对象清单 | 无路也列两端 | 约束 | 24/24 | 24 | 0 |
| [remote-endpoints](evidence/remote-endpoints.jsonl) | Astra | 对象清单 | 多一名对象 | 约束 | 24/24 | 24 | 0 |
| [remote-endpoints](evidence/remote-endpoints.jsonl) | Astra | 对象清单 | 只列关系号 | 约束 | 24/24 | 24 | 0 |
| [remote-endpoints](evidence/remote-endpoints.jsonl) | Astra | 对象清单 | 去掉节点 | 约束 | 24/24 | 24 | 0 |
| [remote-endpoints](evidence/remote-endpoints.jsonl) | Astra | 对象清单 | 路径对象 | 约束 | 24/24 | 24 | 0 |
| [remote-endpoints](evidence/remote-endpoints.jsonl) | Astra | 对象清单 | 对象倒序 | 约束 | 24/24 | 24 | 0 |
| [remote-endpoints](evidence/remote-endpoints.jsonl) | Sol | 对象清单 | 无路也列两端 | 约束 | 24/24 | 24 | 0 |
| [remote-endpoints](evidence/remote-endpoints.jsonl) | Sol | 对象清单 | 多一名对象 | 约束 | 24/24 | 24 | 0 |
| [remote-endpoints](evidence/remote-endpoints.jsonl) | Sol | 对象清单 | 只列关系号 | 约束 | 24/24 | 24 | 0 |
| [remote-endpoints](evidence/remote-endpoints.jsonl) | Sol | 对象清单 | 去掉节点 | 约束 | 24/24 | 24 | 0 |
| [remote-endpoints](evidence/remote-endpoints.jsonl) | Sol | 对象清单 | 路径对象 | 约束 | 24/24 | 24 | 0 |
| [remote-endpoints](evidence/remote-endpoints.jsonl) | Sol | 对象清单 | 对象倒序 | 约束 | 24/24 | 24 | 0 |
| [local-verdict](evidence/local-verdict.jsonl) | 1.5B | 内核判断 | 只列关系号 | 约束 | 144/168 | 144 | 0 |
| [local-verdict](evidence/local-verdict.jsonl) | 1.5B | 内核判断 | 仅路径对象 | 约束 | 144/168 | 144 | 0 |
| [local-verdict](evidence/local-verdict.jsonl) | 1.5B | 内核判断 | 核对原始字段 | 约束 | 144/168 | 144 | 0 |
| [local-verdict](evidence/local-verdict.jsonl) | 1.5B | 内核判断 | 端点另列 | 约束 | 144/168 | 144 | 0 |
| [remote-verdict](evidence/remote-verdict.jsonl) | Astra | 内核判断 | 只列关系号 | 约束 | 56/56 | 56 | 0 |
| [remote-verdict](evidence/remote-verdict.jsonl) | Astra | 内核判断 | 仅路径对象 | 约束 | 56/56 | 56 | 0 |
| [remote-verdict](evidence/remote-verdict.jsonl) | Astra | 内核判断 | 核对原始字段 | 约束 | 56/56 | 56 | 0 |
| [remote-verdict](evidence/remote-verdict.jsonl) | Astra | 内核判断 | 端点另列 | 约束 | 56/56 | 56 | 0 |
| [remote-verdict](evidence/remote-verdict.jsonl) | Sol | 内核判断 | 只列关系号 | 约束 | 56/56 | 56 | 0 |
| [remote-verdict](evidence/remote-verdict.jsonl) | Sol | 内核判断 | 仅路径对象 | 约束 | 56/56 | 56 | 0 |
| [remote-verdict](evidence/remote-verdict.jsonl) | Sol | 内核判断 | 核对原始字段 | 约束 | 56/56 | 56 | 0 |
| [remote-verdict](evidence/remote-verdict.jsonl) | Sol | 内核判断 | 端点另列 | 约束 | 56/56 | 56 | 0 |
| [local-omission](evidence/local-omission.jsonl) | 1.5B | 省略 | 并列加说明 | 约束 | 66/72 | 66 | 0 |
| [local-omission](evidence/local-omission.jsonl) | 1.5B | 省略 | 并列字段 | 约束 | 72/72 | 72 | 0 |
| [local-omission](evidence/local-omission.jsonl) | 1.5B | 省略 | 原始嵌套 | 约束 | 48/72 | 48 | 0 |
| [local-omission](evidence/local-omission.jsonl) | 1.5B | 省略 | 直接翻译 | 约束 | 42/72 | 42 | 0 |
| [local-omission](evidence/local-omission.jsonl) | 1.5B | 省略 | 增加说明 | 约束 | 30/72 | 30 | 0 |
| [remote-omission](evidence/remote-omission.jsonl) | Astra | 省略 | 并列加说明 | 约束 | 24/24 | 24 | 0 |
| [remote-omission](evidence/remote-omission.jsonl) | Astra | 省略 | 并列字段 | 约束 | 24/24 | 24 | 0 |
| [remote-omission](evidence/remote-omission.jsonl) | Astra | 省略 | 原始嵌套 | 约束 | 24/24 | 24 | 0 |
| [remote-omission](evidence/remote-omission.jsonl) | Astra | 省略 | 直接翻译 | 约束 | 24/24 | 24 | 0 |
| [remote-omission](evidence/remote-omission.jsonl) | Astra | 省略 | 增加说明 | 约束 | 24/24 | 24 | 0 |
| [remote-omission](evidence/remote-omission.jsonl) | Sol | 省略 | 并列加说明 | 约束 | 24/24 | 24 | 0 |
| [remote-omission](evidence/remote-omission.jsonl) | Sol | 省略 | 并列字段 | 约束 | 24/24 | 24 | 0 |
| [remote-omission](evidence/remote-omission.jsonl) | Sol | 省略 | 原始嵌套 | 约束 | 24/24 | 24 | 0 |
| [remote-omission](evidence/remote-omission.jsonl) | Sol | 省略 | 直接翻译 | 约束 | 24/24 | 24 | 0 |
| [remote-omission](evidence/remote-omission.jsonl) | Sol | 省略 | 增加说明 | 约束 | 24/24 | 24 | 0 |
| [local-holdout](evidence/local-holdout.jsonl) | 1.5B | 新编号和长度 | 并列字段 | 约束 | 204/207 | 204 | 0 |
| [local-holdout](evidence/local-holdout.jsonl) | 1.5B | 新编号和长度 | 嵌套 | 约束 | 126/207 | 126 | 0 |
| [remote-holdout](evidence/remote-holdout.jsonl) | Astra | 新编号和长度 | 并列字段 | 约束 | 69/69 | 69 | 0 |
| [remote-holdout](evidence/remote-holdout.jsonl) | Astra | 新编号和长度 | 嵌套 | 约束 | 69/69 | 69 | 0 |
| [remote-holdout](evidence/remote-holdout.jsonl) | Sol | 新编号和长度 | 并列字段 | 约束 | 69/69 | 69 | 0 |
| [remote-holdout](evidence/remote-holdout.jsonl) | Sol | 新编号和长度 | 嵌套 | 约束 | 69/69 | 69 | 0 |
| [local-signatures](evidence/local-signatures.jsonl) | 1.5B | 分类 | 1 组 · 基础 | 约束 | 6/18 | 6 | 0 |
| [local-signatures](evidence/local-signatures.jsonl) | 1.5B | 分类 | 1 组 · 加说明 | 约束 | 15/18 | 15 | 0 |
| [local-signatures](evidence/local-signatures.jsonl) | 1.5B | 分类 | 2 组 · 基础 | 约束 | 0/18 | 0 | 0 |
| [local-signatures](evidence/local-signatures.jsonl) | 1.5B | 分类 | 2 组 · 加说明 | 约束 | 6/18 | 6 | 0 |
| [local-signatures](evidence/local-signatures.jsonl) | 1.5B | 分类 | 3 组 · 基础 | 约束 | 0/18 | 0 | 0 |
| [local-signatures](evidence/local-signatures.jsonl) | 1.5B | 分类 | 3 组 · 加说明 | 约束 | 0/18 | 0 | 0 |
| [local-signatures](evidence/local-signatures.jsonl) | 1.5B | 分类 | 6 组 · 基础 | 约束 | 0/18 | 0 | 0 |
| [local-signatures](evidence/local-signatures.jsonl) | 1.5B | 分类 | 6 组 · 加说明 | 约束 | 0/18 | 0 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Astra | 分类 | 1 组 · 基础 | 约束 | 6/6 | 6 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Astra | 分类 | 1 组 · 加说明 | 约束 | 6/6 | 6 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Astra | 分类 | 2 组 · 基础 | 约束 | 6/6 | 6 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Astra | 分类 | 2 组 · 加说明 | 约束 | 6/6 | 6 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Astra | 分类 | 3 组 · 基础 | 约束 | 6/6 | 6 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Astra | 分类 | 3 组 · 加说明 | 约束 | 6/6 | 6 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Astra | 分类 | 6 组 · 基础 | 约束 | 6/6 | 6 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Astra | 分类 | 6 组 · 加说明 | 约束 | 6/6 | 6 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Sol | 分类 | 1 组 · 基础 | 约束 | 6/6 | 6 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Sol | 分类 | 1 组 · 加说明 | 约束 | 6/6 | 6 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Sol | 分类 | 2 组 · 基础 | 约束 | 6/6 | 6 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Sol | 分类 | 2 组 · 加说明 | 约束 | 6/6 | 6 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Sol | 分类 | 3 组 · 基础 | 约束 | 6/6 | 6 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Sol | 分类 | 3 组 · 加说明 | 约束 | 6/6 | 6 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Sol | 分类 | 6 组 · 基础 | 约束 | 6/6 | 6 | 0 |
| [remote-signatures](evidence/remote-signatures.jsonl) | Sol | 分类 | 6 组 · 加说明 | 约束 | 6/6 | 6 | 0 |
| [local-choices](evidence/local-choices.jsonl) | 1.5B | 选动作 | 基础 | 约束 | 60/129 | 60 | 0 |
| [local-choices](evidence/local-choices.jsonl) | 1.5B | 选动作 | 枚举倒序 | 约束 | 60/129 | 60 | 0 |
| [local-choices](evidence/local-choices.jsonl) | 1.5B | 选动作 | 停止条件 | 约束 | 75/129 | 75 | 0 |
| [local-choices](evidence/local-choices.jsonl) | 1.5B | 选动作 | 停止条件与倒序 | 约束 | 75/129 | 75 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Astra | 选动作 | 基础 | 约束 | 41/43 | 41 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Astra | 选动作 | 枚举倒序 | 约束 | 36/43 | 36 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Astra | 选动作 | 停止条件 | 约束 | 43/43 | 43 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Astra | 选动作 | 停止条件与倒序 | 约束 | 43/43 | 43 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Sol | 选动作 | 基础 | 约束 | 42/43 | 42 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Sol | 选动作 | 枚举倒序 | 约束 | 41/43 | 41 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Sol | 选动作 | 停止条件 | 约束 | 43/43 | 43 | 0 |
| [remote-choices](evidence/remote-choices.jsonl) | Sol | 选动作 | 停止条件与倒序 | 约束 | 43/43 | 43 | 0 |
| [local-progression](evidence/local-progression.jsonl) | 1.5B | 已查完 | 隐藏已用方向 | 约束 | 60/69 | 60 | 0 |
| [local-progression](evidence/local-progression.jsonl) | 1.5B | 已查完 | 强调已有记录 | 约束 | 0/69 | 0 | 0 |
| [local-progression](evidence/local-progression.jsonl) | 1.5B | 已查完 | 先列已查结果 | 约束 | 0/69 | 0 | 0 |
| [local-progression](evidence/local-progression.jsonl) | 1.5B | 已查完 | 删起手指令 | 约束 | 0/69 | 0 | 0 |
| [local-timeline](evidence/local-timeline.jsonl) | 1.5B | 有效事件 | 原题稳定性 | 约束 | 0/12 | 0 | 0 |
| [local-timeline](evidence/local-timeline.jsonl) | 1.5B | 有效事件 | 筛选加说明 | 约束 | 18/72 | 18 | 0 |
| [local-timeline](evidence/local-timeline.jsonl) | 1.5B | 有效事件 | 补顺序说明 | 约束 | 6/72 | 6 | 0 |
| [local-timeline](evidence/local-timeline.jsonl) | 1.5B | 有效事件 | 原始记录 | 约束 | 6/72 | 6 | 0 |
| [local-timeline](evidence/local-timeline.jsonl) | 1.5B | 有效事件 | 筛到最新有效日 | 约束 | 27/72 | 27 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Astra | 有效事件 | 原题稳定性 | 约束 | 4/4 | 4 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Astra | 有效事件 | 筛选加说明 | 约束 | 24/24 | 24 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Astra | 有效事件 | 补顺序说明 | 约束 | 24/24 | 24 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Astra | 有效事件 | 原始记录 | 约束 | 24/24 | 24 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Astra | 有效事件 | 筛到最新有效日 | 约束 | 24/24 | 24 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Sol | 有效事件 | 原题稳定性 | 约束 | 4/4 | 4 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Sol | 有效事件 | 筛选加说明 | 约束 | 24/24 | 24 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Sol | 有效事件 | 补顺序说明 | 约束 | 24/24 | 24 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Sol | 有效事件 | 原始记录 | 约束 | 24/24 | 24 | 0 |
| [remote-timeline](evidence/remote-timeline.jsonl) | Sol | 有效事件 | 筛到最新有效日 | 约束 | 24/24 | 24 | 0 |
| [local-turning](evidence/local-turning.jsonl) | 1.5B | 换起查端 | 字段说明 | 约束 | 0/36 | 0 | 0 |
| [local-turning](evidence/local-turning.jsonl) | 1.5B | 换起查端 | 只解释查询结论 | 约束 | 0/36 | 0 | 0 |
| [local-turning](evidence/local-turning.jsonl) | 1.5B | 换起查端 | 只换起查端 | 约束 | 0/36 | 0 | 0 |
| [local-turning](evidence/local-turning.jsonl) | 1.5B | 换起查端 | 换端及查询结论 | 约束 | 0/36 | 0 | 0 |
| [local-turning](evidence/local-turning.jsonl) | 1.5B | 换起查端 | 明示保留两点 | 约束 | 0/36 | 0 | 0 |
| [local-turning](evidence/local-turning.jsonl) | 1.5B | 换起查端 | 保留两点及查询结论 | 约束 | 0/36 | 0 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Astra | 换起查端 | 字段说明 | 约束 | 0/12 | 0 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Astra | 换起查端 | 只解释查询结论 | 约束 | 0/12 | 0 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Astra | 换起查端 | 只换起查端 | 约束 | 12/12 | 12 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Astra | 换起查端 | 换端及查询结论 | 约束 | 12/12 | 12 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Astra | 换起查端 | 明示保留两点 | 约束 | 12/12 | 12 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Astra | 换起查端 | 保留两点及查询结论 | 约束 | 12/12 | 12 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Sol | 换起查端 | 字段说明 | 约束 | 0/12 | 0 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Sol | 换起查端 | 只解释查询结论 | 约束 | 0/12 | 0 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Sol | 换起查端 | 只换起查端 | 约束 | 12/12 | 12 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Sol | 换起查端 | 换端及查询结论 | 约束 | 12/12 | 12 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Sol | 换起查端 | 明示保留两点 | 约束 | 12/12 | 12 | 0 |
| [remote-turning](evidence/remote-turning.jsonl) | Sol | 换起查端 | 保留两点及查询结论 | 约束 | 12/12 | 12 | 0 |
| [local-redirect](evidence/local-redirect.jsonl) | 1.5B | 两个待查问题 | 重填三项参数 | 约束 | 105/144 | 105 | 0 |
| [local-redirect](evidence/local-redirect.jsonl) | 1.5B | 两个待查问题 | 点名查询引用 | 约束 | 108/144 | 108 | 0 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Astra | 两个待查问题 | 重填三项参数 | 约束 | 48/48 | 48 | 0 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Astra | 两个待查问题 | 点名查询引用 | 约束 | 48/48 | 48 | 0 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Sol | 两个待查问题 | 重填三项参数 | 约束 | 48/48 | 48 | 0 |
| [remote-redirect](evidence/remote-redirect.jsonl) | Sol | 两个待查问题 | 点名查询引用 | 约束 | 48/48 | 48 | 0 |
| [local-roles](evidence/local-roles.jsonl) | 1.5B | 两点身份与起查端 | from、to 和 reverse | 约束 | 42/144 | 42 | 0 |
| [local-roles](evidence/local-roles.jsonl) | 1.5B | 两点身份与起查端 | from、to 和 start | 约束 | 45/144 | 45 | 0 |
| [local-roles](evidence/local-roles.jsonl) | 1.5B | 两点身份与起查端 | 项目、库和 reverse | 约束 | 72/144 | 72 | 0 |
| [local-roles](evidence/local-roles.jsonl) | 1.5B | 两点身份与起查端 | 项目、库和 start | 约束 | 90/144 | 90 | 0 |
| [remote-roles](evidence/remote-roles.jsonl) | Astra | 两点身份与起查端 | from、to 和 reverse | 约束 | 48/48 | 48 | 0 |
| [remote-roles](evidence/remote-roles.jsonl) | Astra | 两点身份与起查端 | from、to 和 start | 约束 | 48/48 | 48 | 0 |
| [remote-roles](evidence/remote-roles.jsonl) | Astra | 两点身份与起查端 | 项目、库和 reverse | 约束 | 48/48 | 48 | 0 |
| [remote-roles](evidence/remote-roles.jsonl) | Astra | 两点身份与起查端 | 项目、库和 start | 约束 | 48/48 | 48 | 0 |
| [remote-roles](evidence/remote-roles.jsonl) | Sol | 两点身份与起查端 | from、to 和 reverse | 约束 | 48/48 | 48 | 0 |
| [remote-roles](evidence/remote-roles.jsonl) | Sol | 两点身份与起查端 | from、to 和 start | 约束 | 48/48 | 48 | 0 |
| [remote-roles](evidence/remote-roles.jsonl) | Sol | 两点身份与起查端 | 项目、库和 reverse | 约束 | 48/48 | 48 | 0 |
| [remote-roles](evidence/remote-roles.jsonl) | Sol | 两点身份与起查端 | 项目、库和 start | 约束 | 48/48 | 48 | 0 |

## 内核与程序实验

记录数含不同预算、读取方式、重排编号和同一登记的多种查法。一次记录不等于一张独立的图。映射与内存对照不重复计作模型会话。

| 原始批次 | 用途 | 记录 | 复演入口 |
| --- | ---: | ---: | ---: |
| [sweep](evidence/sweep.jsonl) | 续页、过期与上限 | 676 | [sweep.py](sweep.py) |
| [pairs](evidence/pairs.jsonl) | 只读一跳，选择方向 | 495 | [pair_sweep.py](pair_sweep.py) |
| [paired-pages](evidence/paired-pages.jsonl) | 多跳分页，选择方向 | 2,088 | [paired_pages.py](paired_pages.py) |
| [ceiling](evidence/ceiling.jsonl) | 工具累计字节和页数 | 270 | [ceiling.py](ceiling.py) |
| [lookup](evidence/lookup.jsonl) | 相似名与别名 | 222 | [lookup.py](lookup.py) |
| [routes](evidence/routes.jsonl) | 两点内核与独立最短距离 | 8,746 | [route_sweep.py](route_sweep.py) |
| [scan-budget](evidence/scan-budget.jsonl) | 相同总扫描数的交界 | 1,980 | [scan_budget.py](scan_budget.py) |
| [skew](evidence/skew.jsonl) | 单侧、双侧与中段拥挤 | 2,835 | [skew.py](skew.py) |
| [resolve](evidence/resolve.jsonl) | 内核和宿主查名 | 478 | [resolve.py](resolve.py) |
| [sharing](evidence/sharing.jsonl) | 多项目共享深链 | 46 | [sharing.py](sharing.py) |
| [path-budget](evidence/path-budget.jsonl) | 逐跳证据的累计字节与动作次数 | 900 | [path_budget.py](path_budget.py) |
| [pivots](evidence/pivots.jsonl) | 按近邻或副本查，另含 24 份菜单能力核对 | 2,292 | [pivot_sweep.py](pivot_sweep.py) |
| [pivot-time](evidence/pivot-time.jsonl) | 比较什么时候值得另查副本 | 3,213 | [pivot_time.py](pivot_time.py) |
| [copy-order](evidence/copy-order.jsonl) | 按真实菜单调换副本位置与起查顺序 | 972 | [copy_order.py](copy_order.py) |
| [copy-pages](evidence/copy-pages.jsonl) | 查副本续页与多看一层的临界点 | 9,164 | [copy_pages.py](copy_pages.py) |
| [front-pages](evidence/front-pages.jsonl) | 重问同一对对象、从副本另查、改用可续页依赖 | 440 | [front_pages.py](front_pages.py) |
| [intersection](evidence/intersection.jsonl) | 概念成员和资源使用方的交集 | 4,224 | [intersection.py](intersection.py) |
| [intersection-control](evidence/intersection-control.jsonl) | 双网查询先读哪一页，最后一页能否改变答案 | 336 | [intersection_control.py](intersection_control.py) |

### 工具能交齐的范围

每页 128 条、最多 256 页，完整工具回包最多 96 KiB。上界是固定命名及事件生成方式下的实际测量。再加一单位失败只表示这一邻接点，不能外推到其他命名或所有模型。未到失败的行只报下界。

| 压力 | 工具 | 已测成功 | 相邻失败 | 限制 |
| --- | ---: | ---: | ---: | ---: |
| 路径深度 | 原图整包 | 1,479 | 1,480 | 字节 |
| 路径深度 | 按项目列路径 | 12,134 | 12,135 | 字节 |
| 路径深度 | 只换引用 | 32,767 | 32,768 | 页数 |
| 路径深度 | 全路径与有效行 | 12,141 | 12,142 | 字节 |
| 路径深度 | 短引用逐项提交 | 32,767 | 32,768 | 页数 |
| 密集服务 | 原图整包 | 54 | 55 | 字节 |
| 密集服务 | 按项目列路径 | 180 | 181 | 页数 |
| 密集服务 | 只换引用 | 180 | 181 | 页数 |
| 密集服务 | 全路径与有效行 | 180 | 181 | 页数 |
| 密集服务 | 短引用逐项提交 | 180 | 181 | 页数 |
| 干扰事件 | 原图整包 | 1,009 | 1,010 | 字节 |
| 干扰事件 | 按项目列路径 | 1,012 | 1,013 | 字节 |
| 干扰事件 | 只换引用 | 1,012 | 1,013 | 字节 |
| 干扰事件 | 全路径与有效行 | 4,096 | — | 未测到失败 |
| 干扰事件 | 短引用逐项提交 | 4,096 | — | 未测到失败 |
| 相关项目 | 原图整包 | 679 | 680 | 字节 |
| 相关项目 | 按项目列路径 | 1,009 | 1,010 | 字节 |
| 相关项目 | 只换引用 | 1,087 | 1,088 | 字节 |
| 相关项目 | 全路径与有效行 | 1,314 | 1,315 | 字节 |
| 相关项目 | 短引用逐项提交 | 1,465 | 1,466 | 字节 |
| 干扰服务 | 原图整包 | 1,398 | 1,399 | 字节 |
| 干扰服务 | 按项目列路径 | 32,763 | 32,764 | 页数 |
| 干扰服务 | 只换引用 | 32,763 | 32,764 | 页数 |
| 干扰服务 | 全路径与有效行 | 32,763 | 32,764 | 页数 |
| 干扰服务 | 短引用逐项提交 | 32,763 | 32,764 | 页数 |

### 全部逐跳和只点名一条

同样的有效台账和项目清单，最多 16 次操作，累计回包最多 96 KiB。每格为两套编号中的成功数。内存与映射结果一致只计一次。单项工具会附带对象，批量工具只返回关系号。481 项、3 跳另测 17 次操作，见原始记录。这里仅测能否将要求的资料交给模型。

| 项目 | 最长跳数 | 直接全部 | 分批全部 | 点名单查 | 点名批查 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 24 | 3 | 2/2 | 2/2 | 2/2 | 2/2 |
| 24 | 8 | 2/2 | 2/2 | 2/2 | 2/2 |
| 24 | 32 | 2/2 | 2/2 | 2/2 | 2/2 |
| 24 | 64 | 2/2 | 2/2 | 2/2 | 2/2 |
| 24 | 128 | 2/2 | 2/2 | 2/2 | 2/2 |
| 24 | 256 | 2/2 | 2/2 | 2/2 | 2/2 |
| 24 | 512 | 2/2 | 2/2 | 2/2 | 2/2 |
| 24 | 1,024 | 0/2 | 0/2 | 2/2 | 2/2 |
| 24 | 2,048 | 0/2 | 0/2 | 0/2 | 2/2 |
| 24 | 4,096 | 0/2 | 0/2 | 0/2 | 2/2 |
| 24 | 8,192 | 0/2 | 0/2 | 0/2 | 2/2 |
| 24 | 16,384 | 0/2 | 0/2 | 0/2 | 0/2 |
| 64 | 3 | 2/2 | 2/2 | 2/2 | 2/2 |
| 64 | 8 | 2/2 | 2/2 | 2/2 | 2/2 |
| 64 | 32 | 2/2 | 2/2 | 2/2 | 2/2 |
| 64 | 64 | 2/2 | 2/2 | 2/2 | 2/2 |
| 64 | 128 | 2/2 | 2/2 | 2/2 | 2/2 |
| 64 | 256 | 2/2 | 2/2 | 2/2 | 2/2 |
| 64 | 512 | 0/2 | 0/2 | 2/2 | 2/2 |
| 64 | 1,024 | 0/2 | 0/2 | 2/2 | 2/2 |
| 64 | 2,048 | 0/2 | 0/2 | 0/2 | 2/2 |
| 64 | 4,096 | 0/2 | 0/2 | 0/2 | 2/2 |
| 64 | 8,192 | 0/2 | 0/2 | 0/2 | 2/2 |
| 64 | 16,384 | 0/2 | 0/2 | 0/2 | 0/2 |
| 256 | 3 | 2/2 | 2/2 | 2/2 | 2/2 |
| 256 | 8 | 2/2 | 2/2 | 2/2 | 2/2 |
| 256 | 32 | 2/2 | 2/2 | 2/2 | 2/2 |
| 256 | 64 | 2/2 | 2/2 | 2/2 | 2/2 |
| 256 | 128 | 0/2 | 0/2 | 2/2 | 2/2 |
| 256 | 256 | 0/2 | 0/2 | 2/2 | 2/2 |
| 256 | 512 | 0/2 | 0/2 | 2/2 | 2/2 |
| 256 | 1,024 | 0/2 | 0/2 | 2/2 | 2/2 |
| 480 | 3 | 2/2 | 2/2 | 2/2 | 2/2 |
| 480 | 8 | 2/2 | 2/2 | 2/2 | 2/2 |
| 480 | 32 | 2/2 | 0/2 | 2/2 | 2/2 |
| 480 | 64 | 0/2 | 0/2 | 2/2 | 2/2 |
| 480 | 128 | 0/2 | 0/2 | 2/2 | 2/2 |
| 480 | 256 | 0/2 | 0/2 | 2/2 | 2/2 |
| 480 | 512 | 0/2 | 0/2 | 2/2 | 2/2 |
| 480 | 1,024 | 0/2 | 0/2 | 0/2 | 2/2 |
| 481 | 3 | 2/2 | 0/2 | 2/2 | 2/2 |
| 481 | 8 | 2/2 | 0/2 | 2/2 | 2/2 |
| 481 | 32 | 2/2 | 0/2 | 2/2 | 2/2 |
| 481 | 64 | 0/2 | 0/2 | 2/2 | 2/2 |
| 481 | 128 | 0/2 | 0/2 | 2/2 | 2/2 |
| 481 | 256 | 0/2 | 0/2 | 2/2 | 2/2 |
| 481 | 512 | 0/2 | 0/2 | 2/2 | 2/2 |
| 481 | 1,024 | 0/2 | 0/2 | 0/2 | 2/2 |
| 1,024 | 3 | 2/2 | 0/2 | 2/2 | 2/2 |
| 1,024 | 8 | 0/2 | 0/2 | 2/2 | 2/2 |
| 1,024 | 32 | 0/2 | 0/2 | 2/2 | 2/2 |
| 1,024 | 64 | 0/2 | 0/2 | 2/2 | 2/2 |
| 1,024 | 128 | 0/2 | 0/2 | 2/2 | 2/2 |
| 1,024 | 256 | 0/2 | 0/2 | 2/2 | 2/2 |
| 1,024 | 512 | 0/2 | 0/2 | 0/2 | 2/2 |
| 1,024 | 1,024 | 0/2 | 0/2 | 0/2 | 2/2 |

### 全名、别名和真重名

以下列出内存图中带 65,536 个干扰对象的测量。可见扫描含分页的边界对象重复扫描。宽页是宿主取回子串候选后再筛，内核只返回完整命中。两者都要扫描可见目录。映射快照对照在原始记录中。

| 情形 | 筛选位置 | 页宽 | 完整命中 | 返回对象 | 页数 | 可见扫描 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 唯一完整别名 | 宿主 | 128 | 1 | 65,537 | 513 | 66,049 |
| 唯一完整别名 | 内核 | 2 | 1 | 1 | 1 | 65,537 |
| 唯一完整别名 | 内核 | 128 | 1 | 1 | 1 | 65,537 |
| 最后有第二项 | 宿主 | 128 | 2 | 65,538 | 513 | 66,050 |
| 最后有第二项 | 内核 | 2 | 2 | 2 | 1 | 65,538 |
| 最后有第二项 | 内核 | 128 | 2 | 2 | 1 | 65,538 |
| 另一个不可见 | 宿主 | 128 | 1 | 65,537 | 513 | 66,049 |
| 另一个不可见 | 内核 | 2 | 1 | 1 | 1 | 65,537 |
| 另一个不可见 | 内核 | 128 | 1 | 1 | 1 | 65,537 |
| 无完整命中 | 宿主 | 128 | 0 | 65,536 | 512 | 66,047 |
| 无完整命中 | 内核 | 2 | 0 | 0 | 1 | 65,536 |
| 无完整命中 | 内核 | 128 | 0 | 0 | 1 | 65,536 |
| 少有相似名 | 宿主 | 128 | 1 | 1 | 1 | 65,537 |
| 少有相似名 | 内核 | 2 | 1 | 1 | 1 | 65,537 |
| 少有相似名 | 内核 | 128 | 1 | 1 | 1 | 65,537 |
| 别的类型同名 | 宿主 | 128 | 1 | 65,537 | 513 | 66,049 |
| 别的类型同名 | 内核 | 2 | 1 | 1 | 1 | 65,537 |
| 别的类型同名 | 内核 | 128 | 1 | 1 | 1 | 65,537 |
| 同类真重名 | 宿主 | 128 | 3,857 | 65,537 | 513 | 66,049 |
| 同类真重名 | 内核 | 2 | 3,857 | 3,857 | 1,929 | 98,297 |
| 同类真重名 | 内核 | 128 | 3,857 | 3,857 | 31 | 66,047 |

### 很多项目共用一条长链

内存图中，单独测量取回授权登记和台账之后，建短引用表时 Python 新分配的峰值字节。排除 Rust、原始台账、序列化、展开和模型。累计跳数由独立距离相加。原法在累计超过 150 万跳时未运行。未取全或未交付不计算可再展开数。可再展开按路径从长到短，计入初次回包，单次至多 32 条。

| 项目 | 深度 | 页数 | 累计跳数 | 保留关系 | 原法峰值 | 共享峰值 | 初次所需字节 | 可再展开 | 工具结果 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 24 | 3 | 1 | 48 | 33 | 35,327 | 17,023 | 1,462 | 24 | ok |
| 1,465 | 3 | 16 | 2,929 | 1,954 | 1,722,463 | 859,779 | 98,282 | 0 | ok |
| 1,466 | 3 | 16 | 2,932 | 1,956 | 1,723,365 | 860,145 | 98,367 | — | byte_cap |
| 24 | 32 | 1 | 512 | 62 | 46,983 | 22,487 | 1,482 | 24 | ok |
| 256 | 128 | 4 | 21,761 | 467 | 845,948 | 177,140 | 16,669 | 32 | ok |
| 512 | 256 | 8 | 87,297 | 937 | 2,807,448 | 352,956 | 33,692 | 32 | ok |
| 768 | 1,024 | 16 | 524,288 | 2,046 | 14,206,500 | 738,532 | 52,296 | 6 | ok |
| 1,024 | 2,048 | 27 | 1,396,737 | 3,411 | 37,342,541 | 1,324,377 | 70,482 | 1 | ok |
| 512 | 8,192 | 70 | 2,793,473 | 8,873 | — | 2,707,044 | 35,077 | 0 | ok |
| 512 | 12,288 | 102 | 4,190,209 | 12,969 | — | 4,804,228 | 35,658 | 0 | ok |
| 1,024 | 16,384 | 139 | 11,173,889 | 17,747 | — | 5,420,377 | 72,613 | 0 | ok |
| 1,200 | 31,170 | 256 | 24,936,000 | 32,768 | — | 11,077,317 | 86,214 | 0 | ok |
| 1,200 | 31,171 | 256 | 24,936,800 | — | — | — | — | — | page_cap |
| 6,144 | 24,578 | 256 | 100,671,488 | 32,768 | — | 11,759,261 | 453,560 | — | byte_cap |

复验时用共享路径重放下列已调用短引用的会话。逐一检查工具返回、证据路径、操作数量和原始评分，不增加新模型请求。

| 批次 | 重放会话 |
| --- | ---: |
| pressure | 66 |
| extreme | 36 |
| output | 52 |
| drill | 60 |
| edge | 14 |
| latency | 32 |
| expand | 26 |
| explicit | 40 |

### 同样的总扫描额度

数字为查明次数 / 该组输入数。预算为 32、128、512，合并列出。任何一端查全后仍然无路，可以排除本次可见范围中的路径。两边都没有查完时必须保留未知。分额度、页数和扫描见交互报告。

| 批次 | 情形 | 项目端正查 | 库端反查 | 程序换端 | 两端逐页交替 | 按分支选择 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| scan-budget | 长链与缺口 | 99/108 | 99/108 | 72/108 | 99/108 | — |
| scan-budget | 分支交界 | 306/324 | 306/324 | 261/324 | 270/324 | — |
| scan-budget | 关系例外 | 63/63 | 63/63 | 63/63 | 63/63 | — |
| skew | 两端 | 24/81 | 27/81 | 0/81 | 0/81 | 0/81 |
| skew | 长链与缺口 | 59/81 | 63/81 | 27/81 | 63/81 | 63/81 |
| skew | 库端 | 81/81 | 27/81 | 81/81 | 81/81 | 81/81 |
| skew | 两侧中段 | 24/81 | 27/81 | 0/81 | 0/81 | 0/81 |
| skew | 库侧中段 | 81/81 | 27/81 | 81/81 | 81/81 | 81/81 |
| skew | 项目侧中段 | 23/81 | 81/81 | 81/81 | 81/81 | 81/81 |
| skew | 项目端 | 23/81 | 81/81 | 81/81 | 81/81 | 81/81 |

### 两端都查不完，再选一个对象

每种输入分别与按已见分支选择的基线配对。多查明和丢失表示同一题从未知变成查明，或反过来。查明包括证实与排除。初测和按分叉决定使用同一批 567 份材料，只是方法不同。另有 504 份新样本。页和扫描分别为各组累计实际内核读取和有效扫描。

| 对照 | 总额度 | 策略 | 查明 | 多查明 | 丢失 | 找到 | 排除 | 页 | 扫描 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 固定预留 | 32 | 预留一半给副本 | 111/189 | 18 | 36 | 72 | 39 | 657 | 4,513 |
| 固定预留 | 32 | 按分支选择 | 129/189 | 0 | 0 | 84 | 45 | 915 | 3,588 |
| 固定预留 | 32 | 预留一半给近邻 | 75/189 | 0 | 54 | 36 | 39 | 792 | 4,461 |
| 固定预留 | 32 | 程序换端 | 117/189 | 0 | 12 | 72 | 45 | 315 | 4,086 |
| 固定预留 | 128 | 预留一半给副本 | 129/189 | 18 | 18 | 90 | 39 | 477 | 11,078 |
| 固定预留 | 128 | 按分支选择 | 129/189 | 0 | 0 | 84 | 45 | 771 | 11,472 |
| 固定预留 | 128 | 预留一半给近邻 | 129/189 | 18 | 18 | 90 | 39 | 504 | 11,159 |
| 固定预留 | 128 | 程序换端 | 117/189 | 0 | 12 | 72 | 45 | 315 | 13,948 |
| 固定预留 | 512 | 预留一半给副本 | 129/189 | 18 | 18 | 90 | 39 | 477 | 41,328 |
| 固定预留 | 512 | 按分支选择 | 129/189 | 0 | 0 | 84 | 45 | 771 | 43,296 |
| 固定预留 | 512 | 预留一半给近邻 | 129/189 | 18 | 18 | 90 | 39 | 504 | 41,409 |
| 固定预留 | 512 | 程序换端 | 117/189 | 0 | 12 | 72 | 45 | 315 | 53,412 |
| 新样本 | 32 | 两端分叉就查副本 | 95/168 | 26 | 15 | 71 | 24 | 1,062 | 3,685 |
| 新样本 | 32 | 按分支选择 | 84/168 | 0 | 0 | 60 | 24 | 1,108 | 4,333 |
| 新样本 | 32 | 五页后按分叉查副本 | 70/168 | 12 | 26 | 46 | 24 | 1,092 | 3,973 |
| 新样本 | 128 | 两端分叉就查副本 | 113/168 | 29 | 0 | 89 | 24 | 978 | 10,261 |
| 新样本 | 128 | 按分支选择 | 84/168 | 0 | 0 | 60 | 24 | 944 | 14,360 |
| 新样本 | 128 | 五页后按分叉查副本 | 109/168 | 25 | 0 | 85 | 24 | 919 | 11,748 |
| 新样本 | 512 | 两端分叉就查副本 | 112/168 | 28 | 0 | 88 | 24 | 974 | 36,521 |
| 新样本 | 512 | 按分支选择 | 84/168 | 0 | 0 | 60 | 24 | 924 | 54,540 |
| 新样本 | 512 | 五页后按分叉查副本 | 109/168 | 25 | 0 | 85 | 24 | 900 | 42,700 |
| 按分叉决定 | 32 | 两端分叉就查副本 | 147/189 | 18 | 0 | 102 | 45 | 735 | 3,286 |
| 按分叉决定 | 32 | 按分支选择 | 129/189 | 0 | 0 | 84 | 45 | 915 | 3,588 |
| 按分叉决定 | 32 | 五页后按分叉查副本 | 147/189 | 18 | 0 | 102 | 45 | 870 | 3,502 |
| 按分叉决定 | 128 | 两端分叉就查副本 | 147/189 | 18 | 0 | 102 | 45 | 591 | 9,658 |
| 按分叉决定 | 128 | 按分支选择 | 129/189 | 0 | 0 | 84 | 45 | 771 | 11,472 |
| 按分叉决定 | 128 | 五页后按分叉查副本 | 147/189 | 18 | 0 | 102 | 45 | 726 | 10,522 |
| 按分叉决定 | 512 | 两端分叉就查副本 | 147/189 | 18 | 0 | 102 | 45 | 591 | 35,436 |
| 按分叉决定 | 512 | 按分支选择 | 129/189 | 0 | 0 | 84 | 45 | 771 | 43,296 |
| 按分叉决定 | 512 | 五页后按分叉查副本 | 147/189 | 18 | 0 | 102 | 45 | 726 | 38,892 |

### 列出多个副本后还剩几次读取

程序重现远程第 17 题在两份副本时看到的前四个答复，再改变唯一可通的副本、拥挤侧和顺序。各组同样 18 份登记，2、4、9 份副本各有一题无通路，其余 15 题各有一份副本连通。按实际列表次序查，菜单只展示前四份。按查明数计，不能证实或排除的题不计为查明。映射和内存匹配，只计一次。

| 拥挤侧 | 每题可读 | 先两端后副本 | 先项目后副本再查库 | 先副本后两端 |
| --- | ---: | ---: | ---: | ---: |
| 两端 | 4 | 3/18 | 6/18 | 8/18 |
| 两端 | 5 | 6/18 | 8/18 | 10/18 |
| 两端 | 7 | 10/18 | 10/18 | 10/18 |
| 项目端 | 4 | 18/18 | 6/18 | 8/18 |
| 项目端 | 5 | 18/18 | 9/18 | 11/18 |
| 项目端 | 7 | 18/18 | 18/18 | 18/18 |
| 库端 | 4 | 18/18 | 18/18 | 9/18 |
| 库端 | 5 | 18/18 | 18/18 | 11/18 |
| 库端 | 7 | 18/18 | 18/18 | 18/18 |

### 副本名单可以续页，或先看副本还有哪些出边

两次查两端后再从副本补查。总次数包含两端。只计实际证实的通路。无通路对照应保留未知，不能从分支排除全局。原有材料含 15 份有通路和 3 份无通路登记。其余各组来自新编号。只计内存图，映射复核一致。

| 可通位置 | 其余资料 | 可读 | 仅首页 | 逐页逐个查 | 多看一层 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 原有材料 | 全部 | 4 | 3/18 | 3/18 | 2/18 |
| 原有材料 | 全部 | 7 | 10/18 | 10/18 | 15/18 |
| 原有材料 | 全部 | 8 | 10/18 | 10/18 | 15/18 |
| 原有材料 | 全部 | 14 | 10/18 | 15/18 | 15/18 |
| 原有材料 | 全部 | 24 | 10/18 | 15/18 | 15/18 |
| 首份可通 | 全部 | 4 | 66/88 | 66/88 | 0/88 |
| 首份可通 | 全部 | 7 | 66/88 | 66/88 | 24/88 |
| 首份可通 | 全部 | 8 | 66/88 | 66/88 | 36/88 |
| 首份可通 | 全部 | 14 | 66/88 | 66/88 | 48/88 |
| 首份可通 | 全部 | 24 | 66/88 | 66/88 | 66/88 |
| 末份可通 | 全部 | 4 | 0/88 | 0/88 | 0/88 |
| 末份可通 | 其他副本无出边 | 4 | 0/22 | 0/22 | 0/22 |
| 末份可通 | 其他副本只有中继 | 4 | 0/22 | 0/22 | 0/22 |
| 末份可通 | 其他副本各有一条无关依赖 | 4 | 0/22 | 0/22 | 0/22 |
| 末份可通 | 首份副本有 128 条无关依赖 | 4 | 0/22 | 0/22 | 0/22 |
| 末份可通 | 全部 | 7 | 8/88 | 8/88 | 14/88 |
| 末份可通 | 其他副本无出边 | 7 | 2/22 | 2/22 | 8/22 |
| 末份可通 | 其他副本只有中继 | 7 | 2/22 | 2/22 | 6/22 |
| 末份可通 | 其他副本各有一条无关依赖 | 7 | 2/22 | 2/22 | 0/22 |
| 末份可通 | 首份副本有 128 条无关依赖 | 7 | 2/22 | 2/22 | 0/22 |
| 末份可通 | 全部 | 8 | 8/88 | 8/88 | 22/88 |
| 末份可通 | 其他副本无出边 | 8 | 2/22 | 2/22 | 12/22 |
| 末份可通 | 其他副本只有中继 | 8 | 2/22 | 2/22 | 8/22 |
| 末份可通 | 其他副本各有一条无关依赖 | 8 | 2/22 | 2/22 | 2/22 |
| 末份可通 | 首份副本有 128 条无关依赖 | 8 | 2/22 | 2/22 | 0/22 |
| 末份可通 | 全部 | 14 | 8/88 | 32/88 | 34/88 |
| 末份可通 | 其他副本无出边 | 14 | 2/22 | 8/22 | 16/22 |
| 末份可通 | 其他副本只有中继 | 14 | 2/22 | 8/22 | 12/22 |
| 末份可通 | 其他副本各有一条无关依赖 | 14 | 2/22 | 8/22 | 6/22 |
| 末份可通 | 首份副本有 128 条无关依赖 | 14 | 2/22 | 8/22 | 0/22 |
| 末份可通 | 全部 | 24 | 8/88 | 48/88 | 46/88 |
| 末份可通 | 其他副本无出边 | 24 | 2/22 | 12/22 | 22/22 |
| 末份可通 | 其他副本只有中继 | 24 | 2/22 | 12/22 | 16/22 |
| 末份可通 | 其他副本各有一条无关依赖 | 24 | 2/22 | 12/22 | 8/22 |
| 末份可通 | 首份副本有 128 条无关依赖 | 24 | 2/22 | 12/22 | 0/22 |
| 无通路 | 全部 | 4 | 0/88 | 0/88 | 0/88 |
| 无通路 | 全部 | 7 | 0/88 | 0/88 | 0/88 |
| 无通路 | 全部 | 8 | 0/88 | 0/88 | 0/88 |
| 无通路 | 全部 | 14 | 0/88 | 0/88 | 0/88 |
| 无通路 | 全部 | 24 | 0/88 | 0/88 | 0/88 |

下表固定末份可通。两套编号的临界值相同。每种方法均从头实测该次数和少一次。页数只含副本枚举。扫描计总有效扫描，首两次已用 128 条。只在两法均完成后比较。

| 副本数 | 干扰 | 逐个查所需读取 | 其中枚举页 | 累计扫描 | 多看一层所需读取 | 其中枚举页 | 累计扫描 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 其他副本无出边 | 7 | 1 | 140 | 5 | 2 | 141 |
| 4 | 其他副本只有中继 | 7 | 1 | 140 | 5 | 2 | 144 |
| 4 | 其他副本各有一条无关依赖 | 7 | 1 | 143 | 8 | 2 | 147 |
| 4 | 首份副本有 128 条无关依赖 | 7 | 1 | 204 | 38 | 34 | 333 |
| 5 | 其他副本无出边 | 9 | 2 | 141 | 5 | 2 | 142 |
| 5 | 其他副本只有中继 | 9 | 2 | 141 | 6 | 3 | 146 |
| 5 | 其他副本各有一条无关依赖 | 9 | 2 | 145 | 10 | 3 | 150 |
| 5 | 首份副本有 128 条无关依赖 | 9 | 2 | 205 | 38 | 34 | 334 |
| 8 | 其他副本无出边 | 12 | 2 | 144 | 6 | 3 | 145 |
| 8 | 其他副本只有中继 | 12 | 2 | 144 | 7 | 4 | 152 |
| 8 | 其他副本各有一条无关依赖 | 12 | 2 | 151 | 14 | 4 | 159 |
| 8 | 首份副本有 128 条无关依赖 | 12 | 2 | 208 | 39 | 35 | 337 |
| 9 | 其他副本无出边 | 14 | 3 | 145 | 6 | 3 | 146 |
| 9 | 其他副本只有中继 | 14 | 3 | 145 | 8 | 5 | 154 |
| 9 | 其他副本各有一条无关依赖 | 14 | 3 | 153 | 16 | 5 | 162 |
| 9 | 首份副本有 128 条无关依赖 | 14 | 3 | 209 | 39 | 35 | 338 |
| 16 | 其他副本无出边 | 22 | 4 | 152 | 8 | 5 | 153 |
| 16 | 其他副本只有中继 | 22 | 4 | 152 | 11 | 8 | 168 |
| 16 | 其他副本各有一条无关依赖 | 22 | 4 | 167 | 26 | 8 | 183 |
| 16 | 首份副本有 128 条无关依赖 | 22 | 4 | 216 | 41 | 37 | 345 |
| 17 | 其他副本无出边 | 24 | 5 | 153 | 8 | 5 | 154 |
| 17 | 其他副本只有中继 | 24 | 5 | 153 | 12 | 9 | 170 |
| 17 | 其他副本各有一条无关依赖 | 24 | 5 | 169 | 28 | 9 | 186 |
| 17 | 首份副本有 128 条无关依赖 | 24 | 5 | 217 | 41 | 37 | 346 |
| 32 | 其他副本无出边 | 42 | 8 | 168 | 12 | 9 | 169 |
| 32 | 其他副本只有中继 | 42 | 8 | 168 | 19 | 16 | 200 |
| 32 | 其他副本各有一条无关依赖 | 42 | 8 | 199 | 50 | 16 | 231 |
| 32 | 首份副本有 128 条无关依赖 | 42 | 8 | 232 | 45 | 41 | 361 |
| 33 | 其他副本无出边 | 44 | 9 | 169 | 12 | 9 | 170 |
| 33 | 其他副本只有中继 | 44 | 9 | 169 | 20 | 17 | 202 |
| 33 | 其他副本各有一条无关依赖 | 44 | 9 | 201 | 52 | 17 | 234 |
| 33 | 首份副本有 128 条无关依赖 | 44 | 9 | 233 | 45 | 41 | 362 |
| 63 | 其他副本无出边 | 81 | 16 | 199 | 19 | 16 | 200 |
| 63 | 其他副本只有中继 | 81 | 16 | 199 | 35 | 32 | 262 |
| 63 | 其他副本各有一条无关依赖 | 81 | 16 | 261 | 97 | 32 | 324 |
| 63 | 首份副本有 128 条无关依赖 | 81 | 16 | 263 | 52 | 48 | 392 |
| 64 | 其他副本无出边 | 82 | 16 | 200 | 20 | 17 | 201 |
| 64 | 其他副本只有中继 | 82 | 16 | 200 | 35 | 32 | 264 |
| 64 | 其他副本各有一条无关依赖 | 82 | 16 | 263 | 98 | 32 | 327 |
| 64 | 首份副本有 128 条无关依赖 | 82 | 16 | 264 | 53 | 49 | 393 |
| 65 | 其他副本无出边 | 84 | 17 | 201 | 20 | 17 | 202 |
| 65 | 其他副本只有中继 | 84 | 17 | 201 | 36 | 33 | 266 |
| 65 | 其他副本各有一条无关依赖 | 84 | 17 | 265 | 100 | 33 | 330 |
| 65 | 首份副本有 128 条无关依赖 | 84 | 17 | 265 | 53 | 49 | 394 |

### 第一次两端都未查完，怎样拿到新证据

在前台适配器独立运行。查名、查询与翻页共八次，首三次查名并分别核对两端，某一端已查清则提前结束。页宽只改变依赖查询的展示条数。另列首三次后尚未查明的登记，按证实与排除分开统计。最后一列指原来两端各有 18 条干扰的两份登记。这里没有新的模型成绩。

| 查法 | 页宽 | 全部查明 | 两端未查完后查明 | 证实 | 排除 | 原两份图的判断（有路、断路） |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 交替重问两端 | — | 3/40 | 0/37 | 0/20 | 0/17 | 未查完、未查完 |
| 查项目副本 | — | 23/40 | 20/37 | 20/20 | 0/17 | 依赖、未查完 |
| 先查副本再从库翻页 | 8 | 30/40 | 27/37 | 20/20 | 7/17 | 依赖、未见 |
| 从项目翻页 | 2 | 3/40 | 0/37 | 0/20 | 0/17 | 未查完、未查完 |
| 从项目翻页 | 4 | 8/40 | 5/37 | 2/20 | 3/17 | 未查完、未查完 |
| 从项目翻页 | 8 | 40/40 | 37/37 | 20/20 | 17/17 | 依赖、未见 |
| 从项目翻页 | 16 | 40/40 | 37/37 | 20/20 | 17/17 | 依赖、未见 |
| 从库翻页 | 2 | 3/40 | 0/37 | 0/20 | 0/17 | 未查完、未查完 |
| 从库翻页 | 4 | 12/40 | 9/37 | 4/20 | 5/17 | 未查完、未见 |
| 从库翻页 | 8 | 40/40 | 37/37 | 20/20 | 17/17 | 依赖、未见 |
| 从库翻页 | 16 | 40/40 | 37/37 | 20/20 | 17/17 | 依赖、未见 |

### 既属于概念，又对库有依赖

每次最多扫描 32 条关系。每份登记只计内存图一次，映射快照另核对相同操作和结果。碰巧相等是名单已等于真值但证据还不能排除漏项，计入未完成。最后三列只含四种方法全部证明完整的同题，次数和扫描为这些同题的合计。

| 登记 | 最多读取 | 查法 | 完整查明 | 碰巧相等 | 四法都对 | 读取 | 扫描 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 两侧同量 | 8 | 两边读全 | 30/54 | 10 | 0 | — | — |
| 两侧同量 | 8 | 先列概念成员 | 0/54 | 18 | 0 | — | — |
| 两侧同量 | 8 | 先列库使用方 | 0/54 | 18 | 0 | — | — |
| 两侧同量 | 8 | 边看边选 | 30/54 | 10 | 0 | — | — |
| 两侧同量 | 32 | 两边读全 | 48/54 | 4 | 6 | 12 | 372 |
| 两侧同量 | 32 | 先列概念成员 | 6/54 | 20 | 6 | 192 | 252 |
| 两侧同量 | 32 | 先列库使用方 | 6/54 | 20 | 6 | 192 | 252 |
| 两侧同量 | 32 | 边看边选 | 48/54 | 4 | 6 | 192 | 252 |
| 候选项目另有许多依赖 | 8 | 两边读全 | 18/24 | 4 | 0 | — | — |
| 候选项目另有许多依赖 | 8 | 先列概念成员 | 3/24 | 12 | 0 | — | — |
| 候选项目另有许多依赖 | 8 | 先列库使用方 | 8/24 | 8 | 0 | — | — |
| 候选项目另有许多依赖 | 8 | 边看边选 | 20/24 | 4 | 0 | — | — |
| 候选项目另有许多依赖 | 32 | 两边读全 | 24/24 | 0 | 0 | — | — |
| 候选项目另有许多依赖 | 32 | 先列概念成员 | 3/24 | 12 | 0 | — | — |
| 候选项目另有许多依赖 | 32 | 先列库使用方 | 12/24 | 6 | 0 | — | — |
| 候选项目另有许多依赖 | 32 | 边看边选 | 24/24 | 0 | 0 | — | — |
| 经副本和设备 | 8 | 两边读全 | 12/24 | 6 | 0 | — | — |
| 经副本和设备 | 8 | 先列概念成员 | 8/24 | 8 | 0 | — | — |
| 经副本和设备 | 8 | 先列库使用方 | 8/24 | 8 | 0 | — | — |
| 经副本和设备 | 8 | 边看边选 | 22/24 | 2 | 0 | — | — |
| 经副本和设备 | 32 | 两边读全 | 24/24 | 0 | 4 | 12 | 256 |
| 经副本和设备 | 32 | 先列概念成员 | 12/24 | 6 | 4 | 68 | 160 |
| 经副本和设备 | 32 | 先列库使用方 | 12/24 | 6 | 4 | 72 | 224 |
| 经副本和设备 | 32 | 边看边选 | 24/24 | 0 | 4 | 68 | 160 |
| 权限、过期和相似归属 | 8 | 两边读全 | 16/24 | 6 | 0 | — | — |
| 权限、过期和相似归属 | 8 | 先列概念成员 | 4/24 | 10 | 0 | — | — |
| 权限、过期和相似归属 | 8 | 先列库使用方 | 4/24 | 10 | 0 | — | — |
| 权限、过期和相似归属 | 8 | 边看边选 | 17/24 | 7 | 0 | — | — |
| 权限、过期和相似归属 | 32 | 两边读全 | 24/24 | 0 | 4 | 8 | 160 |
| 权限、过期和相似归属 | 32 | 先列概念成员 | 12/24 | 6 | 4 | 76 | 112 |
| 权限、过期和相似归属 | 32 | 先列库使用方 | 12/24 | 6 | 4 | 76 | 118 |
| 权限、过期和相似归属 | 32 | 边看边选 | 24/24 | 0 | 4 | 76 | 112 |
| 库小，概念有 4,096 项 | 8 | 两边读全 | 0/54 | 20 | 0 | — | — |
| 库小，概念有 4,096 项 | 8 | 先列概念成员 | 0/54 | 20 | 0 | — | — |
| 库小，概念有 4,096 项 | 8 | 先列库使用方 | 18/54 | 16 | 0 | — | — |
| 库小，概念有 4,096 项 | 8 | 边看边选 | 12/54 | 14 | 0 | — | — |
| 库小，概念有 4,096 项 | 32 | 两边读全 | 0/54 | 20 | 0 | — | — |
| 库小，概念有 4,096 项 | 32 | 先列概念成员 | 0/54 | 20 | 0 | — | — |
| 库小，概念有 4,096 项 | 32 | 先列库使用方 | 42/54 | 8 | 0 | — | — |
| 库小，概念有 4,096 项 | 32 | 边看边选 | 36/54 | 7 | 0 | — | — |
| 概念小，库有 4,096 项 | 8 | 两边读全 | 2/54 | 18 | 0 | — | — |
| 概念小，库有 4,096 项 | 8 | 先列概念成员 | 18/54 | 13 | 0 | — | — |
| 概念小，库有 4,096 项 | 8 | 先列库使用方 | 0/54 | 20 | 0 | — | — |
| 概念小，库有 4,096 项 | 8 | 边看边选 | 18/54 | 12 | 0 | — | — |
| 概念小，库有 4,096 项 | 32 | 两边读全 | 2/54 | 18 | 0 | — | — |
| 概念小，库有 4,096 项 | 32 | 先列概念成员 | 42/54 | 8 | 0 | — | — |
| 概念小，库有 4,096 项 | 32 | 先列库使用方 | 0/54 | 20 | 0 | — | — |
| 概念小，库有 4,096 项 | 32 | 边看边选 | 42/54 | 4 | 0 | — | — |
| 一侧或两侧有 65,536 项 | 8 | 两边读全 | 0/6 | 0 | 0 | — | — |
| 一侧或两侧有 65,536 项 | 8 | 先列概念成员 | 2/6 | 0 | 0 | — | — |
| 一侧或两侧有 65,536 项 | 8 | 先列库使用方 | 2/6 | 0 | 0 | — | — |
| 一侧或两侧有 65,536 项 | 8 | 边看边选 | 4/6 | 0 | 0 | — | — |
| 一侧或两侧有 65,536 项 | 32 | 两边读全 | 0/6 | 0 | 0 | — | — |
| 一侧或两侧有 65,536 项 | 32 | 先列概念成员 | 2/6 | 0 | 0 | — | — |
| 一侧或两侧有 65,536 项 | 32 | 先列库使用方 | 2/6 | 0 | 0 | — | — |
| 一侧或两侧有 65,536 项 | 32 | 边看边选 | 4/6 | 0 | 0 | — | — |
| 候选项目另有许多概念 | 8 | 两边读全 | 18/24 | 4 | 0 | — | — |
| 候选项目另有许多概念 | 8 | 先列概念成员 | 8/24 | 8 | 0 | — | — |
| 候选项目另有许多概念 | 8 | 先列库使用方 | 3/24 | 12 | 0 | — | — |
| 候选项目另有许多概念 | 8 | 边看边选 | 21/24 | 2 | 0 | — | — |
| 候选项目另有许多概念 | 32 | 两边读全 | 24/24 | 0 | 4 | 8 | 128 |
| 候选项目另有许多概念 | 32 | 先列概念成员 | 12/24 | 6 | 4 | 68 | 96 |
| 候选项目另有许多概念 | 32 | 先列库使用方 | 12/24 | 6 | 4 | 117 | 2,546 |
| 候选项目另有许多概念 | 32 | 边看边选 | 24/24 | 0 | 4 | 68 | 96 |

### 只改第一步或最后一条登记

新编号按同图配对。先查较小的一侧与先查 4,096 项的一侧由离线程序事后标记，查图程序只知道从概念或库出发。单元格为完整查明次数。

| 少量项目数 | 读取次数上限 | 先查较少一侧 | 先查较多一侧 |
| --- | ---: | ---: | ---: |
| 6 | 8 | 12/12 | 12/12 |
| 6 | 9 | 12/12 | 12/12 |
| 7 | 8 | 12/12 | 0/12 |
| 7 | 9 | 12/12 | 12/12 |
| 8 | 8 | 0/12 | 0/12 |
| 8 | 9 | 12/12 | 0/12 |
| 30 | 32 | 12/12 | 12/12 |
| 30 | 33 | 12/12 | 12/12 |
| 31 | 32 | 12/12 | 1/12 |
| 31 | 33 | 12/12 | 12/12 |
| 32 | 32 | 0/12 | 0/12 |
| 32 | 33 | 12/12 | 1/12 |

两份登记只在最后一条依赖的项目身份上有区别。第一份有两项，另一份有三项。比较时只忽略随机游标的内容，保留有没有后页。下表列内存图，映射快照另验。

| 每侧项目数 | 第一步 | 读取次数上限 | 已见资料相同 | 两项时已见 | 三项时已见 | 两题完整查明数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 129 | 库 | 8 | 是 | 2 | 2 | 0 |
| 129 | 库 | 9 | 否 | 2 | 2 | 0 |
| 129 | 库 | 10 | 否 | 2 | 3 | 2 |
| 129 | 概念 | 8 | 是 | 2 | 2 | 0 |
| 129 | 概念 | 9 | 是 | 2 | 2 | 0 |
| 129 | 概念 | 10 | 否 | 2 | 3 | 2 |
| 513 | 库 | 32 | 是 | 2 | 2 | 0 |
| 513 | 库 | 33 | 否 | 2 | 2 | 0 |
| 513 | 库 | 34 | 否 | 2 | 3 | 2 |
| 513 | 概念 | 32 | 是 | 2 | 2 | 0 |
| 513 | 概念 | 33 | 是 | 2 | 2 | 0 |
| 513 | 概念 | 34 | 否 | 2 | 3 | 2 |

## 同题都完成后再比较成本

每项只保留同模型、同任务与预算下所列方法都正确且每轮都有计量的会话。不同对照的配对集合不同。项目清单和分组的底层读取列只计两份台账，图另按内核页计。其他任务底层读取为图查询，副本实际读数另列。工具调用不含交卷。时长为会话中位数，含服务等待。次数和 Token 为合计。

全名对照排除了查名时耗尽八次预算的情形，因为五种查法在该题下能证明的范围不同。按组交卷与按项目逐行交卷也不合并。

| 同题组 | 查法 | 每法题数 | 模型请求 | 工具调用 | 内核页 | 底层读取 | Token | 中位秒 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 首轮同题 | 分查三份 | 26 | 76 | 74 | 30 | 48 | 189,186 | 11.385 |
| 首轮同题 | 原图整包 | 26 | 52 | 26 | 30 | 52 | 121,554 | 7.767 |
| 首轮同题 | 按项目列路径 | 26 | 52 | 26 | 30 | 52 | 92,413 | 8.152 |
| 首轮同题 | 短引用逐项提交 | 26 | 52 | 26 | 30 | 52 | 63,497 | 7.139 |
| 首轮同题 | 自选工具 | 26 | 52 | 26 | 30 | 52 | 112,176 | 7.112 |
| 固定小页与翻倍 | 固定 8 条 | 11 | 92 | 92 | 70 | 22 | 271,889 | 23.396 |
| 固定小页与翻倍 | 逐页翻倍 | 11 | 54 | 54 | 32 | 22 | 125,278 | 17.315 |
| 扩展压力 | 原图整包 | 25 | 50 | 25 | 125 | 50 | 783,221 | 22.425 |
| 扩展压力 | 按项目列路径 | 25 | 50 | 25 | 125 | 50 | 371,902 | 17.357 |
| 扩展压力 | 短引用逐项提交 | 25 | 50 | 25 | 125 | 50 | 82,117 | 7.365 |
| 拆开筛选与引用 | 按项目列路径 | 8 | 16 | 8 | 22 | 16 | 191,533 | 23.671 |
| 拆开筛选与引用 | 全路径与有效行 | 8 | 16 | 8 | 22 | 16 | 49,265 | 23.530 |
| 拆开筛选与引用 | 只换引用 | 8 | 16 | 8 | 22 | 16 | 171,037 | 8.448 |
| 拆开筛选与引用 | 短引用逐项提交 | 8 | 16 | 8 | 22 | 16 | 34,180 | 8.137 |
| 按项目或按状态 | 短引用逐项提交 | 14 | 28 | 14 | 20 | 28 | 111,064 | 20.777 |
| 按项目或按状态 | 按状态分组 | 14 | 28 | 14 | 20 | 28 | 102,554 | 16.039 |
| 展开所有 | 短引用逐项提交 | 8 | 34 | 62 | 8 | 16 | 68,490 | 12.393 |
| 展开所有 | 短引用加整图 | 8 | 23 | 20 | 14 | 16 | 40,338 | 9.863 |
| 展开所有 | 原图整包 | 8 | 16 | 8 | 8 | 16 | 39,139 | 8.332 |
| 展开所有 | 自选工具 | 8 | 17 | 10 | 8 | 16 | 60,488 | 8.012 |
| 展开一项 | 短引用逐项提交 | 12 | 36 | 24 | 12 | 24 | 58,706 | 12.666 |
| 展开一项 | 短引用加整图 | 12 | 36 | 24 | 12 | 24 | 64,134 | 13.243 |
| 展开一项 | 原图整包 | 12 | 24 | 12 | 12 | 24 | 58,055 | 10.552 |
| 展开一项 | 自选工具 | 12 | 36 | 24 | 12 | 24 | 92,468 | 11.556 |
| 批量展开 | 短引用加整图 | 9 | 25 | 20 | 49 | 18 | 80,141 | 19.322 |
| 批量展开 | 短引用加批量展开 | 9 | 27 | 22 | 41 | 18 | 79,099 | 17.894 |
| 批量展开 | 按项目列路径 | 9 | 18 | 9 | 41 | 18 | 45,799 | 15.499 |
| 全部明细 | 全路径与有效行 | 32 | 64 | 32 | 456 | 64 | 124,202 | 13.784 |
| 全部明细 | 短引用加批量展开 | 32 | 97 | 72 | 456 | 64 | 233,590 | 19.389 |
| 点名一项 | 全路径与有效行 | 8 | 16 | 8 | 16 | 16 | 51,178 | 24.766 |
| 点名一项 | 短引用加批量展开 | 8 | 24 | 16 | 16 | 16 | 72,545 | 23.735 |
| 等待 180 秒 | 短引用逐项提交 | 3 | 6 | 3 | 7 | 6 | 47,806 | 78.022 |
| 等待 180 秒 | 按状态分组 | 3 | 6 | 3 | 7 | 6 | 47,006 | 26.781 |
| 两端已知 | 逐页从项目查 | 36 | 88 | 52 | — | 50 | 126,666 | 6.218 |
| 两端已知 | 两点核对 | 36 | 78 | 42 | — | 42 | 72,235 | 5.982 |
| 两端已知 | 自主选择 | 36 | 78 | 42 | — | 42 | 98,328 | 6.173 |
| 从已见副本继续查 | 两点核对 | 34 | 110 | 76 | — | 76 | 107,675 | 10.023 |
| 从已见副本继续查 | 可查副本 | 34 | 121 | 87 | — | 87 | 132,825 | 11.942 |
| 从已见副本继续查 | 可查副本加说明 | 34 | 126 | 92 | — | 92 | 144,044 | 13.146 |
| 是否换端 | 自选 JSON 操作 | 40 | 99 | 59 | — | 59 | 63,776 | 7.547 |
| 是否换端 | 提示上次方向 | 40 | 86 | 46 | — | 46 | 32,818 | 7.234 |
| 是否换端 | 程序换端 | 40 | 80 | 40 | — | 46 | 31,191 | 7.029 |
| 完整库名 | 字段说明 | 21 | 84 | 63 | — | 63 | 84,289 | 10.492 |
| 完整库名 | 加语义说明 | 21 | 82 | 61 | — | 61 | 100,908 | 9.677 |
| 完整库名 | 自动核对完整名称 | 21 | 59 | 38 | — | 61 | 57,859 | 8.701 |
| 完整库名 | 宿主加宽到 128 条 | 21 | 59 | 38 | — | 38 | 57,909 | 9.210 |
| 完整库名 | 内核按类型与全名查 | 21 | 58 | 37 | — | 37 | 56,440 | 8.662 |
| 换端只改变方向 | 字段说明 | 6 | 26 | 20 | — | 20 | 26,920 | 14.180 |
| 换端只改变方向 | 只换起查端 | 6 | 26 | 20 | — | 20 | 26,857 | 15.895 |
| 换端只改变方向 | 明示保留两点 | 6 | 26 | 20 | — | 20 | 27,242 | 15.004 |
| 换端只改变方向 | 只解释查询结论 | 6 | 30 | 24 | — | 24 | 33,864 | 16.355 |
| 换端只改变方向 | 换端及查询结论 | 6 | 26 | 20 | — | 20 | 27,657 | 15.221 |
| 换端只改变方向 | 保留两点及查询结论 | 6 | 25 | 19 | — | 19 | 26,603 | 11.896 |
| 换端只改变方向 | 可用原查询引用 | 6 | 22 | 16 | — | 16 | 24,546 | 12.430 |
| 发布副本 | 指定副本 | 20 | 60 | 40 | — | 80 | 47,567 | 8.947 |
| 发布副本 | 指定发布角色 | 20 | 60 | 40 | — | 80 | 46,020 | 8.637 |
| 新登记检验 | 原两点说明 | 24 | 97 | 73 | — | 73 | 114,942 | 10.585 |
| 新登记检验 | 明示换端和结束条件 | 24 | 91 | 67 | — | 67 | 109,976 | 11.294 |
| 新登记检验 | 宿主绑定已选项目 | 24 | 96 | 72 | — | 72 | 114,908 | 11.944 |
| 按用户原话选择 | 字段说明 | 24 | 72 | 48 | — | 96 | 61,605 | 9.227 |
| 按用户原话选择 | 加语义说明 | 24 | 72 | 48 | — | 96 | 65,304 | 8.607 |

## 全部尝试的实际调用记录

含中断和答错，仅用于核账。服务未返回计量的请求不计入已知 Token。离线逐请求核对报告的输入与输出之和是否等于总量，无法由此核实实际扣款。answer 表示产生结构化提交，还要单独看评分。总秒为各会话时长相加，并发时不同于实际等待时间。两标签同属一个远程服务，不能视作独立厂商。

| 批次 | 方法 | 会话 | 模型请求 | 工具调用 | 有计量请求 | 已知 Token | 中位秒 | 结束情况 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| drill | 原图整包 | 24 | 48 | 24 | 48 | 116,093 | 10.652 | answer 24 |
| drill | 自选工具 | 24 | 62 | 40 | 62 | 184,293 | 11.396 | answer 24 |
| drill | 短引用加整图 | 24 | 70 | 52 | 70 | 132,570 | 12.388 | answer 24 |
| drill | 短引用逐项提交 | 24 | 98 | 150 | 98 | 220,935 | 13.729 | answer 24 |
| edge | 原图整包 | 4 | 6 | 4 | 4 | 3,184 | 36.404 | byte_cap 2、timeout 2 |
| edge | 短引用逐项提交 | 14 | 22 | 14 | 22 | 24,098 | 7.371 | answer 8、page_cap 6 |
| expand | 按项目列路径 | 14 | 26 | 14 | 26 | 53,711 | 12.180 | answer 12、byte_cap 2 |
| expand | 短引用加批量展开 | 14 | 42 | 32 | 42 | 99,603 | 15.450 | answer 14 |
| expand | 短引用加整图 | 14 | 35 | 30 | 35 | 94,192 | 14.469 | answer 11、byte_cap 3 |
| explicit | 短引用加批量展开 | 40 | 121 | 88 | 121 | 306,135 | 19.389 | answer 40 |
| explicit | 全路径与有效行 | 40 | 80 | 40 | 80 | 175,380 | 18.173 | answer 40 |
| extreme | 原图整包 | 28 | 56 | 28 | 53 | 785,609 | 24.703 | answer 25、timeout 3 |
| extreme | 自选工具 | 8 | 16 | 8 | 16 | 49,158 | 7.957 | answer 8 |
| extreme | 按项目列路径 | 28 | 56 | 28 | 56 | 422,759 | 19.081 | answer 28 |
| extreme | 只换引用 | 8 | 16 | 8 | 16 | 171,037 | 8.448 | answer 8 |
| extreme | 路径加分表 | 8 | 16 | 8 | 16 | 187,204 | 25.249 | answer 8 |
| extreme | 全路径与有效行 | 8 | 16 | 8 | 16 | 49,265 | 23.530 | answer 8 |
| extreme | 短引用逐项提交 | 28 | 56 | 28 | 56 | 115,163 | 7.382 | answer 28 |
| latency | 按状态分组 | 16 | 32 | 16 | 25 | 152,571 | 52.916 | HTTP 524 2、answer 9、timeout 5 |
| latency | 短引用逐项提交 | 16 | 32 | 16 | 23 | 145,718 | 68.893 | HTTP 524 1、answer 7、timeout 8 |
| output | 按项目列路径 | 12 | 24 | 12 | 24 | 44,635 | 13.953 | answer 12 |
| output | 按状态分组 | 20 | 40 | 20 | 36 | 138,235 | 23.917 | answer 16、timeout 4 |
| output | 短引用逐项提交 | 32 | 64 | 32 | 60 | 182,774 | 17.634 | answer 28、timeout 4 |
| pressure | 原图整包 | 40 | 80 | 40 | 80 | 154,860 | 7.650 | answer 40 |
| pressure | 自选工具 | 26 | 52 | 26 | 52 | 112,176 | 7.112 | answer 26 |
| pressure | 按项目列路径 | 26 | 52 | 26 | 52 | 92,413 | 8.152 | answer 26 |
| pressure | 短引用逐项提交 | 40 | 80 | 40 | 80 | 96,490 | 7.239 | answer 40 |
| pressure | 分查三份 | 26 | 76 | 74 | 76 | 189,186 | 11.385 | answer 26 |
| walk | 逐页翻倍 | 14 | 72 | 72 | 72 | 184,777 | 17.817 | answer 14 |
| walk | 固定 8 条 | 18 | 193 | 188 | 192 | 666,222 | 47.395 | answer 17、timeout 1 |
| walk | 逐点展开 | 22 | 246 | 268 | 246 | 490,737 | 43.593 | answer 22 |
| local-branching | 换序并提示 | 20 | 79 | 59 | 79 | 23,322 | 1.535 | answer 7、limit 13 |
| local-branching | 提示可以交卷 | 20 | 79 | 59 | 79 | 23,322 | 1.466 | answer 7、limit 13 |
| local-branching | 交换格式顺序 | 20 | 100 | 80 | 100 | 28,842 | 1.575 | limit 20 |
| local-formats | 可选函数 | 6 | 12 | 6 | 12 | 8,203 | 1.855 | format 6 |
| local-formats | 输出上限加倍 | 6 | 12 | 6 | 12 | 14,116 | 13.668 | length 6 |
| local-formats | 空格分隔关系号 | 6 | 7 | 1 | 7 | 7,295 | 6.190 | length 6 |
| local-link | 自主选择 | 20 | 20 | 0 | 20 | 26,436 | 7.210 | format 1、length 19 |
| local-link | 逐页从项目查 | 20 | 25 | 5 | 25 | 28,812 | 7.167 | length 20 |
| local-link | 两点核对 | 20 | 38 | 18 | 38 | 35,311 | 8.784 | length 20 |
| local-staged | 固定两端 | 20 | 38 | 18 | 38 | 34,643 | 7.612 | length 20 |
| local-staged | 分步并列字段 | 20 | 49 | 29 | 49 | 7,605 | 0.732 | answer 20 |
| local-staged | 分步转述 | 20 | 49 | 29 | 49 | 7,146 | 0.686 | answer 20 |
| local-switching | 自选 JSON 操作 | 20 | 100 | 80 | 100 | 28,842 | 1.567 | limit 20 |
| local-switching | 提示上次方向 | 20 | 43 | 23 | 43 | 6,524 | 0.699 | answer 20 |
| local-switching | 程序换端 | 20 | 40 | 20 | 40 | 6,099 | 0.684 | answer 20 |
| remote-link | 自主选择 | 40 | 90 | 50 | 90 | 113,116 | 6.274 | answer 40 |
| remote-link | 逐页从项目查 | 40 | 108 | 68 | 108 | 173,790 | 6.301 | answer 40 |
| remote-link | 两点核对 | 40 | 90 | 50 | 90 | 83,631 | 6.037 | answer 40 |
| remote-pivots | 可查副本加说明 | 48 | 196 | 148 | 196 | 227,945 | 14.780 | answer 48 |
| remote-pivots | 可查副本 | 48 | 191 | 143 | 191 | 211,438 | 14.879 | answer 48 |
| remote-pivots | 两点核对 | 48 | 176 | 128 | 176 | 175,311 | 13.363 | answer 48 |
| remote-switching | 自选 JSON 操作 | 40 | 99 | 59 | 99 | 63,776 | 7.547 | answer 40 |
| remote-switching | 提示上次方向 | 40 | 86 | 46 | 86 | 32,818 | 7.234 | answer 40 |
| remote-switching | 程序换端 | 40 | 80 | 40 | 80 | 31,191 | 7.029 | answer 40 |
| remote-direction | 字段说明 | 12 | 52 | 40 | 52 | 53,578 | 15.262 | answer 12 |
| remote-direction | 只解释查询结论 | 12 | 62 | 50 | 62 | 70,014 | 21.262 | answer 12 |
| remote-direction | 只换起查端 | 12 | 51 | 39 | 51 | 52,286 | 14.052 | answer 12 |
| remote-direction | 换端及查询结论 | 12 | 48 | 36 | 47 | 49,681 | 15.221 | answer 11、timeout 1 |
| remote-direction | 明示保留两点 | 12 | 50 | 38 | 50 | 51,463 | 13.235 | answer 12 |
| remote-direction | 保留两点及查询结论 | 12 | 48 | 36 | 48 | 50,281 | 12.665 | answer 12 |
| remote-direction | 可用原查询引用 | 12 | 47 | 35 | 46 | 51,889 | 14.338 | answer 11、timeout 1 |
| remote-fresh | 明示换端和结束条件 | 24 | 91 | 67 | 91 | 109,976 | 11.294 | answer 24 |
| remote-fresh | 宿主绑定已选项目 | 24 | 96 | 72 | 96 | 114,908 | 11.944 | answer 24 |
| remote-fresh | 原两点说明 | 24 | 97 | 73 | 97 | 114,942 | 10.585 | answer 24 |
| remote-front | 字段说明 | 28 | 128 | 100 | 128 | 134,689 | 12.543 | answer 28 |
| remote-front | 自动核对完整名称 | 28 | 91 | 63 | 91 | 95,848 | 8.726 | answer 28 |
| remote-front | 内核按类型与全名查 | 28 | 92 | 64 | 92 | 96,521 | 8.764 | answer 28 |
| remote-front | 加语义说明 | 28 | 122 | 94 | 122 | 154,573 | 10.719 | answer 28 |
| remote-front | 宿主加宽到 128 条 | 28 | 95 | 67 | 95 | 100,330 | 9.473 | answer 28 |
| remote-purpose | 字段说明 | 24 | 72 | 48 | 72 | 61,605 | 9.227 | answer 24 |
| remote-purpose | 加语义说明 | 24 | 72 | 48 | 72 | 65,304 | 8.607 | answer 24 |
| remote-replicas | 指定副本 | 24 | 72 | 48 | 72 | 57,008 | 8.947 | answer 24 |
| remote-replicas | 指定发布角色 | 24 | 72 | 48 | 72 | 55,510 | 8.694 | answer 24 |
| local-bundles | 给定分组 | 42 | 42 | 0 | 42 | 12,976 | 0.352 | answer 42 |
| local-keys | 删空提示 | 42 | 42 | 0 | 42 | 17,694 | 1.915 | answer 42 |
| local-keys | 组号作键 | 42 | 42 | 0 | 42 | 14,356 | 1.079 | answer 42 |
| local-keys | 组号作键加注释 | 42 | 42 | 0 | 42 | 14,356 | 1.080 | answer 42 |
| remote-bundles | 自主查组 | 88 | 255 | 308 | 255 | 584,746 | 7.649 | answer 84、page_cap 4 |

### 分批总量

| 批次 | 会话 | 模型请求 | 有计量请求 | 输入 | 输出 | 已知 Token | 累计秒 | 结束情况 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [pressure](evidence/pressure.jsonl) | 158 | 340 | 340 | 585,795 | 59,330 | 645,125 | 1476.78 | answer 158 |
| [walk](evidence/walk.jsonl) | 54 | 511 | 510 | 1,304,716 | 37,020 | 1,341,736 | 1773.57 | answer 53、timeout 1 |
| [extreme](evidence/extreme.jsonl) | 116 | 232 | 229 | 1,579,888 | 200,307 | 1,780,195 | 2498.32 | answer 113、timeout 3 |
| [output](evidence/output.jsonl) | 64 | 128 | 120 | 259,456 | 106,188 | 365,644 | 1724.29 | answer 56、timeout 8 |
| [drill](evidence/drill.jsonl) | 96 | 278 | 278 | 584,998 | 68,893 | 653,891 | 1307.32 | answer 96 |
| [edge](evidence/edge.jsonl) | 18 | 28 | 26 | 25,336 | 1,946 | 27,282 | 233.84 | answer 8、byte_cap 2、page_cap 6、timeout 2 |
| [latency](evidence/latency.jsonl) | 32 | 64 | 48 | 210,424 | 87,865 | 298,289 | 2167.11 | HTTP 524 3、answer 16、timeout 13 |
| [expand](evidence/expand.jsonl) | 42 | 103 | 103 | 204,118 | 43,388 | 247,506 | 630.48 | answer 37、byte_cap 5 |
| [explicit](evidence/explicit.jsonl) | 80 | 201 | 201 | 378,251 | 103,264 | 481,515 | 1509.38 | answer 80 |
| [local](evidence/local.jsonl) | 720 | 720 | 720 | 86,136 | 12,423 | 98,559 | 202.90 | answer 720 |
| [remote](evidence/remote.jsonl) | 480 | 480 | 480 | 368,957 | 41,604 | 410,561 | 2444.13 | answer 480 |
| [local-contrast](evidence/local-contrast.jsonl) | 648 | 648 | 648 | 84,234 | 10,491 | 94,725 | 173.47 | answer 648 |
| [remote-contrast](evidence/remote-contrast.jsonl) | 432 | 432 | 432 | 165,753 | 33,983 | 199,736 | 1483.92 | answer 432 |
| [local-names](evidence/local-names.jsonl) | 384 | 384 | 384 | 38,364 | 5,091 | 43,455 | 92.38 | answer 384 |
| [remote-names](evidence/remote-names.jsonl) | 256 | 256 | 256 | 64,053 | 19,727 | 83,780 | 857.81 | answer 256 |
| [local-terms](evidence/local-terms.jsonl) | 360 | 360 | 360 | 29,376 | 5,784 | 35,160 | 92.42 | answer 360 |
| [local-worlds](evidence/local-worlds.jsonl) | 216 | 216 | 216 | 61,413 | 7,887 | 69,300 | 109.58 | answer 216 |
| [remote-worlds](evidence/remote-worlds.jsonl) | 144 | 144 | 144 | 92,121 | 9,766 | 101,887 | 457.56 | answer 144 |
| [local-clutter](evidence/local-clutter.jsonl) | 360 | 360 | 360 | 105,462 | 7,251 | 112,713 | 112.12 | answer 360 |
| [local-factor](evidence/local-factor.jsonl) | 576 | 576 | 576 | 148,140 | 14,514 | 162,654 | 203.31 | answer 576 |
| [remote-factor](evidence/remote-factor.jsonl) | 384 | 384 | 384 | 223,098 | 20,630 | 243,728 | 1172.48 | answer 384 |
| [local-endpoints](evidence/local-endpoints.jsonl) | 432 | 432 | 432 | 97,857 | 18,792 | 116,649 | 245.05 | answer 396、format 15、length 21 |
| [remote-endpoints](evidence/remote-endpoints.jsonl) | 288 | 288 | 288 | 151,995 | 16,912 | 168,907 | 899.00 | answer 288 |
| [local-verdict](evidence/local-verdict.jsonl) | 672 | 672 | 672 | 152,472 | 22,140 | 174,612 | 351.64 | answer 672 |
| [remote-verdict](evidence/remote-verdict.jsonl) | 448 | 448 | 448 | 228,677 | 36,510 | 265,187 | 1457.14 | answer 448 |
| [local-omission](evidence/local-omission.jsonl) | 360 | 360 | 360 | 67,203 | 12,246 | 79,449 | 194.16 | answer 360 |
| [remote-omission](evidence/remote-omission.jsonl) | 240 | 240 | 240 | 105,603 | 21,599 | 127,202 | 797.95 | answer 240 |
| [local-holdout](evidence/local-holdout.jsonl) | 414 | 414 | 414 | 86,076 | 16,215 | 102,291 | 241.63 | answer 414 |
| [remote-holdout](evidence/remote-holdout.jsonl) | 276 | 276 | 276 | 130,017 | 26,519 | 156,536 | 945.14 | answer 276 |
| [local-signatures](evidence/local-signatures.jsonl) | 144 | 144 | 144 | 25,416 | 5,439 | 30,855 | 70.31 | answer 144 |
| [remote-signatures](evidence/remote-signatures.jsonl) | 96 | 96 | 96 | 46,925 | 7,329 | 54,254 | 343.50 | answer 96 |
| [local-choices](evidence/local-choices.jsonl) | 516 | 516 | 516 | 73,872 | 7,740 | 81,612 | 110.71 | answer 516 |
| [remote-choices](evidence/remote-choices.jsonl) | 344 | 344 | 344 | 112,309 | 32,677 | 144,986 | 1223.36 | answer 344 |
| [local-progression](evidence/local-progression.jsonl) | 276 | 276 | 276 | 50,259 | 4,140 | 54,399 | 73.67 | answer 276 |
| [local-timeline](evidence/local-timeline.jsonl) | 300 | 300 | 300 | 49,272 | 7,485 | 56,757 | 121.75 | answer 300 |
| [remote-timeline](evidence/remote-timeline.jsonl) | 200 | 200 | 200 | 73,207 | 15,037 | 88,244 | 693.14 | answer 200 |
| [local-turning](evidence/local-turning.jsonl) | 216 | 216 | 216 | 32,472 | 3,672 | 36,144 | 60.79 | answer 216 |
| [remote-turning](evidence/remote-turning.jsonl) | 144 | 144 | 144 | 87,268 | 14,959 | 102,227 | 630.48 | answer 144 |
| [local-redirect](evidence/local-redirect.jsonl) | 288 | 288 | 288 | 49,968 | 6,624 | 56,592 | 103.01 | answer 288 |
| [remote-redirect](evidence/remote-redirect.jsonl) | 192 | 192 | 192 | 71,194 | 11,229 | 82,423 | 638.86 | answer 192 |
| [local-roles](evidence/local-roles.jsonl) | 576 | 576 | 576 | 79,344 | 9,792 | 89,136 | 147.00 | answer 576 |
| [remote-roles](evidence/remote-roles.jsonl) | 384 | 384 | 384 | 127,958 | 32,552 | 160,510 | 1355.26 | answer 384 |
| [remote-link](evidence/remote-link.jsonl) | 120 | 288 | 288 | 353,373 | 17,164 | 370,537 | 881.40 | answer 120 |
| [local-link](evidence/local-link.jsonl) | 60 | 83 | 83 | 57,553 | 33,006 | 90,559 | 469.17 | format 1、length 59 |
| [local-staged](evidence/local-staged.jsonl) | 60 | 136 | 136 | 34,650 | 14,744 | 49,394 | 185.35 | answer 40、length 20 |
| [local-formats](evidence/local-formats.jsonl) | 18 | 31 | 31 | 18,758 | 10,856 | 29,614 | 131.57 | format 6、length 12 |
| [local-switching](evidence/local-switching.jsonl) | 60 | 183 | 183 | 37,141 | 4,324 | 41,465 | 63.89 | answer 40、limit 20 |
| [remote-switching](evidence/remote-switching.jsonl) | 120 | 265 | 265 | 101,453 | 26,332 | 127,785 | 984.16 | answer 120 |
| [local-branching](evidence/local-branching.jsonl) | 60 | 258 | 258 | 70,049 | 5,437 | 75,486 | 84.32 | answer 14、limit 46 |
| [remote-pivots](evidence/remote-pivots.jsonl) | 144 | 563 | 563 | 583,289 | 31,405 | 614,694 | 1855.22 | answer 144 |
| [local-bundles](evidence/local-bundles.jsonl) | 42 | 42 | 42 | 12,178 | 798 | 12,976 | 17.71 | answer 42 |
| [local-keys](evidence/local-keys.jsonl) | 126 | 126 | 126 | 34,182 | 12,224 | 46,406 | 168.77 | answer 126 |
| [remote-bundles](evidence/remote-bundles.jsonl) | 88 | 255 | 255 | 555,613 | 29,133 | 584,746 | 921.83 | answer 84、page_cap 4 |
| [remote-front](evidence/remote-front.jsonl) | 140 | 528 | 528 | 555,617 | 26,344 | 581,961 | 1628.12 | answer 140 |
| [remote-direction](evidence/remote-direction.jsonl) | 84 | 358 | 356 | 354,333 | 24,859 | 379,192 | 1378.63 | answer 82、timeout 2 |
| [remote-fresh](evidence/remote-fresh.jsonl) | 72 | 284 | 284 | 326,656 | 13,170 | 339,826 | 972.84 | answer 72 |
| [remote-replicas](evidence/remote-replicas.jsonl) | 48 | 144 | 144 | 106,195 | 6,323 | 112,518 | 435.03 | answer 48 |
| [remote-purpose](evidence/remote-purpose.jsonl) | 48 | 144 | 144 | 119,748 | 7,161 | 126,909 | 433.94 | answer 48 |
