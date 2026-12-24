# OntoBraid Studio

Use the local workbench to follow a concept to a concrete object, inspect the evidence on a link, and try a reversible edit. The Chinese UI runs on loopback. The sample needs no model, account, production workspace or ClusterPilot checkout.

**从 OntoBraid 根目录启动。** 需要 Rust 1.89+、C 编译工具、Node.js、npm 和 Python 3.9+。首次运行安装锁定的前端依赖。macOS 也可双击 [start.command](start.command)。

```sh
bash studio/start.command
```

The launcher builds the UI and opens a disposable workspace. It starts [Bench](../bench/README.md) on a separate local port. Use `--no-open` to print the one-time entry file instead. Keep that file and private workspace links local. Stop both processes with Ctrl+C.

![Studio showing a project, two replicas, their machines and network dependencies](figures/studio.png)

## 看同一份图里的三类问题

1. **全景**。从 966 个对象、1,817 条连接的合成样本开始。切换立体布局，点选“素材库”，在侧栏查直接关系。点图和局部模型共享对象编号。
2. **实体网与抽象网**。查找“东京机 21”，从设备打开概念，查看“服务器”和“月租资源”的归属。切换查询投影看依赖方向，点连线查依据。在演示里调整维护人，再从记录里核对版本或撤销。
3. **测试实验室**。点右上角进入只读档案，搜索 B02 复查条件误读。对比 before-ready、after-split。归档查看器沿用 ClusterPilot 的历史标题。题面、判据、回执和浏览器会话留在管理员一侧。用“返回工作区”回到图。

| 分层全景 | 概念与实例 |
| --- | --- |
| ![分层全景](figures/atlas-spatial.png) | ![东京机 21 的两个概念](figures/concept.png) |

## 独立的开发工作区

在仓库根目录执行。使用新建的空目录存放合成样本。导入会实际修改这个开发库，关闭后仍保留。启动服务后只在本机打开终端给出的完整地址。

```sh
npm ci --prefix studio/ui
npm run build --prefix studio/ui
cargo build --locked --manifest-path studio/Cargo.toml
studio=studio/target/debug/ontobraid-studio
work=$(mktemp -d)
"$studio" create "$work/graph"
"$studio" pattern-sample | "$studio" ingest "$work/graph"
"$studio" open "$work/graph"
```

`serve 0` 单独启动临时演示。可在地址后加 `?view=studio`、`?view=concept` 或 `?view=atlas&layout=layers`。终端另有 `sample`、`read-tools`、`query`、`usage` 和 `patterns`。浏览器没有打开任意路径、连接设备、签发授权或调用模型的路由。

## 旧版画面

[36 份开发记录](../docs/experiments/clusterpilot/docs/frontend/figures/)保留了当时的 ClusterPilot 标题和样本。可依次看[双网映射](../docs/experiments/clusterpilot/docs/frontend/figures/cognition-mapping-2026-12-20.jpg)、[局部图模式](../docs/experiments/clusterpilot/docs/frontend/figures/cognition-patterns-2026-12-21.jpg)、[半球剖面](../docs/experiments/clusterpilot/docs/frontend/figures/cognition-atlas-cutaway-2026-12-22.jpg)和[小屏工作台](../docs/experiments/clusterpilot/docs/frontend/figures/cognition-studio-320-2026-12-22.jpg)。复查当时的代码见[版本归档](../bench/editions/README.md)。

## Shared development code

The [CLI and fixtures](src/lib.rs), [same-origin loopback bridge](src/server.rs), and [graph modules](ui/cognition/) live here. A development host can reuse the CLI with its own trusted UI directory and local worker. A custom loopback handler always requires a per-session key. The handler must also check the host grant before and after a call. Keep the embedding product’s authenticated transport in its own view adapter. See [the host boundary and version policy](../docs/embedding.md).

## Tests and scope

```sh
cargo test --locked --manifest-path studio/Cargo.toml
npm test --prefix studio/ui
npm ci --prefix studio/pi/governance
npm test --prefix studio/pi/governance
```

Build the UI and debug binary first. UI regression uses the project's Playwright setup with local Chrome. The optional [Pi worker](pi/governance/curate.mjs) reads two [policy sections](../research/resource-model.md#内置治理-pi-基础提示词草案). Its tests use a simulated local endpoint. Only explicit terminal commands `govern`, `cycle` or `interpret` ask a separately configured local model for advice.

Studio uses the [OntoBraid crate](../Cargo.toml) by relative path. Its local-only host, worker and page builder derive from [the original workbench](https://github.com/jzg-lab/ClusterPilot/tree/f78f2921). The graph views, fixtures and browser regression come from [the later host](https://github.com/jzg-lab/ClusterPilot/tree/8954d839). ClusterPilot retains its integrated product UI, production access checks and resource execution. The core crate has no dependency on Studio.
