# xmon 开发规则

[English](AGENTS.en.md)

- 使用 Bash；运行依赖保持标准库或可选，不绑定 BCM、inventory、nodetools、数据库或服务。
- 修改采集前先读 docs/METRICS.md，遵循 docs/DEVELOPMENT.md。
- 默认只读：不得启动 MST、修改配置、清计数器、生成流量、终止其他进程或启动 profiler 工作负载。
- 采集器、速率、录制、图表、界面和导出分层；屏幕与录制使用同一快照。
- 速率使用单调时钟；先做整数差值，再换算。区分首次、重置、缺测和真实零。
- 保留 GPU UUID 和观察到的 PCI/PF/VF/端口/GID 身份。
- 不靠接口名、GPU 型号或 VF 存在猜 HWMP/SWMP；不把 Next Boot 当 Current。
- 不自动相加 PF/VF/物理口或不同优先级的统计。
- 默认面板为 GPU 利用率、显存、GPU 功耗、IB/RoCE、普通网络和 NVLink；十四类面板均独立开关。
- 不得退回平铺指标或逐行相对火花线；验证轴、单位、时间窗、缺测、图例和小屏分页。
- 进程表只读且按需启用，不读取进程命令行参数。
- 所有公开解析器支持 -x/--debug；帮助以可解析的典型 Examples 结尾；调试写 stderr。
- 原始数据为带版本的 JSONL，可选 gzip；文件私有且拒绝覆盖。
- 不提交凭据、inventory、现场录制或主机身份；演示必须明确使用模拟数据。
- 中文文档为默认，英文以 .en.md 提供；功能、语义、界面和验收改动同步两种语言。
- 测试真实行为、单位、缺测、故障隔离与资源清理；夹具不等于现场认证。
- 发布前运行 PYTHONPATH=src python3 -m unittest discover -s tests -v 与 git diff --check。
- 提交作者使用 junli-nv <junliz@nvidia.com>；未完成事项保留在双语路线图。

高级 GPU 约束：参见 [覆盖清单](docs/GPU-COVERAGE.md)。采集 GPU 时默认连接已有 DCGM 服务读取 profiling 计数器。--no-gpu-advanced 禁用，面板开关与采集设置独立。必须验证 UUID、分别汇总 TX/RX、枚举失败、缺测、过期、子进程清理及十四类面板开关。

宽屏组合布局每页最多六块：默认上排 GPU 利用率/已用显存/功耗，下排为 IB/RoCE、普通网络和 NVLink。额外面板与 NVLink 共用下排第三个位置，不得跳到只有新面板的页面；更多面板仅在下排分页。默认 GPU、IB/RoCE 和普通网络图在分页中保留，只有 Enter 可显式放大。必须用按键后的模型与画布回归验证。
