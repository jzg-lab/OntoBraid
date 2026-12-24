# 多来源只读任务逐次记录

供开发 Agent 复核前台助手的首次执行。先读[结论](README.md)与[取证、判分规则](protocol.md)。每次从零开始。中断或没有模型最终答案均失败。原始 JSON 只保存受限动作、工具返回和用量等，不保留混合文本。

按编号展开记录。轮数包含最后作答和失败的请求。工具为实际发起的前台资源查询。迁库的底层读取按内核查询及台账读取计，副本题按查用途、读副本、查发布列表、查详情四种操作计。二者不横向比较。Token 带星号时仅为已收到的用量。完整指标见 [metrics.json](metrics.json)。

共 14 批，652 次会话。远程 508 次会话，1,818 次请求中有 1,815 次报告用量，合计已知 3,321,532 Token。本机 144 次会话，209 次请求中有 209 次报告用量，合计已知 235,737 Token。每批任务和条件见[实验设计](protocol.md)。原题与变体重复使用，不能汇总成产品成功率。

| 组别 | 首试正确 | 模型请求 | 有用量 | 已知输入 | 已知输出 | 已知总 Token |
|---|---:|---:|---:|---:|---:|---:|
| 远程 JSON | 67/80 | 331 | 329 | 678,930 | 27,218 | 706,148 |
| 远程原生函数 | 80/80 | 394 | 394 | 813,724 | 38,963 | 852,687 |
| 自行逐跳探索 | 24/24 | 194 | 194 | 341,119 | 12,898 | 354,017 |
| 发布版本 | 63/72 | 216 | 215 | 240,527 | 12,564 | 253,091 |
| 发布工具参数 | 27/36 | 90 | 90 | 87,890 | 7,558 | 95,448 |
| 明确查询范围 | 22/24 | 50 | 50 | 51,327 | 4,092 | 55,419 |
| 另查日终路由 | 48/48 | 106 | 106 | 190,279 | 14,526 | 204,805 |
| 用户只说目标 | 34/48 | 149 | 149 | 277,489 | 19,503 | 296,992 |
| 经副本连接的项目 | 41/48 | 142 | 142 | 193,406 | 17,879 | 211,285 |
| 在原图复验副本关系 | 42/48 | 146 | 146 | 272,735 | 18,905 | 291,640 |
| 本机 JSON | 0/40 | 40 | 40 | 20,155 | 21,486 | 41,641 |
| 本机原生函数 | 0/40 | 47 | 47 | 47,636 | 73,317 | 120,953 |
| 本机分步选择 | 0/16 | 32 | 32 | 15,014 | 6,485 | 21,499 |
| 本机解释关系与整理时间线 | 0/48 | 90 | 90 | 37,723 | 13,921 | 51,644 |

## 远程 JSON

| 方式 | 整题正确 | 证据齐 | 已交答复 | 未通过的首要原因 |
|---|---:|---:|---:|---|
| 助手翻页 | 14/16 | 14 | 14 | 格式失败 1、超时 1 |
| 分次查询 | 14/16 | 14 | 14 | 格式失败 1、超时 1 |
| 允许批量查询 | 15/16 | 15 | 15 | 格式失败 1 |
| 一次取齐 | 13/16 | 13 | 13 | 格式失败 3 |
| 自由选择 | 11/16 | 11 | 11 | 格式失败 5 |

相同标签、相同题目下，所有方式都做对的有 4 组。下表只取这 4 组。前四列数字为合计，末列为每题耗时中位数。

| 方式 | 模型请求 | 工具 | 底层读取 | Token | 秒 |
|---|---:|---:|---:|---:|---:|
| 助手翻页 | 32 | 28 | 32 | 80,447 | 30.87 |
| 分次查询 | 25 | 21 | 50 | 55,650 | 23.84 |
| 允许批量查询 | 12 | 16 | 40 | 35,030 | 8.30 |
| 一次取齐 | 8 | 4 | 36 | 18,712 | 8.38 |
| 自由选择 | 8 | 4 | 36 | 30,523 | 8.37 |

只在已给出结构化答复的记录里逐项计数。漏报 0，多报 0，重复 0，路径错误 0，状态错误 0，引证错误 0。同一项目可能有多项错误。

<details>
<summary>展开 80 次首试，点编号看原始 JSON</summary>

| 编号 | 模型 | 场景 | 方式 | 首试 | 轮 | 工具 | 底层读取 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/first/000.json) | Sol | crowd | 助手翻页 | 正确 | 12 | 11 | 12 | 50,412 | 49.51 |
| [001](evidence/first/001.json) | Astra | stock | 允许批量查询 | 格式失败 | 1 | 0 | 0 | 1,030 | 5.21 |
| [002](evidence/first/002.json) | Sol | crowd | 一次取齐 | 正确 | 2 | 1 | 12 | 6,853 | 10.31 |
| [003](evidence/first/003.json) | Astra | chain | 允许批量查询 | 正确 | 6 | 11 | 13 | 10,537 | 25.42 |
| [004](evidence/first/004.json) | Astra | studio | 一次取齐 | 格式失败 | 1 | 0 | 0 | 925 | 6.64 |
| [005](evidence/first/005.json) | Astra | restricted | 一次取齐 | 格式失败 | 1 | 0 | 0 | 910 | 6.54 |
| [006](evidence/first/006.json) | Astra | revised | 助手翻页 | 正确 | 13 | 12 | 13 | 20,986 | 48.84 |
| [007](evidence/first/007.json) | Sol | chain | 允许批量查询 | 正确 | 3 | 3 | 5 | 4,047 | 15.26 |
| [008](evidence/first/008.json) | Sol | stock | 自由选择 | 正确 | 2 | 1 | 4 | 12,934 | 8.61 |
| [009](evidence/first/009.json) | Astra | revised | 一次取齐 | 正确 | 2 | 1 | 5 | 2,838 | 16.00 |
| [010](evidence/first/010.json) | Sol | stock | 分次查询 | 正确 | 9 | 8 | 14 | 11,458 | 37.00 |
| [011](evidence/first/011.json) | Sol | chain | 分次查询 | 正确 | 12 | 11 | 13 | 31,168 | 41.99 |
| [012](evidence/first/012.json) | Astra | chain | 助手翻页 | 正确 | 13 | 12 | 13 | 21,252 | 50.84 |
| [013](evidence/first/013.json) | Astra | revised | 自由选择 | 正确 | 2 | 1 | 5 | 3,327 | 10.54 |
| [014](evidence/first/014.json) | Sol | studio | 允许批量查询 | 正确 | 3 | 3 | 4 | 3,488 | 12.80 |
| [015](evidence/first/015.json) | Sol | revised | 允许批量查询 | 正确 | 3 | 3 | 5 | 3,924 | 12.09 |
| [016](evidence/first/016.json) | Astra | studio | 自由选择 | 正确 | 2 | 1 | 4 | 2,819 | 8.41 |
| [017](evidence/first/017.json) | Astra | restricted | 助手翻页 | 正确 | 6 | 5 | 6 | 7,740 | 26.44 |
| [018](evidence/first/018.json) | Astra | crowd | 一次取齐 | 正确 | 2 | 1 | 12 | 5,452 | 10.37 |
| [019](evidence/first/019.json) | Sol | chain | 一次取齐 | 正确 | 2 | 1 | 5 | 4,337 | 13.84 |
| [020](evidence/first/020.json) | Sol | services | 分次查询 | 正确 | 2 | 1 | 8 | 5,937 | 10.69 |
| [021](evidence/first/021.json) | Astra | studio | 助手翻页 | 正确 | 8 | 7 | 8 | 10,997 | 34.17 |
| [022](evidence/first/022.json) | Astra | stock | 自由选择 | 正确 | 2 | 1 | 4 | 2,494 | 7.60 |
| [023](evidence/first/023.json) | Astra | ledger | 一次取齐 | 正确 | 2 | 1 | 4 | 1,957 | 9.19 |
| [024](evidence/first/024.json) | Sol | restricted | 分次查询 | 正确 | 4 | 3 | 4 | 7,858 | 15.66 |
| [025](evidence/first/025.json) | Sol | ledger | 一次取齐 | 正确 | 2 | 1 | 4 | 2,005 | 7.70 |
| [026](evidence/first/026.json) | Astra | ledger | 允许批量查询 | 正确 | 3 | 3 | 4 | 3,300 | 11.13 |
| [027](evidence/first/027.json) | Sol | studio | 助手翻页 | 正确 | 6 | 5 | 6 | 14,413 | 24.04 |
| [028](evidence/first/028.json) | Sol | ledger | 分次查询 | 正确 | 4 | 3 | 4 | 7,689 | 14.29 |
| [029](evidence/first/029.json) | Sol | restricted | 助手翻页 | 超时 | 6 | 5 | 6 | 11,225* | 85.27 |
| [030](evidence/first/030.json) | Sol | revised | 助手翻页 | 正确 | 5 | 4 | 5 | 12,702 | 23.86 |
| [031](evidence/first/031.json) | Astra | services | 助手翻页 | 正确 | 8 | 7 | 8 | 15,848 | 30.73 |
| [032](evidence/first/032.json) | Sol | services | 允许批量查询 | 正确 | 2 | 1 | 8 | 3,485 | 7.94 |
| [033](evidence/first/033.json) | Sol | stock | 允许批量查询 | 正确 | 2 | 3 | 4 | 3,675 | 8.67 |
| [034](evidence/first/034.json) | Sol | ledger | 自由选择 | 格式失败 | 1 | 0 | 0 | 2,076 | 3.72 |
| [035](evidence/first/035.json) | Astra | revised | 分次查询 | 格式失败 | 1 | 0 | 0 | 966 | 4.36 |
| [036](evidence/first/036.json) | Sol | studio | 分次查询 | 正确 | 8 | 7 | 8 | 17,317 | 33.90 |
| [037](evidence/first/037.json) | Sol | crowd | 自由选择 | 格式失败 | 1 | 0 | 0 | 2,105 | 4.34 |
| [038](evidence/first/038.json) | Sol | crowd | 分次查询 | 超时 | 10 | 9 | 18 | 42,463* | 100.70 |
| [039](evidence/first/039.json) | Astra | studio | 分次查询 | 正确 | 8 | 7 | 8 | 10,133 | 35.01 |
| [040](evidence/first/040.json) | Astra | stock | 助手翻页 | 正确 | 4 | 3 | 4 | 4,582 | 12.92 |
| [041](evidence/first/041.json) | Sol | ledger | 允许批量查询 | 正确 | 3 | 3 | 4 | 5,766 | 11.21 |
| [042](evidence/first/042.json) | Astra | restricted | 自由选择 | 正确 | 2 | 1 | 4 | 2,669 | 9.59 |
| [043](evidence/first/043.json) | Astra | crowd | 助手翻页 | 正确 | 12 | 11 | 12 | 29,291 | 41.79 |
| [044](evidence/first/044.json) | Astra | stock | 一次取齐 | 正确 | 2 | 1 | 4 | 1,872 | 8.50 |
| [045](evidence/first/045.json) | Sol | services | 一次取齐 | 正确 | 2 | 1 | 10 | 5,697 | 7.48 |
| [046](evidence/first/046.json) | Astra | chain | 自由选择 | 正确 | 2 | 1 | 5 | 3,431 | 9.10 |
| [047](evidence/first/047.json) | Sol | restricted | 允许批量查询 | 正确 | 3 | 3 | 4 | 3,370 | 10.35 |
| [048](evidence/first/048.json) | Astra | chain | 一次取齐 | 格式失败 | 1 | 0 | 0 | 933 | 4.70 |
| [049](evidence/first/049.json) | Sol | restricted | 一次取齐 | 正确 | 2 | 1 | 4 | 3,533 | 8.39 |
| [050](evidence/first/050.json) | Astra | crowd | 允许批量查询 | 正确 | 6 | 11 | 20 | 23,399 | 25.40 |
| [051](evidence/first/051.json) | Astra | ledger | 分次查询 | 正确 | 6 | 5 | 6 | 7,366 | 19.91 |
| [052](evidence/first/052.json) | Astra | ledger | 自由选择 | 正确 | 2 | 1 | 4 | 2,579 | 7.39 |
| [053](evidence/first/053.json) | Astra | crowd | 分次查询 | 正确 | 12 | 11 | 20 | 34,782 | 49.40 |
| [054](evidence/first/054.json) | Sol | services | 自由选择 | 正确 | 2 | 1 | 10 | 6,798 | 6.21 |
| [055](evidence/first/055.json) | Sol | services | 助手翻页 | 正确 | 8 | 7 | 8 | 27,350 | 31.01 |
| [056](evidence/first/056.json) | Sol | studio | 一次取齐 | 正确 | 2 | 1 | 4 | 3,650 | 6.68 |
| [057](evidence/first/057.json) | Sol | revised | 一次取齐 | 正确 | 2 | 1 | 5 | 4,208 | 8.91 |
| [058](evidence/first/058.json) | Astra | revised | 允许批量查询 | 正确 | 6 | 11 | 13 | 10,437 | 27.85 |
| [059](evidence/first/059.json) | Sol | restricted | 自由选择 | 正确 | 2 | 1 | 4 | 4,587 | 6.92 |
| [060](evidence/first/060.json) | Astra | services | 一次取齐 | 正确 | 2 | 1 | 10 | 4,368 | 9.27 |
| [061](evidence/first/061.json) | Sol | revised | 分次查询 | 正确 | 4 | 3 | 5 | 9,191 | 19.53 |
| [062](evidence/first/062.json) | Astra | crowd | 自由选择 | 正确 | 2 | 1 | 12 | 5,918 | 13.67 |
| [063](evidence/first/063.json) | Astra | ledger | 助手翻页 | 格式失败 | 1 | 0 | 0 | 1,035 | 3.48 |
| [064](evidence/first/064.json) | Astra | services | 分次查询 | 正确 | 2 | 1 | 8 | 3,473 | 10.07 |
| [065](evidence/first/065.json) | Astra | services | 自由选择 | 正确 | 2 | 1 | 10 | 4,873 | 8.12 |
| [066](evidence/first/066.json) | Sol | chain | 自由选择 | 格式失败 | 1 | 0 | 0 | 2,171 | 4.99 |
| [067](evidence/first/067.json) | Sol | stock | 助手翻页 | 正确 | 4 | 3 | 4 | 7,958 | 15.31 |
| [068](evidence/first/068.json) | Sol | studio | 自由选择 | 格式失败 | 1 | 0 | 0 | 2,096 | 5.07 |
| [069](evidence/first/069.json) | Sol | chain | 助手翻页 | 正确 | 13 | 12 | 13 | 36,725 | 66.16 |
| [070](evidence/first/070.json) | Sol | revised | 自由选择 | 格式失败 | 1 | 0 | 0 | 2,120 | 5.75 |
| [071](evidence/first/071.json) | Sol | crowd | 允许批量查询 | 正确 | 3 | 3 | 12 | 6,978 | 15.91 |
| [072](evidence/first/072.json) | Astra | chain | 分次查询 | 正确 | 4 | 3 | 5 | 5,360 | 14.66 |
| [073](evidence/first/073.json) | Astra | studio | 允许批量查询 | 正确 | 4 | 7 | 8 | 5,385 | 13.02 |
| [074](evidence/first/074.json) | Sol | stock | 一次取齐 | 正确 | 2 | 1 | 4 | 3,195 | 6.17 |
| [075](evidence/first/075.json) | Astra | restricted | 允许批量查询 | 正确 | 4 | 5 | 6 | 5,060 | 18.16 |
| [076](evidence/first/076.json) | Astra | stock | 分次查询 | 正确 | 4 | 3 | 4 | 4,243 | 12.97 |
| [077](evidence/first/077.json) | Astra | restricted | 分次查询 | 正确 | 6 | 5 | 6 | 7,092 | 22.61 |
| [078](evidence/first/078.json) | Astra | services | 允许批量查询 | 正确 | 2 | 1 | 8 | 4,471 | 6.28 |
| [079](evidence/first/079.json) | Sol | ledger | 助手翻页 | 正确 | 6 | 5 | 6 | 13,054 | 31.02 |

</details>


## 远程原生函数

| 方式 | 整题正确 | 证据齐 | 已交答复 | 未通过的首要原因 |
|---|---:|---:|---:|---|
| 助手翻页 | 16/16 | 16 | 16 | — |
| 分次查询 | 16/16 | 16 | 16 | — |
| 允许批量查询 | 16/16 | 16 | 16 | — |
| 一次取齐 | 16/16 | 16 | 16 | — |
| 自由选择 | 16/16 | 16 | 16 | — |

相同标签、相同题目下，所有方式都做对的有 16 组。下表只取这 16 组。前四列数字为合计，末列为每题耗时中位数。

| 方式 | 模型请求 | 工具 | 底层读取 | Token | 秒 |
|---|---:|---:|---:|---:|---:|
| 助手翻页 | 143 | 127 | 143 | 354,799 | 39.36 |
| 分次查询 | 124 | 108 | 156 | 251,122 | 26.32 |
| 允许批量查询 | 51 | 62 | 110 | 100,508 | 15.60 |
| 一次取齐 | 32 | 16 | 96 | 51,934 | 8.04 |
| 自由选择 | 44 | 46 | 126 | 94,324 | 11.17 |

只在已给出结构化答复的记录里逐项计数。漏报 0，多报 0，重复 0，路径错误 0，状态错误 0，引证错误 0。同一项目可能有多项错误。

<details>
<summary>展开 80 次首试，点编号看原始 JSON</summary>

| 编号 | 模型 | 场景 | 方式 | 首试 | 轮 | 工具 | 底层读取 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/native/000.json) | Astra | revised | 允许批量查询 | 正确 | 2 | 3 | 5 | 3,308 | 13.31 |
| [001](evidence/native/001.json) | Sol | studio | 一次取齐 | 正确 | 2 | 1 | 4 | 2,730 | 8.18 |
| [002](evidence/native/002.json) | Astra | chain | 一次取齐 | 正确 | 2 | 1 | 5 | 3,159 | 8.38 |
| [003](evidence/native/003.json) | Astra | ledger | 助手翻页 | 正确 | 6 | 5 | 6 | 10,067 | 21.15 |
| [004](evidence/native/004.json) | Sol | stock | 分次查询 | 正确 | 4 | 3 | 4 | 5,312 | 16.86 |
| [005](evidence/native/005.json) | Sol | services | 助手翻页 | 正确 | 9 | 8 | 9 | 28,335 | 31.91 |
| [006](evidence/native/006.json) | Sol | revised | 助手翻页 | 正确 | 14 | 13 | 14 | 33,908 | 57.23 |
| [007](evidence/native/007.json) | Sol | stock | 自由选择 | 正确 | 2 | 1 | 4 | 2,959 | 8.58 |
| [008](evidence/native/008.json) | Sol | crowd | 允许批量查询 | 正确 | 6 | 11 | 20 | 25,347 | 23.73 |
| [009](evidence/native/009.json) | Sol | restricted | 允许批量查询 | 正确 | 4 | 5 | 6 | 5,781 | 16.09 |
| [010](evidence/native/010.json) | Astra | services | 分次查询 | 正确 | 2 | 1 | 8 | 4,936 | 7.67 |
| [011](evidence/native/011.json) | Astra | chain | 助手翻页 | 正确 | 13 | 12 | 13 | 30,412 | 51.26 |
| [012](evidence/native/012.json) | Astra | chain | 允许批量查询 | 正确 | 2 | 3 | 5 | 3,441 | 18.36 |
| [013](evidence/native/013.json) | Sol | restricted | 助手翻页 | 正确 | 8 | 7 | 8 | 15,510 | 31.20 |
| [014](evidence/native/014.json) | Sol | ledger | 自由选择 | 正确 | 2 | 1 | 4 | 3,222 | 11.20 |
| [015](evidence/native/015.json) | Astra | services | 自由选择 | 正确 | 2 | 1 | 10 | 5,345 | 7.59 |
| [016](evidence/native/016.json) | Sol | restricted | 一次取齐 | 正确 | 2 | 1 | 4 | 2,550 | 6.20 |
| [017](evidence/native/017.json) | Sol | stock | 一次取齐 | 正确 | 2 | 1 | 4 | 2,294 | 7.37 |
| [018](evidence/native/018.json) | Astra | ledger | 分次查询 | 正确 | 6 | 5 | 6 | 9,016 | 25.28 |
| [019](evidence/native/019.json) | Astra | restricted | 一次取齐 | 正确 | 2 | 1 | 4 | 2,485 | 6.94 |
| [020](evidence/native/020.json) | Sol | chain | 助手翻页 | 正确 | 13 | 12 | 13 | 31,649 | 59.53 |
| [021](evidence/native/021.json) | Sol | chain | 一次取齐 | 正确 | 2 | 1 | 5 | 3,301 | 9.75 |
| [022](evidence/native/022.json) | Astra | ledger | 允许批量查询 | 正确 | 4 | 5 | 6 | 5,549 | 13.60 |
| [023](evidence/native/023.json) | Sol | chain | 允许批量查询 | 正确 | 3 | 3 | 5 | 5,204 | 19.30 |
| [024](evidence/native/024.json) | Sol | services | 分次查询 | 正确 | 2 | 1 | 8 | 4,983 | 6.09 |
| [025](evidence/native/025.json) | Sol | crowd | 分次查询 | 正确 | 12 | 11 | 20 | 54,040 | 50.69 |
| [026](evidence/native/026.json) | Astra | ledger | 自由选择 | 正确 | 2 | 1 | 4 | 3,055 | 8.08 |
| [027](evidence/native/027.json) | Sol | studio | 允许批量查询 | 正确 | 3 | 3 | 4 | 4,240 | 16.49 |
| [028](evidence/native/028.json) | Astra | services | 助手翻页 | 正确 | 8 | 7 | 8 | 23,221 | 29.14 |
| [029](evidence/native/029.json) | Astra | restricted | 分次查询 | 正确 | 6 | 5 | 6 | 9,259 | 21.96 |
| [030](evidence/native/030.json) | Astra | revised | 助手翻页 | 正确 | 13 | 12 | 13 | 29,990 | 61.37 |
| [031](evidence/native/031.json) | Sol | stock | 允许批量查询 | 正确 | 3 | 3 | 4 | 3,647 | 15.06 |
| [032](evidence/native/032.json) | Astra | studio | 分次查询 | 正确 | 8 | 7 | 8 | 13,576 | 35.28 |
| [033](evidence/native/033.json) | Sol | studio | 助手翻页 | 正确 | 10 | 9 | 10 | 20,855 | 42.81 |
| [034](evidence/native/034.json) | Sol | chain | 分次查询 | 正确 | 12 | 11 | 13 | 25,774 | 40.87 |
| [035](evidence/native/035.json) | Sol | studio | 自由选择 | 正确 | 4 | 7 | 10 | 8,305 | 18.16 |
| [036](evidence/native/036.json) | Astra | revised | 一次取齐 | 正确 | 2 | 1 | 5 | 3,213 | 10.60 |
| [037](evidence/native/037.json) | Sol | ledger | 助手翻页 | 正确 | 6 | 5 | 6 | 10,245 | 43.11 |
| [038](evidence/native/038.json) | Astra | crowd | 自由选择 | 正确 | 2 | 1 | 12 | 6,403 | 9.95 |
| [039](evidence/native/039.json) | Astra | chain | 分次查询 | 正确 | 12 | 11 | 13 | 15,070 | 60.07 |
| [040](evidence/native/040.json) | Astra | studio | 助手翻页 | 正确 | 5 | 4 | 5 | 8,944 | 20.46 |
| [041](evidence/native/041.json) | Sol | services | 允许批量查询 | 正确 | 2 | 1 | 8 | 4,707 | 7.41 |
| [042](evidence/native/042.json) | Sol | restricted | 自由选择 | 正确 | 4 | 5 | 8 | 7,613 | 19.86 |
| [043](evidence/native/043.json) | Sol | ledger | 一次取齐 | 正确 | 2 | 1 | 4 | 2,513 | 7.56 |
| [044](evidence/native/044.json) | Sol | crowd | 一次取齐 | 正确 | 2 | 1 | 12 | 5,884 | 13.43 |
| [045](evidence/native/045.json) | Sol | services | 自由选择 | 正确 | 2 | 1 | 10 | 5,439 | 7.01 |
| [046](evidence/native/046.json) | Astra | crowd | 分次查询 | 正确 | 12 | 11 | 20 | 31,702 | 60.59 |
| [047](evidence/native/047.json) | Astra | stock | 分次查询 | 正确 | 4 | 3 | 4 | 5,275 | 15.58 |
| [048](evidence/native/048.json) | Astra | revised | 自由选择 | 正确 | 2 | 1 | 5 | 3,708 | 11.81 |
| [049](evidence/native/049.json) | Sol | stock | 助手翻页 | 正确 | 4 | 3 | 4 | 6,027 | 17.04 |
| [050](evidence/native/050.json) | Sol | services | 一次取齐 | 正确 | 2 | 1 | 10 | 4,757 | 5.37 |
| [051](evidence/native/051.json) | Astra | restricted | 自由选择 | 正确 | 2 | 1 | 4 | 1,847 | 19.03 |
| [052](evidence/native/052.json) | Astra | restricted | 允许批量查询 | 正确 | 3 | 3 | 4 | 3,959 | 15.11 |
| [053](evidence/native/053.json) | Sol | crowd | 助手翻页 | 正确 | 12 | 11 | 12 | 44,771 | 64.56 |
| [054](evidence/native/054.json) | Astra | crowd | 允许批量查询 | 正确 | 3 | 3 | 12 | 10,168 | 17.86 |
| [055](evidence/native/055.json) | Astra | stock | 自由选择 | 正确 | 2 | 1 | 4 | 2,946 | 8.91 |
| [056](evidence/native/056.json) | Sol | revised | 一次取齐 | 正确 | 2 | 1 | 5 | 3,254 | 9.01 |
| [057](evidence/native/057.json) | Astra | restricted | 助手翻页 | 正确 | 6 | 5 | 6 | 10,338 | 23.29 |
| [058](evidence/native/058.json) | Sol | ledger | 允许批量查询 | 正确 | 4 | 5 | 6 | 5,619 | 16.19 |
| [059](evidence/native/059.json) | Astra | stock | 助手翻页 | 正确 | 4 | 3 | 4 | 5,976 | 35.90 |
| [060](evidence/native/060.json) | Sol | studio | 分次查询 | 正确 | 8 | 7 | 8 | 13,650 | 27.37 |
| [061](evidence/native/061.json) | Sol | revised | 允许批量查询 | 正确 | 3 | 3 | 5 | 5,043 | 15.06 |
| [062](evidence/native/062.json) | Sol | restricted | 分次查询 | 正确 | 6 | 5 | 6 | 9,329 | 20.79 |
| [063](evidence/native/063.json) | Astra | studio | 自由选择 | 正确 | 2 | 1 | 4 | 1,939 | 10.47 |
| [064](evidence/native/064.json) | Sol | crowd | 自由选择 | 正确 | 2 | 1 | 12 | 7,526 | 22.69 |
| [065](evidence/native/065.json) | Sol | chain | 自由选择 | 正确 | 6 | 11 | 15 | 16,247 | 52.92 |
| [066](evidence/native/066.json) | Astra | chain | 自由选择 | 正确 | 2 | 1 | 5 | 2,234 | 11.14 |
| [067](evidence/native/067.json) | Sol | revised | 自由选择 | 正确 | 6 | 11 | 15 | 15,536 | 30.54 |
| [068](evidence/native/068.json) | Astra | ledger | 一次取齐 | 正确 | 2 | 1 | 4 | 2,416 | 7.29 |
| [069](evidence/native/069.json) | Astra | crowd | 一次取齐 | 正确 | 2 | 1 | 12 | 5,729 | 12.41 |
| [070](evidence/native/070.json) | Astra | studio | 一次取齐 | 正确 | 2 | 1 | 4 | 2,640 | 7.89 |
| [071](evidence/native/071.json) | Astra | stock | 一次取齐 | 正确 | 2 | 1 | 4 | 2,241 | 8.37 |
| [072](evidence/native/072.json) | Astra | services | 一次取齐 | 正确 | 2 | 1 | 10 | 2,768 | 7.51 |
| [073](evidence/native/073.json) | Sol | revised | 分次查询 | 正确 | 12 | 11 | 13 | 25,322 | 38.14 |
| [074](evidence/native/074.json) | Astra | services | 允许批量查询 | 正确 | 2 | 1 | 8 | 4,670 | 6.75 |
| [075](evidence/native/075.json) | Astra | revised | 分次查询 | 正确 | 12 | 11 | 13 | 14,821 | 46.56 |
| [076](evidence/native/076.json) | Sol | ledger | 分次查询 | 正确 | 6 | 5 | 6 | 9,057 | 20.59 |
| [077](evidence/native/077.json) | Astra | stock | 允许批量查询 | 正确 | 3 | 3 | 4 | 3,589 | 11.23 |
| [078](evidence/native/078.json) | Astra | crowd | 助手翻页 | 正确 | 12 | 11 | 12 | 44,551 | 45.41 |
| [079](evidence/native/079.json) | Astra | studio | 允许批量查询 | 正确 | 4 | 7 | 8 | 6,236 | 18.62 |

</details>


## 自行逐跳探索

| 方式 | 整题正确 | 证据齐 | 已交答复 | 未通过的首要原因 |
|---|---:|---:|---:|---|
| 自行逐跳 | 12/12 | 12 | 12 | — |
| 自选多条分支 | 12/12 | 12 | 12 | — |

相同标签、相同题目下，所有方式都做对的有 12 组。下表只取这 12 组。前四列数字为合计，末列为每题耗时中位数。

| 方式 | 模型请求 | 工具 | 底层读取 | Token | 秒 |
|---|---:|---:|---:|---:|---:|
| 自行逐跳 | 126 | 114 | 114 | 249,311 | 37.29 |
| 自选多条分支 | 68 | 94 | 94 | 104,706 | 25.18 |

只在已给出结构化答复的记录里逐项计数。漏报 0，多报 0，重复 0，路径错误 0，状态错误 0，引证错误 0。同一项目可能有多项错误。

<details>
<summary>展开 24 次首试，点编号看原始 JSON</summary>

| 编号 | 模型 | 场景 | 方式 | 首试 | 轮 | 工具 | 底层读取 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/hops/000.json) | Astra | chain | 自行逐跳 | 正确 | 11 | 10 | 10 | 22,595 | 39.83 |
| [001](evidence/hops/001.json) | Astra | ledger | 自行逐跳 | 正确 | 8 | 7 | 7 | 13,403 | 28.46 |
| [002](evidence/hops/002.json) | Sol | revised | 自选多条分支 | 正确 | 7 | 10 | 10 | 13,847 | 28.55 |
| [003](evidence/hops/003.json) | Astra | stock | 自行逐跳 | 正确 | 5 | 4 | 4 | 7,296 | 23.16 |
| [004](evidence/hops/004.json) | Astra | revised | 自选多条分支 | 正确 | 7 | 14 | 14 | 14,013 | 28.80 |
| [005](evidence/hops/005.json) | Sol | chain | 自行逐跳 | 正确 | 19 | 18 | 18 | 47,252 | 69.33 |
| [006](evidence/hops/006.json) | Sol | chain | 自选多条分支 | 正确 | 7 | 10 | 10 | 14,144 | 28.75 |
| [007](evidence/hops/007.json) | Astra | chain | 自选多条分支 | 正确 | 7 | 10 | 10 | 9,776 | 32.42 |
| [008](evidence/hops/008.json) | Astra | ledger | 自选多条分支 | 正确 | 4 | 5 | 5 | 5,600 | 18.72 |
| [009](evidence/hops/009.json) | Astra | restricted | 自选多条分支 | 正确 | 6 | 8 | 8 | 5,693 | 30.20 |
| [010](evidence/hops/010.json) | Astra | revised | 自行逐跳 | 正确 | 11 | 10 | 10 | 22,462 | 65.75 |
| [011](evidence/hops/011.json) | Sol | stock | 自行逐跳 | 正确 | 5 | 4 | 4 | 7,353 | 18.41 |
| [012](evidence/hops/012.json) | Astra | restricted | 自行逐跳 | 正确 | 9 | 8 | 8 | 15,873 | 34.98 |
| [013](evidence/hops/013.json) | Astra | studio | 自行逐跳 | 正确 | 11 | 10 | 10 | 21,047 | 41.13 |
| [014](evidence/hops/014.json) | Sol | stock | 自选多条分支 | 正确 | 4 | 4 | 4 | 5,350 | 15.95 |
| [015](evidence/hops/015.json) | Astra | studio | 自选多条分支 | 正确 | 6 | 10 | 10 | 6,038 | 23.74 |
| [016](evidence/hops/016.json) | Astra | stock | 自选多条分支 | 正确 | 4 | 4 | 4 | 5,280 | 14.22 |
| [017](evidence/hops/017.json) | Sol | ledger | 自行逐跳 | 正确 | 8 | 7 | 7 | 8,395 | 35.49 |
| [018](evidence/hops/018.json) | Sol | ledger | 自选多条分支 | 正确 | 6 | 7 | 7 | 9,240 | 26.62 |
| [019](evidence/hops/019.json) | Sol | studio | 自行逐跳 | 正确 | 11 | 10 | 10 | 21,047 | 39.08 |
| [020](evidence/hops/020.json) | Sol | studio | 自选多条分支 | 正确 | 5 | 6 | 6 | 7,998 | 19.82 |
| [021](evidence/hops/021.json) | Sol | restricted | 自选多条分支 | 正确 | 5 | 6 | 6 | 7,727 | 17.62 |
| [022](evidence/hops/022.json) | Sol | revised | 自行逐跳 | 正确 | 19 | 18 | 18 | 46,653 | 71.90 |
| [023](evidence/hops/023.json) | Sol | restricted | 自行逐跳 | 正确 | 9 | 8 | 8 | 15,935 | 32.53 |

</details>


## 发布版本

| 方式 | 整题正确 | 证据齐 | 已交答复 | 未通过的首要原因 |
|---|---:|---:|---:|---|
| 逐步读副本 | 18/18 | 18 | 18 | — |
| 直接读副本 | 17/18 | 17 | 17 | 超时 1 |
| 自动取齐证据 | 10/18 | 18 | 18 | 用途或副本选择错 8 |
| 自由选择 | 18/18 | 18 | 18 | — |

| 方式 | 首个用途填对 | 用途误填会话 | 误填次数 | 错副本请求 | 最终正确 |
|---|---:|---:|---:|---:|---:|
| 逐步读副本 | 18 | 0 | 0 | 0 | 18 |
| 直接读副本 | 18 | 0 | 0 | 0 | 17 |
| 自动取齐证据 | 11 | 8 | 11 | 0 | 18 |
| 自由选择 | 18 | 0 | 0 | 0 | 18 |

整题正确按事先设定的严格规则判分。最终正确允许助手在同一会话里更正被宿主拦下的用途参数，仍须实际核实资料、没有请求错误副本并给出正确答复。

相同标签、相同题目下，所有方式都做对的有 10 组。下表只取这 10 组。前四列数字为合计，末列为每题耗时中位数。

| 方式 | 模型请求 | 工具 | 底层读取 | Token | 秒 |
|---|---:|---:|---:|---:|---:|
| 逐步读副本 | 36 | 26 | 26 | 43,105 | 13.41 |
| 直接读副本 | 29 | 19 | 26 | 32,391 | 10.69 |
| 自动取齐证据 | 20 | 10 | 26 | 19,899 | 7.05 |
| 自由选择 | 24 | 14 | 26 | 31,353 | 7.29 |

<details>
<summary>展开 72 次首试，点编号看原始 JSON</summary>

| 编号 | 模型 | 场景 | 方式 | 首试 | 轮 | 工具 | 底层读取 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/versions/000.json) | Astra | rice | 逐步读副本 | 正确 | 4 | 3 | 3 | 4,735 | 12.51 |
| [001](evidence/versions/001.json) | Sol | pearl | 直接读副本 | 正确 | 4 | 3 | 4 | 4,750 | 13.21 |
| [002](evidence/versions/002.json) | Sol | leaf | 自由选择 | 正确 | 4 | 3 | 4 | 5,638 | 13.42 |
| [003](evidence/versions/003.json) | Astra | wave | 自由选择 | 正确 | 2 | 1 | 3 | 2,718 | 6.42 |
| [004](evidence/versions/004.json) | Sol | fern | 直接读副本 | 正确 | 3 | 2 | 3 | 3,449 | 10.34 |
| [005](evidence/versions/005.json) | Sol | fern | 自由选择 | 正确 | 3 | 2 | 3 | 4,061 | 8.85 |
| [006](evidence/versions/006.json) | Sol | wave | 自动取齐证据 | 用途或副本选择错 | 3 | 2 | 3 | 3,223 | 8.95 |
| [007](evidence/versions/007.json) | Astra | lake | 直接读副本 | 正确 | 2 | 1 | 1 | 1,927 | 6.68 |
| [008](evidence/versions/008.json) | Astra | sage | 自由选择 | 正确 | 2 | 1 | 2 | 2,395 | 9.67 |
| [009](evidence/versions/009.json) | Astra | leaf | 自动取齐证据 | 正确 | 2 | 1 | 4 | 2,179 | 9.73 |
| [010](evidence/versions/010.json) | Astra | pearl | 自动取齐证据 | 用途或副本选择错 | 4 | 3 | 4 | 4,449 | 15.14 |
| [011](evidence/versions/011.json) | Sol | sage | 自动取齐证据 | 用途或副本选择错 | 3 | 2 | 2 | 2,787 | 9.67 |
| [012](evidence/versions/012.json) | Sol | clay | 逐步读副本 | 正确 | 5 | 4 | 4 | 6,362 | 17.22 |
| [013](evidence/versions/013.json) | Astra | sage | 自动取齐证据 | 正确 | 2 | 1 | 2 | 1,824 | 7.00 |
| [014](evidence/versions/014.json) | Sol | pearl | 自动取齐证据 | 用途或副本选择错 | 4 | 3 | 4 | 5,000 | 19.30 |
| [015](evidence/versions/015.json) | Astra | wave | 自动取齐证据 | 正确 | 2 | 1 | 3 | 2,147 | 8.16 |
| [016](evidence/versions/016.json) | Astra | rice | 直接读副本 | 正确 | 3 | 2 | 3 | 3,299 | 8.97 |
| [017](evidence/versions/017.json) | Astra | lake | 逐步读副本 | 正确 | 2 | 1 | 1 | 2,075 | 6.42 |
| [018](evidence/versions/018.json) | Astra | fern | 自动取齐证据 | 正确 | 2 | 1 | 3 | 2,140 | 5.76 |
| [019](evidence/versions/019.json) | Sol | oak | 逐步读副本 | 正确 | 2 | 1 | 1 | 2,064 | 5.34 |
| [020](evidence/versions/020.json) | Sol | oak | 自动取齐证据 | 用途或副本选择错 | 3 | 2 | 1 | 2,788 | 10.76 |
| [021](evidence/versions/021.json) | Astra | fern | 直接读副本 | 正确 | 3 | 2 | 3 | 3,449 | 15.98 |
| [022](evidence/versions/022.json) | Astra | pearl | 逐步读副本 | 正确 | 5 | 4 | 4 | 6,303 | 17.22 |
| [023](evidence/versions/023.json) | Sol | wave | 直接读副本 | 正确 | 3 | 2 | 3 | 3,458 | 10.03 |
| [024](evidence/versions/024.json) | Sol | clay | 直接读副本 | 正确 | 4 | 3 | 4 | 4,802 | 13.14 |
| [025](evidence/versions/025.json) | Sol | wave | 自由选择 | 正确 | 3 | 2 | 3 | 4,070 | 22.04 |
| [026](evidence/versions/026.json) | Sol | lake | 自动取齐证据 | 正确 | 2 | 1 | 1 | 1,765 | 5.93 |
| [027](evidence/versions/027.json) | Astra | pearl | 自由选择 | 正确 | 3 | 2 | 5 | 4,199 | 11.65 |
| [028](evidence/versions/028.json) | Sol | lake | 直接读副本 | 正确 | 2 | 1 | 1 | 1,927 | 5.23 |
| [029](evidence/versions/029.json) | Astra | leaf | 逐步读副本 | 正确 | 5 | 4 | 4 | 6,375 | 16.72 |
| [030](evidence/versions/030.json) | Astra | oak | 自由选择 | 正确 | 2 | 1 | 1 | 2,326 | 5.44 |
| [031](evidence/versions/031.json) | Astra | fern | 逐步读副本 | 正确 | 4 | 3 | 3 | 4,878 | 16.68 |
| [032](evidence/versions/032.json) | Sol | oak | 自由选择 | 正确 | 2 | 1 | 1 | 2,326 | 6.84 |
| [033](evidence/versions/033.json) | Astra | oak | 自动取齐证据 | 正确 | 2 | 1 | 1 | 1,754 | 7.11 |
| [034](evidence/versions/034.json) | Sol | sage | 直接读副本 | 正确 | 2 | 1 | 2 | 1,987 | 5.01 |
| [035](evidence/versions/035.json) | Sol | fern | 自动取齐证据 | 用途或副本选择错 | 3 | 2 | 3 | 3,266 | 10.67 |
| [036](evidence/versions/036.json) | Astra | sage | 直接读副本 | 正确 | 2 | 1 | 2 | 1,987 | 6.31 |
| [037](evidence/versions/037.json) | Astra | leaf | 自由选择 | 正确 | 4 | 3 | 4 | 5,638 | 16.69 |
| [038](evidence/versions/038.json) | Astra | rice | 自动取齐证据 | 正确 | 2 | 1 | 3 | 1,989 | 6.63 |
| [039](evidence/versions/039.json) | Sol | leaf | 直接读副本 | 超时 | 3 | 2 | 3 | 2,018* | 73.25 |
| [040](evidence/versions/040.json) | Astra | oak | 逐步读副本 | 正确 | 2 | 1 | 1 | 2,064 | 7.16 |
| [041](evidence/versions/041.json) | Sol | clay | 自动取齐证据 | 正确 | 2 | 1 | 4 | 2,190 | 7.21 |
| [042](evidence/versions/042.json) | Astra | wave | 直接读副本 | 正确 | 3 | 2 | 3 | 3,458 | 13.89 |
| [043](evidence/versions/043.json) | Sol | lake | 自由选择 | 正确 | 2 | 1 | 1 | 2,335 | 5.58 |
| [044](evidence/versions/044.json) | Astra | lake | 自由选择 | 正确 | 2 | 1 | 1 | 2,335 | 6.40 |
| [045](evidence/versions/045.json) | Sol | pearl | 自由选择 | 正确 | 4 | 3 | 4 | 5,566 | 20.39 |
| [046](evidence/versions/046.json) | Sol | sage | 逐步读副本 | 正确 | 3 | 2 | 2 | 3,292 | 12.03 |
| [047](evidence/versions/047.json) | Sol | oak | 直接读副本 | 正确 | 2 | 1 | 1 | 1,918 | 6.12 |
| [048](evidence/versions/048.json) | Sol | lake | 逐步读副本 | 正确 | 2 | 1 | 1 | 2,075 | 6.91 |
| [049](evidence/versions/049.json) | Astra | wave | 逐步读副本 | 正确 | 4 | 3 | 3 | 4,887 | 14.32 |
| [050](evidence/versions/050.json) | Astra | clay | 自动取齐证据 | 正确 | 2 | 1 | 4 | 2,146 | 8.37 |
| [051](evidence/versions/051.json) | Sol | rice | 自由选择 | 正确 | 3 | 2 | 3 | 3,911 | 8.24 |
| [052](evidence/versions/052.json) | Astra | rice | 自由选择 | 正确 | 2 | 1 | 3 | 2,560 | 7.17 |
| [053](evidence/versions/053.json) | Sol | sage | 自由选择 | 正确 | 2 | 1 | 2 | 2,395 | 7.50 |
| [054](evidence/versions/054.json) | Sol | clay | 自由选择 | 正确 | 4 | 3 | 4 | 5,618 | 14.44 |
| [055](evidence/versions/055.json) | Sol | pearl | 逐步读副本 | 正确 | 5 | 4 | 4 | 6,303 | 14.83 |
| [056](evidence/versions/056.json) | Astra | pearl | 直接读副本 | 正确 | 4 | 3 | 4 | 4,750 | 13.76 |
| [057](evidence/versions/057.json) | Sol | leaf | 逐步读副本 | 正确 | 5 | 4 | 4 | 6,375 | 17.48 |
| [058](evidence/versions/058.json) | Sol | rice | 直接读副本 | 正确 | 3 | 2 | 3 | 3,299 | 10.21 |
| [059](evidence/versions/059.json) | Astra | oak | 直接读副本 | 正确 | 2 | 1 | 1 | 1,918 | 6.43 |
| [060](evidence/versions/060.json) | Sol | leaf | 自动取齐证据 | 用途或副本选择错 | 4 | 3 | 4 | 4,781 | 13.97 |
| [061](evidence/versions/061.json) | Sol | rice | 自动取齐证据 | 用途或副本选择错 | 3 | 2 | 3 | 3,417 | 11.52 |
| [062](evidence/versions/062.json) | Sol | rice | 逐步读副本 | 正确 | 4 | 3 | 3 | 4,735 | 13.21 |
| [063](evidence/versions/063.json) | Astra | clay | 直接读副本 | 正确 | 4 | 3 | 4 | 4,802 | 12.70 |
| [064](evidence/versions/064.json) | Astra | clay | 逐步读副本 | 正确 | 5 | 4 | 4 | 6,362 | 15.26 |
| [065](evidence/versions/065.json) | Astra | leaf | 直接读副本 | 正确 | 4 | 3 | 4 | 4,822 | 12.41 |
| [066](evidence/versions/066.json) | Sol | fern | 逐步读副本 | 正确 | 4 | 3 | 3 | 4,878 | 13.76 |
| [067](evidence/versions/067.json) | Sol | wave | 逐步读副本 | 正确 | 4 | 3 | 3 | 4,887 | 10.67 |
| [068](evidence/versions/068.json) | Astra | lake | 自动取齐证据 | 正确 | 2 | 1 | 1 | 1,765 | 6.33 |
| [069](evidence/versions/069.json) | Astra | clay | 自由选择 | 正确 | 2 | 1 | 4 | 2,716 | 9.74 |
| [070](evidence/versions/070.json) | Astra | sage | 逐步读副本 | 正确 | 3 | 2 | 2 | 3,292 | 11.66 |
| [071](evidence/versions/071.json) | Astra | fern | 自由选择 | 正确 | 2 | 1 | 3 | 2,712 | 7.41 |

</details>


## 发布工具参数

| 方式 | 整题正确 | 证据齐 | 已交答复 | 未通过的首要原因 |
|---|---:|---:|---:|---|
| 原参数 | 11/18 | 18 | 18 | 用途或副本选择错 7 |
| 站点用途参数 | 16/18 | 18 | 18 | 用途或副本选择错 2 |

| 方式 | 首个用途填对 | 用途误填会话 | 误填次数 | 错副本请求 | 最终正确 |
|---|---:|---:|---:|---:|---:|
| 原参数 | 13 | 7 | 16 | 0 | 18 |
| 站点用途参数 | 18 | 2 | 2 | 0 | 18 |

整题正确按事先设定的严格规则判分。最终正确允许助手在同一会话里更正被宿主拦下的用途参数，仍须实际核实资料、没有请求错误副本并给出正确答复。

相同标签、相同题目下，所有方式都做对的有 11 组。下表只取这 11 组。前四列数字为合计，末列为每题耗时中位数。

| 方式 | 模型请求 | 工具 | 底层读取 | Token | 秒 |
|---|---:|---:|---:|---:|---:|
| 原参数 | 22 | 11 | 28 | 22,049 | 7.95 |
| 站点用途参数 | 22 | 11 | 28 | 22,786 | 7.11 |

<details>
<summary>展开 36 次首试，点编号看原始 JSON</summary>

| 编号 | 模型 | 场景 | 方式 | 首试 | 轮 | 工具 | 底层读取 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/arguments/000.json) | Sol | pearl | 原参数 | 用途或副本选择错 | 3 | 2 | 4 | 3,476 | 12.51 |
| [001](evidence/arguments/001.json) | Astra | pearl | 原参数 | 正确 | 2 | 1 | 4 | 2,300 | 15.46 |
| [002](evidence/arguments/002.json) | Sol | rice | 原参数 | 用途或副本选择错 | 5 | 4 | 3 | 6,175 | 21.01 |
| [003](evidence/arguments/003.json) | Sol | oak | 原参数 | 正确 | 2 | 1 | 1 | 1,744 | 7.65 |
| [004](evidence/arguments/004.json) | Sol | clay | 站点用途参数 | 正确 | 2 | 1 | 4 | 2,285 | 7.18 |
| [005](evidence/arguments/005.json) | Astra | leaf | 站点用途参数 | 正确 | 2 | 1 | 4 | 2,230 | 6.89 |
| [006](evidence/arguments/006.json) | Astra | clay | 站点用途参数 | 正确 | 2 | 1 | 4 | 2,230 | 7.80 |
| [007](evidence/arguments/007.json) | Astra | lake | 站点用途参数 | 正确 | 2 | 1 | 1 | 1,849 | 7.11 |
| [008](evidence/arguments/008.json) | Sol | wave | 原参数 | 用途或副本选择错 | 3 | 2 | 3 | 3,247 | 11.20 |
| [009](evidence/arguments/009.json) | Astra | leaf | 原参数 | 用途或副本选择错 | 4 | 3 | 4 | 4,123 | 15.39 |
| [010](evidence/arguments/010.json) | Astra | rice | 原参数 | 正确 | 2 | 1 | 3 | 1,986 | 7.60 |
| [011](evidence/arguments/011.json) | Sol | lake | 原参数 | 正确 | 2 | 1 | 1 | 1,761 | 13.22 |
| [012](evidence/arguments/012.json) | Sol | oak | 站点用途参数 | 正确 | 2 | 1 | 1 | 1,833 | 5.89 |
| [013](evidence/arguments/013.json) | Astra | lake | 原参数 | 正确 | 2 | 1 | 1 | 1,761 | 8.54 |
| [014](evidence/arguments/014.json) | Astra | rice | 站点用途参数 | 正确 | 2 | 1 | 3 | 2,074 | 8.35 |
| [015](evidence/arguments/015.json) | Sol | fern | 站点用途参数 | 正确 | 2 | 1 | 3 | 2,219 | 5.31 |
| [016](evidence/arguments/016.json) | Sol | wave | 站点用途参数 | 正确 | 2 | 1 | 3 | 2,222 | 7.17 |
| [017](evidence/arguments/017.json) | Sol | pearl | 站点用途参数 | 用途或副本选择错 | 3 | 2 | 4 | 3,561 | 11.03 |
| [018](evidence/arguments/018.json) | Sol | leaf | 站点用途参数 | 正确 | 2 | 1 | 4 | 2,269 | 6.47 |
| [019](evidence/arguments/019.json) | Astra | wave | 站点用途参数 | 正确 | 2 | 1 | 3 | 2,222 | 8.36 |
| [020](evidence/arguments/020.json) | Astra | sage | 站点用途参数 | 正确 | 2 | 1 | 2 | 1,892 | 7.43 |
| [021](evidence/arguments/021.json) | Sol | clay | 原参数 | 正确 | 2 | 1 | 4 | 2,217 | 6.55 |
| [022](evidence/arguments/022.json) | Astra | pearl | 站点用途参数 | 正确 | 2 | 1 | 4 | 2,173 | 6.63 |
| [023](evidence/arguments/023.json) | Astra | clay | 原参数 | 正确 | 2 | 1 | 4 | 2,142 | 7.95 |
| [024](evidence/arguments/024.json) | Astra | oak | 原参数 | 正确 | 2 | 1 | 1 | 1,744 | 7.89 |
| [025](evidence/arguments/025.json) | Astra | fern | 原参数 | 正确 | 2 | 1 | 3 | 2,130 | 7.25 |
| [026](evidence/arguments/026.json) | Sol | lake | 站点用途参数 | 正确 | 2 | 1 | 1 | 1,849 | 6.60 |
| [027](evidence/arguments/027.json) | Astra | oak | 站点用途参数 | 正确 | 2 | 1 | 1 | 1,833 | 8.37 |
| [028](evidence/arguments/028.json) | Astra | wave | 原参数 | 正确 | 2 | 1 | 3 | 2,134 | 8.14 |
| [029](evidence/arguments/029.json) | Sol | fern | 原参数 | 正确 | 2 | 1 | 3 | 2,130 | 8.14 |
| [030](evidence/arguments/030.json) | Astra | fern | 站点用途参数 | 正确 | 2 | 1 | 3 | 2,219 | 6.30 |
| [031](evidence/arguments/031.json) | Astra | sage | 原参数 | 用途或副本选择错 | 4 | 3 | 2 | 3,790 | 13.51 |
| [032](evidence/arguments/032.json) | Sol | leaf | 原参数 | 用途或副本选择错 | 7 | 6 | 4 | 8,331 | 29.96 |
| [033](evidence/arguments/033.json) | Sol | sage | 原参数 | 用途或副本选择错 | 4 | 3 | 2 | 3,991 | 14.35 |
| [034](evidence/arguments/034.json) | Sol | rice | 站点用途参数 | 用途或副本选择错 | 3 | 2 | 3 | 3,414 | 11.19 |
| [035](evidence/arguments/035.json) | Sol | sage | 站点用途参数 | 正确 | 2 | 1 | 2 | 1,892 | 8.69 |

</details>


## 明确查询范围

| 方式 | 整题正确 | 证据齐 | 已交答复 | 未通过的首要原因 |
|---|---:|---:|---:|---|
| 只给字段 | 10/12 | 12 | 12 | 用途或副本选择错 2 |
| 注明查询范围 | 12/12 | 12 | 12 | — |

| 方式 | 首个用途填对 | 用途误填会话 | 误填次数 | 错副本请求 | 最终正确 |
|---|---:|---:|---:|---:|---:|
| 只给字段 | 12 | 2 | 2 | 0 | 12 |
| 注明查询范围 | 12 | 0 | 0 | 0 | 12 |

整题正确按事先设定的严格规则判分。最终正确允许助手在同一会话里更正被宿主拦下的用途参数，仍须实际核实资料、没有请求错误副本并给出正确答复。

相同标签、相同题目下，所有方式都做对的有 10 组。下表只取这 10 组。前四列数字为合计，末列为每题耗时中位数。

| 方式 | 模型请求 | 工具 | 底层读取 | Token | 秒 |
|---|---:|---:|---:|---:|---:|
| 只给字段 | 20 | 10 | 36 | 21,743 | 7.41 |
| 注明查询范围 | 20 | 10 | 36 | 22,067 | 7.22 |

<details>
<summary>展开 24 次首试，点编号看原始 JSON</summary>

| 编号 | 模型 | 场景 | 方式 | 首试 | 轮 | 工具 | 底层读取 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/feedback/000.json) | Astra | rice·问法2 | 注明查询范围 | 正确 | 2 | 1 | 3 | 2,095 | 7.69 |
| [001](evidence/feedback/001.json) | Sol | clay·问法1 | 只给字段 | 正确 | 2 | 1 | 4 | 2,271 | 8.21 |
| [002](evidence/feedback/002.json) | Astra | rice·问法2 | 只给字段 | 正确 | 2 | 1 | 3 | 2,057 | 12.80 |
| [003](evidence/feedback/003.json) | Sol | pearl·问法1 | 注明查询范围 | 正确 | 2 | 1 | 4 | 2,248 | 6.71 |
| [004](evidence/feedback/004.json) | Astra | clay·问法1 | 注明查询范围 | 正确 | 2 | 1 | 4 | 2,271 | 7.81 |
| [005](evidence/feedback/005.json) | Astra | rice·问法1 | 只给字段 | 正确 | 2 | 1 | 3 | 2,074 | 7.70 |
| [006](evidence/feedback/006.json) | Astra | clay·问法2 | 只给字段 | 正确 | 2 | 1 | 4 | 2,214 | 9.41 |
| [007](evidence/feedback/007.json) | Sol | clay·问法2 | 注明查询范围 | 正确 | 2 | 1 | 4 | 2,290 | 7.65 |
| [008](evidence/feedback/008.json) | Astra | rice·问法1 | 注明查询范围 | 正确 | 2 | 1 | 3 | 2,111 | 6.10 |
| [009](evidence/feedback/009.json) | Sol | rice·问法1 | 注明查询范围 | 正确 | 2 | 1 | 3 | 2,142 | 6.61 |
| [010](evidence/feedback/010.json) | Sol | rice·问法2 | 注明查询范围 | 正确 | 2 | 1 | 3 | 2,212 | 7.51 |
| [011](evidence/feedback/011.json) | Sol | rice·问法2 | 只给字段 | 正确 | 2 | 1 | 3 | 2,108 | 6.64 |
| [012](evidence/feedback/012.json) | Astra | clay·问法2 | 注明查询范围 | 正确 | 2 | 1 | 4 | 2,254 | 6.39 |
| [013](evidence/feedback/013.json) | Astra | pearl·问法2 | 只给字段 | 正确 | 2 | 1 | 4 | 2,162 | 9.74 |
| [014](evidence/feedback/014.json) | Astra | pearl·问法1 | 只给字段 | 正确 | 2 | 1 | 4 | 2,173 | 6.73 |
| [015](evidence/feedback/015.json) | Sol | pearl·问法1 | 只给字段 | 用途或副本选择错 | 3 | 2 | 4 | 3,559 | 10.03 |
| [016](evidence/feedback/016.json) | Sol | pearl·问法2 | 只给字段 | 用途或副本选择错 | 3 | 2 | 4 | 3,558 | 10.27 |
| [017](evidence/feedback/017.json) | Sol | pearl·问法2 | 注明查询范围 | 正确 | 2 | 1 | 4 | 2,244 | 6.62 |
| [018](evidence/feedback/018.json) | Astra | pearl·问法2 | 注明查询范围 | 正确 | 2 | 1 | 4 | 2,205 | 7.52 |
| [019](evidence/feedback/019.json) | Astra | clay·问法1 | 只给字段 | 正确 | 2 | 1 | 4 | 2,230 | 7.12 |
| [020](evidence/feedback/020.json) | Sol | clay·问法2 | 只给字段 | 正确 | 2 | 1 | 4 | 2,243 | 6.45 |
| [021](evidence/feedback/021.json) | Astra | pearl·问法1 | 注明查询范围 | 正确 | 2 | 1 | 4 | 2,216 | 6.67 |
| [022](evidence/feedback/022.json) | Sol | clay·问法1 | 注明查询范围 | 正确 | 2 | 1 | 4 | 2,271 | 6.92 |
| [023](evidence/feedback/023.json) | Sol | rice·问法1 | 只给字段 | 正确 | 2 | 1 | 3 | 2,211 | 6.76 |

</details>


## 另查日终路由

| 方式 | 整题正确 | 证据齐 | 已交答复 | 未通过的首要原因 |
|---|---:|---:|---:|---|
| 助手按需补查 | 16/16 | 16 | 16 | — |
| 程序查所有项目 | 16/16 | 16 | 16 | — |
| 程序只查疑点 | 16/16 | 16 | 16 | — |

| 方式 | 需查 | 实查 | 漏查 | 额外查 | 据新记录确认 | 正确保留未知 |
|---|---:|---:|---:|---:|---:|---:|
| 助手按需补查 | 14 | 14 | 0 | 0 | 6 | 8 |
| 程序查所有项目 | 14 | 46 | 0 | 32 | 6 | 8 |
| 程序只查疑点 | 14 | 14 | 0 | 0 | 6 | 8 |

相同标签、相同题目下，所有方式都做对的有 16 组。下表只取这 16 组。前四列数字为合计，末列为每题耗时中位数。

| 方式 | 模型请求 | 工具 | 底层读取 | Token | 秒 |
|---|---:|---:|---:|---:|---:|
| 助手按需补查 | 42 | 30 | 110 | 81,819 | 10.35 |
| 程序查所有项目 | 32 | 16 | 142 | 61,699 | 7.89 |
| 程序只查疑点 | 32 | 16 | 110 | 61,287 | 8.51 |

只在已给出结构化答复的记录里逐项计数。漏报 0，多报 0，重复 0，路径错误 0，状态错误 0，引证错误 0。同一项目可能有多项错误。

<details>
<summary>展开 48 次首试，点编号看原始 JSON</summary>

| 编号 | 模型 | 场景 | 方式 | 首试 | 轮 | 工具 | 底层读取 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/routing/000.json) | Astra | restricted | 程序查所有项目 | 正确 | 2 | 1 | 6 | 2,956 | 10.21 |
| [001](evidence/routing/001.json) | Astra | revised | 程序查所有项目 | 正确 | 2 | 1 | 10 | 3,626 | 9.79 |
| [002](evidence/routing/002.json) | Sol | services | 程序只查疑点 | 正确 | 2 | 1 | 10 | 5,185 | 6.43 |
| [003](evidence/routing/003.json) | Sol | restricted | 程序只查疑点 | 正确 | 2 | 1 | 4 | 3,007 | 9.06 |
| [004](evidence/routing/004.json) | Sol | restricted | 程序查所有项目 | 正确 | 2 | 1 | 6 | 3,041 | 7.67 |
| [005](evidence/routing/005.json) | Astra | restricted | 程序只查疑点 | 正确 | 2 | 1 | 4 | 2,924 | 6.85 |
| [006](evidence/routing/006.json) | Sol | revised | 助手按需补查 | 正确 | 3 | 2 | 6 | 5,531 | 15.89 |
| [007](evidence/routing/007.json) | Sol | studio | 助手按需补查 | 正确 | 3 | 2 | 5 | 4,737 | 11.82 |
| [008](evidence/routing/008.json) | Sol | chain | 程序查所有项目 | 正确 | 2 | 1 | 10 | 3,956 | 13.15 |
| [009](evidence/routing/009.json) | Sol | ledger | 程序查所有项目 | 正确 | 2 | 1 | 6 | 2,936 | 8.70 |
| [010](evidence/routing/010.json) | Astra | chain | 程序只查疑点 | 正确 | 2 | 1 | 7 | 3,650 | 7.80 |
| [011](evidence/routing/011.json) | Astra | studio | 助手按需补查 | 正确 | 3 | 2 | 5 | 4,552 | 10.33 |
| [012](evidence/routing/012.json) | Astra | studio | 程序只查疑点 | 正确 | 2 | 1 | 5 | 3,111 | 7.13 |
| [013](evidence/routing/013.json) | Astra | stock | 程序只查疑点 | 正确 | 2 | 1 | 4 | 2,679 | 7.41 |
| [014](evidence/routing/014.json) | Sol | studio | 程序查所有项目 | 正确 | 2 | 1 | 7 | 3,236 | 7.52 |
| [015](evidence/routing/015.json) | Sol | crowd | 程序只查疑点 | 正确 | 2 | 1 | 14 | 6,443 | 9.15 |
| [016](evidence/routing/016.json) | Astra | crowd | 程序只查疑点 | 正确 | 2 | 1 | 14 | 6,220 | 8.56 |
| [017](evidence/routing/017.json) | Astra | crowd | 程序查所有项目 | 正确 | 2 | 1 | 17 | 6,264 | 8.12 |
| [018](evidence/routing/018.json) | Astra | stock | 助手按需补查 | 正确 | 2 | 1 | 4 | 2,441 | 8.37 |
| [019](evidence/routing/019.json) | Astra | ledger | 助手按需补查 | 正确 | 3 | 2 | 5 | 4,112 | 10.35 |
| [020](evidence/routing/020.json) | Astra | ledger | 程序只查疑点 | 正确 | 2 | 1 | 5 | 2,863 | 8.46 |
| [021](evidence/routing/021.json) | Sol | revised | 程序只查疑点 | 正确 | 2 | 1 | 6 | 3,702 | 10.08 |
| [022](evidence/routing/022.json) | Astra | services | 程序只查疑点 | 正确 | 2 | 1 | 10 | 5,144 | 8.25 |
| [023](evidence/routing/023.json) | Sol | chain | 程序只查疑点 | 正确 | 2 | 1 | 7 | 3,881 | 9.81 |
| [024](evidence/routing/024.json) | Astra | ledger | 程序查所有项目 | 正确 | 2 | 1 | 6 | 2,866 | 7.59 |
| [025](evidence/routing/025.json) | Astra | services | 助手按需补查 | 正确 | 2 | 1 | 10 | 4,906 | 6.55 |
| [026](evidence/routing/026.json) | Astra | crowd | 助手按需补查 | 正确 | 3 | 3 | 14 | 10,731 | 13.58 |
| [027](evidence/routing/027.json) | Astra | revised | 程序只查疑点 | 正确 | 2 | 1 | 6 | 3,534 | 9.53 |
| [028](evidence/routing/028.json) | Astra | revised | 助手按需补查 | 正确 | 3 | 2 | 6 | 5,249 | 13.59 |
| [029](evidence/routing/029.json) | Sol | crowd | 助手按需补查 | 正确 | 3 | 3 | 14 | 11,059 | 15.44 |
| [030](evidence/routing/030.json) | Sol | stock | 程序只查疑点 | 正确 | 2 | 1 | 4 | 2,756 | 7.11 |
| [031](evidence/routing/031.json) | Sol | revised | 程序查所有项目 | 正确 | 2 | 1 | 10 | 3,774 | 9.90 |
| [032](evidence/routing/032.json) | Astra | restricted | 助手按需补查 | 正确 | 2 | 1 | 4 | 2,686 | 7.66 |
| [033](evidence/routing/033.json) | Sol | ledger | 助手按需补查 | 正确 | 3 | 2 | 5 | 4,173 | 10.17 |
| [034](evidence/routing/034.json) | Sol | restricted | 助手按需补查 | 正确 | 2 | 1 | 4 | 2,777 | 10.35 |
| [035](evidence/routing/035.json) | Astra | stock | 程序查所有项目 | 正确 | 2 | 1 | 5 | 2,679 | 6.74 |
| [036](evidence/routing/036.json) | Sol | studio | 程序只查疑点 | 正确 | 2 | 1 | 5 | 3,247 | 9.53 |
| [037](evidence/routing/037.json) | Astra | studio | 程序查所有项目 | 正确 | 2 | 1 | 7 | 3,146 | 7.31 |
| [038](evidence/routing/038.json) | Sol | crowd | 程序查所有项目 | 正确 | 2 | 1 | 17 | 6,499 | 9.98 |
| [039](evidence/routing/039.json) | Astra | chain | 助手按需补查 | 正确 | 3 | 3 | 7 | 5,589 | 13.12 |
| [040](evidence/routing/040.json) | Sol | stock | 助手按需补查 | 正确 | 2 | 1 | 4 | 2,519 | 6.76 |
| [041](evidence/routing/041.json) | Sol | services | 助手按需补查 | 正确 | 2 | 1 | 10 | 4,952 | 5.82 |
| [042](evidence/routing/042.json) | Sol | chain | 助手按需补查 | 正确 | 3 | 3 | 7 | 5,805 | 13.58 |
| [043](evidence/routing/043.json) | Sol | services | 程序查所有项目 | 正确 | 2 | 1 | 10 | 5,152 | 5.42 |
| [044](evidence/routing/044.json) | Sol | stock | 程序查所有项目 | 正确 | 2 | 1 | 5 | 2,756 | 7.09 |
| [045](evidence/routing/045.json) | Astra | services | 程序查所有项目 | 正确 | 2 | 1 | 10 | 5,118 | 6.18 |
| [046](evidence/routing/046.json) | Sol | ledger | 程序只查疑点 | 正确 | 2 | 1 | 5 | 2,941 | 9.75 |
| [047](evidence/routing/047.json) | Astra | chain | 程序查所有项目 | 正确 | 2 | 1 | 10 | 3,694 | 9.86 |

</details>


## 用户只说目标

| 方式 | 整题正确 | 证据齐 | 已交答复 | 未通过的首要原因 |
|---|---:|---:|---:|---|
| 只有工具说明 | 12/16 | 15 | 16 | 未查完记录 1、漏报 3 |
| 图中标可查资料 | 11/16 | 14 | 16 | 未查完记录 2、漏报 3 |
| 用户点名来源 | 11/16 | 14 | 16 | 未查完记录 2、漏报 3 |

| 方式 | 需查 | 实查 | 漏查 | 额外查 | 据新记录确认 | 正确保留未知 |
|---|---:|---:|---:|---:|---:|---:|
| 只有工具说明 | 14 | 13 | 1 | 0 | 6 | 7 |
| 图中标可查资料 | 14 | 12 | 2 | 0 | 6 | 6 |
| 用户点名来源 | 14 | 12 | 2 | 0 | 6 | 6 |

| 方式 | 经副本连接的项目 | 其中漏报 | 其他漏报 | 答案吻合但未查全的会话 | 结论或依据有误却报在用或已迁的项目 |
|---|---:|---:|---:|---:|---:|
| 只有工具说明 | 16 | 6 | 0 | 0 | 0 |
| 图中标可查资料 | 16 | 8 | 0 | 0 | 0 |
| 用户点名来源 | 16 | 8 | 0 | 0 | 0 |

项目按已交答复的会话逐次计数，漏报包含因漏查优先判为证据不足的情况。漏报的 22 项中，22 项曾在返回里出现，0 项还单独查过日终路由。各模型标签分开看如下。

| 方式 | 模型标签 | 整题正确 | 经副本连接的项目漏报 |
|---|---|---:|---:|
| 只有工具说明 | Astra | 4/8 | 6 |
| 只有工具说明 | Sol | 8/8 | 0 |
| 图中标可查资料 | Astra | 3/8 | 8 |
| 图中标可查资料 | Sol | 8/8 | 0 |
| 用户点名来源 | Astra | 3/8 | 8 |
| 用户点名来源 | Sol | 8/8 | 0 |

相同标签、相同题目下，所有方式都做对的有 11 组。下表只取这 11 组。前四列数字为合计，末列为每题耗时中位数。

| 方式 | 模型请求 | 工具 | 底层读取 | Token | 秒 |
|---|---:|---:|---:|---:|---:|
| 只有工具说明 | 36 | 41 | 74 | 69,185 | 14.54 |
| 图中标可查资料 | 35 | 39 | 72 | 67,635 | 13.23 |
| 用户点名来源 | 36 | 41 | 74 | 71,587 | 12.75 |

只在已给出结构化答复的记录里逐项计数。漏报 22，多报 0，重复 0，路径错误 0，状态错误 0，引证错误 0。同一项目可能有多项错误。

<details>
<summary>展开 48 次首试，点编号看原始 JSON</summary>

| 编号 | 模型 | 场景 | 方式 | 首试 | 轮 | 工具 | 底层读取 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/discovery/000.json) | Sol | services | 用户点名来源 | 正确 | 3 | 3 | 10 | 8,870 | 12.75 |
| [001](evidence/discovery/001.json) | Sol | stock | 图中标可查资料 | 正确 | 3 | 3 | 4 | 3,793 | 13.23 |
| [002](evidence/discovery/002.json) | Astra | stock | 图中标可查资料 | 正确 | 2 | 3 | 4 | 2,544 | 10.28 |
| [003](evidence/discovery/003.json) | Sol | ledger | 只有工具说明 | 正确 | 4 | 4 | 5 | 5,630 | 15.90 |
| [004](evidence/discovery/004.json) | Sol | chain | 只有工具说明 | 正确 | 4 | 5 | 7 | 7,743 | 20.20 |
| [005](evidence/discovery/005.json) | Astra | studio | 图中标可查资料 | 漏报 | 3 | 4 | 5 | 4,803 | 12.73 |
| [006](evidence/discovery/006.json) | Astra | restricted | 图中标可查资料 | 漏报 | 2 | 3 | 4 | 2,804 | 7.68 |
| [007](evidence/discovery/007.json) | Sol | crowd | 图中标可查资料 | 正确 | 4 | 5 | 14 | 15,491 | 16.68 |
| [008](evidence/discovery/008.json) | Sol | restricted | 只有工具说明 | 正确 | 3 | 3 | 4 | 4,149 | 10.83 |
| [009](evidence/discovery/009.json) | Astra | ledger | 只有工具说明 | 正确 | 3 | 4 | 5 | 4,241 | 14.54 |
| [010](evidence/discovery/010.json) | Sol | studio | 只有工具说明 | 正确 | 4 | 4 | 5 | 6,119 | 15.54 |
| [011](evidence/discovery/011.json) | Sol | ledger | 图中标可查资料 | 正确 | 4 | 4 | 5 | 5,780 | 15.66 |
| [012](evidence/discovery/012.json) | Astra | crowd | 只有工具说明 | 正确 | 3 | 5 | 14 | 10,921 | 13.93 |
| [013](evidence/discovery/013.json) | Sol | studio | 图中标可查资料 | 正确 | 4 | 4 | 5 | 6,286 | 14.16 |
| [014](evidence/discovery/014.json) | Sol | crowd | 用户点名来源 | 正确 | 4 | 5 | 14 | 15,475 | 16.96 |
| [015](evidence/discovery/015.json) | Astra | chain | 只有工具说明 | 未查完记录 | 3 | 4 | 6 | 5,554 | 12.85 |
| [016](evidence/discovery/016.json) | Sol | restricted | 图中标可查资料 | 正确 | 3 | 3 | 4 | 4,218 | 9.38 |
| [017](evidence/discovery/017.json) | Sol | revised | 图中标可查资料 | 正确 | 4 | 4 | 6 | 7,580 | 16.76 |
| [018](evidence/discovery/018.json) | Astra | services | 图中标可查资料 | 正确 | 2 | 3 | 10 | 5,004 | 9.14 |
| [019](evidence/discovery/019.json) | Sol | revised | 只有工具说明 | 正确 | 5 | 6 | 8 | 9,944 | 23.56 |
| [020](evidence/discovery/020.json) | Sol | services | 图中标可查资料 | 正确 | 2 | 1 | 8 | 4,799 | 7.08 |
| [021](evidence/discovery/021.json) | Astra | ledger | 图中标可查资料 | 正确 | 3 | 4 | 5 | 4,339 | 10.73 |
| [022](evidence/discovery/022.json) | Astra | crowd | 用户点名来源 | 未查完记录 | 3 | 4 | 13 | 10,763 | 16.86 |
| [023](evidence/discovery/023.json) | Astra | studio | 用户点名来源 | 漏报 | 3 | 4 | 5 | 4,774 | 11.87 |
| [024](evidence/discovery/024.json) | Astra | revised | 图中标可查资料 | 漏报 | 3 | 4 | 6 | 5,674 | 17.38 |
| [025](evidence/discovery/025.json) | Astra | revised | 用户点名来源 | 漏报 | 3 | 4 | 6 | 5,551 | 13.06 |
| [026](evidence/discovery/026.json) | Sol | services | 只有工具说明 | 正确 | 2 | 1 | 8 | 4,787 | 7.84 |
| [027](evidence/discovery/027.json) | Sol | studio | 用户点名来源 | 正确 | 4 | 4 | 5 | 6,253 | 13.90 |
| [028](evidence/discovery/028.json) | Sol | crowd | 只有工具说明 | 正确 | 4 | 5 | 14 | 15,330 | 22.70 |
| [029](evidence/discovery/029.json) | Astra | revised | 只有工具说明 | 漏报 | 3 | 4 | 6 | 5,291 | 13.07 |
| [030](evidence/discovery/030.json) | Sol | stock | 只有工具说明 | 正确 | 3 | 3 | 4 | 3,750 | 10.13 |
| [031](evidence/discovery/031.json) | Astra | stock | 只有工具说明 | 正确 | 2 | 3 | 4 | 2,510 | 8.74 |
| [032](evidence/discovery/032.json) | Astra | stock | 用户点名来源 | 正确 | 2 | 3 | 4 | 2,588 | 7.46 |
| [033](evidence/discovery/033.json) | Astra | services | 只有工具说明 | 正确 | 2 | 3 | 10 | 4,982 | 6.95 |
| [034](evidence/discovery/034.json) | Sol | ledger | 用户点名来源 | 正确 | 4 | 4 | 5 | 5,732 | 13.62 |
| [035](evidence/discovery/035.json) | Sol | revised | 用户点名来源 | 正确 | 4 | 4 | 6 | 7,379 | 16.65 |
| [036](evidence/discovery/036.json) | Astra | chain | 图中标可查资料 | 未查完记录 | 3 | 4 | 6 | 5,658 | 10.67 |
| [037](evidence/discovery/037.json) | Sol | chain | 图中标可查资料 | 正确 | 4 | 5 | 7 | 7,801 | 23.36 |
| [038](evidence/discovery/038.json) | Astra | restricted | 用户点名来源 | 漏报 | 2 | 3 | 4 | 2,822 | 8.09 |
| [039](evidence/discovery/039.json) | Astra | crowd | 图中标可查资料 | 未查完记录 | 3 | 4 | 13 | 10,834 | 13.03 |
| [040](evidence/discovery/040.json) | Sol | stock | 用户点名来源 | 正确 | 3 | 3 | 4 | 3,864 | 11.23 |
| [041](evidence/discovery/041.json) | Sol | chain | 用户点名来源 | 正确 | 4 | 5 | 7 | 7,753 | 17.14 |
| [042](evidence/discovery/042.json) | Astra | chain | 用户点名来源 | 未查完记录 | 3 | 4 | 6 | 5,597 | 14.45 |
| [043](evidence/discovery/043.json) | Astra | restricted | 只有工具说明 | 漏报 | 2 | 3 | 4 | 2,821 | 7.90 |
| [044](evidence/discovery/044.json) | Sol | restricted | 用户点名来源 | 正确 | 3 | 3 | 4 | 4,255 | 11.64 |
| [045](evidence/discovery/045.json) | Astra | ledger | 用户点名来源 | 正确 | 3 | 4 | 5 | 4,358 | 11.41 |
| [046](evidence/discovery/046.json) | Astra | services | 用户点名来源 | 正确 | 2 | 3 | 10 | 5,060 | 8.41 |
| [047](evidence/discovery/047.json) | Astra | studio | 只有工具说明 | 漏报 | 3 | 4 | 5 | 4,718 | 15.21 |

</details>


## 经副本连接的项目

| 方式 | 整题正确 | 证据齐 | 已交答复 | 未通过的首要原因 |
|---|---:|---:|---:|---|
| 原始图 | 10/16 | 15 | 16 | 未查完记录 1、漏报 5 |
| 说明副本关系 | 16/16 | 16 | 16 | — |
| 附登记路径 | 15/16 | 16 | 16 | 漏报 1 |

| 方式 | 需查 | 实查 | 漏查 | 额外查 | 据新记录确认 | 正确保留未知 |
|---|---:|---:|---:|---:|---:|---:|
| 原始图 | 8 | 7 | 1 | 0 | 2 | 2 |
| 说明副本关系 | 8 | 8 | 0 | 0 | 4 | 4 |
| 附登记路径 | 8 | 8 | 0 | 0 | 4 | 3 |

| 方式 | 经副本连接的项目 | 其中漏报 | 其他漏报 | 答案吻合但未查全的会话 | 结论或依据有误却报在用或已迁的项目 |
|---|---:|---:|---:|---:|---:|
| 原始图 | 16 | 8 | 0 | 0 | 0 |
| 说明副本关系 | 16 | 0 | 0 | 0 | 0 |
| 附登记路径 | 16 | 1 | 0 | 0 | 0 |

项目按已交答复的会话逐次计数，漏报包含因漏查优先判为证据不足的情况。漏报的 9 项中，9 项曾在返回里出现，4 项还单独查过日终路由。各模型标签分开看如下。

| 方式 | 模型标签 | 整题正确 | 经副本连接的项目漏报 |
|---|---|---:|---:|
| 原始图 | Astra | 2/8 | 8 |
| 原始图 | Sol | 8/8 | 0 |
| 说明副本关系 | Astra | 8/8 | 0 |
| 说明副本关系 | Sol | 8/8 | 0 |
| 附登记路径 | Astra | 7/8 | 1 |
| 附登记路径 | Sol | 8/8 | 0 |

相同标签、相同题目下，所有方式都做对的有 10 组。下表只取这 10 组。前四列数字为合计，末列为每题耗时中位数。

| 方式 | 模型请求 | 工具 | 底层读取 | Token | 秒 |
|---|---:|---:|---:|---:|---:|
| 原始图 | 32 | 34 | 44 | 44,492 | 12.66 |
| 说明副本关系 | 30 | 38 | 48 | 46,014 | 11.59 |
| 附登记路径 | 32 | 34 | 44 | 45,380 | 12.54 |

只在已给出结构化答复的记录里逐项计数。漏报 9，多报 0，重复 0，路径错误 0，状态错误 0，引证错误 0。同一项目可能有多项错误。

<details>
<summary>展开 48 次首试，点编号看原始 JSON</summary>

| 编号 | 模型 | 场景 | 方式 | 首试 | 轮 | 工具 | 底层读取 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/copies/000.json) | Astra | book | 附登记路径 | 正确 | 3 | 4 | 5 | 4,814 | 13.72 |
| [001](evidence/copies/001.json) | Sol | film | 说明副本关系 | 正确 | 3 | 3 | 4 | 4,465 | 12.09 |
| [002](evidence/copies/002.json) | Astra | show | 说明副本关系 | 正确 | 4 | 7 | 8 | 6,588 | 15.99 |
| [003](evidence/copies/003.json) | Sol | mail | 附登记路径 | 正确 | 3 | 3 | 4 | 4,134 | 10.52 |
| [004](evidence/copies/004.json) | Astra | show | 原始图 | 正确 | 2 | 3 | 4 | 2,760 | 9.18 |
| [005](evidence/copies/005.json) | Sol | show | 说明副本关系 | 正确 | 3 | 3 | 4 | 4,174 | 11.08 |
| [006](evidence/copies/006.json) | Astra | tour | 附登记路径 | 正确 | 3 | 4 | 5 | 4,701 | 12.57 |
| [007](evidence/copies/007.json) | Astra | mail | 说明副本关系 | 正确 | 2 | 3 | 4 | 2,824 | 9.52 |
| [008](evidence/copies/008.json) | Sol | fish | 原始图 | 正确 | 4 | 4 | 5 | 6,128 | 15.01 |
| [009](evidence/copies/009.json) | Sol | tea | 原始图 | 正确 | 4 | 4 | 5 | 6,067 | 17.86 |
| [010](evidence/copies/010.json) | Sol | fish | 附登记路径 | 正确 | 4 | 4 | 5 | 6,344 | 16.44 |
| [011](evidence/copies/011.json) | Sol | tea | 说明副本关系 | 正确 | 3 | 4 | 5 | 4,810 | 12.45 |
| [012](evidence/copies/012.json) | Astra | mail | 附登记路径 | 正确 | 2 | 3 | 4 | 2,787 | 8.24 |
| [013](evidence/copies/013.json) | Sol | tea | 附登记路径 | 正确 | 4 | 4 | 5 | 6,262 | 15.10 |
| [014](evidence/copies/014.json) | Sol | film | 原始图 | 正确 | 3 | 3 | 4 | 4,331 | 9.76 |
| [015](evidence/copies/015.json) | Astra | fish | 原始图 | 未查完记录 | 2 | 3 | 4 | 2,904 | 8.16 |
| [016](evidence/copies/016.json) | Sol | wood | 附登记路径 | 正确 | 3 | 3 | 4 | 4,464 | 13.32 |
| [017](evidence/copies/017.json) | Sol | tour | 说明副本关系 | 正确 | 3 | 4 | 5 | 4,655 | 10.72 |
| [018](evidence/copies/018.json) | Astra | film | 说明副本关系 | 正确 | 2 | 3 | 4 | 2,984 | 9.56 |
| [019](evidence/copies/019.json) | Astra | mail | 原始图 | 正确 | 2 | 3 | 4 | 2,725 | 9.58 |
| [020](evidence/copies/020.json) | Sol | tour | 原始图 | 正确 | 4 | 4 | 5 | 3,904 | 14.81 |
| [021](evidence/copies/021.json) | Astra | tea | 原始图 | 漏报 | 3 | 4 | 5 | 5,051 | 16.69 |
| [022](evidence/copies/022.json) | Astra | fish | 说明副本关系 | 正确 | 3 | 4 | 5 | 4,770 | 13.02 |
| [023](evidence/copies/023.json) | Astra | wood | 说明副本关系 | 正确 | 2 | 3 | 4 | 2,974 | 7.59 |
| [024](evidence/copies/024.json) | Astra | wood | 原始图 | 漏报 | 3 | 5 | 6 | 4,786 | 12.33 |
| [025](evidence/copies/025.json) | Sol | wood | 说明副本关系 | 正确 | 2 | 3 | 4 | 3,050 | 9.07 |
| [026](evidence/copies/026.json) | Astra | fish | 附登记路径 | 漏报 | 3 | 4 | 5 | 4,891 | 13.87 |
| [027](evidence/copies/027.json) | Astra | tour | 原始图 | 漏报 | 3 | 4 | 5 | 4,795 | 13.49 |
| [028](evidence/copies/028.json) | Astra | film | 原始图 | 漏报 | 2 | 3 | 4 | 3,064 | 10.29 |
| [029](evidence/copies/029.json) | Sol | show | 原始图 | 正确 | 3 | 3 | 4 | 4,019 | 12.59 |
| [030](evidence/copies/030.json) | Sol | tour | 附登记路径 | 正确 | 4 | 4 | 5 | 3,627 | 15.40 |
| [031](evidence/copies/031.json) | Astra | tea | 附登记路径 | 正确 | 3 | 4 | 5 | 4,724 | 11.34 |
| [032](evidence/copies/032.json) | Sol | fish | 说明副本关系 | 正确 | 3 | 4 | 5 | 4,865 | 12.61 |
| [033](evidence/copies/033.json) | Astra | book | 说明副本关系 | 正确 | 3 | 4 | 5 | 4,777 | 10.75 |
| [034](evidence/copies/034.json) | Astra | tea | 说明副本关系 | 正确 | 3 | 4 | 5 | 4,683 | 12.12 |
| [035](evidence/copies/035.json) | Sol | show | 附登记路径 | 正确 | 3 | 3 | 4 | 4,137 | 11.76 |
| [036](evidence/copies/036.json) | Sol | mail | 原始图 | 正确 | 3 | 3 | 4 | 4,031 | 10.60 |
| [037](evidence/copies/037.json) | Sol | book | 原始图 | 正确 | 4 | 4 | 5 | 6,156 | 16.21 |
| [038](evidence/copies/038.json) | Astra | tour | 说明副本关系 | 正确 | 3 | 4 | 5 | 4,655 | 12.57 |
| [039](evidence/copies/039.json) | Astra | book | 原始图 | 漏报 | 3 | 4 | 5 | 4,873 | 13.55 |
| [040](evidence/copies/040.json) | Sol | book | 说明副本关系 | 正确 | 4 | 4 | 5 | 6,384 | 15.64 |
| [041](evidence/copies/041.json) | Sol | film | 附登记路径 | 正确 | 3 | 3 | 4 | 4,462 | 10.31 |
| [042](evidence/copies/042.json) | Astra | wood | 附登记路径 | 正确 | 2 | 3 | 4 | 2,942 | 7.83 |
| [043](evidence/copies/043.json) | Astra | show | 附登记路径 | 正确 | 2 | 3 | 4 | 2,799 | 9.07 |
| [044](evidence/copies/044.json) | Sol | mail | 说明副本关系 | 正确 | 3 | 3 | 4 | 4,199 | 10.27 |
| [045](evidence/copies/045.json) | Astra | film | 附登记路径 | 正确 | 2 | 3 | 4 | 3,011 | 9.07 |
| [046](evidence/copies/046.json) | Sol | book | 附登记路径 | 正确 | 4 | 4 | 5 | 6,364 | 15.98 |
| [047](evidence/copies/047.json) | Sol | wood | 原始图 | 正确 | 3 | 3 | 4 | 4,371 | 12.72 |

</details>


## 在原图复验副本关系

| 方式 | 整题正确 | 证据齐 | 已交答复 | 未通过的首要原因 |
|---|---:|---:|---:|---|
| 原始图 | 11/16 | 14 | 16 | 未查完记录 2、漏报 3 |
| 说明副本关系 | 16/16 | 16 | 16 | — |
| 附登记路径 | 15/16 | 16 | 16 | 漏报 1 |

| 方式 | 需查 | 实查 | 漏查 | 额外查 | 据新记录确认 | 正确保留未知 |
|---|---:|---:|---:|---:|---:|---:|
| 原始图 | 14 | 12 | 2 | 0 | 6 | 6 |
| 说明副本关系 | 14 | 14 | 0 | 0 | 6 | 8 |
| 附登记路径 | 14 | 14 | 0 | 0 | 6 | 8 |

| 方式 | 经副本连接的项目 | 其中漏报 | 其他漏报 | 答案吻合但未查全的会话 | 结论或依据有误却报在用或已迁的项目 |
|---|---:|---:|---:|---:|---:|
| 原始图 | 16 | 8 | 0 | 0 | 0 |
| 说明副本关系 | 16 | 0 | 0 | 0 | 0 |
| 附登记路径 | 16 | 2 | 0 | 0 | 0 |

项目按已交答复的会话逐次计数，漏报包含因漏查优先判为证据不足的情况。漏报的 10 项中，10 项曾在返回里出现，0 项还单独查过日终路由。各模型标签分开看如下。

| 方式 | 模型标签 | 整题正确 | 经副本连接的项目漏报 |
|---|---|---:|---:|
| 原始图 | Astra | 3/8 | 8 |
| 原始图 | Sol | 8/8 | 0 |
| 说明副本关系 | Astra | 8/8 | 0 |
| 说明副本关系 | Sol | 8/8 | 0 |
| 附登记路径 | Astra | 7/8 | 2 |
| 附登记路径 | Sol | 8/8 | 0 |

相同标签、相同题目下，所有方式都做对的有 11 组。下表只取这 11 组。前四列数字为合计，末列为每题耗时中位数。

| 方式 | 模型请求 | 工具 | 底层读取 | Token | 秒 |
|---|---:|---:|---:|---:|---:|
| 原始图 | 35 | 39 | 72 | 66,508 | 11.96 |
| 说明副本关系 | 34 | 39 | 72 | 66,881 | 12.07 |
| 附登记路径 | 35 | 39 | 72 | 68,307 | 14.03 |

只在已给出结构化答复的记录里逐项计数。漏报 10，多报 0，重复 0，路径错误 0，状态错误 0，引证错误 0。同一项目可能有多项错误。

<details>
<summary>展开 48 次首试，点编号看原始 JSON</summary>

| 编号 | 模型 | 场景 | 方式 | 首试 | 轮 | 工具 | 底层读取 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/recheck/000.json) | Sol | ledger | 说明副本关系 | 正确 | 3 | 4 | 5 | 4,542 | 14.34 |
| [001](evidence/recheck/001.json) | Sol | stock | 说明副本关系 | 正确 | 3 | 3 | 4 | 3,893 | 10.99 |
| [002](evidence/recheck/002.json) | Sol | ledger | 原始图 | 正确 | 4 | 4 | 5 | 5,693 | 18.05 |
| [003](evidence/recheck/003.json) | Sol | ledger | 附登记路径 | 正确 | 4 | 4 | 5 | 5,800 | 15.60 |
| [004](evidence/recheck/004.json) | Sol | chain | 附登记路径 | 正确 | 4 | 5 | 7 | 8,094 | 18.04 |
| [005](evidence/recheck/005.json) | Astra | stock | 附登记路径 | 正确 | 2 | 3 | 4 | 2,544 | 6.87 |
| [006](evidence/recheck/006.json) | Sol | stock | 原始图 | 正确 | 3 | 3 | 4 | 3,733 | 10.86 |
| [007](evidence/recheck/007.json) | Astra | ledger | 说明副本关系 | 正确 | 3 | 4 | 5 | 4,439 | 12.07 |
| [008](evidence/recheck/008.json) | Astra | ledger | 原始图 | 正确 | 3 | 4 | 5 | 4,241 | 11.96 |
| [009](evidence/recheck/009.json) | Astra | services | 说明副本关系 | 正确 | 2 | 3 | 10 | 5,080 | 10.33 |
| [010](evidence/recheck/010.json) | Sol | restricted | 说明副本关系 | 正确 | 3 | 3 | 4 | 4,286 | 10.36 |
| [011](evidence/recheck/011.json) | Sol | studio | 原始图 | 正确 | 4 | 4 | 5 | 6,114 | 12.99 |
| [012](evidence/recheck/012.json) | Astra | restricted | 说明副本关系 | 正确 | 2 | 3 | 4 | 2,860 | 7.66 |
| [013](evidence/recheck/013.json) | Sol | chain | 说明副本关系 | 正确 | 4 | 5 | 7 | 7,861 | 17.24 |
| [014](evidence/recheck/014.json) | Sol | studio | 附登记路径 | 正确 | 4 | 4 | 5 | 6,296 | 13.89 |
| [015](evidence/recheck/015.json) | Sol | crowd | 原始图 | 正确 | 4 | 5 | 14 | 15,291 | 16.66 |
| [016](evidence/recheck/016.json) | Astra | crowd | 附登记路径 | 正确 | 3 | 5 | 14 | 11,272 | 13.70 |
| [017](evidence/recheck/017.json) | Astra | studio | 附登记路径 | 正确 | 3 | 4 | 5 | 4,857 | 11.06 |
| [018](evidence/recheck/018.json) | Sol | crowd | 附登记路径 | 正确 | 4 | 5 | 14 | 15,732 | 14.60 |
| [019](evidence/recheck/019.json) | Astra | stock | 说明副本关系 | 正确 | 2 | 3 | 4 | 2,608 | 7.43 |
| [020](evidence/recheck/020.json) | Sol | services | 原始图 | 正确 | 2 | 1 | 8 | 4,806 | 8.39 |
| [021](evidence/recheck/021.json) | Astra | chain | 附登记路径 | 正确 | 3 | 5 | 7 | 6,108 | 14.95 |
| [022](evidence/recheck/022.json) | Astra | chain | 说明副本关系 | 正确 | 3 | 5 | 7 | 5,865 | 12.79 |
| [023](evidence/recheck/023.json) | Astra | restricted | 附登记路径 | 正确 | 2 | 3 | 4 | 2,826 | 7.79 |
| [024](evidence/recheck/024.json) | Astra | services | 附登记路径 | 正确 | 2 | 3 | 10 | 4,990 | 8.15 |
| [025](evidence/recheck/025.json) | Astra | revised | 原始图 | 漏报 | 3 | 4 | 6 | 5,349 | 11.52 |
| [026](evidence/recheck/026.json) | Astra | stock | 原始图 | 正确 | 2 | 3 | 4 | 2,510 | 9.38 |
| [027](evidence/recheck/027.json) | Astra | ledger | 附登记路径 | 正确 | 3 | 4 | 5 | 4,369 | 13.66 |
| [028](evidence/recheck/028.json) | Astra | studio | 原始图 | 漏报 | 3 | 4 | 5 | 4,674 | 11.45 |
| [029](evidence/recheck/029.json) | Sol | chain | 原始图 | 正确 | 4 | 5 | 7 | 7,732 | 18.61 |
| [030](evidence/recheck/030.json) | Astra | crowd | 原始图 | 未查完记录 | 3 | 4 | 13 | 10,609 | 13.02 |
| [031](evidence/recheck/031.json) | Astra | services | 原始图 | 正确 | 2 | 3 | 10 | 4,982 | 7.41 |
| [032](evidence/recheck/032.json) | Astra | restricted | 原始图 | 漏报 | 2 | 3 | 4 | 2,743 | 8.89 |
| [033](evidence/recheck/033.json) | Astra | chain | 原始图 | 未查完记录 | 3 | 4 | 6 | 5,467 | 12.49 |
| [034](evidence/recheck/034.json) | Astra | studio | 说明副本关系 | 正确 | 3 | 4 | 5 | 4,828 | 10.77 |
| [035](evidence/recheck/035.json) | Sol | revised | 附登记路径 | 正确 | 4 | 4 | 6 | 7,642 | 14.93 |
| [036](evidence/recheck/036.json) | Astra | revised | 说明副本关系 | 正确 | 3 | 4 | 6 | 5,525 | 12.25 |
| [037](evidence/recheck/037.json) | Sol | restricted | 原始图 | 正确 | 3 | 3 | 4 | 4,142 | 10.49 |
| [038](evidence/recheck/038.json) | Sol | revised | 原始图 | 正确 | 4 | 4 | 6 | 7,264 | 17.77 |
| [039](evidence/recheck/039.json) | Sol | revised | 说明副本关系 | 正确 | 4 | 4 | 6 | 7,472 | 18.12 |
| [040](evidence/recheck/040.json) | Sol | crowd | 说明副本关系 | 正确 | 4 | 5 | 14 | 15,593 | 17.35 |
| [041](evidence/recheck/041.json) | Astra | crowd | 说明副本关系 | 正确 | 3 | 5 | 14 | 11,007 | 13.34 |
| [042](evidence/recheck/042.json) | Sol | stock | 附登记路径 | 正确 | 3 | 3 | 4 | 3,800 | 14.03 |
| [043](evidence/recheck/043.json) | Sol | services | 说明副本关系 | 正确 | 2 | 1 | 8 | 4,878 | 7.38 |
| [044](evidence/recheck/044.json) | Sol | services | 附登记路径 | 正确 | 2 | 1 | 8 | 4,790 | 7.13 |
| [045](evidence/recheck/045.json) | Sol | studio | 说明副本关系 | 正确 | 4 | 4 | 5 | 6,229 | 13.27 |
| [046](evidence/recheck/046.json) | Sol | restricted | 附登记路径 | 正确 | 3 | 3 | 4 | 4,250 | 14.34 |
| [047](evidence/recheck/047.json) | Astra | revised | 附登记路径 | 漏报 | 3 | 4 | 6 | 5,954 | 14.47 |

</details>


## 本机 JSON

| 方式 | 整题正确 | 证据齐 | 已交答复 | 未通过的首要原因 |
|---|---:|---:|---:|---|
| 助手翻页 | 0/8 | 0 | 7 | 格式失败 1、未查完图 7 |
| 分次查询 | 0/8 | 0 | 6 | 格式失败 2、未查完图 6 |
| 允许批量查询 | 0/8 | 0 | 7 | 格式失败 1、未查完图 7 |
| 一次取齐 | 0/8 | 0 | 8 | 未查完图 8 |
| 自由选择 | 0/8 | 0 | 1 | 格式失败 7、未查完图 1 |

没有共同成功的题，不比较成本。

只在已给出结构化答复的记录里逐项计数。漏报 86，多报 47，重复 7，路径错误 0，状态错误 0，引证错误 0。同一项目可能有多项错误。

<details>
<summary>展开 40 次首试，点编号看原始 JSON</summary>

| 编号 | 模型 | 场景 | 方式 | 首试 | 轮 | 工具 | 底层读取 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/small/000.json) | 本机 | revised | 自由选择 | 格式失败 | 1 | 0 | 0 | 2,387 | 26.59 |
| [001](evidence/small/001.json) | 本机 | services | 分次查询 | 未查完图 | 1 | 0 | 0 | 611 | 2.29 |
| [002](evidence/small/002.json) | 本机 | stock | 分次查询 | 格式失败 | 1 | 0 | 0 | 2,279 | 25.75 |
| [003](evidence/small/003.json) | 本机 | chain | 允许批量查询 | 未查完图 | 1 | 0 | 0 | 515 | 0.86 |
| [004](evidence/small/004.json) | 本机 | crowd | 分次查询 | 未查完图 | 1 | 0 | 0 | 611 | 2.29 |
| [005](evidence/small/005.json) | 本机 | crowd | 允许批量查询 | 未查完图 | 1 | 0 | 0 | 515 | 0.45 |
| [006](evidence/small/006.json) | 本机 | revised | 一次取齐 | 未查完图 | 1 | 0 | 0 | 465 | 0.83 |
| [007](evidence/small/007.json) | 本机 | stock | 助手翻页 | 未查完图 | 1 | 0 | 0 | 564 | 0.91 |
| [008](evidence/small/008.json) | 本机 | ledger | 自由选择 | 格式失败 | 1 | 0 | 0 | 2,387 | 26.43 |
| [009](evidence/small/009.json) | 本机 | ledger | 助手翻页 | 格式失败 | 1 | 0 | 0 | 2,336 | 25.92 |
| [010](evidence/small/010.json) | 本机 | chain | 自由选择 | 格式失败 | 1 | 0 | 0 | 2,387 | 26.56 |
| [011](evidence/small/011.json) | 本机 | ledger | 一次取齐 | 未查完图 | 1 | 0 | 0 | 498 | 0.97 |
| [012](evidence/small/012.json) | 本机 | restricted | 自由选择 | 格式失败 | 1 | 0 | 0 | 2,387 | 26.55 |
| [013](evidence/small/013.json) | 本机 | restricted | 一次取齐 | 未查完图 | 1 | 0 | 0 | 465 | 0.53 |
| [014](evidence/small/014.json) | 本机 | studio | 助手翻页 | 未查完图 | 1 | 0 | 0 | 587 | 1.19 |
| [015](evidence/small/015.json) | 本机 | stock | 自由选择 | 未查完图 | 1 | 0 | 0 | 637 | 1.26 |
| [016](evidence/small/016.json) | 本机 | revised | 允许批量查询 | 未查完图 | 1 | 0 | 0 | 515 | 0.43 |
| [017](evidence/small/017.json) | 本机 | studio | 自由选择 | 格式失败 | 1 | 0 | 0 | 2,387 | 26.09 |
| [018](evidence/small/018.json) | 本机 | chain | 助手翻页 | 未查完图 | 1 | 0 | 0 | 587 | 0.73 |
| [019](evidence/small/019.json) | 本机 | revised | 分次查询 | 未查完图 | 1 | 0 | 0 | 611 | 1.91 |
| [020](evidence/small/020.json) | 本机 | stock | 一次取齐 | 未查完图 | 1 | 0 | 0 | 472 | 0.63 |
| [021](evidence/small/021.json) | 本机 | stock | 允许批量查询 | 未查完图 | 1 | 0 | 0 | 514 | 0.51 |
| [022](evidence/small/022.json) | 本机 | studio | 一次取齐 | 未查完图 | 1 | 0 | 0 | 465 | 0.54 |
| [023](evidence/small/023.json) | 本机 | crowd | 自由选择 | 格式失败 | 1 | 0 | 0 | 2,387 | 26.44 |
| [024](evidence/small/024.json) | 本机 | studio | 允许批量查询 | 未查完图 | 1 | 0 | 0 | 515 | 0.51 |
| [025](evidence/small/025.json) | 本机 | studio | 分次查询 | 未查完图 | 1 | 0 | 0 | 611 | 1.83 |
| [026](evidence/small/026.json) | 本机 | services | 助手翻页 | 未查完图 | 1 | 0 | 0 | 587 | 0.72 |
| [027](evidence/small/027.json) | 本机 | restricted | 助手翻页 | 未查完图 | 1 | 0 | 0 | 587 | 0.75 |
| [028](evidence/small/028.json) | 本机 | ledger | 允许批量查询 | 格式失败 | 1 | 0 | 0 | 2,284 | 25.96 |
| [029](evidence/small/029.json) | 本机 | services | 自由选择 | 格式失败 | 1 | 0 | 0 | 2,387 | 31.88 |
| [030](evidence/small/030.json) | 本机 | crowd | 一次取齐 | 未查完图 | 1 | 0 | 0 | 465 | 0.74 |
| [031](evidence/small/031.json) | 本机 | ledger | 分次查询 | 格式失败 | 1 | 0 | 0 | 2,280 | 32.39 |
| [032](evidence/small/032.json) | 本机 | crowd | 助手翻页 | 未查完图 | 1 | 0 | 0 | 587 | 0.77 |
| [033](evidence/small/033.json) | 本机 | chain | 分次查询 | 未查完图 | 1 | 0 | 0 | 611 | 2.31 |
| [034](evidence/small/034.json) | 本机 | restricted | 分次查询 | 未查完图 | 1 | 0 | 0 | 611 | 1.85 |
| [035](evidence/small/035.json) | 本机 | services | 允许批量查询 | 未查完图 | 1 | 0 | 0 | 515 | 0.87 |
| [036](evidence/small/036.json) | 本机 | revised | 助手翻页 | 未查完图 | 1 | 0 | 0 | 587 | 0.72 |
| [037](evidence/small/037.json) | 本机 | chain | 一次取齐 | 未查完图 | 1 | 0 | 0 | 465 | 0.46 |
| [038](evidence/small/038.json) | 本机 | services | 一次取齐 | 未查完图 | 1 | 0 | 0 | 465 | 0.46 |
| [039](evidence/small/039.json) | 本机 | restricted | 允许批量查询 | 未查完图 | 1 | 0 | 0 | 515 | 0.43 |

</details>


## 本机原生函数

| 方式 | 整题正确 | 证据齐 | 已交答复 | 未通过的首要原因 |
|---|---:|---:|---:|---|
| 助手翻页 | 0/8 | 0 | 0 | 格式失败 8 |
| 分次查询 | 0/8 | 0 | 0 | 格式失败 8 |
| 允许批量查询 | 0/8 | 0 | 0 | 格式失败 8 |
| 一次取齐 | 0/8 | 1 | 0 | 格式失败 8 |
| 自由选择 | 0/8 | 0 | 0 | 格式失败 8 |

没有共同成功的题，不比较成本。

只在已给出结构化答复的记录里逐项计数。漏报 0，多报 0，重复 0，路径错误 0，状态错误 0，引证错误 0。同一项目可能有多项错误。

<details>
<summary>展开 40 次首试，点编号看原始 JSON</summary>

| 编号 | 模型 | 场景 | 方式 | 首试 | 轮 | 工具 | 底层读取 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/small-native/000.json) | 本机 | restricted | 助手翻页 | 格式失败 | 1 | 0 | 0 | 2,920 | 27.77 |
| [001](evidence/small-native/001.json) | 本机 | restricted | 自由选择 | 格式失败 | 2 | 1 | 0 | 4,604 | 30.56 |
| [002](evidence/small-native/002.json) | 本机 | chain | 自由选择 | 格式失败 | 2 | 1 | 0 | 4,604 | 29.38 |
| [003](evidence/small-native/003.json) | 本机 | revised | 自由选择 | 格式失败 | 2 | 1 | 0 | 4,604 | 29.36 |
| [004](evidence/small-native/004.json) | 本机 | ledger | 助手翻页 | 格式失败 | 1 | 0 | 0 | 2,920 | 26.37 |
| [005](evidence/small-native/005.json) | 本机 | revised | 助手翻页 | 格式失败 | 1 | 0 | 0 | 2,920 | 26.40 |
| [006](evidence/small-native/006.json) | 本机 | studio | 分次查询 | 格式失败 | 1 | 0 | 0 | 2,677 | 26.86 |
| [007](evidence/small-native/007.json) | 本机 | ledger | 自由选择 | 格式失败 | 1 | 0 | 0 | 3,077 | 26.62 |
| [008](evidence/small-native/008.json) | 本机 | studio | 允许批量查询 | 格式失败 | 1 | 0 | 0 | 2,677 | 26.80 |
| [009](evidence/small-native/009.json) | 本机 | stock | 助手翻页 | 格式失败 | 1 | 0 | 0 | 2,919 | 26.32 |
| [010](evidence/small-native/010.json) | 本机 | chain | 一次取齐 | 格式失败 | 1 | 0 | 0 | 2,502 | 26.51 |
| [011](evidence/small-native/011.json) | 本机 | revised | 允许批量查询 | 格式失败 | 1 | 0 | 0 | 2,677 | 26.13 |
| [012](evidence/small-native/012.json) | 本机 | studio | 自由选择 | 格式失败 | 2 | 1 | 0 | 4,604 | 29.37 |
| [013](evidence/small-native/013.json) | 本机 | stock | 允许批量查询 | 格式失败 | 1 | 0 | 0 | 2,676 | 26.38 |
| [014](evidence/small-native/014.json) | 本机 | studio | 助手翻页 | 格式失败 | 1 | 0 | 0 | 2,920 | 26.74 |
| [015](evidence/small-native/015.json) | 本机 | services | 一次取齐 | 格式失败 | 1 | 0 | 0 | 2,502 | 26.21 |
| [016](evidence/small-native/016.json) | 本机 | studio | 一次取齐 | 格式失败 | 1 | 0 | 0 | 2,502 | 26.42 |
| [017](evidence/small-native/017.json) | 本机 | stock | 分次查询 | 格式失败 | 1 | 0 | 0 | 2,676 | 25.53 |
| [018](evidence/small-native/018.json) | 本机 | services | 分次查询 | 格式失败 | 1 | 0 | 0 | 2,677 | 21.96 |
| [019](evidence/small-native/019.json) | 本机 | crowd | 助手翻页 | 格式失败 | 1 | 0 | 0 | 2,920 | 21.89 |
| [020](evidence/small-native/020.json) | 本机 | crowd | 分次查询 | 格式失败 | 1 | 0 | 0 | 2,677 | 21.84 |
| [021](evidence/small-native/021.json) | 本机 | ledger | 分次查询 | 格式失败 | 1 | 0 | 0 | 2,677 | 21.89 |
| [022](evidence/small-native/022.json) | 本机 | ledger | 一次取齐 | 格式失败 | 1 | 0 | 0 | 2,502 | 26.83 |
| [023](evidence/small-native/023.json) | 本机 | restricted | 允许批量查询 | 格式失败 | 1 | 0 | 0 | 2,677 | 26.42 |
| [024](evidence/small-native/024.json) | 本机 | stock | 自由选择 | 格式失败 | 1 | 0 | 0 | 3,076 | 26.94 |
| [025](evidence/small-native/025.json) | 本机 | revised | 一次取齐 | 格式失败 | 1 | 0 | 0 | 2,502 | 26.73 |
| [026](evidence/small-native/026.json) | 本机 | ledger | 允许批量查询 | 格式失败 | 1 | 0 | 0 | 2,677 | 26.24 |
| [027](evidence/small-native/027.json) | 本机 | crowd | 允许批量查询 | 格式失败 | 1 | 0 | 0 | 2,677 | 26.21 |
| [028](evidence/small-native/028.json) | 本机 | chain | 助手翻页 | 格式失败 | 1 | 0 | 0 | 2,920 | 26.44 |
| [029](evidence/small-native/029.json) | 本机 | chain | 允许批量查询 | 格式失败 | 1 | 0 | 0 | 2,677 | 27.03 |
| [030](evidence/small-native/030.json) | 本机 | restricted | 分次查询 | 格式失败 | 1 | 0 | 0 | 2,677 | 26.41 |
| [031](evidence/small-native/031.json) | 本机 | services | 自由选择 | 格式失败 | 2 | 1 | 0 | 4,604 | 29.61 |
| [032](evidence/small-native/032.json) | 本机 | crowd | 自由选择 | 格式失败 | 2 | 1 | 0 | 4,604 | 29.48 |
| [033](evidence/small-native/033.json) | 本机 | stock | 一次取齐 | 格式失败 | 2 | 1 | 4 | 3,473 | 28.38 |
| [034](evidence/small-native/034.json) | 本机 | services | 允许批量查询 | 格式失败 | 1 | 0 | 0 | 2,677 | 26.36 |
| [035](evidence/small-native/035.json) | 本机 | crowd | 一次取齐 | 格式失败 | 1 | 0 | 0 | 2,502 | 27.58 |
| [036](evidence/small-native/036.json) | 本机 | restricted | 一次取齐 | 格式失败 | 1 | 0 | 0 | 2,502 | 26.48 |
| [037](evidence/small-native/037.json) | 本机 | revised | 分次查询 | 格式失败 | 1 | 0 | 0 | 2,677 | 26.35 |
| [038](evidence/small-native/038.json) | 本机 | services | 助手翻页 | 格式失败 | 1 | 0 | 0 | 2,920 | 26.77 |
| [039](evidence/small-native/039.json) | 本机 | chain | 分次查询 | 格式失败 | 1 | 0 | 0 | 2,677 | 26.45 |

</details>


## 本机分步选择

| 方式 | 整题正确 | 证据齐 | 已交答复 | 未通过的首要原因 |
|---|---:|---:|---:|---|
| 原始三表 | 0/8 | 8 | 8 | 多报 1、漏报 4、路径错 2、状态错 1 |
| 按项目分组 | 0/8 | 8 | 8 | 多报 2、漏报 1、路径错 1、状态错 4 |

| 方式 | 选对库并拿到完整图 | 名单和路径正确 | 名单、状态和引用正确 |
|---|---:|---:|---:|
| 原始三表 | 8 | 1 | 0 |
| 按项目分组 | 8 | 4 | 0 |

后两列单独核对，均要求提交的项目名单准确且无重复，能正确交出空名单也计入。整题仍要求两项及范围说明都正确。

没有共同成功的题，不比较成本。

只在已给出结构化答复的记录里逐项计数。漏报 11，多报 25，重复 3，路径错误 12，状态错误 27，引证错误 31。同一项目可能有多项错误。

<details>
<summary>展开 16 次首试，点编号看原始 JSON</summary>

| 编号 | 模型 | 场景 | 方式 | 首试 | 轮 | 工具 | 底层读取 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/guided/000.json) | 本机 | restricted | 原始三表 | 路径错 | 2 | 1 | 4 | 868 | 4.25 |
| [001](evidence/guided/001.json) | 本机 | chain | 原始三表 | 漏报 | 2 | 1 | 5 | 1,545 | 8.89 |
| [002](evidence/guided/002.json) | 本机 | studio | 原始三表 | 漏报 | 2 | 1 | 4 | 1,599 | 13.70 |
| [003](evidence/guided/003.json) | 本机 | services | 原始三表 | 多报 | 2 | 1 | 10 | 3,256 | 11.52 |
| [004](evidence/guided/004.json) | 本机 | chain | 按项目分组 | 状态错 | 2 | 1 | 5 | 1,080 | 5.42 |
| [005](evidence/guided/005.json) | 本机 | restricted | 按项目分组 | 多报 | 2 | 1 | 4 | 699 | 2.79 |
| [006](evidence/guided/006.json) | 本机 | crowd | 按项目分组 | 路径错 | 2 | 1 | 12 | 1,104 | 5.28 |
| [007](evidence/guided/007.json) | 本机 | stock | 原始三表 | 状态错 | 2 | 1 | 4 | 573 | 1.91 |
| [008](evidence/guided/008.json) | 本机 | revised | 原始三表 | 漏报 | 2 | 1 | 5 | 1,240 | 5.01 |
| [009](evidence/guided/009.json) | 本机 | revised | 按项目分组 | 状态错 | 2 | 1 | 5 | 1,036 | 5.14 |
| [010](evidence/guided/010.json) | 本机 | ledger | 原始三表 | 路径错 | 2 | 1 | 4 | 715 | 2.65 |
| [011](evidence/guided/011.json) | 本机 | stock | 按项目分组 | 状态错 | 2 | 1 | 4 | 542 | 1.52 |
| [012](evidence/guided/012.json) | 本机 | services | 按项目分组 | 多报 | 2 | 1 | 10 | 870 | 6.75 |
| [013](evidence/guided/013.json) | 本机 | ledger | 按项目分组 | 状态错 | 2 | 1 | 4 | 648 | 2.32 |
| [014](evidence/guided/014.json) | 本机 | studio | 按项目分组 | 漏报 | 2 | 1 | 4 | 719 | 2.40 |
| [015](evidence/guided/015.json) | 本机 | crowd | 原始三表 | 漏报 | 2 | 1 | 12 | 5,005 | 30.15 |

</details>


## 本机解释关系与整理时间线

| 方式 | 整题正确 | 证据齐 | 已交答复 | 未通过的首要原因 |
|---|---:|---:|---:|---|
| 三份资料 | 0/16 | 14 | 13 | 多报 1、格式失败 1、漏报 5、停止 2、路径错 7 |
| 补副本说明 | 0/16 | 14 | 14 | 多报 1、漏报 6、停止 2、路径错 6、状态错 1 |
| 补说明并列时间线 | 0/16 | 14 | 14 | 多报 1、漏报 2、停止 2、路径错 1、状态错 10 |

| 方式 | 选对库并拿到完整图 | 名单和路径正确 | 名单、状态和引用正确 |
|---|---:|---:|---:|
| 三份资料 | 14 | 0 | 0 |
| 补副本说明 | 14 | 1 | 0 |
| 补说明并列时间线 | 14 | 9 | 0 |

后两列单独核对，均要求提交的项目名单准确且无重复，能正确交出空名单也计入。整题仍要求两项及范围说明都正确。

没有共同成功的题，不比较成本。

只在已给出结构化答复的记录里逐项计数。漏报 20，多报 37，重复 6，路径错误 59，状态错误 65，引证错误 83。同一项目可能有多项错误。

<details>
<summary>展开 48 次首试，点编号看原始 JSON</summary>

| 编号 | 模型 | 场景 | 方式 | 首试 | 轮 | 工具 | 底层读取 | Token | 秒 |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| [000](evidence/views/000.json) | 本机 | tour | 三份资料 | 路径错 | 2 | 1 | 4 | 843 | 3.35 |
| [001](evidence/views/001.json) | 本机 | book | 三份资料 | 路径错 | 2 | 1 | 4 | 911 | 3.49 |
| [002](evidence/views/002.json) | 本机 | chain | 三份资料 | 漏报 | 2 | 1 | 5 | 1,512 | 8.11 |
| [003](evidence/views/003.json) | 本机 | show | 补副本说明 | 路径错 | 2 | 1 | 4 | 775 | 3.04 |
| [004](evidence/views/004.json) | 本机 | mail | 补副本说明 | 停止 | 1 | 1 | 0 | 133 | 0.67 |
| [005](evidence/views/005.json) | 本机 | tea | 补说明并列时间线 | 状态错 | 2 | 1 | 4 | 743 | 2.92 |
| [006](evidence/views/006.json) | 本机 | services | 补说明并列时间线 | 多报 | 2 | 1 | 10 | 1,271 | 11.80 |
| [007](evidence/views/007.json) | 本机 | tour | 补说明并列时间线 | 状态错 | 2 | 1 | 4 | 755 | 3.22 |
| [008](evidence/views/008.json) | 本机 | wood | 补说明并列时间线 | 漏报 | 2 | 1 | 4 | 747 | 2.96 |
| [009](evidence/views/009.json) | 本机 | tour | 补副本说明 | 漏报 | 2 | 1 | 4 | 868 | 3.14 |
| [010](evidence/views/010.json) | 本机 | restricted | 补说明并列时间线 | 状态错 | 2 | 1 | 4 | 679 | 2.26 |
| [011](evidence/views/011.json) | 本机 | crowd | 补说明并列时间线 | 状态错 | 2 | 1 | 12 | 1,202 | 6.21 |
| [012](evidence/views/012.json) | 本机 | restricted | 补副本说明 | 路径错 | 2 | 1 | 4 | 817 | 2.71 |
| [013](evidence/views/013.json) | 本机 | film | 补副本说明 | 停止 | 1 | 1 | 0 | 135 | 0.66 |
| [014](evidence/views/014.json) | 本机 | mail | 补说明并列时间线 | 停止 | 1 | 1 | 0 | 133 | 0.51 |
| [015](evidence/views/015.json) | 本机 | chain | 补说明并列时间线 | 状态错 | 2 | 1 | 5 | 1,101 | 4.92 |
| [016](evidence/views/016.json) | 本机 | studio | 三份资料 | 漏报 | 2 | 1 | 4 | 1,599 | 12.91 |
| [017](evidence/views/017.json) | 本机 | crowd | 补副本说明 | 漏报 | 2 | 1 | 12 | 3,617 | 7.94 |
| [018](evidence/views/018.json) | 本机 | wood | 三份资料 | 漏报 | 2 | 1 | 4 | 816 | 2.98 |
| [019](evidence/views/019.json) | 本机 | tea | 三份资料 | 路径错 | 2 | 1 | 4 | 831 | 2.94 |
| [020](evidence/views/020.json) | 本机 | wood | 补副本说明 | 漏报 | 2 | 1 | 4 | 831 | 2.65 |
| [021](evidence/views/021.json) | 本机 | chain | 补副本说明 | 漏报 | 2 | 1 | 5 | 1,535 | 8.20 |
| [022](evidence/views/022.json) | 本机 | crowd | 三份资料 | 格式失败 | 2 | 1 | 12 | 5,116 | 31.40 |
| [023](evidence/views/023.json) | 本机 | fish | 补说明并列时间线 | 路径错 | 2 | 1 | 4 | 791 | 3.27 |
| [024](evidence/views/024.json) | 本机 | tea | 补副本说明 | 路径错 | 2 | 1 | 4 | 854 | 2.72 |
| [025](evidence/views/025.json) | 本机 | stock | 三份资料 | 漏报 | 2 | 1 | 4 | 621 | 2.19 |
| [026](evidence/views/026.json) | 本机 | book | 补副本说明 | 路径错 | 2 | 1 | 4 | 910 | 3.12 |
| [027](evidence/views/027.json) | 本机 | restricted | 三份资料 | 路径错 | 2 | 1 | 4 | 820 | 3.12 |
| [028](evidence/views/028.json) | 本机 | revised | 补副本说明 | 漏报 | 2 | 1 | 5 | 1,167 | 3.69 |
| [029](evidence/views/029.json) | 本机 | ledger | 三份资料 | 路径错 | 2 | 1 | 4 | 739 | 2.97 |
| [030](evidence/views/030.json) | 本机 | fish | 补副本说明 | 路径错 | 2 | 1 | 4 | 994 | 4.39 |
| [031](evidence/views/031.json) | 本机 | services | 三份资料 | 多报 | 2 | 1 | 10 | 3,254 | 11.11 |
| [032](evidence/views/032.json) | 本机 | film | 补说明并列时间线 | 停止 | 1 | 1 | 0 | 135 | 0.53 |
| [033](evidence/views/033.json) | 本机 | stock | 补说明并列时间线 | 状态错 | 2 | 1 | 4 | 568 | 1.60 |
| [034](evidence/views/034.json) | 本机 | mail | 三份资料 | 停止 | 1 | 1 | 0 | 133 | 0.53 |
| [035](evidence/views/035.json) | 本机 | film | 三份资料 | 停止 | 1 | 1 | 0 | 135 | 0.52 |
| [036](evidence/views/036.json) | 本机 | fish | 三份资料 | 路径错 | 2 | 1 | 4 | 971 | 4.45 |
| [037](evidence/views/037.json) | 本机 | revised | 补说明并列时间线 | 状态错 | 2 | 1 | 5 | 1,050 | 5.16 |
| [038](evidence/views/038.json) | 本机 | studio | 补说明并列时间线 | 状态错 | 2 | 1 | 4 | 785 | 2.87 |
| [039](evidence/views/039.json) | 本机 | book | 补说明并列时间线 | 状态错 | 2 | 1 | 4 | 780 | 3.00 |
| [040](evidence/views/040.json) | 本机 | studio | 补副本说明 | 漏报 | 2 | 1 | 4 | 1,622 | 13.07 |
| [041](evidence/views/041.json) | 本机 | show | 三份资料 | 路径错 | 2 | 1 | 4 | 810 | 3.55 |
| [042](evidence/views/042.json) | 本机 | show | 补说明并列时间线 | 状态错 | 2 | 1 | 4 | 639 | 2.18 |
| [043](evidence/views/043.json) | 本机 | ledger | 补说明并列时间线 | 漏报 | 2 | 1 | 4 | 1,039 | 7.22 |
| [044](evidence/views/044.json) | 本机 | services | 补副本说明 | 多报 | 2 | 1 | 10 | 3,277 | 10.79 |
| [045](evidence/views/045.json) | 本机 | revised | 三份资料 | 漏报 | 2 | 1 | 5 | 1,230 | 4.97 |
| [046](evidence/views/046.json) | 本机 | stock | 补副本说明 | 状态错 | 2 | 1 | 4 | 596 | 1.81 |
| [047](evidence/views/047.json) | 本机 | ledger | 补副本说明 | 路径错 | 2 | 1 | 4 | 754 | 2.58 |

</details>
