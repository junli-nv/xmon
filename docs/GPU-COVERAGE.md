# GPU 指标覆盖与验收

[English](GPU-COVERAGE.en.md) · [使用说明](../README.md)

本表对照原 gpumon。已实现表示代码和离线夹具通过，不表示 GB300 现场认证。
当前 headnode 没有 GPU 驱动；真实 GPU 负载、权限、版本兼容性仍需验收。

| gpumon 指标 | xmon 来源 / 字段 | 状态 |
|---|---|---|
| name | NVML，保留于 source | 已实现 |
| pci_busid | NVML PCI BDF，按 GPU UUID 写入录制的 `gpu_devices` | 已采集 |
| sm_clock / memory_clock | NVML，MHz | SM 主频可按 `f` 查看逐卡趋势；二者均可录制和导出 |
| gpu_temp | NVML temperature，C；h 面板 | 已实现 |
| memory_temp | NVML 显存温度字段 82，°C | 已采集，可录制和导出 |
| enforced_power_limit / power_usage | NVML，W；w 面板显示功耗 | 已实现 |
| gpu_utilization | gpu_busy，%；g 面板 | 已实现 |
| mem_copy_utilization | memory_busy，%；不是容量占比 | 已实现 |
| fb_total / free / used | NVML，B；v 面板已用 GiB | 已实现 |
| Tensor 总活跃率 | DCGM 1004 tensor_active，%；e 面板 | 默认高级采集 |
| tensor_imma_active / tensor_hmma_active | DCGM 1013 / 1014，% | 默认高级采集 |
| fp64_active / fp32_active | DCGM 1006 / 1007，% | 默认高级采集 |
| NVLink 带宽 | NVML 141 / 140 原始整卡计数差分；可选 DCGM 1011 / 1012 回退 | 默认采集；l 面板 |
| 旧 NVLink 汇总字段 | 同时录制载荷与含开销的 RX/TX，分方向保留；按新字段名区分 | 使用 `--nvlink-details` |
| NVLink 错误计数 | NVML 逐链路及同类型完整整卡总计；`b` 查看逐链路 RX 错误趋势 | 已在 HGX B300 验证 |
| ECC volatile SBE / DBE | NVML ecc_corrected / uncorrected，累计 events | 已实现 |
| ECC aggregate SBE / DBE | NVML 对应 _aggregate，累计 events | 已实现 |
| xid_errors | NVML 本次会话 Xid 边沿事件和逐卡计数；`j` 面板 | 已验证订阅；实际 Xid 尚未出现 |

高级采集使用已有 dcgmi 与 host engine。三组持久连接隔离 Tensor 总量、NVLink、
额外 Tensor/FP 指标的 watch 失败。可选组不支持时不能影响基础 NVML 和主曲线。
不安装服务、不启动 host engine、不运行负载或诊断。退出只清理自己创建的客户端。

DCGM ID 经 discovery 的完整 GPU UUID 关联 NVML，不假定两套数字 ID 相同。
1004 等活跃率从 fraction 转为 %；1011/1012 已经是 B/s，不能再次差分。
N/A 无法单独区分权限、预热和不支持，因此不虚构具体故障原因。
数据超过三秒失效。GPU 采集默认启用 profiling。`--no-gpu-advanced` 禁用 xmon 的 DCGM 采集，面板开关独立于采集设置。

NVLink 原始逐卡值和节点逐方向汇总均保存。任一卡缺测或 GPU 枚举失败，
对应汇总为 null；设备消失不能让节点总量悄悄变小。节点内 TX/RX 不相加。
没有已验证有效链路容量时只画 GB/s，不生成百分比。

## 官方依据

- [DCGM dmon](https://docs.nvidia.com/datacenter/dcgm/latest/reference/command-line-reference/dcgmi/dcgmi-dmon.html)
- [DCGM 字段定义](https://docs.nvidia.com/datacenter/dcgm/latest/dcgm-api/dcgm-api-field-ids.html)
- [指标语义](https://docs.nvidia.com/datacenter/dcgm/latest/user-guide/feature-overview.html)
- [GPU 身份](https://docs.nvidia.com/datacenter/dcgm/latest/learn/core-services/entities-and-groups.html)

NVML 的 141/140 是包含协议开销的原始 KiB 累计值，按实际单调时间差换算为 B/s。首帧与计数器重置均不按零处理。
