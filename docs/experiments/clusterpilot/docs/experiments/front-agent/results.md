# 前台会话逐项核对

由 verify.py 对照实际可见关系计算。[实验口径和限制](README.md)说明判分、离线回放和异常补跑。总耗时为各会话墙钟时间相加，含工具和等待。调用只计拿到用量的请求。接口异常单列，未作语义漏报。

## 取得模型结果的会话

分母含格式错误和预算用尽，不含接口异常。扫描数取离线重放时内核返回的 scanned，含定位、重复查询及续查。逐条记录的 bytes 是各请求发出的消息正文 UTF-8 字节之和，含重复历史和未收到响应的请求。

| 条件 | 组别 | 通过 | 间接证据正确 | 遗漏 | 误报 | 错引 | 工具 | 扫描 | 请求 | 输入 Token | 输出 Token | 秒中位数 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| continuation | A | 3/3 | 3 | 0 | 0 | 0 | 17 | 62 | 20 | 10838 | 1411 | 39.8 |
| full | A | 3/3 | 3 | 0 | 0 | 0 | 8 | 40 | 11 | 4992 | 1218 | 16.0 |
| full | B | 3/3 | 3 | 0 | 0 | 0 | 15 | 54 | 18 | 18637 | 3384 | 36.2 |
| full | C | 3/3 | 3 | 0 | 0 | 0 | 12 | 42 | 15 | 14141 | 2863 | 33.6 |
| limited | A | 3/3 | 3 | 0 | 0 | 0 | 6 | 33 | 9 | 3630 | 1010 | 20.9 |
| limited | B | 3/3 | 3 | 0 | 0 | 0 | 14 | 42 | 17 | 16277 | 3010 | 33.5 |
| limited | C | 3/3 | 3 | 0 | 0 | 0 | 14 | 42 | 17 | 16612 | 3136 | 34.0 |
| paged | A | 3/3 | 3 | 0 | 0 | 0 | 20 | 45 | 23 | 13264 | 1475 | 45.9 |
| paged | B | 3/3 | 3 | 0 | 0 | 0 | 22 | 47 | 25 | 26920 | 3935 | 43.5 |
| paged | C | 3/3 | 3 | 0 | 0 | 0 | 18 | 45 | 21 | 21677 | 2992 | 29.9 |

## 含接口故障的全部尝试

| 条件 | 组别 | 通过/尝试 | 接口异常 | 间接证据正确 | 遗漏 | 误报 | 错引 | 工具 | 请求 | 输入 Token | 输出 Token | 秒合计 | 秒中位数 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| continuation | A | 3/3 | 0 | 3 | 0 | 0 | 0 | 17 | 20 | 10838 | 1411 | 108.2 | 39.8 |
| full | A | 3/4 | 1 | 3 | 0 | 0 | 0 | 8 | 11 | 4992 | 1218 | 125.2 | 23.6 |
| full | B | 3/5 | 2 | 3 | 0 | 0 | 0 | 19 | 22 | 21221 | 3758 | 276.4 | 46.6 |
| full | C | 3/3 | 0 | 3 | 0 | 0 | 0 | 12 | 15 | 14141 | 2863 | 98.9 | 33.6 |
| limited | A | 3/3 | 0 | 3 | 0 | 0 | 0 | 6 | 9 | 3630 | 1010 | 59.7 | 20.9 |
| limited | B | 3/4 | 1 | 3 | 0 | 0 | 0 | 18 | 21 | 19656 | 3366 | 187.9 | 35.6 |
| limited | C | 3/3 | 0 | 3 | 0 | 0 | 0 | 14 | 17 | 16612 | 3136 | 101.2 | 34.0 |
| paged | A | 3/4 | 1 | 3 | 0 | 0 | 0 | 26 | 29 | 16362 | 1636 | 232.1 | 46.9 |
| paged | B | 3/5 | 2 | 3 | 0 | 0 | 0 | 37 | 40 | 42305 | 5776 | 314.0 | 48.5 |
| paged | C | 3/4 | 1 | 3 | 0 | 0 | 0 | 21 | 24 | 23923 | 3266 | 173.6 | 32.6 |

## 逐项轨迹

链接含工具、可见关系、本地引用对照和已取得的回答。证据列为第一次见到全部预期正例路径的查图序号，只能由事后判据计算。它不表示已经排除了其他依赖。

| 会话 | 结果 | 工具顺序 | 证据 | 缺项或错引 | 输入/输出 | 秒 |
|---|---|---|---:|---|---:|---:|
| [first/full-A-1](evidence/first/full-A-1.json) | 通过 | find → dependencies | 2 |  | 1237/313 | 12.9 |
| [first/full-A-2](evidence/first/full-A-2.json) | timeout |  | 未齐 | 未完成 | 0/0 | 65.2 |
| [first/full-A-3](evidence/first/full-A-3.json) | 通过 | find → dependencies → walk → walk | 2 |  | 2518/584 | 31.1 |
| [first/full-B-1](evidence/first/full-B-1.json) | 通过 | find → dependencies → walk → walk → walk | 2 |  | 6088/1040 | 30.9 |
| [first/full-B-2](evidence/first/full-B-2.json) | timeout | find → dependencies | 2 | 未完成 | 1292/180 | 90.3 |
| [first/full-B-3](evidence/first/full-B-3.json) | timeout | find → dependencies | 2 | 未完成 | 1292/194 | 72.4 |
| [first/full-C-1](evidence/first/full-C-1.json) | 通过 | find → dependencies → walk → walk | 2 |  | 4749/953 | 28.2 |
| [first/full-C-2](evidence/first/full-C-2.json) | 通过 | find → dependencies → walk → walk | 2 |  | 4696/1033 | 33.6 |
| [first/full-C-3](evidence/first/full-C-3.json) | 通过 | find → dependencies → walk → walk | 2 |  | 4696/877 | 37.1 |
| [first/limited-A-1](evidence/first/limited-A-1.json) | 通过 | find → dependencies | 2 |  | 1210/357 | 15.0 |
| [first/limited-A-2](evidence/first/limited-A-2.json) | 通过 | find → dependencies | 2 |  | 1210/353 | 23.8 |
| [first/limited-A-3](evidence/first/limited-A-3.json) | 通过 | find → dependencies | 2 |  | 1210/300 | 20.9 |
| [first/limited-B-1](evidence/first/limited-B-1.json) | 通过 | find → dependencies → walk → walk | 2 |  | 4378/1007 | 24.7 |
| [first/limited-B-2](evidence/first/limited-B-2.json) | 通过 | find → dependencies → walk → walk → walk | 2 |  | 5950/1000 | 37.6 |
| [first/limited-B-3](evidence/first/limited-B-3.json) | timeout | find → dependencies → walk → walk | 2 | 未完成 | 3379/356 | 92.1 |
| [first/limited-C-1](evidence/first/limited-C-1.json) | 通过 | find → dependencies → walk → walk | 2 |  | 4558/1075 | 26.1 |
| [first/limited-C-2](evidence/first/limited-C-2.json) | 通过 | find → dependencies → walk → walk → walk | 2 |  | 6027/924 | 34.0 |
| [first/limited-C-3](evidence/first/limited-C-3.json) | 通过 | find → dependencies → walk → walk → walk | 2 |  | 6027/1137 | 41.1 |
| [first/paged-A-1](evidence/first/paged-A-1.json) | timeout | find → dependencies → walk → more → walk → walk | 5 | 未完成 | 3098/161 | 96.7 |
| [first/paged-A-2](evidence/first/paged-A-2.json) | 通过 | find → dependencies → walk → more → walk → walk → walk → walk | 5 |  | 5534/577 | 47.8 |
| [first/paged-A-3](evidence/first/paged-A-3.json) | 通过 | find → dependencies → walk → more → walk → walk | 5 |  | 3865/510 | 45.9 |
| [first/paged-B-1](evidence/first/paged-B-1.json) | ConnectionResetError | find → dependencies → walk → more → walk → walk → walk | 5 | 未完成 | 6975/849 | 80.9 |
| [first/paged-B-2](evidence/first/paged-B-2.json) | 通过 | find → dependencies → walk → more → dependencies → dependencies → walk → walk | 5 |  | 9972/1456 | 48.5 |
| [first/paged-B-3](evidence/first/paged-B-3.json) | timeout | find → dependencies → walk → more → dependencies → dependencies → walk → walk | 5 | 未完成 | 8410/992 | 107.1 |
| [first/paged-C-1](evidence/first/paged-C-1.json) | 通过 | find → dependencies → walk → more → walk → walk | 5 |  | 7225/892 | 29.1 |
| [first/paged-C-2](evidence/first/paged-C-2.json) | timeout | find → dependencies → walk | 未齐 | 未完成 | 2246/274 | 79.3 |
| [first/paged-C-3](evidence/first/paged-C-3.json) | 通过 | find → dependencies → walk → more → walk → walk | 5 |  | 7226/985 | 35.2 |
| [followup/continuation-A-1](evidence/followup/continuation-A-1.json) | 通过 | find → dependencies → more → more | 4 |  | 2335/356 | 23.8 |
| [followup/continuation-A-2](evidence/followup/continuation-A-2.json) | 通过 | find → dependencies → more → more → walk → walk → walk → more | 4 |  | 5510/592 | 44.6 |
| [followup/continuation-A-3](evidence/followup/continuation-A-3.json) | 通过 | find → dependencies → more → more → walk | 4 |  | 2993/463 | 39.8 |
| [followup/full-A-2](evidence/followup/full-A-2.json) | 通过 | find → dependencies | 2 |  | 1237/321 | 16.0 |
| [followup/full-B-2](evidence/followup/full-B-2.json) | 通过 | find → walk → dependencies → walk → walk | 3 |  | 6277/1007 | 36.2 |
| [followup/full-B-3](evidence/followup/full-B-3.json) | 通过 | find → dependencies → walk → walk → walk | 2 |  | 6272/1337 | 46.6 |
| [followup/limited-B-3](evidence/followup/limited-B-3.json) | 通过 | find → dependencies → walk → walk → walk | 2 |  | 5949/1003 | 33.5 |
| [followup/paged-A-1](evidence/followup/paged-A-1.json) | 通过 | find → dependencies → walk → more → walk → walk | 5 |  | 3865/388 | 41.6 |
| [followup/paged-B-1](evidence/followup/paged-B-1.json) | 通过 | find → dependencies → walk → more → dependencies → dependencies → walk → walk | 5 |  | 9972/1308 | 43.5 |
| [followup/paged-B-3](evidence/followup/paged-B-3.json) | 通过 | find → dependencies → walk → more → walk → walk | 5 |  | 6976/1171 | 34.2 |
| [followup/paged-C-2](evidence/followup/paged-C-2.json) | 通过 | find → dependencies → walk → more → walk → walk | 5 |  | 7226/1115 | 29.9 |
