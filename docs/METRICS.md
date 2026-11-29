# 指标语义与数据格式

[English](METRICS.en.md) · [开发指南](DEVELOPMENT.md)

## 原始快照

`xmon/1` 含 UTC 时间、单调时钟、boot ID、序号、采集耗时、
metrics、issues、topology 及可选 processes。
指标含 group/entity/name/unit、value、status、kind、source。
零有效，缺测为 null。超过 2^53 的累计值仍保留整数精度。
状态区分 ok、warmup、reset、inactive、unavailable。

速率用实际单调时钟差。计数下降、身份变化、缺测和设备消失使基线失效。
不猜回绕。优先扩展计数器，切换来源也需重新建立基线。
进程按 PID 和启动时间识别；100% CPU 表示一个核心，首次或 PID 重用时为缺测。

## 系统与 GPU

- CPU busy 排除 idle 和 iowait，不重复计算 guest。
- 已用内存为 MemTotal − MemAvailable；磁盘 sector 按 512 字节换算。
- 普通 netdev 含 IP、bond 和虚拟接口，不能全部称为 RDMA 流量。
- GPU busy 是存在 kernel 执行的时间占比，不等于 SM occupancy、Tensor 活跃率或 FLOPS。
- memory busy 是显存访问活动，不是容量使用率；容量与使用量单独保存。
- NVML 功率由 mW 转为 W；PCIe 保留 NVML 的 KB/s。
- ECC 区分 volatile 与 aggregate 累计值，不可把非零历史值当作当前新增故障。
- 不支持的字段保留缺测；当前未枚举 MIG 实例；高级采集必须显式启用。
- 图表显存用 GiB，IB/RoCE 用 Gb/s，普通网络用 GB/s，磁盘用 MiB/s。

## IB/RoCE 与 PFC

port_rcv_data/port_xmit_data 的单位为四字节；差值乘 4 后计算 B/s。
RX/TX 分别使用各自链路速率计算百分比，不能相加为一个“利用率”。
端口流量不一定是应用的纯 RDMA 字节数。
port_xmit_wait 保留 ticks 与 ticks/s，不虚构等待百分比。

ethtool 物理口流量单独标注。mlx5 每优先级 pause_duration 使用微秒，
其每秒速率除以 10000 得到该方向、该优先级的百分比；不能跨优先级相加。
不假定其他驱动相同字段单位一致。
历史错误、重传、PFC、ECN/CNP 的非零值不单独证明当前硬件故障。

## HWMP/SWMP

逻辑 workload 接口、VF/PF PCI 关系、GID netdev 和物理 PF 分层保留。
即使物理 PF 没有独立 RDMA 条目，也枚举其 netdev。
设备级 hw_counters 只在设备作用域采集一次；VF 和 representor 不是物理口。
PF、VF、物理口不能自动汇总。
物理口利用率使用物理 netdev 速率，不能套用聚合 VF 速率。
物理链路速度和状态变化时重置速率基线。

mlxconfig 必须明确提供 Default/Current/Next Boot 列才解释当前值。
当前 NUM_OF_PLANES_P1 为正且 LAG_RESOURCE_ALLOCATION 开启才构成 HWPLB 证据。
待启动值不算生效。多 PF 不能单独证明 SWMP，可能是 uniplane 或普通 SR-IOV。
接口名、GPU 型号和 PCI function 顺序不能作为 rail/plane 编号依据。
现场布线、配置生效及逐 plane 流量正确性仍需单独验收。

## 官方依据

- [NVML 利用率](https://docs.nvidia.com/deploy/nvml-api/latest/api/structnvmlUtilization__t.html)
- [DOCA 计数器](https://networking-docs.nvidia.com/doca/archive/2-8-0/nvidia-doca-telemetry-service-guide)
- [Spectrum-X 模式](https://docs.nvidia.com/networking/display/kubernetes26100/spectrum-x/spectrum-x-configuration.html)
- [mlxconfig 当前值](https://networking-docs.nvidia.com/mftswum/4.38.0/mlxconfig-changing-device-configuration-tool)
- [NMONVisualizer JSON](https://nmonvisualizer.github.io/nmonvisualizer/json.html)

[GPU coverage / 覆盖清单](GPU-COVERAGE.md): DCGM units, explicit profiling, node totals and remaining fields.

IB/RoCE 曲线对 RX 和 TX 分别取 5 秒滚动平均，以 Gb/s 显示一位小数。图例和纯文本摘要显示对应曲线最后一个点。缩放只改变可见时间范围。缺测处保留断点，图例显示 `-`，恢复后重新计算平均。录制与导出使用原始采样。逻辑端口按链路状态和实报速率排序，高速活跃端口优先；录制保留所有端口。

普通以太网概况只选 sysfs 确认链路活跃的硬件以太网接口，`Ethernet/OS` 使用 Linux 网口计数，包含支持 RoCE 的活跃物理口。逻辑 RDMA 速率由 RDMA 计数器计算，物理视图则是整口计数。统计范围可能重叠，xmon 不合计这些视图。曲线、图例和摘要分别用 RX/TX 的 5 秒滚动平均，以 GB/s 显示一位小数。缺少端口状态的旧录制仍可回放，摘要显示状态不可用。

IB/RoCE 图和纯文本摘要隐藏已确认的 NVSwitch 管理桥接端口。拓扑读取 PCI VPD 的 `SW_MNG` 标记，也接受已在两款 HGX B300 上核实的 PCI 设备及子系统组合 `15b3:1021/15b3:1113`。接口名、链路速率和单独的 ConnectX 型号都不足以判定。证据不足的接口继续显示；拓扑和原始录制保留管理设备与计数器。

CPU 采集同时保留 total 与各逻辑 CPU 的 busy_pct/wait_pct。CPU 图表优先逐逻辑 CPU 显示 busy_pct；每条曲线各自以 100% 为满载，不跨 core 相加，也不把逻辑 CPU 当作物理核心。只有总值的旧录制显示 CPU total。

内存使用 /proc/meminfo 原字段：Cache 为 Cached，Reclaimable 单列 SReclaimable；Available 不等于 Free，各项有重叠，不能相加。Used 保持 MemTotal - MemAvailable。活动视图包含 Active/Inactive、Dirty/Writeback、Anon、Mapped、Shared、Slab、Reclaimable、SwapCached、Committed/CommitLimit。Swap used 为 SwapTotal - SwapFree。pswpin/pswpout 按实际系统页大小转为 B，pgpgin/pgpgout 按 KiB 转为 B；按单调时间差计算速率。pgfault/pgmajfault 为 events/s。首次、计数下降及缺测不伪造零值。依据：[Linux proc](https://www.kernel.org/doc/html/v6.12/filesystems/proc.html)。

CPU busy 直接累加非 idle/iowait 分量，避免浮点相减生成负利用率。五秒平均使用当前窗口的稳定求和，不保留过期样本的浮点残差；真实零与缺测仍分开。

可选通用采集的来源、状态、单位和公式见 [后台采集](COLLECTION.md)。新增字段保持 xmon/1 的加法兼容；CPU 时间、I/O 字节、系统调用字节和命名空间作用域均不混用。cgroup CPU 100% 表示一个逻辑 CPU，可能超过 100%。
