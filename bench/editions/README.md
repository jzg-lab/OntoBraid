# Historical editions

Use this directory to recover earlier checks, source versions and overwritten notes. Run the commands from an OntoBraid Git checkout. The files in the [frozen experiment tree](../../docs/experiments/clusterpilot/README.md) stay unchanged. No live credentials or model are required.

## 先核对原件

```sh
bash bench/editions/check.sh
python3 -B bench/lab.py --check
PYTHON39=/usr/bin/python3 bash docs/experiments/clusterpilot/check-host.sh
```

前两行核对归档和索引。最后一行用原实验的 Python 3.9.6 复算。按本机安装位置设置 `PYTHON39`。新版 Python 对一个标准差末位的取舍不同。另有独立宿主的 [13 批轨迹](../../docs/experiments/host-split/README.md)，与早期的 109 批合并查看，不能合算通过率。

| 要找什么 | 保存方式 |
| --- | --- |
| 408 题及中间尝试 | [原件](../../docs/experiments/clusterpilot/docs/experiments/)来自 [f37bbe76](https://github.com/jzg-lab/ClusterPilot/tree/f37bbe76/docs/experiments)，21,725 份文件。对应 Git 目录为 `96e1e3cbdd87ba0b04d6d7190cf109092874a307` |
| 384 题旧版 | [还原程序](restore.sh)用临时索引和差量重建 [59177591](https://github.com/jzg-lab/ClusterPilot/tree/59177591/docs/experiments) 的 14,607 份文件。目录为 `162562d58b6d97b15c15372b765bb3b102eb6856` |
| 内核和理论怎样演进 | [只读快照](clusterpilot.bundle)的 19 个 `engine-*` 标签，按原路径保留源码、两份理论文档及两个独立示例。不同阶段存在不同文件 |
| 两个完整题库之外的修改 | 同一归档的 12 个 `notes-*` 标签，补齐 17 份不同的索引、判据说明、摘要清单和复核脚本。每个标签仅包含补入的文件 |
| 双网工作台与前台接入怎样变化 | `workbench-*` 的 42 个标签保存 226 份不同内容，包括交接、资源模型、视图、治理 Pi、样本、前台适配和测试。每份内容保留一次，标签只含当次收录的文件。另存 [36 份原始画面](../../docs/experiments/clusterpilot/docs/frontend/figures/) |
| 实验程序需要核对哪一版宿主 | `host-550ec533` 和 `host-f37bbe76` 逐一保留旧判卷器需要的源码和锁文件。前者 47 份，后者 50 份。只用于复算。重新采集设备数据或运行当时的完整宿主仍要按原项目的版本和授权准备 |

## 怎样查看旧版本

[归档](clusterpilot.bundle)是独立 Git 包。每个标签后缀指向原 ClusterPilot 提交，完整来源写在该快照的提交说明里。筛选后生成的提交号与原仓库不同。下例只读 Git 对象，不执行旧程序。

```sh
tmp=$(mktemp -d)
git clone -q --bare bench/editions/clusterpilot.bundle "$tmp/history.git"
git -C "$tmp/history.git" tag --list
git -C "$tmp/history.git" log -1 --format=%s engine-f78f2921
git -C "$tmp/history.git" diff --stat engine-f78f2921 engine-54ed6d87 -- node-rs/src/cognition
git -C "$tmp/history.git" show notes-1b6b4d46:docs/experiments/benchmark/verified_use/README.md
```

## 迁移范围与结果

2026-12-25 在 macOS arm64 逐项复核到 [ClusterPilot 4d144edd](https://github.com/jzg-lab/ClusterPilot/tree/4d144edd13610feac8e13b130a20788491a7d224)。[检查脚本](check.sh)可另传一个包含这段历史的本地仓库，读取已提交版本，忽略未提交改动。

```sh
bash bench/editions/check.sh /path/to/ClusterPilot
```

- 枚举 44 个不同实验目录版本。除产品独立验收目录 `self-project/` 外，共 **21,539** 份不同内容。内核目录、终端与性能示例、两份理论文档另有 **84** 份。这两组共 **21,623** 份。再计入上表工作台与前台接入的 **262** 份，按 Git blob 编号去重，**21,885 份均能从本仓库恢复**。完整范围以[脚本中的路径](check.sh)为准。两个题库和原始画面另核对目录编号，覆盖路径和文件模式。
- 分别用内置快照和原宿主复算，扣除运行时间后输出相同。涉及 57 批、1,776 次 MCP 尝试、400 份 CL-Bench 回复和 58 项测试。原比较门槛仍报告 `comparison gate 1`。这里核对旧证据，未重跑模型或更新排行榜。
- 后续生产发布、授权与设备回执在[产品验收区](https://github.com/jzg-lab/ClusterPilot/tree/main/docs/experiments/self-project)。私有交接资料、未脱敏日志、权重和本机工作区不在公开核对范围内。请勿把归档当作当前构建源或向前台助手提供答案。
