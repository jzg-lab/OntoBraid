# 前端任务书 · 从三维物件看懂和修正资源关系

> **历史资料，限复核实验。** 摘自 [ClusterPilot f37bbe76](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/frontend/resource-graph.md)。以下项目路径和运行说明属于当时的完整宿主。先读[复验范围](../../README.md)。当前内核以 [oh-my-brain](../../../../../README.md) 为准。

## 开发版测试实验室入口

开发者问「这次改动让哪些题变好，又在哪些题上做错了事？」从[本机开发版启动器](../delivery/cognition-handoff.md#在-mac-上试用)进入，点[右上角的测试实验室](figures/cognition-lab-entry.png)。同一标签页进入独立的只读后台，按题查看每轮结果、筛选关键异常或[对比两批](figures/cognition-lab-compare.png)。点「返回工作区」重新读取当前工作区。正在执行资源任务或保存修改时，入口暂时不可用。实验室不执行任务，也不发起测试。

[启动程序](../../scripts/cognition_dev.py)让本机实验管理员在独立端口建立会话。[工作区](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/ui/cognition/app.js)仅在当前浏览记录里保存该端口，普通地址另开时隐藏入口。管理员身份由[实验室服务](../experiments/benchmark/README.md#管理员怎么查看)逐次核对。题目、答案、实验记录和会话凭据都不进入工作区页面包、`/rpc` 或助手工具。正式用户展示与交互页没有这个入口。
