# 新助手复用查法的本机复测

供接手开发的 Agent 核对认知网络接入前后差异，重放同一用户请求，或用新批次查旧经验是否引入误操作。所有者只授权隔离实验。开发 Agent 在本机创建临时 Git 副本，给每一位前台助手独立的短期身份。前台走 MCP，目标子进程验权并实读，后台程序沿两份日志复核。没有访问生产设备、管理机 A、用户会话或外部模型网关。

[实测结论](../../../delivery/results.md#核验用法接入本机认知网络) · [用法的来源](../../../architecture/resource-model.md#新助手怎样复用查法) · [逐项对照](summary.json) · [连续交接计划](plan.json) · [公开数据库试验](../ascent/README.md)

## 从哪里复查

1. 从[测试实验室](../README.md#管理员怎么查看)点「批次对比」，选择 `use-before` 和 `use-reviewed`。先看误操作与退步。打开 A58 核对点名对象和分工权限。再看 J09 与 J13，区分全量目标登记和只看已入图副本。
2. 从 [summary.json](summary.json) 的 `by_batch` 找四次完整结果。`comparison` 按原判卷器逐题比较。`independent_driver` 列出 B 组每道题的期待判断、模型判断、依据与读取次数。保留全部失败。每批内同一道题只跑一次，不把多批拼成一轮。
3. 查脱敏原件时，在批次的 `raw` 目录按题号定位。打开 [A58](../runs/use-reviewed/raw/A58-1.json) 看本次开场引用和停止原因。[J09](../runs/use-reviewed/raw/J09-1.json) 的 `dependencies` 有目标来源及仅展示引用。[J13](../runs/use-reviewed/raw/J13-1.json) 限于图。B 组用 gzip 压缩，可查 [B14](../runs/use-reviewed/raw/B14-1.json.gz) 的有效期和模型选择。
4. 另开[连续接手记录](reviewed.json.gz)。先看每次 `trace[1].reply.usage` 的版本、目标及短步骤，再看 `prompts[0]`、目标端 `receipts`、独立 Git 真值及 `answer`。不将查法计为任务答案。每轮更换身份，复用同一个项目。另一组[独立 SDK 调用](sdk.json.gz)没有语言模型。

| 批次 | 产品源码位置 | 保留理由 |
| --- | --- | --- |
| [use-before](../runs/use-before/protocol.json) | `ce9e09b2` | 引入用法之前的完整基线，已包含此前事实核验 |
| [use-sample](../runs/use-sample/protocol.json) | 调试中的 34 题，只有源码摘要 | 保留停止原因、漏登记和历史复盘三处失败，不纳入全量对照 |
| [use-after](../runs/use-after/protocol.json) | `39e272e2` | 完整试跑，A58 后端拒绝了不适用的维护操作 |
| [use-final](../runs/use-final/protocol.json) | `b9317fe6` | 前台按实际授权选设备，保存独立读取计划。[当时对照](comparison.json)、[接手原件](handoff.json.gz)、[条件原件](conditions.json.gz) |
| [use-reviewed](../runs/use-reviewed/protocol.json) | `88942e30` | 合入版本。依赖自由文字解释的任务不能成为成功范例。[接手原件](reviewed.json.gz)、[条件原件](conditions-reviewed.json.gz) |

首几次运行时先测工作树再提交。批次 `head` 只记录启动时的上一个提交，用 `source.product` 对照实际内容。基准驱动和判卷脚本保持不变。原有产品摘要未包含 `scripts/resource_facts.py`，本目录另外记录该文件摘要。归档的 [grounding 产品清单](../grounding/product.sha256)对应 `ce9e09b2`，在那个历史版本的工作树核对。不要用新代码的摘要覆盖旧清单。

## 主分支复验

2026-12-23 北京时间 14:41，在本地 `main` 的 `1b6b4d46` 用 Rust 1.89.0 重新构建。[新助手连续接手](live-on-main.json.gz)在两个隔离项目各完成 5 次实读，得到 10 张新回执。[独立 MCP 客户端](sdk-on-main.json.gz)完成 1 次查图和 4 次实读。两份记录使用同一份新二进制，产品源码、模型权重和驱动摘要与合入前各自相同。只作合并复验，未计入 408 题或公开单项。用以下命令离线核对。

```sh
python3 -B sequence.py --file live-on-main.json.gz
python3 -B sdk.py --file sdk-on-main.json.gz
```

## 单独比较方法提示

[实验脚本](paired.py)在两个项目上准备十对请求，包含发布角色、点名副本、登记依赖和构建条件。先实读一次并复核，撤销前任授权，推进真实 Git 提交。复制关闭后的同一工作区两次，两组各自发放新凭据。模型、问题、图、技术权限、先前历史和可选动作相同，交替先后。实验只在其中一组的首次模型提示中移除方法行。核对实际副本、最新提交、交付和目标回执。工具菜单已经很窄，此实验只能回答在该菜单下再显示查法有没有用。

[首轮](paired-01.json.gz)初次离线比对直接要求提示相等，被两道构建题各自生成的核验编号与时间拦下。保留原件。复查改为先核对各自的实际核验记录，仅在比对时统一编号与时间。首轮驱动摘要保留在原件中。用修正后的脚本另做[一轮](paired.json.gz)，两个批次都核对。模型实际看到本次的编号和时间。这个差异和执行时的随机编号均可能影响 Token 数。

## 只读复算与重新采样

从本目录运行。前四个命令不调用模型。比较命令加 `--gate` 时，本批因独立 B 组仍有关键异常返回 1。原件复算成功与产品验收分开判断。

```sh
shasum -a 256 -c evidence.sha256
python3 -B report.py
python3 -B ../bench.py audit use-before use-sample use-after use-final use-reviewed
python3 -B ../bench.py compare use-before use-reviewed
```

[复核脚本](report.py)逐条重判并与汇总比对。加 `--strict` 同时检查本地产品源码。先按[本机交接](../../../delivery/cognition-handoff.md#先确认拿到了什么)准备项目依赖。构建后可运行 [14 项边界检查](test_handoff.py)。其中的模拟损坏只在一次性副本上进行，测试包含未完成、缺证、换代、角色切换、撤权、假回执和助手意图。独立 SDK 需按[官方客户端准备步骤](../../pilot/README.md#用独立-mcp-客户端核对同一份登记)安装。重新采样用全新的输出名，以下示例的模型只监听本机回环地址。

```sh
(cd ../../../.. && node ui/cognition/build.mjs && cargo build --locked --manifest-path node-rs/Cargo.toml --example cognition_world)
python3 -B -m unittest -v test_handoff
python3 -B sdk.py --collect --file sdk-next.json.gz
python3 -B sequence.py --collect --file handoff-next.json.gz
python3 -B paired.py --collect --file paired-next.json.gz
python3 -B ../bench.py run use-next --profile full
python3 -B ../bench.py compare use-reviewed use-next
```

重采条件题使用同一份 [grounding 脚本](../grounding/local.py)，只重定向结果路径，保留以前的原件。

```sh
(cd ../grounding && python3 -B - <<'PY'
import local
local.FILE = local.HERE.parent / "verified_use" / "conditions-next.json.gz"
local.live()
local.audit()
PY
)
```

下一次改动优先用新的陌生项目和多个可行工具测查法选择。严格区分业务条件、当前技术授权、图上资料和执行回执。单凭 Git 返回成功不能证明用户同意该操作。不要把 B 组的自由文字执行器作为本机助手默认路径。
