# Sandbox Team 在 cu07 的试运行

工作目录为 /localdata/mqh/sandbox-team。code 是从交接包 main 恢复的独立 Git 仓库。DESIGN.md 为目标设计。本次探针只支持指定版本的 iniconfig，不能直接用来执行任意仓库。

## 已部署的组件
- .venv 使用节点 Python 3.12.3。deps 是从节点已有的 Python 3.12 安装复制的项目私有 pytest 7.4.4、pluggy 1.0.0、packaging 24.1、iniconfig 1.1.1 和 py.py。测试优先导入工作副本 src 中的 iniconfig，检查真实模块路径。
- data/sample 和 data/more1010.json 来自 SWE-bench/SWE-smith 的 default/train，datasets-server rows 接口 offset=1000 和 1010，各 3 条。repo.zip 来自 https://codeload.github.com/pytest-dev/iniconfig/zip/16793ead 。先校验 SHA256SUMS。注入补丁的方向是从干净仓库到故障版本，不得反向。
- tasks.py 负责数据、重建和验收。isolate.py 用 Landlock 及 seccomp 限制只读 Python 测试进程、网络及派生进程。只为文件读写测试放行预创建的 test.txt（4 KiB）。pytest 临时路径固定到工作副本。未使用 Docker 官方镜像。该模式仅用于本次核对过的任务，不能对抗恶意测试篡改、伪造进程输出或宿主内核漏洞。
- pilot.py 用本地 Qwen3.8-27B-UD-Q4_K_M 作为规划和执行模型。每题生成两个方案并自选一个，冻结后运行 1–3 个串行步骤。各步仅能对两个源文件输出行替换。执行模型可阅读公开测试，不能读取参考补丁、评分标签或在线测试反馈。每题规划最多 850 个生成 token，编辑共 9000。未做并行图、独立评分头、参数更新或独立隐藏测试。
- runs 保存规划响应、冻结步骤、编辑响应、提交差异、分项指标及错误。20261229-143434 是早期排错批次，排除出正式汇总。logs 下保留原始日志。reports 中的 JSONL 包含项目需求和真实反馈，不能直接当作无噪声的偏好标签。

## 复核现有记录
在 cu07 执行以下命令，不占用 GPU。仅对本次可信的本地记录重放。

```bash
cd /localdata/mqh/sandbox-team/code
source ../.venv/bin/activate
sha256sum -c SHA256SUMS
python tasks.py
python report.py 20261229-143526 20261229-143648
AUDIT_ALL=1 python compare.py 20261229-153534
```

## 重新推理
先用 nvidia-smi 确认 GPU 1 可用、端口 18437 未被占用。在同一目录执行。现有服务包装器绑定回环地址，凭证从原有私有文件读取。模型启动需要等待 health 检查返回 ok。

```bash
QWEN_PORT=18437 QWEN_GPU=1 bash ../../qwen/start-qwen.sh > ../logs/new-server.log 2>&1 &
server_pid=$!
curl -s http://127.0.0.1:18437/health
# 等待服务可用后执行
python pilot.py
# 只在要复查首轮未选方案时执行，读取固定的历史规划
python pilot.py --alternate
kill "$server_pid"
```

按需给 pilot.py 追加 0 到 5 的任务编号。report.py 接受一个或多个不重叠批次，须覆盖六题。新实验请先归档 reports，避免替换初版摘要。compare.py 的参数为对应的另一个完整批次。

## 解读
主判据是 SWE-smith 列出的 28 个测试全部通过。额外报告仓库 42 个测试结果。配对质量依次比较整题通过、回归数少、修复目标数多。奖励采用临时公式 S + 0.2F − 0.1C − 0.05T。回归发生时 F 为 0，C 是总输入输出 token 除以 50000，T 是秒数除以 300，后二者封顶 1。备选方案复用规划响应，含规划 token 但不含规划耗时，故不用奖励差值判胜。对照仅各一次，不能证明分配策略有效。

