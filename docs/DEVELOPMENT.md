# 开发与持续验收

[English](DEVELOPMENT.en.md) · [使用说明](../README.md) · [指标语义](METRICS.md) · [路线图](ROADMAP.md)

## 产品边界与固定要求

xmon 是独立的 Linux 单机观测工具。运行依赖 Python 3.10+ 标准库；
GPU 使用驱动的 NVML，网络可选使用现有 ethtool、mlxconfig。
不绑定 BCM、inventory、nodetools、数据库或服务端。
nmon 的按键组合和 btm 的分区图表是交互参考，不能只模仿功能名称。

默认面板必须为 GPU 利用率、显存、GPU 功耗、IB/RoCE 带宽、普通以太网和 NVLink。
GPU、显存、IB、CPU、系统内存、普通网络、磁盘、进程表均可独立开关。
不得退回全部指标平铺或逐行相对火花线。数值轴、单位、时间窗口、图例、
缺测断点和小终端分页都是验收内容，不是完成后的装饰。

默认采集只读。不启动 MST、不改设备参数、不清计数器、不生成测试流量，
不向其他进程发送信号，不启动 profiler 或测试负载。
进程表按需启用，只读取名称与资源用量，不读取命令行参数。

## 模块与数据流

| 模块 | 职责 |
|---|---|
| cli.py | 参数、帮助、命令调度、采样节奏和清理 |
| sampler.py | 组合采集器，生成屏幕和录制共用的快照 |
| linux.py / gpu.py | procfs 系统指标与 NVML 基础 GPU 指标 |
| topology.py / rdma.py | 观察 PCI/PF/VF/GID 关系，分层采集网络数据 |
| core.py | 数值校验、计数器基线、实际时间差速率 |
| processes.py | 区间 CPU、RSS、PID 身份及进程表 |
| recording.py | 带版本的私有 JSONL/gzip 与严格读取 |
| history.py | 图表序列、时间窗、默认面板和响应式布局 |
| canvas.py / charts.py | 可测试的终端单元格、坐标轴和曲线 |
| dashboard.py / ui.py | 开关、焦点、分页、缩放、curses 展示 |
| export.py / report.html | NMON JSON、无外部依赖 HTML 分析 |

数据流：采集器 → 同一快照 → 录制与展示；展示侧经 History → Canvas → curses。
回放从原始文件进入相同展示模型，不能重新查询硬件。
导出是分析视图，不能代替保留状态、来源和拓扑的原始文件。

## 增加采集能力

1. 先确定指标来源、单位、作用范围、累计值/瞬时值及不支持时的表现。
2. 设备差异留在采集器中；UI 不猜驱动和设备型号。
3. 原始累计计数保持整数，减法之后才进行速率和单位换算。
4. 必须处理首次采样、设备消失、身份变化、计数下降、重启及字段缺失。
5. 增加离线夹具，并在有对应硬件时记录实际查询和结果范围。
6. 新字段同步更新中英文语义文档；改变含义时考虑 schema 版本。

## 修改界面与提交验收

所有面板开关独立于录制；默认进程快照随面板启用；显式 --collect processes 可在面板关闭时独立采集。
默认显示和快捷键以 README 表格为准。测试需覆盖 8 GPU/8 端口、
80×24、120×40、160×48、面板全关、分页、放大、冻结、缩放、断点和图例。
预览由实际终端画布生成，不能用与实现无关的设计图代替。

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 examples/gallery.py
node tests/report_runtime.cjs examples/demo.html
git diff --check
```

浏览器测试使用独立的 Playwright 测试依赖，设置 `XMON_BROWSER_TEST=1`；
不能把浏览器或测试依赖变成运行依赖。CI 覆盖 Python 3.10、3.12、3.14。
帮助验收必须检查每个解析器的调试参数、末尾示例和示例可解析性。

## 当前证据与未尽事项

现场已短测 headnode 的系统资源、普通 mlx5 RDMA/RoCE、录制与回放导出。
该机没有 GPU 驱动；NVML、HWMP/SWMP 目前为离线夹具验证，尚未完成 GB300
现场负载验收。headnode 无法下载 Chromium，真实浏览器验证交由独立 CI；
脚本运行检查不能冒充浏览器渲染通过。NMON JSON 合约测试也不是所有 GUI 版本认证。

发布前区分：代码已实现、夹具已通过、现场已验证、长时与性能已验收。
原始现场文件留在私有目录，只提交模拟示例。后续优先级见路线图。
每次改动同步中英文文档、测试和验收证据；未完成的项目不得直接写“已完成”。

高级 GPU 约束：参见 [覆盖清单](GPU-COVERAGE.md)。采集 GPU 时默认读取已有 DCGM 服务的 profiling 计数器，--no-gpu-advanced 禁用。面板开关与采集设置独立。必须验证 UUID、分别汇总 TX/RX、枚举失败、缺测、过期、子进程清理及十四类面板开关。

宽屏组合布局每页最多六块：默认上排 GPU 利用率/已用显存/功耗，下排为 IB/RoCE、普通网络和 NVLink。额外面板与 NVLink 共用下排第三个位置，不得跳到只有新面板的页面；更多面板仅在下排分页。默认 GPU、IB/RoCE 和普通网络图在分页中保留，只有 Enter 可显式放大。必须用按键后的模型与画布回归验证。

首版 `5862446` 的 [GitHub CI](https://github.com/junli-nv/xmon/actions/runs/46154524948) 已通过 Python 3.10/3.12/3.14 和真实 Chromium 测试；新版安装包、模拟录制导出及 headnode 两次最终采集通过。后续六块布局修复本地 45 项中 44 通过、1 项浏览器跳过。GPU/HWMP/SWMP 实机负载仍未验收。

2026-11-28 实机复核覆盖 HGX390、HGX391、HGX410、HGX531、HGX582。
HGX390 用同一次采样逐一验证默认、可选及 GPU 子视图，除停链端口按缺测处理外，所有已发现的 GPU 曲线均有数值。
四台抽测各有 8 张 GPU、144 条 NVLink；两类机型上都验证了载荷及含开销的双向速率，错误总计按同一错误类型求和。
Xid 的零仅代表本次已订阅会话中没有事件，真实事件尚未出现，事件计数与代码的回归使用模拟输入。
HGX390 默认模式曾在 Python 分配 ctypes 对象时发生原生段错误。HGX474 在伪终端启用 DCGM 后也曾出现段错误，Python 栈落在
NVML 字段查询的数组构造处。现在按批次大小复用缓冲区，每次查询前清空，未写回的字段按缺测处理。
HGX390、HGX474、HGX531、HGX600 各完成 5 次修订版伪终端启动和 28 次采样，未见段错误。
其中 HGX390/HGX531 使用默认模式，HGX474/HGX600 启用 DCGM。新旧版的短时对照均通过，原生段错误根因仍待确认。
