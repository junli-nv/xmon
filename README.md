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

默认显示 **GPU 利用率、显存、IB/RoCE 带宽和 GPU 功耗** 四个趋势面板。
曲线带数值刻度、实际时间轴和设备图例；GPU 利用率固定 0–100%，显存用 GiB，
IB/RoCE 用 Gb/s。RX 实线、TX 虚线，共用刻度便于比较。

![八 GPU 模拟数据的终端画布预览](docs/previews/default-160x48.svg)

以上预览由实际终端绘制器生成，使用明确标注的模拟数据。没有 GPU 也可以回放：
```bash
./xmon replay examples/dashboard.jsonl.gz --speed 10
```

| 按键 | 显示/隐藏的面板 | 默认 |
|---|---|---|
| g | GPU 利用率 | 开启 |
| v | GPU 显存 | 开启 |
| i | IB/RoCE 带宽 | 开启 |
| w | GPU 功耗（W） | 开启 |
| h | GPU 温度（C） | 关闭 |
| e | Tensor 活跃率 | 关闭 |
| l | NVLink 带宽 | 关闭 |
| c | CPU | 关闭 |
| m | 系统内存 | 关闭 |
| n | 普通网络 | 关闭 |
| d | 磁盘 I/O | 关闭 |
| t | 进程表 | 关闭 |

所有面板都可以再次按同一个键隐藏。`Tab` 选中面板，`Enter` 放大/还原，
`PgUp/PgDn` 翻仪表盘页，`[`/`]` 翻设备页，`+/-` 缩放 10–600 秒时间窗口。
带宽每页最多四个端口，避免多条 RX/TX 曲线挤在一起。
`p` 切换逻辑 RDMA 与物理 PF，`a` 恢复默认面板，`?` 查看帮助，`q` 退出。
空格冻结显示，采集和保存继续。建议终端至少 120×40；
80×24 时首页优先 GPU 利用率和 IB，显存仍开启，下一页可见。

进程表显示 PID、名称、用户、区间 CPU 占用和 RSS。`C/M` 按 CPU/内存排序，
方向键滚动。100% CPU 表示占用一个核心；不读取进程命令行参数。
只有打开进程面板时才采集并录制进程快照，回放缺少进程数据时明确提示。
初始组合也可以指定：
```bash
./xmon --panels gpu,vram,rdma,top
```

趋势最多保留每条曲线 2048 点、最近 600 秒。`--plain` 或重定向输出简洁摘要，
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
./xmon --gpu-advanced --panels gpu,vram,power,temperature,tensor,nvlink
./xmon --gpu-advanced --save run.jsonl.gz
```

`--gpu-advanced` 明确启用可选 DCGM 性能计数器，需要已有 dcgmi 与可用的
host engine、相应权限和硬件支持；可能与其他 profiler 争用，默认不开启。
xmon 不启动 host engine 或测试负载。仅打开 e/l 面板不会隐式启用 profiling。
未启用、预热、不可用、过期均保留缺测，不拿 GPU busy 代替 Tensor 活跃率。

NVLink 默认节点汇总，`b` 切换逐 GPU；RX 实线、TX 虚线，单位为十进制 GB/s。
节点 ΣTX 与 ΣRX 分别求和，绝不相加成一个总带宽；同一传输会同时经过发送端和接收端。
逐卡值与节点值均录制，离线报告可选择 gpu-node 汇总。
汇总只覆盖本次运行中已识别的物理 GPU，枚举失败或任一卡缺测时显示 N/A 与完整性计数，
不将缺测当零。DCGM 原始数据每秒刷新，超过三秒失效；节点曲线是最近样本的近似汇总，
不是链路同步测量。不猜链路容量，因此没有虚构的利用率百分比。

[节点 NVLink 预览](docs/previews/nvlink.svg) ·
[逐 GPU 预览](docs/previews/nvlink-gpu.svg)

宽终端默认上排依次为 GPU 利用率、已用显存、GPU 功耗；下排 IB/RoCE 占满整行。额外面板与 IB 共用下排；按 l 后为 IB/NVLink 两块，再开一个则下排三块，每页最多六块。更多面板在下排分页，上排 GPU 和 IB 保留。Tab/Enter 可放大；小屏保留分页。窄显存图例四舍五入至 GiB 整数，放大后显示一位小数。

IB/RoCE 坐标轴和所有端口图例统一为 Gb/s，所有端口、RX/TX 共用当前窗口刻度。低流量使用足够小数位，如 0.00002 Gb/s，不用科学计数法，也不截成 0.0。逻辑/物理、分页、冻结及回放一致；原始速率仍保存为 B/s。

[低流量预览 / Low-traffic preview](docs/previews/low-bandwidth.svg)
