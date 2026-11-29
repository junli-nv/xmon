# 可选择的后台采集

[English](COLLECTION.en.md) · [使用说明](../README.md) · [指标语义](METRICS.md)

采集与面板独立，新增指标写入录制与导出，不增加面板。
不指定 `--collect` 时保持原有行为；显式选择时加入详细指标。

```bash
./xmon --list-collectors
./xmon --headless --collect cpu,memory,system,disk,network,filesystem,pressure --interval 2 --count 300 --save host.jsonl.gz
./xmon --headless --collect system,processes --pid 1234 --pid 5678 --interval 2 --save tasks.jsonl.gz
./xmon --headless --collect all,-gpu,-rdma --pid 1234 --interval 2 --save detailed.jsonl.gz
./xmon --headless --collect cgroup --cgroup /sys/fs/cgroup/example.slice --save cgroup.jsonl.gz
```

`default` 为基础六组，`all` 为全部，`-名称` 按顺序排除。
`--headless` 要求 `--save`，不初始化界面、不自行 daemonize。
SIGINT/SIGTERM 正常退出会封口录制；文件私有且拒绝覆盖。
`--pid` 可重复，要求显式选择 `processes`；不提供则采集全部可见进程。

| 组 | 数据 |
|---|---|
| cpu | 总计/逐核 busy、iowait、user/nice/system/idle/irq/softirq/steal、ticks |
| memory | 容量/缓存/活动、Swap、分页/缺页、大页/THP、页表、内核栈 |
| system | Load、运行/阻塞队列、任务、上下文切换、中断、fork、uptime、主机信息 |
| disk | 字节、IOPS、合并、延迟、请求大小、in-flight、队列、busy、discard/flush |
| network | RX/TX、包、错误/丢包、链路容量/方向利用率、MTU/双工、TCP/UDP |
| filesystem | 挂载身份、容量、已用/空闲/可用/预留、使用率、inode、只读状态 |
| processes | 身份/状态、CPU/RSS/VIRT/Swap/内存百分比、线程、CPU 时间、I/O |
| sensors | CPU 频率、温度/临界温度、风扇、电压、功耗 |
| pressure | CPU/memory/I/O PSI 的 some/full、avg10/60/300、停顿 |
| cgroup | v2 使用/本地配额、throttling、OOM/PID 事件、I/O；v1 自身资源子集 |
| nfs | 客户端/服务端 RPC、重传、协议操作编号计数 |
| numa | 每节点内存/大页、命中/未命中、本地/远端分配 |
| gpu / rdma | 原有 GPU、IB/RoCE；all 不隐式启用 profiling |

JSONL 保存 collection_profile、collection_metadata、累计整数和状态。
进程也写成通用 process 指标，可导出 HTML/NMON JSON。
缺测或不可访问的值不填零；预热、重置、无限制有独立状态。available 不是资源读数。

## 状态、公式与边界

- 慢传感器约五秒启动一轮异步查询。cached/stale 保留 observed_monotonic，不伪装为新观测。文件系统查询独立且限时，未完成挂载写入 issues。
- 每组耗时见 collection_metadata.collector_seconds；速率使用实际时间差。
- 全进程数据量较大，宜按 PID/组限定。HTML 仍限解码 32 MiB/25,000 样本；大记录用 JSONL 或流式 NMON JSON。
- busy 不代表 NVMe 饱和度；无完成 I/O 时延迟缺测。await 为完成时间增量/完成数；请求大小为字节增量/完成数。
- 文件系统 used_pct=used/(used+available)，预留空间单列，RAID/成员盘、接口/bond、不同挂载不自动相加。
- CPU PSI full 在系统级未定义，不采集；some/full 不相加。
- cgroup v2 展示本地配额，未计算祖先最严格限制；v1 仅兼容自身资源子集，显式路径仅支持 v2。
- NFS 忠实保留操作编号，未实现跨内核操作名映射和逐挂载 RPC 延迟。
- 尚无单字段选择表达式、文件轮转/索引，以及长时资源上限验收。

依据： [disk counters](https://docs.kernel.org/admin-guide/iostats.html), [PSI](https://docs.kernel.org/accounting/psi.html), [cgroup v2](https://docs.kernel.org/admin-guide/cgroup-v2.html).

## 录制数据可视化

headless 保存的仍是标准 JSONL/gzip 录制：

```bash
./xmon replay host.jsonl.gz --panels cpu,memory,disk,network
./xmon export host.jsonl.gz -o host-report.html
```

回放使用已有终端面板。HTML 可按指标、设备和时间范围查看全部已录制字段，包括 IOPS、PSI、cgroup 等尚无专用终端面板的指标。用浏览器打开导出的 HTML 即可。大文件限制见上文；外部分析可用 NMON JSON。
