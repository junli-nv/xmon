# GPU 指标覆盖与验收

[English](GPU-COVERAGE.en.md) · [使用说明](../README.md)

本表对照原 gpumon。已实现表示代码和离线夹具通过，不表示 GB300 现场认证。
当前 headnode 没有 GPU 驱动；真实 GPU 负载、权限、版本兼容性仍需验收。

| gpumon 指标 | xmon 来源 / 字段 | 状态 |
|---|---|---|
| name | NVML，保留于 source | 已实现 |
| pci_busid | 需补 GPU PCI 身份字段 | 待补 |
| sm_clock / memory_clock | NVML，MHz | 已实现、可录制导出 |
| gpu_temp | NVML temperature，C；h 面板 | 已实现 |
| memory_temp | 不以核心温度代替 | 待补 |
| enforced_power_limit / power_usage | NVML，W；w 面板显示功耗 | 已实现 |
| gpu_utilization | gpu_busy，%；g 面板 | 已实现 |
| mem_copy_utilization | memory_busy，%；不是容量占比 | 已实现 |
| fb_total / free / used | NVML，B；v 面板已用 GiB | 已实现 |
| Tensor 总活跃率 | DCGM 1004 tensor_active，%；e 面板 | 显式高级采集 |
| tensor_imma_active / tensor_hmma_active | DCGM 1013 / 1014，% | 显式高级采集 |
| fp64_active / fp32_active | DCGM 1006 / 1007，% | 显式高级采集 |
| NVLink 带宽 | DCGM 1011 / 1012 nvlink_tx / rx，B/s | 显式高级采集；l 面板 |
| 旧 nvlink_bandwidth_total / throughput_total | 不猜旧字段单位，不当作 1011/1012 | 不直接复用 |
| NVLink 各类错误计数 | 需按链路代际验证字段和作用域 | 待补 |
| ECC volatile SBE / DBE | NVML ecc_corrected / uncorrected，累计 events | 已实现 |
| ECC aggregate SBE / DBE | NVML 对应 _aggregate，累计 events | 已实现 |
| xid_errors | 需补事件来源及语义 | 待补 |

高级采集使用已有 dcgmi 与 host engine。三组持久连接隔离 Tensor 总量、NVLink、
额外 Tensor/FP 指标的 watch 失败。可选组不支持时不能影响基础 NVML 和主曲线。
不安装服务、不启动 host engine、不运行负载或诊断。退出只清理自己创建的客户端。

DCGM ID 经 discovery 的完整 GPU UUID 关联 NVML，不假定两套数字 ID 相同。
1004 等活跃率从 fraction 转为 %；1011/1012 已经是 B/s，不能再次差分。
N/A 无法单独区分权限、预热和不支持，因此不虚构具体故障原因。
数据超过三秒失效。默认不启用 profiling；面板开关独立于采集许可。

NVLink 原始逐卡值和节点逐方向汇总均保存。任一卡缺测或 GPU 枚举失败，
对应汇总为 null；设备消失不能让节点总量悄悄变小。节点内 TX/RX 不相加。
没有已验证有效链路容量时只画 GB/s，不生成百分比。

## 官方依据

- [DCGM dmon](https://docs.nvidia.com/datacenter/dcgm/latest/reference/command-line-reference/dcgmi/dcgmi-dmon.html)
- [DCGM 字段定义](https://docs.nvidia.com/datacenter/dcgm/latest/dcgm-api/dcgm-api-field-ids.html)
- [指标语义](https://docs.nvidia.com/datacenter/dcgm/latest/user-guide/feature-overview.html)
- [GPU 身份](https://docs.nvidia.com/datacenter/dcgm/latest/learn/core-services/entities-and-groups.html)
