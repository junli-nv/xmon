# xmon

[English](README.en.md) · [开发指南](docs/DEVELOPMENT.md) · [指标语义](docs/METRICS.md) · [后续路线图](docs/ROADMAP.md)

面向 GPU、IB/RoCE 主机的 Linux 终端监控工具。Python 3.10 以上即可运行，
不需要 Java、BCM、inventory、数据库或常驻服务。

```bash
git clone https://github.com/junli-nv/xmon.git
cd xmon
./xmon
./xmon --save run.jsonl.gz
./xmon --interval 2 --count 300 --save run.jsonl.gz
./xmon replay run.jsonl.gz --speed 10
./xmon export run.jsonl.gz -o report.html
./xmon export run.jsonl.gz --format nmon -o report.json
./xmon topology --probe -x
```

直接打开 `report.html` 就能选择指标、设备和时间范围，悬浮查看读数。
不访问外网，也不需要启动 Web 服务。`report.json` 则供第三方 NMON Visualizer 导入；
只有使用那个第三方程序才需要它自己的 Java 运行环境。

默认显示 **GPU 利用率、显存、GPU 功耗、IB/RoCE 带宽、Tensor 活跃率和 NVLink** 六个趋势面板。
曲线带数值刻度、实际时间轴和设备图例；GPU 利用率固定 0–100%，显存用 GiB，
IB/RoCE 用 Gb/s。RX 实线、TX 虚线，共用刻度便于比较。

所有连续量趋势图使用 5 秒滚动平均，图例显示曲线最右端的值。Xid、ECC 和 NVLink 错误显示整数计数。

![八 GPU 模拟数据的终端画布预览](docs/previews/default-160x48.svg)

以上预览由实际终端绘制器生成，使用明确标注的模拟数据。没有 GPU 也可以回放：
```bash
./xmon replay examples/dashboard.jsonl.gz --speed 10
```

普通以太网图优先显示活跃物理口的 RX/TX 趋势（GB/s）。开启图表后，较小的终端还提供一行 `Ethernet/OS` 平均速率。曲线和摘要统一使用 5 秒滚动平均（GB/s）。`Ethernet/OS` 包含启用 RoCE 的物理以太网口，使用 Linux 网口计数。IB/RoCE 面板单独展示 RDMA 或物理口计数。按 `n` 开关逐接口网络图表。

所有图表内部均不设固定设备数或 4 行图例上限；按面板空间和图例长度计算容量，放不下时才分页。Tab 选中面板后用 `[` / `]` 翻设备页，Enter 放大。整页最多六块图表。

| 按键 | 显示/隐藏的面板 | 默认 |
|---|---|---|
| g | GPU 利用率 | 开启 |
| v | GPU 显存 | 开启 |
| i | IB/RoCE 带宽 | 开启 |
| w | GPU 功耗（W） | 开启 |
| h | GPU 温度（C） | 关闭 |
| f | GPU SM 主频（MHz） | 关闭 |
| e | Tensor 活跃率 | 开启 |
| l | NVLink 带宽 | 开启 |
| c | CPU | 关闭 |
| m | 系统内存 | 关闭 |
| n | 普通网络 | 关闭 |
| d | 磁盘 I/O | 关闭 |
| t | 进程表 | 关闭 |
| j | GPU Xid / ECC 错误 | 关闭 |

`Tab` 选中 GPU 面板，再按 `s` 在该面板的细分指标间切换。NVLink 用 `b` 轮换整机、逐卡、逐链路带宽和逐链路 RX 错误。面板底边会标出专用按键，例如 Tensor 的 `s metric`、NVLink 的 `b view`、IB/RoCE 的 `p scope`。设备需要翻页时会显示 `[ ] devices`。若需在其他面板打开时仍录制链路明细，启动时加 `--nvlink-details --save run.jsonl.gz`。

打开面板时优先使用当前页的空位，当前页满了才转到下一页。隐藏面板后，其他页的窗口不会移过来补位。

所有面板都可以再次按同一个键隐藏。`Tab` 选中面板，`Enter` 放大/还原，
`PgUp/PgDn` 翻仪表盘页，`[`/`]` 翻设备页。
逻辑 IB/RoCE 先显示链路已启用的端口，再按实报链路速率从高到低排列。每页容量由图表宽高和图例长度决定，放不下的端口用 `[` / `]` 翻页。
`p` 切换逻辑 RDMA 与物理 PF，`a` 恢复默认面板，`?` 查看帮助，`q` 退出。
空格冻结显示，采集和保存继续。建议终端至少 120×40；
80×24 时首页显示 GPU 利用率、IB/RoCE 和 Tensor 活跃率，显存仍开启，下一页可见。

进程表显示 PID、名称、用户、区间 CPU 占用和 RSS。`C/M` 按 CPU/内存排序，
方向键滚动。100% CPU 表示占用一个核心；不读取进程命令行参数。
只有打开进程面板时才采集并录制进程快照，回放缺少进程数据时明确提示。
初始组合也可以指定：
```bash
./xmon --panels gpu,vram,rdma,top
```

趋势默认显示最近 60 秒。按 `-` 拉远，按 `+` 拉近，范围为 10 秒到 10 分钟。
用 `./xmon --window 5m` 直接打开 5 分钟视图，或用 `./xmon replay run.jsonl.gz --window 5m` 回放。
历史随采样逐步累积，每条曲线最多保留最近 10 分钟的 2048 点。
用 `--save run.jsonl.gz` 记录更长的运行过程。
`--plain` 或重定向输出简洁摘要，
不输出屏幕控制字符。所有命令帮助有典型示例，并支持写入 stderr 的 `-x/--debug`。

GPU 通过驱动提供的 NVML 读取基础利用率、显存、功耗、温度、频率、PCIe 和 ECC；
不需要额外安装 Python GPU 包。IB/RoCE 使用 sysfs 和只读的 `ethtool -S`。
首次采样、停链、重置、缺测和不支持的指标均明确显示，不能以零代替。
原始计数器与根据实际时间差计算的速率一并保存。

HWMP/SWMP 同时保留逻辑 RDMA 和物理 PF 视图，覆盖没有独立 RDMA 条目的物理口。
通过 PCI、physfn 和 GID 关联 netdev，不依赖 `mlx5_*` 命名或固定端口 1。
PFC 覆盖实际可读的各个优先级，不固定为 3。PF、VF、物理口数据不会自动相加。
可选 `mlxconfig` 查询只认当前生效值；证据不足显示 unknown，不猜模式和 plane 编号。

保存支持 JSONL 和 gzip，每个样本即时刷新。文件权限 0600，拒绝覆盖已有文件。
原始文件保留状态、来源、启动身份和拓扑，是完整数据；导出是分析视图。
HTML 当前限制 25000 个样本及 32 MiB 解码后的样本 JSON；较大文件使用回放或 NMON 导出。

第一版尚未实现 MIG 实例和远程调度。完整指标覆盖与缺项见 [GPU 覆盖清单](docs/GPU-COVERAGE.md)。
GPU/HWMP/SWMP 夹具测试不等于所有实际硬件均已认证，验收范围见开发文档。

## GPU 重点视图

显存曲线显示已用 GiB，图例显示已用/总量及占用率；总容量不单独画曲线。
功耗和核心温度直接来自 NVML，各 GPU 分别显示。

```bash
./xmon --panels tensor
./xmon --panels gpu,vram,power,temperature,tensor,nvlink
./xmon --no-gpu-advanced
```

采集 GPU 时默认启用 DCGM 性能计数器，需要已有 `dcgmi`、可用的 host engine、
相应权限和硬件支持。它可能与 **Nsight Systems、Nsight Compute** 或其他使用
同一组硬件计数器的 profiler 冲突。运行这些工具时可以用 `--no-gpu-advanced`
关闭 xmon 的 DCGM 采集，保留常规 NVML 监控。按 `l` 可查看 NVML 提供的
NVLink 速率，首个样本用于建立基线。DCGM 用于 Tensor/FP 和 NVLink 缺测时的回退。
未启用、预热、不可用、过期均保留缺测，不拿 GPU busy 代替 Tensor 活跃率。

NVLink 默认节点汇总，`b` 切换逐 GPU；RX 实线、TX 虚线，吞吐统一用 Gb/s（吉比特每秒）。纵轴和图例使用普通十进制数字，例如 50,000.0。
节点 ΣTX 与 ΣRX 分别求和，绝不相加成一个总带宽；同一传输会同时经过发送端和接收端。
逐卡值与节点值均录制，离线报告可选择 gpu-node 汇总。
汇总只覆盖本次运行中已识别的物理 GPU，枚举失败或任一卡缺测时显示 N/A 与完整性计数，
不将缺测当零。DCGM 原始数据每秒刷新，超过三秒失效；节点曲线是最近样本的近似汇总，
不是链路同步测量。不猜链路容量，因此没有虚构的利用率百分比。

[节点 NVLink 预览](docs/previews/nvlink.svg) ·
[逐 GPU 预览](docs/previews/nvlink-gpu.svg)

宽终端上排显示 GPU 利用率、显存和功耗，下排并列 IB/RoCE、Tensor 活跃率和 NVLink。启用更多面板后，每页最多显示六张图。用 `PgDn/PgUp` 查看其他面板，每张图只在一页出现。80×24 的首页显示 GPU 利用率、IB/RoCE 和 Tensor 活跃率，其他 GPU 图可翻页查看。Tab/Enter 可放大。窄显存图例用 GiB 整数，放大后显示一位小数。

IB/RoCE 曲线对 RX 和 TX 分别取 5 秒滚动平均，以 Gb/s 显示一位小数。图例和纯文本摘要显示对应曲线最后一个点。缩放只改变可见时间范围。缺测处保留断点，图例显示 `-`，恢复后重新计算平均。录制与导出使用原始采样。

[低流量预览 / Low-traffic preview](docs/previews/low-bandwidth.svg)

## 许可证

项目采用 [Apache-2.0](LICENSE)。

CPU 面板逐个显示 `/proc/stat` 中的逻辑 CPU（CPU0、CPU1……），按数字排序，每个逻辑 CPU 的范围为 0–100%。不设固定 core 数上限，空间不足时翻设备页或放大。仅有整机总值的旧录制回退显示 CPU total。

所有数值显示使用普通十进制，不使用科学计数法；终端和 HTML 报告坐标轴的大数使用千位分隔，轴宽随数值长度调整。录制中的原始数值保持不变。

Tab / Shift+Tab 向后/向前循环选择面板，放大时也支持反向切换。内存面板默认显示 Total、Used、Available、Free、Cache、Buffers；选中内存后按 s 依次切换活动状态、Swap 容量、换入换出及分页 I/O（MiB/s）、缺页速率（events/s）。缺测显示 N/A。磁盘 R 为实线，W 为沿路径均匀分段的虚线，速率显示三位小数（MiB/s）。

## 可选后台采集

`./xmon --list-collectors` 查看采集组。用 `--collect` 按组选择，`--headless --save` 只录制不绘图，`--pid` 限定目标进程。详见 [后台采集](docs/COLLECTION.md)。
