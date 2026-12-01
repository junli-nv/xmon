# 后续路线图

[English](ROADMAP.en.md) · [开发指南](DEVELOPMENT.md)

## 已实现

- 独立 Python 工具，系统、NVML 基础 GPU、IB/RoCE 与 PFC 采集。
- 默认 GPU/显存/功耗/IB/RoCE/Tensor/NVLink 图表，十四类面板独立开关、缩放、分页、冻结和单面板放大。
- 只读进程表，区间 CPU、RSS、排序与 PID 重用处理。
- JSONL/gzip 保存与回放，离线 HTML 和 NMON Visualizer JSON 导出。
- 中文默认文档与英文对应版本，自动测试、模拟回放和终端画布预览。

## P0：现场正确性与可读性

- [ ] 在实际 GB300 GPU 主机验证 NVML 读数和驱动版本兼容性。
- [ ] 在已确认 HWMP 与 SWMP 的主机分别验证逻辑接口、PF、VF 和物理口覆盖。
- [ ] 对照已知负载核实字节增量、实际采样间隔、带宽、PFC 和 ECN/CNP 归属。
- [ ] 以实际终端查看多 GPU、多端口曲线，检查图例、颜色、缺测、缩放和小屏操作。
- [x] [真实 Chromium CI 验收](https://github.com/junli-nv/xmon/actions/runs/46154524948) 已通过。
- [ ] 选择明确版本的 NMON Visualizer 实际导入验收，记录版本与截图。

夹具只能证明给定布局下的处理，不能替代以上硬件验证。
现场原始记录、主机身份、配置文件和凭据保持私有。

## P1：长期录制与性能

- [ ] 测量各采集器 CPU、内存、延迟和对工作负载的影响。
- [ ] 长时录制、压缩中断、磁盘不足、设备热插拔与驱动重载验收。
- [ ] 大文件分段、索引、范围回放和离线图表降采样。
- [ ] 持久保存面板偏好与设备筛选，维持简单的默认入口。

## P2：扩展能力

- [x] 可选 DCGM Tensor/FP 活跃率、NVLink 吞吐量及节点/逐卡切换（夹具验证）。
- [x] NVLink 逐链路吞吐及错误计数、Xid 会话事件、GPU 分指标趋势。
- [ ] 间歇性原生段错误的根因和长时复现。
- [ ] 高级 GPU 指标现场验证、MIG 实例与更多 GPU 厂商后端。
- [ ] 经过现场确认的 rail/plane 标签和更丰富的拥塞分析。
- [ ] 定义稳定的远程采样协议，供 nodetools 调用，保持 xmon 单机独立。
- [ ] 离线进程分析与跨主机报告。

每项完成时记录代码、自动测试、现场证据及剩余限制，并同步英文版。

## 2026-11-29：通用监控基线审计

对照 [nmon Linux](https://nmon.sourceforge.io/pmwiki.php)、
[btm 功能](https://github.com/ClementTsang/bottom)、
[btm 磁盘表](https://github.com/ClementTsang/bottom/blob/main/docs/content/configuration/config-file/disk-table.md)
及 [btm 进程表](https://github.com/ClementTsang/bottom/blob/main/docs/content/configuration/config-file/processes.md)。
以下为源码、视图映射与测试审查，不表示已完成全部功能对齐。
PSI、cgroup 是现代 Linux 额外基线，不声称 nmon/btm 均具备。

| 类别 | 当前实际覆盖 | 未尽事项 | 优先级 |
|---|---|---|---|
| CPU | 逐逻辑 CPU busy；total 和 iowait 已采集；负零根因已修复 | iowait 未展示；user/system/nice/irq/softirq/steal 未独立输出；缺整机/逐核切换 | P0 |
| 系统调度 | 尚无独立采集 | load 1/5/15、运行/阻塞队列、上下文切换、fork、interrupt、uptime | P0 |
| 磁盘 | 每设备读写吞吐及累计字节 | 读写 IOPS、平均请求大小、完成延迟、队列、busy；不得把 busy 等同 NVMe 饱和度 | P0 |
| 文件系统 | 尚未采集 | 挂载点、设备、total/used/available/%、inode；远程挂载超时隔离 | P0 |
| 普通网络 | 每接口 RX/TX 字节与速率、物理口链路状态 | packets/errors/drops、包速率、链路容量/占用；TCP 重传须保持主机作用域 | P0 |
| 进程 | PID、名称、用户、CPU、RSS；状态已保存 | 状态未显示；缺内存百分比、VIRT、Swap、线程数、CPU 时间、进程读写 I/O | P1 |
| 内存/分页 | total/used/available/free/cache/buffers、活动状态、Swap、分页 I/O、缺页 | 基础已补齐；HugePages/THP、NUMA 尚缺 | 基础完成；扩展 P2 |
| 主机资源 | 已有 GPU 时钟/温度，但不代表 CPU/主板覆盖 | CPU 频率、CPU/主板温度、主机资源概况 | P1 |
| 资源压力/容器 | 尚未采集 | CPU/memory/I/O PSI；cgroup 配额、占用和 OOM 事件 | P1 |
| NFS | 尚未采集 | 客户端/服务端操作与重传；按实际挂载需求启用 | P1（使用 NFS 时） |

进程树、搜索/筛选与偏好保存为 P2 交互改进。电池与 AIX/POWER 专有统计不列为 Linux 服务器通用指标门槛。
保留只读进程语义，不以补齐指标为由加入 kill 或读取完整命令行参数。

本轮自检：完整 Python 回归 85 项（84 通过、1 项按需浏览器测试跳过）；
96 组面板/子视图画布边界与数字格式检查通过，现场 CPU 百分比边界检查通过。
短测与 CI 不能替代长时录制、磁盘耗尽、设备热插拔/驱动重载、已知负载对照及原生崩溃根因验证。
上方 GPU/HWMP/SWMP、NMONVisualizer 实际导入及长期性能未尽事项继续有效。

## 后台采集实现状态（取代前述审计表的采集缺口）

- [x] 按组选择、all/default/排除项、无界面录制、按 PID 选择。
- [x] CPU 分项、系统调度、磁盘详细统计、网络包/错误/丢包/TCP/UDP。
- [x] 文件系统容量/inode、有界查询与观测时间。
- [x] 进程资源/状态/I/O 通用指标，独立于面板。
- [x] 传感器异步读取与缓存新鲜度、PSI、cgroup v2 与 v1 自身子集、NFS、NUMA/大页。
- [x] 选择/来源/耗时元数据、JSONL 回读、HTML/NMON JSON 导出。
- [ ] 新指标的专用终端视图、筛选/搜索和偏好保存：按用户要求暂缓。
- [ ] cgroup 祖先有效限制与 v1 完整 I/O；NFS 操作名和逐挂载 RPC 延迟。
- [ ] 单字段表达式、轮转/索引，以及全进程规模与长期稳定性验收。

使用与边界见 [后台采集](COLLECTION.md)。已有 GPU 原生崩溃根因及 HWMP/SWMP/长时验收项目继续有效。
