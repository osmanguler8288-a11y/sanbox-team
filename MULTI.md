# 多模块分工对照

本轮固定安排三种工作流，排除规划器采样差异。执行器共用冻结模型，温度 0，种子 42。三组每题生成上限均为 4,000 token，输入长度、推理耗时和实际用量另报。

|组别|第一阶段|复核与交付|
|---|---|---|
|solo|单人可修改三个文件，最多 2,000 token|读取公开 pytest 反馈，最多 2,000 token 修订|
|parallel|接口开发与解析开发各 1,000 token|同一合并结果交给集成人员，依据测试修订，最多 2,000 token|
|review|复用同一并行开发结果|独立只读审查 550 token，集成人员依据意见和测试修订，最多 1,450 token|

两个并行成员从同一份只读代码出发。接口成员负责 __init__.py，另一成员负责 _parse.py 与 exceptions.py。越界、重叠或无效编辑被拒并留痕。两条并行路径共享首轮产物，但计费各自包含完整首轮。审查者只看到需求、公开测试和合并源码。所有模型仅产生建议或行编辑，不能执行命令。测试隔离限制见 RUNBOOK.md。

## 复现输入

使用 SWE-bench/SWE-smith 的 default/train。将 datasets-server 的 rows 接口 offset=988、length=22 响应保存为 extra.json。以下命令从 code 目录运行，依赖上一轮环境及固定 iniconfig 快照。切勿对未经核验的数据运行。

```bash
python -c "import json;json.dump([x for x in json.load(open('extra.json'))['rows'] if x['row_idx'] in (991,993,998,1005)],open('../data/multi.json','w'))"
sha256sum -c MULTI_SHA256SUMS
# 启动 RUNBOOK.md 所述本地服务，使用 --parallel 2
python -u multi.py
```

产物位于 ../runs/multi-时间戳。plans.json 固定职责和各步预算，.api 保存原始响应与起止时间，.patch 从注入故障后的版本起算，.log 保存测试输出，.score 保存目标修复、回归和全套结果。不要将运行目录提交到 Git。实际成功判据是 28 个指定用例全通过，另报全部 42 个公开测试。一次运行无法证明策略泛化。

## 增补对照与重放

以下 BATCH 换成 multi.py 打印的目录名（不含路径）。补跑未看测试输出的同预算集成步骤，区分反馈的信息量与多一次编辑的作用。它能阅读公开测试源码。audit 会重新创建 24 个副本并验证测试标签、补丁哈希和生成预算。产生的 JSON 位于 ../reports。

```bash
python -m unittest test_multi
python audit_multi.py blind BATCH
python audit_multi.py audit BATCH
```

若保存的开发响应包含多行替换文本，执行器会拆成独立的补丁行。旧批次可用 python multi.py TASK_SUFFIX --resume-workers BATCH 复用同任务的两份开发响应。仅限相同数据快照和代码配置。随后给上述两条 audit_multi.py 命令在 BATCH 后追加修复批次名，重复任务优先用后者。blind 已执行时直接运行 audit。

[查看首轮多模块对照结果](MULTI_RESULTS.md)
