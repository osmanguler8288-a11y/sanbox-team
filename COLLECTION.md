# SWE-smith 团队规划采集 v1

本轮生成真实结果样本，不更新模型权重。3B 在建沙箱前设计团队。27B 为各成员生成行编辑或只读审查意见。两者通过本机回环上的 llama-server 提供服务。密钥在项目外，不复制到数据集。

## 样本与限制

- 任务均来自 SWE-bench/SWE-smith default/train 的 combine_module。pytest-dev/iniconfig 16793ead 有 13 题，jd/tenacity 0d40e76f 有 7 题。前者覆盖库接口、解析和异常，后者覆盖异步重试。每题注入两个模块的故障。使用两个仓库的固定代码范围，不是完整 GitHub 代理环境。
- 行号为 988、989、990、992、994、995、996、997、998、999、1003、1004、1005 和 1066–1072。998、1005 在前期试验出现过。1068 和 1071 文本相同但故障不同，必须同分区。建议按仓库分组。勿将本批作为独立外部测试集。
- 数据接入用 datasets-server 的 rows 接口，取 offset=988 length=22 与 offset=1060 length=24 两批，按行号筛选，保存 rows 对象数组到 ../data/pool.json。源码用两个对应提交的 GitHub zip。下载后校验哈希。先在独立副本各运行两遍原版和注入版，标注通过与失败集合一致才接收。
- 依据输入快照选择固定代码范围。各组都能看该范围内源码，推理端看不到参考差异、修复原版、评分标签或私有日志。公开反馈包含失败用例名及短错误片段。没有独立隐藏评测，这批成绩不等同于官方基准结果。
- 受限测试进程沿用 Landlock 与 seccomp，不在宿主机直接启动任意项目。Tenacity 允许本地 socketpair 与事件轮询以支持 asyncio，仍禁止创建外网套接字、派生进程及读取用户目录。额外依赖为 tornado 6.4.1、sniffio 1.3.0、typing_extensions 4.11.0、typeguard 4.3.0。未标注的可选 Trio 测试允许跳过。仅运行这两个核验过的项目。

## 设计与复现

规划模型 Qwen2.5-3B-Instruct Q4_K_M（GGUF，SHA-256 626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d）。使用温度 0.65 对每题无放回抽取 6 个不同流程，生成每个成员的职责。流程空间受执行器约束，12 种可选组合由以下三项相乘得出。

1. one 表示一名开发者，split 表示接口和支持模块分开并发开发，互不覆盖。
2. tests 提供真实测试反馈，review 只给独立审查，both 同时给两者。审查员不接触测试输出。
3. return 把初始职责和第一次编辑传回主开发者，new 使用新上下文集成。两种均能看到当前源码。return 通过重建上下文实现，不保留推理缓存作为记忆。

每个计划冻结后，用种子 1709、2879、3559 单独运行。执行模型为已有 Qwen3.8-27B-UD-Q4_K_M，温度 0.45。每条最多生成 4000 token，开发共 2000，审查如启用占 500，其余用于最后编辑。输入量另计，规划在六种方案冻结时完成，其费用未计入执行奖励。

项目根目录为 /localdata/mqh/sandbox-team。激活 .venv 后在 code 下运行。服务默认端口分别为 18438（规划），18437、18439（执行）。启动前确认 GPU 可用。避免在已有服务上重复启动。

```bash
python collection_data.py
# 另一个终端运行 bash ../models/start-planner.sh
python plan20.py
# 两个执行服务分别使用 QWEN_PORT=18437 QWEN_GPU=1 与 QWEN_PORT=18439 QWEN_GPU=0 运行 bash ../models/start-coder.sh
python collect20.py 0 &
python collect20.py 1 &
wait
python export20.py --verify
```

每个 GPU 独立加锁，复跑跳过已有结果、复用已保存响应。不改变模型、任务、提示、服务配置或代码时方可断点续跑。新实验另开目录。任务故障与基础设施错误分开处理。原始模型返回、冻结配置、草稿、提交快照、补丁、拒绝信息、测试及重放日志保存在 ../collect/v1/行号/p配置序号-s重复序号。

## 导出与使用

- plans.jsonl 包含需求、任务 ID、prompt_group、方案和职责。config_id 连接其他文件。正式规划输入不应含任务 ID、仓库路径、生成顺序、标签和执行结果。
- runs.jsonl 为逐次执行结果。fixed 是目标恢复数，regress 是指定回归失败数，missing 表示缺少测试结果，pass_total 含未标注用例。success 要求全部目标及指定回归通过。reproduced 表示独立重建和重测吻合。sha 为补丁指纹。
- team_means.jsonl 对每个配置汇总三次执行。successes 是整题成功次数，mean_fixed 为平均目标恢复比例，mean_reward 和 std_reward 是三次奖励的均值和总体标准差。distinct_patches 反映重复实验的实际多样性。
- 奖励 = 整题成功 + 0.2 × 目标恢复比例（存在回归则该项为零）− 0.1 × min(1,执行输入输出 token/50000) − 0.05 × min(1,墙钟秒/300)。并发排队会影响墙钟项。训练前建议单独看成功率、修复率、成本，排除不可重放样本，不要将近似平局或相同补丁强行转换为优劣对。
- 这是离线结果数据。单次生成顺序、方案频数和任务难度均非随机均衡，不能凭总体均值断定哪种流程最优。导出数据不含完整旧策略 token 对数概率，不能直接作为在线策略梯度批次使用。
