# 调用与授权实现

> **历史资料，限复核实验。** 摘自 [ClusterPilot f37bbe76](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/architecture/access.md)。以下项目路径和运行说明属于当时的完整宿主。先读[复验范围](../../README.md)。当前内核以 [oh-my-brain](../../../../../README.md) 为准。

## 设备自检与服务归属

用户选中东京 C，问「还有哪些程序，分别给谁用？」以下是[隔离回放](../experiments/self-project/README.md#从设备发现服务)后的接入建议。正式站的[设备目录](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/docs/frontend/frontend-architecture.md#域名首页和设备管理)与[容量采样](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/resources.rs)都不提供运行服务清单。[节点只读动作](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/src/access.rs)没有自检权限，网页上的[项目图](../../node-rs/src/bin/clusterpilot-cognition.rs)仍只读。

1. **先限定一台机器和来源。** 建议由所有者指定目标、可见来源、调用主体和期限，单独授权「读取服务清单」。在用户展示与交互页的设备详情点「发现服务」，或让获准前台助手发起同一请求。A 校验后交给该机上的 Rust 目标服务，目标独立验权，返回带请求编号、采样时间和覆盖范围的只读摘要。先验证一次性读取，持续发现另行开放。现有容量巡查、模型对话和设备入网都不隐含这项权限。
2. **让设备报告能核实的事实。** 先考虑 [systemd 管理的服务状态](https://www.freedesktop.org/software/systemd/man/latest/org.freedesktop.systemd1.html) 与 [Compose 管理的部署分组](https://docs.docker.com/compose/intro/compose-application-model/)。只给中枢获准的标识、显示名、状态、实例数与来源。区分安装、正在运行和最近观察到。未覆盖的用户服务、脚本、定时任务和无权读取的来源明确标出。原始环境变量、命令行、配置内容与运行时控制接口留在设备侧。
3. **核对身份后再关联。** 设备、来源、可验证的部署身份和服务角色一起用于核对。容器重建或扩容通常只改变实例。同名、同机、使用同一镜像或同一个 Compose 名称都不能单独证明业务归属。缺少稳定依据时保留未知。已登记的发布记录能唯一对应到现有服务就复用，只有运行线索时先记观察。前台助手可沿局部关系解释、归组，不能从一个共同部署推定所有成员的用途、独占关系或停机影响。
4. **让人只补业务含义。** 例如「这套部署里的 web 和 worker 是给哪个项目用的？」允许一句话回答、分开说明、说明共用或先跳过。确认只覆盖当时列出的对象。建议由页面把用户确认的内容、对象引用和当时版本绑定在同一次操作记录里。主体或对象变化时重新核对。前台有写权才提交关系，后台按[两份日志](resource-model.md#任务结束后如何对照两份日志)复查本次差异。AI 转述不能充当用户独立确认。日常缺项等待新证据，按[对外求助](resource-model.md#对外求助)控制重复提问。
5. **保留变化的来由。** 重复上报不重复建点。超时、漏报和授权收窄时标明范围，不据此删除历史关系。独立核对迁移、服务替换和撤销后再更新。写入应由资源中枢的持久工作区承接，查询按身份投影。不要把网页网关的快照导入身份交给设备或助手。

**隔离试点已跑通。** 用户展示与交互页选中一台实验设备点「发现服务」，开发机的[独立启动器](../../scripts/service_spaces.py)先向 [Rust 宿主](https://github.com/jzg-lab/ClusterPilot/blob/f37bbe76d1d82330fb8119b7dd771deafeebf1ab/node-rs/examples/service_spaces.rs)核对版本、请求编号、设备和本机授权。使用明确指定的临时实验机时，启动器经本机 Colima 在该机内执行[固定摘要程序](../../scripts/service_summary.py)。服务和部署事实经 `Kernel::discover` 进入独立 SQLite 库，缺失项保留历史。可信映射由实验操作者另给，工具不按项目名猜测。页面确认和跳过经单独的所有者操作落库，同时保留当时选择、图变更、任务轨迹和复核结论。后任读取身份只沿授权边查回用途，单次采集另需启动者显式开启。复验方式和未解决项见[隔离实测](../experiments/self-project/README.md#双空间与服务发现隔离实测)。

**上线前仍需解决。** 试点信任同一台开发 Mac 的操作者和临时虚拟机。设备侧没有生产目标独立验签、双端撤权或长期采集服务。下一步在隔离设备使用正式协议实现单独的服务清单动作和回执，验证过期、撤销、丢失来源和设备替换，随后按所有者指定的一台设备和来源申请试用。现有 A 网页、管理 Pi、引导执行服务和真实设备均没有从试点取得新权限。
