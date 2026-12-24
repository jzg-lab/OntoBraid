# 用户展示与交互页的使用与维护

> **历史资料，限复核实验。** 摘自 [ClusterPilot f37bbe76](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/frontend/current-page.md)。以下项目路径和运行说明属于当时的完整宿主。先读[复验范围](../../README.md)。当前内核以 [oh-my-brain](../../../../../README.md) 为准。

### 本地新版与线上版本的区别

**先体验设备、服务与项目如何连在一起。** 开发 Mac 在仓库里双击[服务发现.command](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/ui/cognition/服务发现.command)，或在仓库根执行 `bash ui/cognition/服务发现.command`。启动器使用已安装的 UI 依赖、Rust 和 Python 3，在本机打开独立的用户展示与交互页。每次启动都新建工作区，关闭终端就结束本次体验。这个入口与下方正式站分开，东京 C 的额外程序和两个业务项目是合成样本。

1. 在[现实空间](../experiments/self-project/discovery/sample-earth.png)选「东京 C」，查看同一部署里的 web 两个实例和 worker 一个实例。拖动或放大地球，选「查看服务关系」。
2. 在[数字空间](../experiments/self-project/discovery/sample-graph.png)从底层设备往上看服务和项目。点服务或悬停清单能对照相邻连接。橙色虚线只表示有待确认的问题。选「完整关系」进入实体网，仍可使用全景、抽象网、查询投影和列表。窄屏可[逐组翻页](../experiments/self-project/discovery/sample-mobile.png)。
3. 选「客户相册」同时确认列出的两项服务。也可以分开选、点「更多项目」多选、暂时跳过或从单项详情调整。检查[确认后](../experiments/self-project/discovery/sample-bound.png)的实线和两个服务的用途，重新自检后同一组不重复提问。返回现实空间仍保留所选设备和视角。

这里的自检只读隔离样本。实际临时 Linux 的试验与获准来源见[隔离实测](../experiments/self-project/README.md#双空间与服务发现隔离实测)。开发 Agent 不得从此入口推断任何生产服务清单。

查[当前版本证据](../delivery/results.md#真实项目认知网络上线)。已登录站点上的「项目」沿用 A 的独立登记。想查看 ClusterPilot 本身与线上入口、认知内核和 Mac 的联系，在开发机打开[查看本项目](../delivery/cognition-handoff.md#查看真实工作树)。本机 Git 读取在 A 无法联系 Mac 时仍可独立使用，两个入口的请求历史分开保存。

原有[五种视角](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/frontend/implementation.md#五种视角的本地原型)仍在独立的[模拟地球](https://cluster.aglearn.ai/?view=preview)。已登录首页使用[本次发布资料](../experiments/self-project/README.md#线上批次)，按唯一设备编号匹配 A 的管理目录。关系图、3D、列表只切换真实目录的展示方式。登录与通行密钥页、设备管理和模拟地球沿用同一套暖白配色和琥珀色操作标记。

在设备管理的「项目 → 版本历史」展开一条记录，选「问 Pi 这条记录」，可继续打开模型配置。左上返回或 Esc 逐层回到对话、原记录，右上关闭整个弹窗。对话保留未发送的文字，配置中的密钥输入在离开时清空。目录移除对应项目后，返回时不再显示旧记录或引用。模拟世界的「问 Pi」只保留本页草稿。测试与未覆盖项见[本地复查](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/delivery/results.md#五种视角和设备管理复查)。
