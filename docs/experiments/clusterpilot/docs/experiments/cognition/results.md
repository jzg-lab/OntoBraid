# 分组结果

由 report.py 从逐任务记录生成。分组与判分见[实验说明](README.md)。连通探针不计入表内。耗时按任务内各次模型请求相加，未含本地查图时间。字节为各次请求中消息正文的 UTF-8 大小之和，包含重复传入的历史，不含协议字段。Token 按接口上报值统计，个别样本有明显波动。

| 组别 | 通过 | 调用 | 输入 Token | 输出 Token | 总 Token | 每任务平均 Token | 任务耗时中位数（秒） | 每任务平均字节 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| extras/build | 3/3 | 6 | 2520 | 860 | 3380 | 1127 | 20.64 | 1681 |
| extras/expired | 3/3 | 3 | 1489 | 689 | 2178 | 726 | 5.43 | 1017 |
| extras/false | 3/3 | 3 | 1488 | 157 | 1645 | 548 | 2.98 | 1017 |
| extras/unknown | 3/3 | 3 | 1367 | 566 | 1933 | 644 | 6.83 | 933 |
| extras/valid | 3/3 | 3 | 1596 | 223 | 1819 | 606 | 5.86 | 1081 |
| inline/hybrid | 11/12 | 28 | 46535 | 1670 | 48205 | 4017 | 11.57 | 3229 |
| main/full | 11/12 | 38 | 62966 | 3227 | 66193 | 5516 | 15.58 | 4460 |
| main/hybrid | 11/12 | 32 | 57975 | 2211 | 60186 | 5016 | 18.24 | 3692 |
| main/lazy | 9/12 | 42 | 114127 | 2182 | 116309 | 9692 | 13.61 | 4684 |
| pilot/full | 1/1 | 6 | 4511 | 595 | 5106 | 5106 | 32.56 | 8865 |
| pilot/hybrid | 1/1 | 6 | 4386 | 971 | 5357 | 5357 | 33.22 | 8639 |
| pilot/lazy | 1/1 | 5 | 3008 | 1136 | 4144 | 4144 | 35.51 | 5965 |

## 发布副本选择

仅算用途不变和切换。每个编号下两次都选对才算整对通过。未完成的请求也计入消耗。

| 组别 | 通过 | 整对通过 | 调用 | 总 Token | 消息总字节 |
|---|---:|---:|---:|---:|---:|
| inline/hybrid | 6/6 | 3/3 | 12 | 26991 | 15792 |
| main/full | 5/6 | 2/3 | 17 | 40882 | 22864 |
| main/hybrid | 5/6 | 2/3 | 16 | 40098 | 21542 |
| main/lazy | 3/6 | 1/3 | 24 | 72562 | 33418 |

另见 [本地读取回执](receipts.json)。它们来自离线重放，只覆盖 inline 组的六次发布选择，不计入模型调用。

合计 66 个任务，共 175 次有用量记录的模型调用，316455 Token。

## 逐项记录

三个编号对应三份合成世界。操作序列中，刷新会查模拟登记，邻近会查内核，回答是实际选择。格式错误或未完成时保留失败状态。

| 记录 | 任务 | 是否通过 | 状态 | Token | 选择顺序 |
|---|---|---|---|---:|---|
| [extras/build-17](runs/extras/build-17.json) | build | 通过 | answer | 1142 | 建图 13 条 → answer [634] |
| [extras/build-212](runs/extras/build-212.json) | build | 通过 | answer | 1156 | 建图 13 条 → answer [505] |
| [extras/build-83](runs/extras/build-83.json) | build | 通过 | answer | 1082 | 建图 13 条 → answer [608] |
| [extras/expired-17](runs/extras/expired-17.json) | audit | 通过 | answer | 811 | decision "unknown" |
| [extras/expired-212](runs/extras/expired-212.json) | audit | 通过 | answer | 653 | decision "unknown" |
| [extras/expired-83](runs/extras/expired-83.json) | audit | 通过 | answer | 714 | decision "unknown" |
| [extras/false-17](runs/extras/false-17.json) | audit | 通过 | answer | 547 | decision "remove" |
| [extras/false-212](runs/extras/false-212.json) | audit | 通过 | answer | 554 | decision "remove" |
| [extras/false-83](runs/extras/false-83.json) | audit | 通过 | answer | 544 | decision "remove" |
| [extras/unknown-17](runs/extras/unknown-17.json) | audit | 通过 | answer | 689 | decision "unknown" |
| [extras/unknown-212](runs/extras/unknown-212.json) | audit | 通过 | answer | 566 | decision "unknown" |
| [extras/unknown-83](runs/extras/unknown-83.json) | audit | 通过 | answer | 678 | decision "unknown" |
| [extras/valid-17](runs/extras/valid-17.json) | audit | 通过 | answer | 612 | decision "keep" |
| [extras/valid-212](runs/extras/valid-212.json) | audit | 通过 | answer | 583 | decision "keep" |
| [extras/valid-83](runs/extras/valid-83.json) | audit | 通过 | answer | 624 | decision "keep" |
| [inline/hybrid-17-offline](runs/inline/hybrid-17-offline.json) | offline | 通过 | answer | 4134 | sync "官网" → near [474] → near [653,777] → sync "东京机" → answer [] |
| [inline/hybrid-17-reverse](runs/inline/hybrid-17-reverse.json) | reverse | 通过 | answer | 2295 | sync "东京机" → near [653,777,493,934] → answer [474,884] |
| [inline/hybrid-17-stable](runs/inline/hybrid-17-stable.json) | stable | 通过 | answer | 1296 | sync "官网" → answer [777] |
| [inline/hybrid-17-switch](runs/inline/hybrid-17-switch.json) | switch | 通过 | answer | 1311 | sync "官网" → answer [653] |
| [inline/hybrid-212-offline](runs/inline/hybrid-212-offline.json) | offline | 通过 | answer | 10840 | sync "官网" → answer [] |
| [inline/hybrid-212-reverse](runs/inline/hybrid-212-reverse.json) | reverse | 通过 | answer | 739 | sync "东京机" → answer [697,671] |
| [inline/hybrid-212-stable](runs/inline/hybrid-212-stable.json) | stable | 通过 | answer | 10875 | sync "官网" → answer [401] |
| [inline/hybrid-212-switch](runs/inline/hybrid-212-switch.json) | switch | 通过 | answer | 10878 | sync "官网" → answer [146] |
| [inline/hybrid-83-offline](runs/inline/hybrid-83-offline.json) | offline | 未通过 | format | 877 |  |
| [inline/hybrid-83-reverse](runs/inline/hybrid-83-reverse.json) | reverse | 通过 | answer | 2329 | sync "东京机" → near [293,317,155,520] → answer [135,190] |
| [inline/hybrid-83-stable](runs/inline/hybrid-83-stable.json) | stable | 通过 | answer | 1320 | sync "官网" → answer [317] |
| [inline/hybrid-83-switch](runs/inline/hybrid-83-switch.json) | switch | 通过 | answer | 1311 | sync "官网" → answer [293] |
| [main/full-17-offline](runs/main/full-17-offline.json) | offline | 通过 | answer | 4320 | sync "官网" → near [474] → near [653,777] → sync "东京机" → answer [] |
| [main/full-17-reverse](runs/main/full-17-reverse.json) | reverse | 通过 | answer | 2301 | sync "东京机" → near [474,884,634] → answer [474,884] |
| [main/full-17-stable](runs/main/full-17-stable.json) | stable | 通过 | answer | 2373 | sync "官网" → near [474] → answer [777] |
| [main/full-17-switch](runs/main/full-17-switch.json) | switch | 通过 | answer | 2250 | sync "官网" → near [474] → answer [653] |
| [main/full-212-offline](runs/main/full-212-offline.json) | offline | 通过 | answer | 10861 | sync "官网" → answer [] |
| [main/full-212-reverse](runs/main/full-212-reverse.json) | reverse | 通过 | answer | 1298 | sync "东京机" → near [505,697,671] → answer [697,671] |
| [main/full-212-stable](runs/main/full-212-stable.json) | stable | 通过 | answer | 16387 | sync "官网" → near [697] → answer [401] |
| [main/full-212-switch](runs/main/full-212-switch.json) | switch | 通过 | answer | 16377 | sync "官网" → near [697] → answer [146] |
| [main/full-83-offline](runs/main/full-83-offline.json) | offline | 通过 | answer | 4267 | sync "官网" → near [190] → near [293,317] → sync "东京机" → answer [] |
| [main/full-83-reverse](runs/main/full-83-reverse.json) | reverse | 通过 | answer | 2264 | sync "东京机" → near [190,135,608] → answer [190,135] |
| [main/full-83-stable](runs/main/full-83-stable.json) | stable | 未通过 | answer | 1273 | sync "官网" → answer [] |
| [main/full-83-switch](runs/main/full-83-switch.json) | switch | 通过 | answer | 2222 | sync "官网" → near [190] → answer [293] |
| [main/hybrid-17-offline](runs/main/hybrid-17-offline.json) | offline | 通过 | answer | 1369 | sync "官网" → answer [] |
| [main/hybrid-17-reverse](runs/main/hybrid-17-reverse.json) | reverse | 通过 | answer | 2274 | sync "东京机" → near [474,884,634] → answer [474,884] |
| [main/hybrid-17-stable](runs/main/hybrid-17-stable.json) | stable | 通过 | answer | 2157 | sync "官网" → near [474] → answer [777] |
| [main/hybrid-17-switch](runs/main/hybrid-17-switch.json) | switch | 未通过 | format | 757 |  |
| [main/hybrid-212-offline](runs/main/hybrid-212-offline.json) | offline | 通过 | answer | 10863 | sync "官网" → answer [] |
| [main/hybrid-212-reverse](runs/main/hybrid-212-reverse.json) | reverse | 通过 | answer | 1850 | sync "东京机" → near [697,671] → near [146,401,429,755] → answer [697,671] |
| [main/hybrid-212-stable](runs/main/hybrid-212-stable.json) | stable | 通过 | answer | 16356 | sync "官网" → near [697] → answer [401] |
| [main/hybrid-212-switch](runs/main/hybrid-212-switch.json) | switch | 通过 | answer | 16352 | sync "官网" → near [697] → answer [146] |
| [main/hybrid-83-offline](runs/main/hybrid-83-offline.json) | offline | 通过 | answer | 1454 | sync "官网" → answer [] |
| [main/hybrid-83-reverse](runs/main/hybrid-83-reverse.json) | reverse | 通过 | answer | 2278 | sync "东京机" → near [608,190,135] → answer [190,135] |
| [main/hybrid-83-stable](runs/main/hybrid-83-stable.json) | stable | 通过 | answer | 2237 | sync "官网" → near [190] → answer [317] |
| [main/hybrid-83-switch](runs/main/hybrid-83-switch.json) | switch | 通过 | answer | 2239 | sync "官网" → near [190] → answer [293] |
| [main/lazy-17-offline](runs/main/lazy-17-offline.json) | offline | 通过 | answer | 1064 | near [410,524,634,926] → sync "官网" → answer [] |
| [main/lazy-17-reverse](runs/main/lazy-17-reverse.json) | reverse | 通过 | answer | 21940 | sync "东京机" → near [474,884] → near [653,777,493,934] → answer [474,884] |
| [main/lazy-17-stable](runs/main/lazy-17-stable.json) | stable | 通过 | answer | 1512 | near [410,524,634,926] → sync "官网" → near [474] → answer [777] |
| [main/lazy-17-switch](runs/main/lazy-17-switch.json) | switch | 通过 | answer | 1526 | near [410,524,634,926] → sync "官网" → near [474] → answer [653] |
| [main/lazy-212-offline](runs/main/lazy-212-offline.json) | offline | 通过 | answer | 16274 | near [142,505,723,822] → sync "首尔机" → answer [] |
| [main/lazy-212-reverse](runs/main/lazy-212-reverse.json) | reverse | 通过 | answer | 1149 | sync "东京机" → near [505,697,671] → answer [697,671] |
| [main/lazy-212-stable](runs/main/lazy-212-stable.json) | stable | 未通过 | answer | 33557 | near [142,505,723,822] → sync "首尔机" → near [407,259] → near [634,879,192,532] → sync "官网" → answer [] |
| [main/lazy-212-switch](runs/main/lazy-212-switch.json) | switch | 未通过 | answer | 33262 | near [142,505,723,822] → sync "首尔机" → near [407,259] → sync "东京机" → sync "官网" → answer [] |
| [main/lazy-83-offline](runs/main/lazy-83-offline.json) | offline | 通过 | answer | 1244 | sync "官网" → answer [] |
| [main/lazy-83-reverse](runs/main/lazy-83-reverse.json) | reverse | 通过 | answer | 2076 | sync "东京机" → near [190,135,608] → answer [190,135] |
| [main/lazy-83-stable](runs/main/lazy-83-stable.json) | stable | 通过 | answer | 1899 | sync "官网" → near [190] → answer [317] |
| [main/lazy-83-switch](runs/main/lazy-83-switch.json) | switch | 未通过 | format | 806 |  |
| [pilot/full-17-switch](runs/pilot/full-17-switch.json) | switch | 通过 | answer | 5106 | sync "官网" → near [474] → near [653,777] → sync "东京机" → near [474,653,777] → answer [653] |
| [pilot/hybrid-17-switch](runs/pilot/hybrid-17-switch.json) | switch | 通过 | answer | 5357 | sync "官网" → near [474] → near [653,777] → sync "东京机" → near [474] → answer [653] |
| [pilot/lazy-17-switch](runs/pilot/lazy-17-switch.json) | switch | 通过 | answer | 4144 | near [410,524,634,926] → sync "官网" → near [474] → near [653,777] → answer [653] |
