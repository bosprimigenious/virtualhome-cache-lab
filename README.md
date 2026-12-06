# 基于 VirtualHome 状态轨迹的智能体缓存复用与失效管理 — 实验包

> **提交说明**：本仓库在实验包基础上补全了 4 处留白并完成全部实验。复现步骤、结果文件和报告见 [项目说明.md](项目说明.md)。

本实验包配合实验指导书使用，提供：

- 预生成的 VirtualHome 风格状态轨迹数据（60 个任务、5 个连续会话，JSON 格式，无需安装模拟器）
- 状态图表示 / 差分工具、轨迹回放环境、主循环、评测脚本 —— **已完整提供**
- 三种缓存策略的框架与 Mock LLM 后端 —— **已完整提供**
- **留白的核心实现**（标有 `TODO`，需要你完成）：
  - `dependency.py` —— fine 粒度的依赖集合提取（本实验最核心的设计问题）
  - `cache_strategies/dependency.py` —— 基于依赖集合的失效判定
  - `cache_strategies/fixed_expiry.py` —— 固定步数过期判定
  - `judge.py` —— 语义等价判定（值归一化 + 字段比较）
- **单元测试即验收标准**：`python -m pytest tests/ -q` 全绿说明核心实现正确

## 目录结构

```
virtualhome_cache_lab/
├── README.md                  # 本文件
├── requirements.txt
├── run_experiment.py          # 主实验入口：回放轨迹 + 运行缓存策略 + 输出 trace/指标
├── evaluate.py                # 汇总 results/ 下各策略结果，生成对比表
├── agent_base.py              # 轨迹回放环境 TrajectoryEnv（会话内状态持续）
├── agent_loop.py              # 智能体主循环：请求位置描述/环境摘要，判定复用正确性
├── state_graph.py             # 状态图表示、规范化 token、diff
├── dependency.py              # 依赖集合提取（fine / coarse 两种粒度）【重点修改文件】
├── judge.py                   # 语义等价判定（归一化 + 字段比较）
├── metrics.py                 # 指标计算
├── cache_strategies/          # 三种缓存策略实现
│   ├── base.py                #   策略基类与 CacheEntry/CacheEvent
│   ├── always_recompute.py    #   基线：每次重新推理
│   ├── fixed_expiry.py        #   固定 k 步过期
│   └── dependency.py          #   基于依赖集合的失效判定【重点修改文件】
├── llm/
│   ├── client.py              # OpenAI 兼容接口（vLLM / Ollama / API）
│   └── mock.py                # Mock 后端：从 gold 标注直接生成答案，零成本验证流程
├── prompts/                   # 位置描述 / 环境摘要 / 判定提示模板
├── data/
│   ├── gen_trajectories.py    # 轨迹生成器（如需重新生成或扩充数据）
│   ├── sessions.json          # 会话划分（每会话 12 个连续任务，状态跨任务延续）
│   └── tasks/task_XXXX.json   # 每个任务的指令、动作脚本、各步状态图与 gold 标注
├── tests/                     # 单元测试（验收标准：你的实现需全绿）
└── results/
    └── reference/             # 教师参考结果（mock 后端），供对比你的实现
```

实验报告请使用学校提供的官方模板撰写，需覆盖的指标与分析见指导书第 4 节。

## 快速开始

```bash
pip install -r requirements.txt

# 1. 单元测试（可选）
python -m pytest tests/ -q

# 2. Mock 后端冒烟验证（无需模型，几分钟跑完全部 5 个会话）
python run_experiment.py --backend mock --strategy dependency --oracle gold

# 3. 三种策略对比
python run_experiment.py --backend mock --strategy none
python run_experiment.py --backend mock --strategy fixed --k 5
python run_experiment.py --backend mock --strategy dependency --granularity fine
python evaluate.py --results-dir results   # 生成 comparison.csv / comparison.md
```

## 接入真实模型

本地用 vLLM 或 Ollama 部署 Qwen2.5-7B-Instruct 后：

```bash
# vLLM: python -m vllm.entrypoints.openai.api_server --model Qwen/Qwen2.5-7B-Instruct
# Ollama: ollama serve && ollama pull qwen2.5:7b-instruct
python run_experiment.py --backend openai \
    --base-url http://localhost:11434/v1 --model qwen2.5:7b-instruct \
    --strategy dependency --oracle gold
```

建议先用 `--sessions 0` 单会话调试，确认提示词输出格式稳定后再跑全部会话。

## 实验任务（对应指导书）

1. **跑通基线**：先完成 `fixed_expiry.py` 与 `judge.py` 的留白（工作量很小），用 mock 后端
   复现 none / fixed 两种策略的结果，理解各指标含义。
2. **设计依赖失效判定**（核心）：实现 `dependency.py` 的 fine 粒度依赖集合提取和
   `cache_strategies/dependency.py` 的失效判定，让 `pytest tests/ -q` 全绿。
   思考为什么 `HOLDS_RH`（抓取/放下）必须纳入位置描述的依赖集合，验证加与不加
   对错误复用率的影响。
3. **接入真实模型**：替换 mock 后端，比较真实小模型输出下各策略的有效复用率与错误复用率。
4. **粒度分析**：比较 `--granularity fine` 与 `--granularity coarse` 的漏失效/误失效情况。
5. **固定窗口调参**：扫描 `--k 3 5 10`，绘制 k 与"调用次数—错误复用率"的权衡曲线。

## 主要指标

| 指标 | 含义 |
|---|---|
| valid_reuse_rate | 复用结果与基准一致的比例（越高越好） |
| stale_reuse_rate | 复用时缓存已失效的比例（漏失效，越低越好） |
| llm_calls | 模型调用总次数（评估用重算不计入） |
| llm_latency_total | 模型推理总耗时（秒） |

## Mock 后端教师参考结果（seed=42，60 任务 / 5 会话，见 results/reference/）

| 策略 | LLM 调用 | 复用次数 | 有效复用率 | 错误复用率 |
|---|---|---|---|---|
| none | 320 | 0 | — | — |
| fixed k=3 | 124 | 196 | 68.9% | 31.1% |
| fixed k=5 | 84 | 236 | 55.1% | 44.9% |
| dependency (coarse) | 30 | 290 | 29.0% | 71.0% |
| dependency (fine) | 223 | 97 | 100% | 0% |

注意：Mock 后端输出与 gold 完全一致，因此 dependency(fine) 的错误复用率为 0 是"失效判定正确"
的上界；接入真实模型后该值会反映模型输出波动，属正常现象。

## 常见问题

- **为什么会话内任务共享状态、跨会话清空缓存？** 每个会话是一个独立世界实例（同一公寓、节点 id
  稳定），会话内任务连续执行、状态延续，缓存复用才有意义；跨会话节点 id 不同，缓存必须清空。
- **如何重新生成数据？** `python data/gen_trajectories.py --out data/tasks --n-tasks 60 --seed 42`
- **gold 标注是什么？** 每个任务每一步的标准答案（物品位置、环境摘要槽位），由生成器从状态图
  确定性计算得到，作为评估复用正确性的基准（`--oracle gold`）。
