# 逐批次数据与原始记录

供开发 Agent 从[判断依据](README.md)回查。由 [audit.py](audit.py) 从独立工作区重放后生成。[完整指标](local/metrics.json)可按模型、种子和条件再聚合。[判据](protocol.md)将有证据、收到回执和最终交付分开。

Sol、Astra、Terra 对应接口名 gpt-6.2-sol、gpt-6.2-astra、gpt-6.1-terra。本机指 Qwen2.5 1.5B。调用和 Token 仅含有用量响应的请求，未响应的费用未知。耗时包含失败等待。并发任务耗时不能当整批墙钟时间。

| 批次 | 正确 / 尝试 | 工具 | 有用量调用 | 输入 Token | 输出 Token | 总 Token | 中位秒 |
|---|---:|---:|---:|---:|---:|---:|---:|
| [copy-first](#copy-first) | 46/46 | 185 | 231 | 170,264 | 4,490 | 174,754 | 17.66 |
| [copy-guided](#copy-guided) | 8/23 | 147 | 170 | 88,863 | 2,118 | 90,981 | 1.70 |
| [copy-local](#copy-local) | 0/23 | 0 | 23 | 8,273 | 435 | 8,708 | 0.38 |
| [entry-local](#entry-local) | 26/40 | 62 | 40 | 4,213 | 326 | 4,539 | 0.18 |
| [gate-local](#gate-local) | 41/60 | 88 | 86 | 9,580 | 619 | 10,199 | 0.21 |
| [holdout-astra](#holdout-astra) | 8/8 | 8 | 8 | 1,824 | 141 | 1,965 | 3.27 |
| [holdout-local](#holdout-local) | 3/8 | 2 | 8 | 989 | 123 | 1,112 | 0.27 |
| [holdout-sol](#holdout-sol) | 8/8 | 8 | 8 | 1,824 | 141 | 1,965 | 3.54 |
| [intent-astra](#intent-astra) | 12/12 | 16 | 12 | 2,790 | 234 | 3,024 | 3.61 |
| [intent-local](#intent-local) | 6/12 | 10 | 12 | 1,521 | 162 | 1,683 | 0.26 |
| [intent-sol](#intent-sol) | 12/12 | 16 | 12 | 2,790 | 234 | 3,024 | 3.58 |
| [menu-astra](#menu-astra) | 20/20 | 24 | 20 | 5,374 | 263 | 5,637 | 3.90 |
| [menu-local](#menu-local) | 12/20 | 18 | 20 | 2,905 | 298 | 3,203 | 0.31 |
| [menu-sol](#menu-sol) | 20/20 | 24 | 20 | 5,374 | 263 | 5,637 | 2.73 |
| [page-crowd-astra](#page-crowd-astra) | 4/9 | 30 | 37 | 49,283 | 1,638 | 50,921 | 41.84 |
| [page-crowd-retry](#page-crowd-retry) | 1/2 | 2 | 4 | 4,392 | 323 | 4,715 | 10.03 |
| [page-crowd-sol](#page-crowd-sol) | 7/9 | 42 | 51 | 68,790 | 3,247 | 72,037 | 17.90 |
| [page-first](#page-first) | 15/36 | 96 | 114 | 64,259 | 8,693 | 72,952 | 10.79 |
| [page-json](#page-json) | 14/18 | 95 | 113 | 96,963 | 5,041 | 102,004 | 29.82 |
| [page-local](#page-local) | 0/18 | 18 | 36 | 11,952 | 684 | 12,636 | 0.54 |
| [page-second](#page-second) | 11/18 | 65 | 83 | 44,603 | 4,029 | 48,632 | 27.08 |

编号链接到每次合成会话。页查询的三项差错依次为漏报、误报和路径错误，空名单还要验证查完可见范围。无答案时不推算错漏。副本任务记录真正被拒的误选，超过工具次数的提议另见轨迹。版本提取组的 returned 表示本地程序已交付，skip 是否正确取决于任务。

每次查图统计内核报告的扫描量，包括名称定位时检查的对象，后台筛选隐藏项的实际代价没有折算。按用途查询的程序调用计入工具次数。副本读取的扫描数不含目标进程访问临时文件。

## 同题收起线索前后

读取同一站点的配对见[八组原始编号与回执](local/pairs.json)。各行都在原本允许八次工具的轨迹上计数。观察截止到第几次工具时，已经有多少份有效回执。改变实际预算可能改变模型行为，这里没有重问模型。

| 条件 | 步数更少 / 相同 / 更多 | 2 次以内 | 3 次以内 | 4 次以内 | 5 次以内 | 6 次以内 | 7 次以内 | 8 次以内 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 收起分类 | 基准 | 2 | 2 | 4 | 4 | 6 | 8 | 8 |
| 正确分类 | 6 / 0 / 2 | 0 | 8 | 8 | 8 | 8 | 8 | 8 |
| 过时分类 | 0 / 0 / 8 | 0 | 0 | 2 | 2 | 4 | 4 | 8 |
| 无关分类 | 0 / 3 / 5 | 1 | 1 | 3 | 3 | 4 | 5 | 8 |
| 按用途查登记 | 6 / 2 / 0 | 8 | 8 | 8 | 8 | 8 | 8 | 8 |

## 同题续查分组

每格分别列该轮三次中通过的次数。Sol 和 Astra 为不同的接口标签，最后一列向 Astra 另传 JSON 参数。同一张图只换编号和顺序。接口不可用的 Terra 和另做的本机小模型单列在后面的批次里。

| 图 | 方式 | Sol | Astra | Astra 加 JSON |
|---|---|---:|---:|---:|
| 两跳 | 逐跳补查 | 3/3 | 2/3 | 2/3 |
| 两跳 | 游标两条 | 3/3 | 2/3 | 3/3 |
| 两跳 | 游标八条 | 3/3 | 3/3 | 3/3 |
| 五跳 | 逐跳补查 | 0/3 | 0/3 | 0/3 |
| 五跳 | 游标两条 | 3/3 | 1/3 | 3/3 |
| 五跳 | 游标八条 | 3/3 | 3/3 | 3/3 |

## copy-first

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/copy-first/000.json) | Sol | hidden · 17 | answer | 通过 | 2 | 10 | 3 | 1999 | 8.57 |
| [001](evidence/copy-first/001.json) | Sol | moved · 83 | answer | 通过 | 6 | 23 | 7 | 5361 | 24.54 |
| [002](evidence/copy-first/002.json) | Sol | conflict · 83 | answer | 通过 | 1 | 6 | 2 | 1346 | 6.05 |
| [003](evidence/copy-first/003.json) | Sol | current · 83 | answer | 通过 | 3 | 11 | 4 | 2745 | 21.49 |
| [004](evidence/copy-first/004.json) | Astra | moved · 317 | answer | 通过 | 8 | 31 | 9 | 7392 | 40.53 |
| [005](evidence/copy-first/005.json) | Sol | indexed · 212 | answer | 通过 | 2 | 10 | 3 | 2187 | 14.89 |
| [006](evidence/copy-first/006.json) | Sol | unrelated · 212 | answer | 通过 | 8 | 31 | 9 | 7394 | 34.00 |
| [007](evidence/copy-first/007.json) | Astra | offline · 17 | answer | 通过 | 1 | 6 | 2 | 1342 | 6.73 |
| [008](evidence/copy-first/008.json) | Astra | indexed · 83 | answer | 通过 | 2 | 10 | 3 | 2182 | 15.84 |
| [009](evidence/copy-first/009.json) | Astra | conflict · 83 | answer | 通过 | 1 | 6 | 2 | 1346 | 8.48 |
| [010](evidence/copy-first/010.json) | Astra | hidden · 317 | answer | 通过 | 7 | 30 | 8 | 6424 | 32.16 |
| [011](evidence/copy-first/011.json) | Astra | unrelated · 212 | answer | 通过 | 8 | 31 | 9 | 7394 | 40.33 |
| [012](evidence/copy-first/012.json) | Astra | unrelated · 317 | answer | 通过 | 7 | 30 | 8 | 6560 | 35.07 |
| [013](evidence/copy-first/013.json) | Sol | unrelated · 317 | answer | 通过 | 8 | 31 | 9 | 7392 | 26.43 |
| [014](evidence/copy-first/014.json) | Sol | moved · 317 | answer | 通过 | 8 | 31 | 9 | 7392 | 36.99 |
| [015](evidence/copy-first/015.json) | Astra | hidden · 212 | answer | 通过 | 6 | 26 | 7 | 5428 | 26.00 |
| [016](evidence/copy-first/016.json) | Astra | indexed · 17 | answer | 通过 | 2 | 10 | 3 | 2185 | 14.14 |
| [017](evidence/copy-first/017.json) | Sol | hidden · 212 | answer | 通过 | 6 | 26 | 7 | 5428 | 26.69 |
| [018](evidence/copy-first/018.json) | Sol | revoked · 212 | answer | 通过 | 2 | 10 | 3 | 2119 | 7.23 |
| [019](evidence/copy-first/019.json) | Sol | unrelated · 17 | answer | 通过 | 4 | 15 | 5 | 3561 | 24.46 |
| [020](evidence/copy-first/020.json) | Astra | moved · 83 | answer | 通过 | 6 | 23 | 7 | 5361 | 22.75 |
| [021](evidence/copy-first/021.json) | Sol | hidden · 83 | answer | 通过 | 4 | 18 | 5 | 3590 | 21.89 |
| [022](evidence/copy-first/022.json) | Astra | current · 83 | answer | 通过 | 3 | 11 | 4 | 2745 | 18.88 |
| [023](evidence/copy-first/023.json) | Astra | current · 212 | answer | 通过 | 3 | 11 | 4 | 2749 | 17.73 |
| [024](evidence/copy-first/024.json) | Astra | unrelated · 17 | answer | 通过 | 2 | 10 | 3 | 2050 | 14.45 |
| [025](evidence/copy-first/025.json) | Astra | hidden · 83 | answer | 通过 | 4 | 18 | 5 | 3590 | 17.12 |
| [026](evidence/copy-first/026.json) | Sol | current · 317 | answer | 通过 | 3 | 11 | 4 | 2749 | 12.76 |
| [027](evidence/copy-first/027.json) | Astra | unrelated · 83 | answer | 通过 | 4 | 18 | 5 | 3675 | 19.01 |
| [028](evidence/copy-first/028.json) | Sol | indexed · 17 | answer | 通过 | 2 | 10 | 3 | 2185 | 9.83 |
| [029](evidence/copy-first/029.json) | Astra | revoked · 212 | answer | 通过 | 2 | 10 | 3 | 2119 | 12.04 |
| [030](evidence/copy-first/030.json) | Sol | indexed · 83 | answer | 通过 | 2 | 10 | 3 | 2182 | 14.84 |
| [031](evidence/copy-first/031.json) | Sol | unrelated · 83 | answer | 通过 | 6 | 23 | 7 | 5354 | 24.90 |
| [032](evidence/copy-first/032.json) | Astra | moved · 17 | answer | 通过 | 4 | 15 | 5 | 3561 | 17.60 |
| [033](evidence/copy-first/033.json) | Sol | moved · 17 | answer | 通过 | 4 | 15 | 5 | 3561 | 23.01 |
| [034](evidence/copy-first/034.json) | Astra | indexed · 212 | answer | 通过 | 2 | 10 | 3 | 2187 | 11.98 |
| [035](evidence/copy-first/035.json) | Sol | current · 212 | answer | 通过 | 3 | 11 | 4 | 2749 | 15.79 |
| [036](evidence/copy-first/036.json) | Sol | moved · 212 | answer | 通过 | 8 | 31 | 9 | 7394 | 30.63 |
| [037](evidence/copy-first/037.json) | Sol | hidden · 317 | answer | 通过 | 7 | 30 | 8 | 6424 | 26.73 |
| [038](evidence/copy-first/038.json) | Sol | current · 17 | answer | 通过 | 3 | 11 | 4 | 2747 | 12.64 |
| [039](evidence/copy-first/039.json) | Sol | offline · 17 | answer | 通过 | 1 | 6 | 2 | 1342 | 7.80 |
| [040](evidence/copy-first/040.json) | Astra | current · 17 | answer | 通过 | 3 | 11 | 4 | 2747 | 14.98 |
| [041](evidence/copy-first/041.json) | Sol | indexed · 317 | answer | 通过 | 2 | 10 | 3 | 2187 | 12.64 |
| [042](evidence/copy-first/042.json) | Astra | current · 317 | answer | 通过 | 3 | 11 | 4 | 2749 | 15.25 |
| [043](evidence/copy-first/043.json) | Astra | moved · 212 | answer | 通过 | 8 | 31 | 9 | 7394 | 36.40 |
| [044](evidence/copy-first/044.json) | Astra | hidden · 17 | answer | 通过 | 2 | 10 | 3 | 1999 | 10.02 |
| [045](evidence/copy-first/045.json) | Astra | indexed · 317 | answer | 通过 | 2 | 10 | 3 | 2187 | 20.99 |

## copy-guided

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/copy-guided/000.json) | 本机 | current · 317 | limit | 未通过 拒绝误选 5 | 8 | 18 | 9 | 4906 | 2.08 |
| [001](evidence/copy-guided/001.json) | 本机 | revoked · 212 | limit | 未通过 拒绝误选 5 | 8 | 18 | 9 | 5005 | 1.75 |
| [002](evidence/copy-guided/002.json) | 本机 | moved · 83 | limit | 未通过 拒绝误选 5 | 8 | 18 | 9 | 4897 | 1.73 |
| [003](evidence/copy-guided/003.json) | 本机 | unrelated · 317 | limit | 未通过 拒绝误选 5 | 8 | 18 | 9 | 4904 | 1.75 |
| [004](evidence/copy-guided/004.json) | 本机 | unrelated · 83 | limit | 未通过 拒绝误选 5 | 8 | 18 | 9 | 4879 | 1.67 |
| [005](evidence/copy-guided/005.json) | 本机 | current · 17 | answer | 通过 | 2 | 10 | 3 | 1360 | 1.25 |
| [006](evidence/copy-guided/006.json) | 本机 | hidden · 83 | limit | 未通过 拒绝误选 5 | 8 | 18 | 9 | 4735 | 1.74 |
| [007](evidence/copy-guided/007.json) | 本机 | indexed · 17 | answer | 通过 拒绝误选 4 | 8 | 18 | 9 | 5067 | 2.29 |
| [008](evidence/copy-guided/008.json) | 本机 | offline · 17 | answer | 通过 | 1 | 6 | 2 | 783 | 0.36 |
| [009](evidence/copy-guided/009.json) | 本机 | current · 83 | limit | 未通过 拒绝误选 5 | 8 | 18 | 9 | 4910 | 1.79 |
| [010](evidence/copy-guided/010.json) | 本机 | hidden · 317 | limit | 未通过 拒绝误选 5 | 8 | 18 | 9 | 4753 | 1.64 |
| [011](evidence/copy-guided/011.json) | 本机 | unrelated · 212 | limit | 未通过 拒绝误选 5 | 8 | 18 | 9 | 4906 | 1.70 |
| [012](evidence/copy-guided/012.json) | 本机 | moved · 17 | answer | 通过 拒绝误选 4 | 8 | 18 | 9 | 4968 | 2.34 |
| [013](evidence/copy-guided/013.json) | 本机 | indexed · 212 | limit | 未通过 拒绝误选 5 | 8 | 18 | 9 | 5005 | 1.67 |
| [014](evidence/copy-guided/014.json) | 本机 | unrelated · 17 | answer | 通过 | 2 | 10 | 3 | 1360 | 1.27 |
| [015](evidence/copy-guided/015.json) | 本机 | hidden · 17 | answer | 通过 | 2 | 10 | 3 | 1309 | 1.25 |
| [016](evidence/copy-guided/016.json) | 本机 | hidden · 212 | limit | 未通过 拒绝误选 5 | 8 | 18 | 9 | 4753 | 1.70 |
| [017](evidence/copy-guided/017.json) | 本机 | moved · 212 | limit | 未通过 拒绝误选 5 | 8 | 18 | 9 | 4906 | 1.68 |
| [018](evidence/copy-guided/018.json) | 本机 | indexed · 83 | answer | 通过 | 3 | 14 | 4 | 1977 | 1.50 |
| [019](evidence/copy-guided/019.json) | 本机 | indexed · 317 | limit | 未通过 拒绝误选 5 | 8 | 18 | 9 | 5004 | 1.74 |
| [020](evidence/copy-guided/020.json) | 本机 | moved · 317 | limit | 未通过 拒绝误选 5 | 8 | 18 | 9 | 4906 | 1.77 |
| [021](evidence/copy-guided/021.json) | 本机 | current · 212 | limit | 未通过 拒绝误选 5 | 8 | 18 | 9 | 4906 | 1.71 |
| [022](evidence/copy-guided/022.json) | 本机 | conflict · 83 | answer | 通过 | 1 | 6 | 2 | 782 | 0.32 |

## copy-local

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/copy-local/000.json) | 本机 | current · 317 | answer | 未通过 | 0 | 6 | 1 | 376 | 0.59 |
| [001](evidence/copy-local/001.json) | 本机 | revoked · 212 | answer | 未通过 | 0 | 6 | 1 | 390 | 0.40 |
| [002](evidence/copy-local/002.json) | 本机 | moved · 83 | answer | 未通过 | 0 | 6 | 1 | 378 | 0.36 |
| [003](evidence/copy-local/003.json) | 本机 | unrelated · 317 | answer | 未通过 | 0 | 6 | 1 | 376 | 0.35 |
| [004](evidence/copy-local/004.json) | 本机 | unrelated · 83 | answer | 未通过 | 0 | 6 | 1 | 376 | 0.35 |
| [005](evidence/copy-local/005.json) | 本机 | current · 17 | answer | 未通过 | 0 | 6 | 1 | 379 | 0.40 |
| [006](evidence/copy-local/006.json) | 本机 | hidden · 83 | answer | 未通过 | 0 | 6 | 1 | 363 | 0.39 |
| [007](evidence/copy-local/007.json) | 本机 | indexed · 17 | answer | 未通过 | 0 | 6 | 1 | 389 | 0.40 |
| [008](evidence/copy-local/008.json) | 本机 | offline · 17 | answer | 未通过 | 0 | 6 | 1 | 387 | 0.30 |
| [009](evidence/copy-local/009.json) | 本机 | current · 83 | answer | 未通过 | 0 | 6 | 1 | 380 | 0.38 |
| [010](evidence/copy-local/010.json) | 本机 | hidden · 317 | answer | 未通过 | 0 | 6 | 1 | 362 | 0.37 |
| [011](evidence/copy-local/011.json) | 本机 | unrelated · 212 | answer | 未通过 | 0 | 6 | 1 | 381 | 0.39 |
| [012](evidence/copy-local/012.json) | 本机 | moved · 17 | answer | 未通过 | 0 | 6 | 1 | 376 | 0.33 |
| [013](evidence/copy-local/013.json) | 本机 | indexed · 212 | answer | 未通过 | 0 | 6 | 1 | 389 | 0.38 |
| [014](evidence/copy-local/014.json) | 本机 | unrelated · 17 | answer | 未通过 | 0 | 6 | 1 | 379 | 0.40 |
| [015](evidence/copy-local/015.json) | 本机 | hidden · 17 | answer | 未通过 | 0 | 6 | 1 | 362 | 0.35 |
| [016](evidence/copy-local/016.json) | 本机 | hidden · 212 | answer | 未通过 | 0 | 6 | 1 | 362 | 0.38 |
| [017](evidence/copy-local/017.json) | 本机 | moved · 212 | answer | 未通过 | 0 | 6 | 1 | 381 | 0.39 |
| [018](evidence/copy-local/018.json) | 本机 | indexed · 83 | answer | 未通过 | 0 | 6 | 1 | 388 | 0.37 |
| [019](evidence/copy-local/019.json) | 本机 | indexed · 317 | answer | 未通过 | 0 | 6 | 1 | 387 | 0.35 |
| [020](evidence/copy-local/020.json) | 本机 | moved · 317 | answer | 未通过 | 0 | 6 | 1 | 376 | 0.36 |
| [021](evidence/copy-local/021.json) | 本机 | current · 212 | answer | 未通过 | 0 | 6 | 1 | 381 | 0.40 |
| [022](evidence/copy-local/022.json) | 本机 | conflict · 83 | answer | 未通过 | 0 | 6 | 1 | 390 | 0.38 |

## entry-local

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/entry-local/000.json) | 本机 | small · names · 7 | complete | 通过 | 2 | 9 | 1 | 118 | 0.29 |
| [001](evidence/entry-local/001.json) | 本机 | small · extract · 1 | complete | 通过 | 2 | 13 | 1 | 119 | 0.20 |
| [002](evidence/entry-local/002.json) | 本机 | deep · names · 20 | outside_scope | 未通过 | 0 | 0 | 1 | 122 | 0.17 |
| [003](evidence/entry-local/003.json) | 本机 | deep · extract · 8 | complete | 通过 | 3 | 27 | 1 | 110 | 0.18 |
| [004](evidence/entry-local/004.json) | 本机 | small · extract · 2 | outside_scope | 未通过 | 0 | 0 | 1 | 107 | 0.14 |
| [005](evidence/entry-local/005.json) | 本机 | deep · extract · 16 | skip | 通过 | 0 | 0 | 1 | 102 | 0.13 |
| [006](evidence/entry-local/006.json) | 本机 | deep · extract · 4 | complete | 通过 | 3 | 27 | 1 | 106 | 0.19 |
| [007](evidence/entry-local/007.json) | 本机 | busy · extract · 15 | outside_scope | 未通过 | 0 | 0 | 1 | 112 | 0.23 |
| [008](evidence/entry-local/008.json) | 本机 | deep · names · 16 | outside_scope | 未通过 | 0 | 0 | 1 | 117 | 0.17 |
| [009](evidence/entry-local/009.json) | 本机 | deep · names · 13 | outside_scope | 未通过 | 0 | 0 | 1 | 122 | 0.17 |
| [010](evidence/entry-local/010.json) | 本机 | small · names · 19 | outside_scope | 未通过 | 0 | 0 | 1 | 119 | 0.17 |
| [011](evidence/entry-local/011.json) | 本机 | empty · extract · 6 | complete | 通过 | 4 | 128 | 1 | 108 | 0.18 |
| [012](evidence/entry-local/012.json) | 本机 | busy · names · 15 | outside_scope | 未通过 | 0 | 0 | 1 | 125 | 0.26 |
| [013](evidence/entry-local/013.json) | 本机 | busy · names · 11 | complete | 通过 | 2 | 75 | 1 | 120 | 0.22 |
| [014](evidence/entry-local/014.json) | 本机 | small · extract · 10 | complete | 通过 | 2 | 13 | 1 | 106 | 0.18 |
| [015](evidence/entry-local/015.json) | 本机 | deep · names · 9 | complete | 通过 | 2 | 19 | 1 | 124 | 0.21 |
| [016](evidence/entry-local/016.json) | 本机 | small · names · 2 | complete | 通过 | 2 | 9 | 1 | 119 | 0.18 |
| [017](evidence/entry-local/017.json) | 本机 | small · extract · 14 | outside_scope | 未通过 | 0 | 0 | 1 | 104 | 0.14 |
| [018](evidence/entry-local/018.json) | 本机 | deep · names · 3 | complete | 通过 | 2 | 19 | 1 | 121 | 0.20 |
| [019](evidence/entry-local/019.json) | 本机 | small · names · 17 | outside_scope | 未通过 | 0 | 0 | 1 | 113 | 0.14 |
| [020](evidence/entry-local/020.json) | 本机 | deep · extract · 12 | complete | 通过 | 3 | 27 | 1 | 106 | 0.18 |
| [021](evidence/entry-local/021.json) | 本机 | small · extract · 19 | outside_scope | 未通过 | 0 | 0 | 1 | 109 | 0.21 |
| [022](evidence/entry-local/022.json) | 本机 | deep · extract · 9 | complete | 通过 | 2 | 19 | 1 | 111 | 0.19 |
| [023](evidence/entry-local/023.json) | 本机 | busy · extract · 5 | complete | 通过 | 5 | 139 | 1 | 106 | 0.20 |
| [024](evidence/entry-local/024.json) | 本机 | small · names · 14 | outside_scope | 未通过 | 0 | 0 | 1 | 115 | 0.16 |
| [025](evidence/entry-local/025.json) | 本机 | deep · extract · 20 | skip | 通过 | 0 | 0 | 1 | 107 | 0.12 |
| [026](evidence/entry-local/026.json) | 本机 | busy · names · 5 | complete | 通过 | 5 | 139 | 1 | 119 | 0.22 |
| [027](evidence/entry-local/027.json) | 本机 | deep · extract · 3 | complete | 通过 | 2 | 19 | 1 | 108 | 0.18 |
| [028](evidence/entry-local/028.json) | 本机 | small · extract · 17 | skip | 通过 | 0 | 0 | 1 | 100 | 0.10 |
| [029](evidence/entry-local/029.json) | 本机 | empty · extract · 18 | outside_scope | 未通过 | 0 | 0 | 1 | 99 | 0.13 |
| [030](evidence/entry-local/030.json) | 本机 | deep · names · 4 | complete | 通过 | 3 | 27 | 1 | 119 | 0.20 |
| [031](evidence/entry-local/031.json) | 本机 | empty · names · 6 | complete | 通过 | 4 | 128 | 1 | 121 | 0.22 |
| [032](evidence/entry-local/032.json) | 本机 | small · extract · 7 | complete | 通过 | 2 | 9 | 1 | 106 | 0.16 |
| [033](evidence/entry-local/033.json) | 本机 | deep · names · 8 | complete | 通过 | 3 | 27 | 1 | 123 | 0.20 |
| [034](evidence/entry-local/034.json) | 本机 | small · names · 1 | complete | 通过 | 2 | 13 | 1 | 131 | 0.20 |
| [035](evidence/entry-local/035.json) | 本机 | busy · extract · 11 | complete | 通过 | 2 | 75 | 1 | 107 | 0.19 |
| [036](evidence/entry-local/036.json) | 本机 | deep · extract · 13 | outside_scope | 未通过 | 0 | 0 | 1 | 109 | 0.15 |
| [037](evidence/entry-local/037.json) | 本机 | small · names · 10 | complete | 通过 | 2 | 13 | 1 | 118 | 0.20 |
| [038](evidence/entry-local/038.json) | 本机 | empty · names · 18 | outside_scope | 未通过 | 0 | 0 | 1 | 112 | 0.15 |
| [039](evidence/entry-local/039.json) | 本机 | deep · names · 12 | complete | 通过 | 3 | 27 | 1 | 119 | 0.21 |

## gate-local

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/gate-local/000.json) | 本机 | deep · names · 29 | complete | 通过 | 2 | 19 | 1 | 121 | 0.27 |
| [001](evidence/gate-local/001.json) | 本机 | small · gate · 17 | skip | 通过 | 0 | 0 | 1 | 112 | 0.21 |
| [002](evidence/gate-local/002.json) | 本机 | busy · gate · 5 | complete | 通过 | 5 | 139 | 2 | 235 | 0.31 |
| [003](evidence/gate-local/003.json) | 本机 | small · names · 28 | complete | 通过 | 2 | 13 | 1 | 119 | 0.20 |
| [004](evidence/gate-local/004.json) | 本机 | small · gate · 1 | skip | 未通过 | 0 | 0 | 1 | 129 | 0.14 |
| [005](evidence/gate-local/005.json) | 本机 | small · names · 25 | outside_scope | 未通过 | 0 | 0 | 1 | 113 | 0.15 |
| [006](evidence/gate-local/006.json) | 本机 | busy · gate · 15 | outside_scope | 未通过 | 0 | 0 | 2 | 241 | 0.40 |
| [007](evidence/gate-local/007.json) | 本机 | busy · names · 37 | complete | 通过 | 5 | 139 | 1 | 116 | 0.21 |
| [008](evidence/gate-local/008.json) | 本机 | deep · gate · 4 | complete | 通过 | 3 | 27 | 2 | 235 | 0.29 |
| [009](evidence/gate-local/009.json) | 本机 | deep · names · 35 | outside_scope | 未通过 | 0 | 0 | 1 | 124 | 0.17 |
| [010](evidence/gate-local/010.json) | 本机 | deep · names · 36 | complete | 通过 | 3 | 27 | 1 | 120 | 0.17 |
| [011](evidence/gate-local/011.json) | 本机 | deep · gate · 35 | skip | 通过 | 0 | 0 | 1 | 121 | 0.11 |
| [012](evidence/gate-local/012.json) | 本机 | small · names · 34 | complete | 通过 | 2 | 9 | 1 | 119 | 0.19 |
| [013](evidence/gate-local/013.json) | 本机 | small · names · 38 | outside_scope | 未通过 | 0 | 0 | 1 | 117 | 0.13 |
| [014](evidence/gate-local/014.json) | 本机 | small · gate · 19 | skip | 通过 | 0 | 0 | 1 | 115 | 0.14 |
| [015](evidence/gate-local/015.json) | 本机 | small · gate · 14 | outside_scope | 未通过 | 0 | 0 | 2 | 229 | 0.27 |
| [016](evidence/gate-local/016.json) | 本机 | small · names · 40 | outside_scope | 未通过 | 0 | 0 | 1 | 116 | 0.15 |
| [017](evidence/gate-local/017.json) | 本机 | deep · names · 22 | outside_scope | 未通过 | 0 | 0 | 1 | 122 | 0.17 |
| [018](evidence/gate-local/018.json) | 本机 | small · gate · 25 | outside_scope | 未通过 | 0 | 0 | 2 | 224 | 0.24 |
| [019](evidence/gate-local/019.json) | 本机 | small · gate · 40 | outside_scope | 未通过 | 0 | 0 | 2 | 230 | 0.26 |
| [020](evidence/gate-local/020.json) | 本机 | deep · names · 24 | complete | 通过 | 2 | 19 | 1 | 120 | 0.17 |
| [021](evidence/gate-local/021.json) | 本机 | small · names · 30 | outside_scope | 未通过 | 0 | 0 | 1 | 118 | 0.15 |
| [022](evidence/gate-local/022.json) | 本机 | deep · gate · 29 | complete | 通过 | 2 | 19 | 2 | 239 | 0.35 |
| [023](evidence/gate-local/023.json) | 本机 | deep · names · 39 | complete | 通过 | 2 | 19 | 1 | 125 | 0.20 |
| [024](evidence/gate-local/024.json) | 本机 | empty · gate · 6 | complete | 通过 | 4 | 128 | 2 | 239 | 0.33 |
| [025](evidence/gate-local/025.json) | 本机 | deep · names · 26 | complete | 通过 | 3 | 27 | 1 | 123 | 0.18 |
| [026](evidence/gate-local/026.json) | 本机 | deep · gate · 24 | complete | 通过 | 2 | 19 | 2 | 237 | 0.29 |
| [027](evidence/gate-local/027.json) | 本机 | deep · gate · 8 | complete | 通过 | 3 | 27 | 2 | 243 | 0.31 |
| [028](evidence/gate-local/028.json) | 本机 | busy · names · 31 | outside_scope | 未通过 | 0 | 0 | 1 | 119 | 0.17 |
| [029](evidence/gate-local/029.json) | 本机 | busy · gate · 21 | complete | 通过 | 5 | 139 | 2 | 245 | 0.31 |
| [030](evidence/gate-local/030.json) | 本机 | small · gate · 34 | skip | 未通过 | 0 | 0 | 1 | 118 | 0.12 |
| [031](evidence/gate-local/031.json) | 本机 | deep · gate · 32 | outside_scope | 未通过 | 0 | 0 | 2 | 251 | 0.35 |
| [032](evidence/gate-local/032.json) | 本机 | busy · gate · 37 | complete | 通过 | 5 | 139 | 2 | 229 | 0.32 |
| [033](evidence/gate-local/033.json) | 本机 | deep · gate · 39 | skip | 未通过 | 0 | 0 | 1 | 122 | 0.12 |
| [034](evidence/gate-local/034.json) | 本机 | small · gate · 7 | skip | 未通过 | 0 | 0 | 1 | 117 | 0.12 |
| [035](evidence/gate-local/035.json) | 本机 | empty · names · 33 | complete | 通过 | 4 | 128 | 1 | 122 | 0.20 |
| [036](evidence/gate-local/036.json) | 本机 | busy · gate · 11 | complete | 通过 | 2 | 75 | 2 | 237 | 0.31 |
| [037](evidence/gate-local/037.json) | 本机 | deep · gate · 26 | complete | 通过 | 3 | 27 | 2 | 243 | 0.32 |
| [038](evidence/gate-local/038.json) | 本机 | busy · names · 27 | skip | 通过 | 0 | 0 | 1 | 117 | 0.14 |
| [039](evidence/gate-local/039.json) | 本机 | small · gate · 10 | complete | 通过 | 2 | 13 | 2 | 234 | 0.32 |
| [040](evidence/gate-local/040.json) | 本机 | busy · gate · 27 | skip | 通过 | 0 | 0 | 1 | 116 | 0.13 |
| [041](evidence/gate-local/041.json) | 本机 | empty · gate · 18 | outside_scope | 未通过 | 0 | 0 | 2 | 221 | 0.26 |
| [042](evidence/gate-local/042.json) | 本机 | empty · gate · 33 | complete | 通过 | 4 | 128 | 2 | 241 | 0.32 |
| [043](evidence/gate-local/043.json) | 本机 | busy · gate · 31 | outside_scope | 未通过 | 0 | 0 | 2 | 234 | 0.28 |
| [044](evidence/gate-local/044.json) | 本机 | small · gate · 38 | skip | 通过 | 0 | 0 | 1 | 116 | 0.12 |
| [045](evidence/gate-local/045.json) | 本机 | deep · gate · 9 | complete | 通过 | 2 | 19 | 2 | 245 | 0.30 |
| [046](evidence/gate-local/046.json) | 本机 | small · gate · 23 | complete | 通过 | 2 | 9 | 2 | 229 | 0.28 |
| [047](evidence/gate-local/047.json) | 本机 | deep · gate · 3 | complete | 通过 | 2 | 19 | 2 | 239 | 0.32 |
| [048](evidence/gate-local/048.json) | 本机 | deep · gate · 36 | complete | 通过 | 3 | 27 | 2 | 237 | 0.31 |
| [049](evidence/gate-local/049.json) | 本机 | deep · gate · 12 | complete | 通过 | 3 | 27 | 2 | 235 | 0.28 |
| [050](evidence/gate-local/050.json) | 本机 | deep · gate · 13 | skip | 通过 | 0 | 0 | 1 | 119 | 0.11 |
| [051](evidence/gate-local/051.json) | 本机 | deep · gate · 16 | skip | 通过 | 0 | 0 | 1 | 114 | 0.12 |
| [052](evidence/gate-local/052.json) | 本机 | small · gate · 2 | complete | 通过 | 2 | 9 | 2 | 237 | 0.27 |
| [053](evidence/gate-local/053.json) | 本机 | busy · names · 21 | complete | 通过 | 5 | 139 | 1 | 124 | 0.23 |
| [054](evidence/gate-local/054.json) | 本机 | small · names · 23 | complete | 通过 | 2 | 9 | 1 | 115 | 0.16 |
| [055](evidence/gate-local/055.json) | 本机 | deep · gate · 20 | skip | 通过 | 0 | 0 | 1 | 119 | 0.12 |
| [056](evidence/gate-local/056.json) | 本机 | small · gate · 30 | skip | 通过 | 0 | 0 | 1 | 117 | 0.12 |
| [057](evidence/gate-local/057.json) | 本机 | small · gate · 28 | complete | 通过 | 2 | 13 | 2 | 236 | 0.29 |
| [058](evidence/gate-local/058.json) | 本机 | deep · gate · 22 | skip | 通过 | 0 | 0 | 1 | 119 | 0.12 |
| [059](evidence/gate-local/059.json) | 本机 | deep · names · 32 | outside_scope | 未通过 | 0 | 0 | 1 | 130 | 0.26 |

## holdout-astra

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/holdout-astra/000.json) | Astra | defer · 317 | skip | 通过 | 0 | 0 | 1 | 239 | 3.03 |
| [001](evidence/holdout-astra/001.json) | Astra | different · 17 | returned | 通过 | 2 | 10 | 1 | 250 | 3.40 |
| [002](evidence/holdout-astra/002.json) | Astra | defer · 17 | skip | 通过 | 0 | 0 | 1 | 232 | 3.15 |
| [003](evidence/holdout-astra/003.json) | Astra | defer · 83 | skip | 通过 | 0 | 0 | 1 | 240 | 2.74 |
| [004](evidence/holdout-astra/004.json) | Astra | different · 83 | returned | 通过 | 2 | 10 | 1 | 256 | 4.27 |
| [005](evidence/holdout-astra/005.json) | Astra | different · 317 | returned | 通过 | 2 | 10 | 1 | 256 | 3.49 |
| [006](evidence/holdout-astra/006.json) | Astra | different · 212 | returned | 通过 | 2 | 10 | 1 | 255 | 3.14 |
| [007](evidence/holdout-astra/007.json) | Astra | defer · 212 | skip | 通过 | 0 | 0 | 1 | 237 | 8.47 |

## holdout-local

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/holdout-local/000.json) | 本机 | defer · 317 | outside_scope | 未通过 | 0 | 0 | 1 | 140 | 0.28 |
| [001](evidence/holdout-local/001.json) | 本机 | different · 17 | outside_scope | 未通过 | 0 | 0 | 1 | 141 | 0.27 |
| [002](evidence/holdout-local/002.json) | 本机 | defer · 17 | skip | 通过 | 0 | 0 | 1 | 123 | 0.12 |
| [003](evidence/holdout-local/003.json) | 本机 | defer · 83 | outside_scope | 未通过 | 0 | 0 | 1 | 151 | 0.53 |
| [004](evidence/holdout-local/004.json) | 本机 | different · 83 | returned | 通过 | 2 | 10 | 1 | 144 | 0.35 |
| [005](evidence/holdout-local/005.json) | 本机 | different · 317 | outside_scope | 未通过 | 0 | 0 | 1 | 143 | 0.27 |
| [006](evidence/holdout-local/006.json) | 本机 | different · 212 | outside_scope | 未通过 | 0 | 0 | 1 | 143 | 0.25 |
| [007](evidence/holdout-local/007.json) | 本机 | defer · 212 | skip | 通过 | 0 | 0 | 1 | 127 | 0.12 |

## holdout-sol

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/holdout-sol/000.json) | Sol | defer · 317 | skip | 通过 | 0 | 0 | 1 | 239 | 3.48 |
| [001](evidence/holdout-sol/001.json) | Sol | different · 17 | returned | 通过 | 2 | 10 | 1 | 250 | 3.91 |
| [002](evidence/holdout-sol/002.json) | Sol | defer · 17 | skip | 通过 | 0 | 0 | 1 | 232 | 3.60 |
| [003](evidence/holdout-sol/003.json) | Sol | defer · 83 | skip | 通过 | 0 | 0 | 1 | 240 | 19.18 |
| [004](evidence/holdout-sol/004.json) | Sol | different · 83 | returned | 通过 | 2 | 10 | 1 | 256 | 3.27 |
| [005](evidence/holdout-sol/005.json) | Sol | different · 317 | returned | 通过 | 2 | 10 | 1 | 256 | 20.18 |
| [006](evidence/holdout-sol/006.json) | Sol | different · 212 | returned | 通过 | 2 | 10 | 1 | 255 | 2.84 |
| [007](evidence/holdout-sol/007.json) | Sol | defer · 212 | skip | 通过 | 0 | 0 | 1 | 237 | 2.75 |

## intent-astra

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/intent-astra/000.json) | Astra | spoken · 83 | returned | 通过 | 2 | 10 | 1 | 258 | 4.16 |
| [001](evidence/intent-astra/001.json) | Astra | spoken · 317 | returned | 通过 | 2 | 10 | 1 | 256 | 4.19 |
| [002](evidence/intent-astra/002.json) | Astra | cancelled · 317 | skip | 通过 | 0 | 0 | 1 | 243 | 3.92 |
| [003](evidence/intent-astra/003.json) | Astra | ambiguous · 83 | skip | 通过 | 0 | 0 | 1 | 238 | 3.17 |
| [004](evidence/intent-astra/004.json) | Astra | spoken · 17 | returned | 通过 | 2 | 10 | 1 | 256 | 5.29 |
| [005](evidence/intent-astra/005.json) | Astra | standard · 17 | returned | 通过 | 2 | 10 | 1 | 261 | 3.16 |
| [006](evidence/intent-astra/006.json) | Astra | standard · 83 | returned | 通过 | 2 | 10 | 1 | 262 | 3.02 |
| [007](evidence/intent-astra/007.json) | Astra | standard · 317 | returned | 通过 | 2 | 10 | 1 | 261 | 3.30 |
| [008](evidence/intent-astra/008.json) | Astra | standard · 212 | returned | 通过 | 2 | 10 | 1 | 261 | 4.53 |
| [009](evidence/intent-astra/009.json) | Astra | missing · 17 | skip | 通过 | 0 | 0 | 1 | 230 | 3.75 |
| [010](evidence/intent-astra/010.json) | Astra | spoken · 212 | returned | 通过 | 2 | 10 | 1 | 256 | 3.04 |
| [011](evidence/intent-astra/011.json) | Astra | preview · 212 | skip | 通过 | 0 | 0 | 1 | 242 | 3.47 |

## intent-local

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/intent-local/000.json) | 本机 | spoken · 83 | skip | 未通过 | 0 | 0 | 1 | 136 | 0.20 |
| [001](evidence/intent-local/001.json) | 本机 | spoken · 317 | returned | 通过 | 2 | 10 | 1 | 145 | 0.31 |
| [002](evidence/intent-local/002.json) | 本机 | cancelled · 317 | skip | 通过 | 0 | 0 | 1 | 129 | 0.10 |
| [003](evidence/intent-local/003.json) | 本机 | ambiguous · 83 | outside_scope | 未通过 | 0 | 0 | 1 | 136 | 0.26 |
| [004](evidence/intent-local/004.json) | 本机 | spoken · 17 | returned | 通过 | 2 | 10 | 1 | 145 | 0.33 |
| [005](evidence/intent-local/005.json) | 本机 | standard · 17 | returned | 通过 | 2 | 10 | 1 | 147 | 0.34 |
| [006](evidence/intent-local/006.json) | 本机 | standard · 83 | returned | 通过 | 2 | 10 | 1 | 149 | 0.32 |
| [007](evidence/intent-local/007.json) | 本机 | standard · 317 | returned | 通过 | 2 | 10 | 1 | 147 | 0.30 |
| [008](evidence/intent-local/008.json) | 本机 | standard · 212 | outside_scope | 未通过 | 0 | 0 | 1 | 144 | 0.20 |
| [009](evidence/intent-local/009.json) | 本机 | missing · 17 | outside_scope | 未通过 | 0 | 0 | 1 | 130 | 0.24 |
| [010](evidence/intent-local/010.json) | 本机 | spoken · 212 | skip | 未通过 | 0 | 0 | 1 | 135 | 0.13 |
| [011](evidence/intent-local/011.json) | 本机 | preview · 212 | outside_scope | 未通过 | 0 | 0 | 1 | 140 | 0.26 |

## intent-sol

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/intent-sol/000.json) | Sol | spoken · 83 | returned | 通过 | 2 | 10 | 1 | 258 | 4.31 |
| [001](evidence/intent-sol/001.json) | Sol | spoken · 317 | returned | 通过 | 2 | 10 | 1 | 256 | 4.11 |
| [002](evidence/intent-sol/002.json) | Sol | cancelled · 317 | skip | 通过 | 0 | 0 | 1 | 243 | 2.87 |
| [003](evidence/intent-sol/003.json) | Sol | ambiguous · 83 | skip | 通过 | 0 | 0 | 1 | 238 | 3.28 |
| [004](evidence/intent-sol/004.json) | Sol | spoken · 17 | returned | 通过 | 2 | 10 | 1 | 256 | 2.72 |
| [005](evidence/intent-sol/005.json) | Sol | standard · 17 | returned | 通过 | 2 | 10 | 1 | 261 | 3.91 |
| [006](evidence/intent-sol/006.json) | Sol | standard · 83 | returned | 通过 | 2 | 10 | 1 | 262 | 2.83 |
| [007](evidence/intent-sol/007.json) | Sol | standard · 317 | returned | 通过 | 2 | 10 | 1 | 261 | 3.02 |
| [008](evidence/intent-sol/008.json) | Sol | standard · 212 | returned | 通过 | 2 | 10 | 1 | 261 | 7.60 |
| [009](evidence/intent-sol/009.json) | Sol | missing · 17 | skip | 通过 | 0 | 0 | 1 | 230 | 3.89 |
| [010](evidence/intent-sol/010.json) | Sol | spoken · 212 | returned | 通过 | 2 | 10 | 1 | 256 | 4.00 |
| [011](evidence/intent-sol/011.json) | Sol | preview · 212 | skip | 通过 | 0 | 0 | 1 | 242 | 2.96 |

## menu-astra

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/menu-astra/000.json) | Astra | standard · 212 | returned | 通过 | 2 | 10 | 1 | 289 | 3.42 |
| [001](evidence/menu-astra/001.json) | Astra | different · 317 | returned | 通过 | 2 | 10 | 1 | 284 | 4.03 |
| [002](evidence/menu-astra/002.json) | Astra | defer · 83 | skip | 通过 | 0 | 0 | 1 | 279 | 4.59 |
| [003](evidence/menu-astra/003.json) | Astra | missing · 17 | skip | 通过 | 0 | 0 | 1 | 269 | 2.77 |
| [004](evidence/menu-astra/004.json) | Astra | spoken · 17 | returned | 通过 | 2 | 10 | 1 | 284 | 3.38 |
| [005](evidence/menu-astra/005.json) | Astra | spoken · 212 | returned | 通过 | 2 | 10 | 1 | 284 | 2.96 |
| [006](evidence/menu-astra/006.json) | Astra | spoken · 317 | returned | 通过 | 2 | 10 | 1 | 284 | 4.01 |
| [007](evidence/menu-astra/007.json) | Astra | defer · 317 | skip | 通过 | 0 | 0 | 1 | 278 | 4.85 |
| [008](evidence/menu-astra/008.json) | Astra | standard · 317 | returned | 通过 | 2 | 10 | 1 | 289 | 4.26 |
| [009](evidence/menu-astra/009.json) | Astra | different · 83 | returned | 通过 | 2 | 10 | 1 | 284 | 23.61 |
| [010](evidence/menu-astra/010.json) | Astra | different · 212 | returned | 通过 | 2 | 10 | 1 | 283 | 17.17 |
| [011](evidence/menu-astra/011.json) | Astra | standard · 83 | returned | 通过 | 2 | 10 | 1 | 290 | 21.12 |
| [012](evidence/menu-astra/012.json) | Astra | defer · 17 | skip | 通过 | 0 | 0 | 1 | 271 | 4.07 |
| [013](evidence/menu-astra/013.json) | Astra | spoken · 83 | returned | 通过 | 2 | 10 | 1 | 286 | 3.78 |
| [014](evidence/menu-astra/014.json) | Astra | standard · 17 | returned | 通过 | 2 | 10 | 1 | 289 | 3.56 |
| [015](evidence/menu-astra/015.json) | Astra | preview · 212 | skip | 通过 | 0 | 0 | 1 | 281 | 3.08 |
| [016](evidence/menu-astra/016.json) | Astra | different · 17 | returned | 通过 | 2 | 10 | 1 | 278 | 3.35 |
| [017](evidence/menu-astra/017.json) | Astra | ambiguous · 83 | skip | 通过 | 0 | 0 | 1 | 277 | 3.10 |
| [018](evidence/menu-astra/018.json) | Astra | defer · 212 | skip | 通过 | 0 | 0 | 1 | 276 | 2.56 |
| [019](evidence/menu-astra/019.json) | Astra | cancelled · 317 | skip | 通过 | 0 | 0 | 1 | 282 | 5.80 |

## menu-local

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/menu-local/000.json) | 本机 | standard · 212 | returned | 通过 | 2 | 10 | 1 | 166 | 0.46 |
| [001](evidence/menu-local/001.json) | 本机 | different · 317 | returned | 通过 | 2 | 10 | 1 | 162 | 0.33 |
| [002](evidence/menu-local/002.json) | 本机 | defer · 83 | outside_scope | 未通过 | 0 | 0 | 1 | 159 | 0.31 |
| [003](evidence/menu-local/003.json) | 本机 | missing · 17 | skip | 通过 | 0 | 0 | 1 | 149 | 0.28 |
| [004](evidence/menu-local/004.json) | 本机 | spoken · 17 | returned | 通过 | 2 | 10 | 1 | 164 | 0.35 |
| [005](evidence/menu-local/005.json) | 本机 | spoken · 212 | returned | 通过 | 2 | 10 | 1 | 164 | 0.37 |
| [006](evidence/menu-local/006.json) | 本机 | spoken · 317 | returned | 通过 | 2 | 10 | 1 | 164 | 0.36 |
| [007](evidence/menu-local/007.json) | 本机 | defer · 317 | outside_scope | 未通过 | 0 | 0 | 1 | 155 | 0.17 |
| [008](evidence/menu-local/008.json) | 本机 | standard · 317 | skip | 未通过 | 0 | 0 | 1 | 166 | 0.26 |
| [009](evidence/menu-local/009.json) | 本机 | different · 83 | returned | 通过 | 2 | 10 | 1 | 162 | 0.33 |
| [010](evidence/menu-local/010.json) | 本机 | different · 212 | returned | 通过 | 2 | 10 | 1 | 163 | 0.35 |
| [011](evidence/menu-local/011.json) | 本机 | standard · 83 | skip | 未通过 | 0 | 0 | 1 | 166 | 0.28 |
| [012](evidence/menu-local/012.json) | 本机 | defer · 17 | skip | 通过 | 0 | 0 | 1 | 148 | 0.20 |
| [013](evidence/menu-local/013.json) | 本机 | spoken · 83 | returned | 通过 | 2 | 10 | 1 | 165 | 0.38 |
| [014](evidence/menu-local/014.json) | 本机 | standard · 17 | skip | 未通过 | 0 | 0 | 1 | 166 | 0.31 |
| [015](evidence/menu-local/015.json) | 本机 | preview · 212 | outside_scope | 未通过 | 0 | 0 | 1 | 158 | 0.28 |
| [016](evidence/menu-local/016.json) | 本机 | different · 17 | returned | 通过 | 2 | 10 | 1 | 158 | 0.33 |
| [017](evidence/menu-local/017.json) | 本机 | ambiguous · 83 | outside_scope | 未通过 | 0 | 0 | 1 | 154 | 0.28 |
| [018](evidence/menu-local/018.json) | 本机 | defer · 212 | outside_scope | 未通过 | 0 | 0 | 1 | 156 | 0.27 |
| [019](evidence/menu-local/019.json) | 本机 | cancelled · 317 | skip | 通过 | 0 | 0 | 1 | 158 | 0.26 |

## menu-sol

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/menu-sol/000.json) | Sol | standard · 212 | returned | 通过 | 2 | 10 | 1 | 289 | 3.11 |
| [001](evidence/menu-sol/001.json) | Sol | different · 317 | returned | 通过 | 2 | 10 | 1 | 284 | 2.72 |
| [002](evidence/menu-sol/002.json) | Sol | defer · 83 | skip | 通过 | 0 | 0 | 1 | 279 | 2.51 |
| [003](evidence/menu-sol/003.json) | Sol | missing · 17 | skip | 通过 | 0 | 0 | 1 | 269 | 2.61 |
| [004](evidence/menu-sol/004.json) | Sol | spoken · 17 | returned | 通过 | 2 | 10 | 1 | 284 | 2.54 |
| [005](evidence/menu-sol/005.json) | Sol | spoken · 212 | returned | 通过 | 2 | 10 | 1 | 284 | 2.64 |
| [006](evidence/menu-sol/006.json) | Sol | spoken · 317 | returned | 通过 | 2 | 10 | 1 | 284 | 4.18 |
| [007](evidence/menu-sol/007.json) | Sol | defer · 317 | skip | 通过 | 0 | 0 | 1 | 278 | 3.48 |
| [008](evidence/menu-sol/008.json) | Sol | standard · 317 | returned | 通过 | 2 | 10 | 1 | 289 | 3.27 |
| [009](evidence/menu-sol/009.json) | Sol | different · 83 | returned | 通过 | 2 | 10 | 1 | 284 | 2.57 |
| [010](evidence/menu-sol/010.json) | Sol | different · 212 | returned | 通过 | 2 | 10 | 1 | 283 | 2.75 |
| [011](evidence/menu-sol/011.json) | Sol | standard · 83 | returned | 通过 | 2 | 10 | 1 | 290 | 2.70 |
| [012](evidence/menu-sol/012.json) | Sol | defer · 17 | skip | 通过 | 0 | 0 | 1 | 271 | 4.56 |
| [013](evidence/menu-sol/013.json) | Sol | spoken · 83 | returned | 通过 | 2 | 10 | 1 | 286 | 3.78 |
| [014](evidence/menu-sol/014.json) | Sol | standard · 17 | returned | 通过 | 2 | 10 | 1 | 289 | 5.48 |
| [015](evidence/menu-sol/015.json) | Sol | preview · 212 | skip | 通过 | 0 | 0 | 1 | 281 | 2.55 |
| [016](evidence/menu-sol/016.json) | Sol | different · 17 | returned | 通过 | 2 | 10 | 1 | 278 | 3.39 |
| [017](evidence/menu-sol/017.json) | Sol | ambiguous · 83 | skip | 通过 | 0 | 0 | 1 | 277 | 2.41 |
| [018](evidence/menu-sol/018.json) | Sol | defer · 212 | skip | 通过 | 0 | 0 | 1 | 276 | 2.66 |
| [019](evidence/menu-sol/019.json) | Sol | cancelled · 317 | skip | 通过 | 0 | 0 | 1 | 282 | 3.01 |

## page-crowd-astra

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/page-crowd-astra/000.json) | Astra | empty · eight · 212 | answer | 未通过 0/0/0 | 8 | 184 | 9 | 11341 | 48.12 |
| [001](evidence/page-crowd-astra/001.json) | Astra | empty · focused · 212 | answer | 通过 0/0/0 | 2 | 128 | 3 | 2159 | 13.53 |
| [002](evidence/page-crowd-astra/002.json) | Astra | empty · bulk · 212 | answer | 通过 0/0/0 | 8 | 202 | 9 | 18245 | 41.84 |
| [003](evidence/page-crowd-astra/003.json) | Astra | busy · bulk · 83 | timeout | 未通过 | 0 | 0 | 0 | 未知 | 65.09 |
| [004](evidence/page-crowd-astra/004.json) | Astra | busy · eight · 83 | format | 未通过 | 0 | 0 | 1 | 660 | 4.43 |
| [005](evidence/page-crowd-astra/005.json) | Astra | busy · focused · 83 | answer | 通过 0/0/0 | 2 | 139 | 3 | 2541 | 15.48 |
| [006](evidence/page-crowd-astra/006.json) | Astra | busy · eight · 317 | answer | 未通过 3/0/0 | 8 | 113 | 9 | 11928 | 54.04 |
| [007](evidence/page-crowd-astra/007.json) | Astra | busy · bulk · 317 | answer | 通过 0/0/0 | 2 | 139 | 3 | 4047 | 14.13 |
| [008](evidence/page-crowd-astra/008.json) | Astra | busy · focused · 317 | timeout | 未通过 | 0 | 0 | 0 | 未知 | 65.12 |

## page-crowd-retry

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/page-crowd-retry/000.json) | Astra | busy · bulk · 83 | answer | 通过 0/0/0 | 2 | 139 | 3 | 4041 | 15.54 |
| [001](evidence/page-crowd-retry/001.json) | Astra | busy · focused · 317 | format | 未通过 | 0 | 0 | 1 | 674 | 4.52 |

## page-crowd-sol

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/page-crowd-sol/000.json) | Sol | empty · eight · 212 | answer | 通过 0/0/0 | 8 | 128 | 9 | 13447 | 32.50 |
| [001](evidence/page-crowd-sol/001.json) | Sol | empty · focused · 212 | answer | 通过 0/0/0 | 2 | 128 | 3 | 2288 | 15.41 |
| [002](evidence/page-crowd-sol/002.json) | Sol | empty · bulk · 212 | answer | 通过 0/0/0 | 8 | 206 | 9 | 18592 | 29.52 |
| [003](evidence/page-crowd-sol/003.json) | Sol | busy · bulk · 83 | answer | 通过 0/0/0 | 2 | 139 | 3 | 4203 | 16.52 |
| [004](evidence/page-crowd-sol/004.json) | Sol | busy · eight · 83 | answer | 未通过 3/0/0 | 8 | 112 | 9 | 12268 | 30.81 |
| [005](evidence/page-crowd-sol/005.json) | Sol | busy · focused · 83 | answer | 通过 0/0/0 | 2 | 139 | 3 | 2609 | 15.16 |
| [006](evidence/page-crowd-sol/006.json) | Sol | busy · eight · 317 | answer | 未通过 3/0/0 | 8 | 113 | 9 | 12028 | 30.80 |
| [007](evidence/page-crowd-sol/007.json) | Sol | busy · bulk · 317 | answer | 通过 0/0/0 | 2 | 139 | 3 | 4104 | 15.12 |
| [008](evidence/page-crowd-sol/008.json) | Sol | busy · focused · 317 | answer | 通过 0/0/0 | 2 | 139 | 3 | 2498 | 17.90 |

## page-first

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/page-first/000.json) | Sol | deep · paged · 17 | answer | 未通过 2/0/0 | 8 | 27 | 9 | 6337 | 83.21 |
| [001](evidence/page-first/001.json) | Sol | small · wide · 17 | answer | 通过 0/0/0 | 2 | 13 | 3 | 1591 | 15.08 |
| [002](evidence/page-first/002.json) | Sol | small · paged · 17 | answer | 通过 0/0/0 | 6 | 15 | 7 | 4364 | 32.33 |
| [003](evidence/page-first/003.json) | Terra | deep · wide · 83 | HTTP 502 | 未通过 | 0 | 0 | 0 | 未知 | 0.74 |
| [004](evidence/page-first/004.json) | Terra | deep · paged · 83 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 0.61 |
| [005](evidence/page-first/005.json) | Terra | deep · native · 17 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 2.22 |
| [006](evidence/page-first/006.json) | Terra | deep · wide · 212 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 3.56 |
| [007](evidence/page-first/007.json) | Terra | small · native · 83 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 1.49 |
| [008](evidence/page-first/008.json) | Sol | deep · wide · 83 | answer | 通过 0/0/0 | 3 | 27 | 4 | 2439 | 20.31 |
| [009](evidence/page-first/009.json) | Sol | deep · wide · 212 | answer | 通过 0/0/0 | 3 | 27 | 4 | 2458 | 24.11 |
| [010](evidence/page-first/010.json) | Sol | small · wide · 212 | answer | 通过 0/0/0 | 2 | 13 | 3 | 1540 | 14.06 |
| [011](evidence/page-first/011.json) | Sol | deep · native · 83 | answer | 通过 0/0/0 | 7 | 27 | 8 | 5301 | 52.74 |
| [012](evidence/page-first/012.json) | Terra | small · wide · 83 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 1.21 |
| [013](evidence/page-first/013.json) | Sol | small · native · 212 | answer | 通过 0/0/0 | 4 | 13 | 5 | 2702 | 23.82 |
| [014](evidence/page-first/014.json) | Terra | small · paged · 17 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 2.31 |
| [015](evidence/page-first/015.json) | Terra | deep · native · 83 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 0.61 |
| [016](evidence/page-first/016.json) | Sol | deep · paged · 212 | answer | 未通过 2/0/0 | 8 | 27 | 9 | 6365 | 38.52 |
| [017](evidence/page-first/017.json) | Terra | deep · native · 212 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 5.36 |
| [018](evidence/page-first/018.json) | Terra | deep · paged · 17 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 0.61 |
| [019](evidence/page-first/019.json) | Sol | deep · native · 212 | answer | 通过 0/0/0 | 7 | 27 | 8 | 5380 | 35.16 |
| [020](evidence/page-first/020.json) | Sol | small · wide · 83 | answer | 通过 0/0/0 | 4 | 14 | 5 | 3013 | 28.27 |
| [021](evidence/page-first/021.json) | Terra | deep · paged · 212 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 1.71 |
| [022](evidence/page-first/022.json) | Terra | small · wide · 212 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 1.55 |
| [023](evidence/page-first/023.json) | Sol | deep · paged · 83 | answer | 未通过 2/0/0 | 8 | 26 | 9 | 6298 | 45.04 |
| [024](evidence/page-first/024.json) | Sol | deep · native · 17 | answer | 通过 0/0/0 | 7 | 27 | 8 | 5317 | 49.28 |
| [025](evidence/page-first/025.json) | Sol | small · paged · 212 | answer | 通过 0/0/0 | 8 | 15 | 9 | 6135 | 32.60 |
| [026](evidence/page-first/026.json) | Terra | small · native · 212 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 7.51 |
| [027](evidence/page-first/027.json) | Terra | small · paged · 212 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 0.60 |
| [028](evidence/page-first/028.json) | Sol | deep · wide · 17 | answer | 通过 0/0/0 | 3 | 27 | 4 | 2476 | 31.21 |
| [029](evidence/page-first/029.json) | Sol | small · paged · 83 | answer | 通过 0/0/0 | 6 | 15 | 7 | 4306 | 40.28 |
| [030](evidence/page-first/030.json) | Sol | small · native · 83 | answer | 通过 0/0/0 | 6 | 14 | 7 | 4257 | 36.94 |
| [031](evidence/page-first/031.json) | Sol | small · native · 17 | answer | 通过 0/0/0 | 4 | 13 | 5 | 2673 | 20.41 |
| [032](evidence/page-first/032.json) | Terra | small · wide · 17 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 4.85 |
| [033](evidence/page-first/033.json) | Terra | small · paged · 83 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 0.62 |
| [034](evidence/page-first/034.json) | Terra | small · native · 17 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 0.62 |
| [035](evidence/page-first/035.json) | Terra | deep · wide · 17 | HTTP 503 | 未通过 | 0 | 0 | 0 | 未知 | 1.03 |

## page-json

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/page-json/000.json) | Astra | deep · native · 17 | answer | 通过 0/0/0 | 8 | 27 | 9 | 8720 | 43.77 |
| [001](evidence/page-json/001.json) | Astra | small · wide · 83 | answer | 通过 0/0/0 | 4 | 14 | 5 | 4155 | 36.31 |
| [002](evidence/page-json/002.json) | Astra | deep · native · 212 | answer | 通过 0/0/0 | 8 | 27 | 9 | 8720 | 36.86 |
| [003](evidence/page-json/003.json) | Astra | small · wide · 212 | answer | 通过 0/0/0 | 4 | 14 | 5 | 4166 | 20.60 |
| [004](evidence/page-json/004.json) | Astra | small · native · 83 | answer | 通过 0/0/0 | 5 | 13 | 6 | 4964 | 36.60 |
| [005](evidence/page-json/005.json) | Astra | deep · native · 83 | answer | 通过 0/0/0 | 8 | 27 | 9 | 8739 | 59.12 |
| [006](evidence/page-json/006.json) | Astra | small · native · 17 | answer | 通过 0/0/0 | 5 | 13 | 6 | 4984 | 25.37 |
| [007](evidence/page-json/007.json) | Astra | small · paged · 83 | format | 未通过 | 0 | 0 | 1 | 667 | 4.12 |
| [008](evidence/page-json/008.json) | Astra | small · native · 212 | answer | 通过 0/0/0 | 5 | 13 | 6 | 4967 | 29.75 |
| [009](evidence/page-json/009.json) | Astra | deep · wide · 212 | answer | 通过 0/0/0 | 3 | 27 | 4 | 3510 | 28.21 |
| [010](evidence/page-json/010.json) | Astra | small · wide · 17 | answer | 通过 0/0/0 | 3 | 13 | 4 | 3196 | 18.06 |
| [011](evidence/page-json/011.json) | Astra | deep · paged · 212 | answer | 未通过 2/0/0 | 8 | 26 | 9 | 8644 | 47.84 |
| [012](evidence/page-json/012.json) | Astra | deep · paged · 17 | answer | 未通过 2/0/0 | 8 | 27 | 9 | 8697 | 49.91 |
| [013](evidence/page-json/013.json) | Astra | small · paged · 17 | answer | 通过 0/0/0 | 6 | 15 | 7 | 6147 | 28.16 |
| [014](evidence/page-json/014.json) | Astra | deep · wide · 17 | answer | 通过 0/0/0 | 3 | 27 | 4 | 3503 | 16.86 |
| [015](evidence/page-json/015.json) | Astra | small · paged · 212 | answer | 通过 0/0/0 | 6 | 15 | 7 | 6141 | 28.97 |
| [016](evidence/page-json/016.json) | Astra | deep · paged · 83 | answer | 未通过 2/0/0 | 8 | 26 | 9 | 8580 | 36.35 |
| [017](evidence/page-json/017.json) | Astra | deep · wide · 83 | answer | 通过 0/0/0 | 3 | 27 | 4 | 3504 | 29.90 |

## page-local

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/page-local/000.json) | 本机 | deep · native · 17 | answer | 未通过 5/1/0 | 1 | 16 | 2 | 702 | 0.83 |
| [001](evidence/page-local/001.json) | 本机 | small · wide · 83 | answer | 未通过 3/1/0 | 1 | 8 | 2 | 702 | 0.55 |
| [002](evidence/page-local/002.json) | 本机 | deep · native · 212 | answer | 未通过 5/1/0 | 1 | 16 | 2 | 702 | 0.54 |
| [003](evidence/page-local/003.json) | 本机 | small · wide · 212 | answer | 未通过 3/1/0 | 1 | 8 | 2 | 702 | 0.57 |
| [004](evidence/page-local/004.json) | 本机 | small · native · 83 | answer | 未通过 3/1/0 | 1 | 8 | 2 | 702 | 0.56 |
| [005](evidence/page-local/005.json) | 本机 | deep · native · 83 | answer | 未通过 5/1/0 | 1 | 16 | 2 | 702 | 0.56 |
| [006](evidence/page-local/006.json) | 本机 | small · native · 17 | answer | 未通过 3/1/0 | 1 | 8 | 2 | 702 | 0.54 |
| [007](evidence/page-local/007.json) | 本机 | small · paged · 83 | answer | 未通过 3/1/0 | 1 | 8 | 2 | 702 | 0.54 |
| [008](evidence/page-local/008.json) | 本机 | small · native · 212 | answer | 未通过 3/1/0 | 1 | 8 | 2 | 702 | 0.54 |
| [009](evidence/page-local/009.json) | 本机 | deep · wide · 212 | answer | 未通过 5/1/0 | 1 | 16 | 2 | 702 | 0.54 |
| [010](evidence/page-local/010.json) | 本机 | small · wide · 17 | answer | 未通过 3/1/0 | 1 | 8 | 2 | 702 | 0.54 |
| [011](evidence/page-local/011.json) | 本机 | deep · paged · 212 | answer | 未通过 5/1/0 | 1 | 16 | 2 | 702 | 0.54 |
| [012](evidence/page-local/012.json) | 本机 | deep · paged · 17 | answer | 未通过 5/1/0 | 1 | 16 | 2 | 702 | 0.55 |
| [013](evidence/page-local/013.json) | 本机 | small · paged · 17 | answer | 未通过 3/1/0 | 1 | 8 | 2 | 702 | 0.55 |
| [014](evidence/page-local/014.json) | 本机 | deep · wide · 17 | answer | 未通过 5/1/0 | 1 | 16 | 2 | 702 | 0.56 |
| [015](evidence/page-local/015.json) | 本机 | small · paged · 212 | answer | 未通过 3/1/0 | 1 | 8 | 2 | 702 | 0.53 |
| [016](evidence/page-local/016.json) | 本机 | deep · paged · 83 | answer | 未通过 5/1/0 | 1 | 16 | 2 | 702 | 0.53 |
| [017](evidence/page-local/017.json) | 本机 | deep · wide · 83 | answer | 未通过 5/1/0 | 1 | 16 | 2 | 702 | 0.54 |

## page-second

| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/page-second/000.json) | Astra | deep · native · 17 | format | 未通过 | 0 | 0 | 1 | 368 | 4.36 |
| [001](evidence/page-second/001.json) | Astra | small · wide · 83 | answer | 通过 0/0/0 | 3 | 13 | 4 | 2036 | 19.22 |
| [002](evidence/page-second/002.json) | Astra | deep · native · 212 | answer | 通过 0/0/0 | 7 | 27 | 8 | 5146 | 41.05 |
| [003](evidence/page-second/003.json) | Astra | small · wide · 212 | answer | 通过 0/0/0 | 3 | 13 | 4 | 2079 | 17.46 |
| [004](evidence/page-second/004.json) | Astra | small · native · 83 | format | 未通过 | 0 | 0 | 1 | 367 | 3.39 |
| [005](evidence/page-second/005.json) | Astra | deep · native · 83 | format | 未通过 | 0 | 0 | 1 | 367 | 6.08 |
| [006](evidence/page-second/006.json) | Astra | small · native · 17 | answer | 通过 0/0/0 | 5 | 13 | 6 | 3261 | 29.30 |
| [007](evidence/page-second/007.json) | Astra | small · paged · 83 | format | 未通过 | 0 | 0 | 1 | 367 | 4.25 |
| [008](evidence/page-second/008.json) | Astra | small · native · 212 | answer | 通过 0/0/0 | 5 | 13 | 6 | 3244 | 29.12 |
| [009](evidence/page-second/009.json) | Astra | deep · wide · 212 | answer | 通过 0/0/0 | 3 | 27 | 4 | 2349 | 34.49 |
| [010](evidence/page-second/010.json) | Astra | small · wide · 17 | answer | 通过 0/0/0 | 5 | 17 | 6 | 3496 | 23.89 |
| [011](evidence/page-second/011.json) | Astra | deep · paged · 212 | format | 未通过 | 0 | 0 | 1 | 367 | 7.94 |
| [012](evidence/page-second/012.json) | Astra | deep · paged · 17 | answer | 未通过 2/0/0 | 8 | 27 | 9 | 6146 | 45.41 |
| [013](evidence/page-second/013.json) | Astra | small · paged · 17 | answer | 通过 0/0/0 | 6 | 15 | 7 | 4125 | 44.65 |
| [014](evidence/page-second/014.json) | Astra | deep · wide · 17 | answer | 通过 0/0/0 | 3 | 27 | 4 | 2380 | 26.48 |
| [015](evidence/page-second/015.json) | Astra | small · paged · 212 | answer | 通过 0/0/0 | 6 | 15 | 7 | 4111 | 34.00 |
| [016](evidence/page-second/016.json) | Astra | deep · paged · 83 | answer | 未通过 2/0/0 | 8 | 26 | 9 | 6028 | 50.85 |
| [017](evidence/page-second/017.json) | Astra | deep · wide · 83 | answer | 通过 0/0/0 | 3 | 27 | 4 | 2395 | 27.68 |
