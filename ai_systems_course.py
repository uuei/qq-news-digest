# -*- coding: utf-8 -*-
"""12-week (84-day) AI Systems & Infra curriculum generator & progress tracker."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

PROGRESS_FILE = Path("course_progress.json")

STAGES: list[dict[str, Any]] = [
    {"stage": 1, "name": "GPU 架构与数值精度", "range": (1, 14), "topics": [
        ("SM、Warp 与 SIMT 执行模型", "GPU 靠成千上万个轻量线程掩盖访存延迟。", "SM 按 Warp(32线程)调度，分支发散会串行执行。", "threads_per_warp = 32; warps_per_sm = active // 32"),
        ("HBM、L2 与 Shared Memory 层次", "带宽层次决定真实吞吐上限。", "HBM 容量大但延迟高；SRAM 容量小但带宽高 10x+。", "reg(1) < smem(~20) < L2(~200) < HBM(~400 cycles)"),
        ("Roofline 模型与算术强度 (AI)", "一眼判断算力瓶颈还是带宽瓶颈。", "AI = FLOPs/Bytes，低于拐点即为 Memory-Bound。", "ridge = 989 TFLOPS / 3.35 TB/s ≈ 295 FLOPs/B"),
        ("Memory-Bound 与 Compute-Bound", "Decode 吃带宽，Prefill 吃算力。", "逐元素算子 AI≈1，优化重点是算子融合减少 HBM 读写。", "add_ai = 1 / (3 * 2B) = 0.167 FLOP/B"),
        ("FP32 与 FP16 溢出风险", "字节减半换带宽，但动态范围变窄。", "FP16 仅 5 位指数(max 65504)，训练常需 Loss Scaling。", "FP16: 1|5|10 vs FP32: 1|8|23"),
        ("BF16 为何成为训练主流", "保留 FP32 指数范围，免 Loss Scaling。", "BF16 为 8 位指数 + 7 位尾数，数值极其稳定。", "BF16: 1|8|7 (range ≈ 3.4e38)"),
        ("FP8 (E4M3 / E5M2) 双格式", "前向重精度，梯度重动态范围。", "H100/B200 原生支持 FP8 Tensor Core，较 BF16 省一半显存。", "bytes_per_param(FP8) = 1.0"),
        ("INT8 / INT4 对称与非对称量化", "用整数加 scale/zp 压缩权重至 1/2~1/4。", "q = round(x/scale)+zp，对称 zp=0 更快。", "x_hat = (q - zp) * scale"),
        ("Tensor Core 矩阵乘硬件加速", "专用 MMA 单元比 CUDA Core 快一个量级。", "需对齐 M/N/K 至 8/16 以打满 Tensor Core。", "m16n8k16 MMA tile"),
        ("MFU 与 MBU 利用率指标", "区分算力没吃满还是带宽没吃满。", "MFU=实际FLOPs/峰值；MBU=实际带宽/峰值。", "MFU = 6*N*tok_s / peak_flops"),
        ("PCIe、NVLink 与机间互联", "分布式瓶颈常在卡间水管粗细。", "H100 NVLink 双向 900GB/s，远超 PCIe5 128GB/s。", "t_ar ≈ 2*(k-1)/k * bytes / bw"),
        ("Pinned Memory 与异步拷贝", "锁页内存让传输与计算真正重叠。", "cudaMemcpyAsync + Stream 实现边算边取。", "x.pin_memory().to('cuda', non_blocking=True)"),
        ("CUDA Stream 与计算通信重叠", "不让 GPU 傻等 CPU 启动或网络。", "无依赖 Stream 可并发执行，配合 Event 同步。", "with torch.cuda.stream(s): dist.all_reduce(t)"),
        ("复盘：用 Roofline 评估推理请求", "把前 13 天串成性能心算框架。", "对比 Prefill 与 Decode 瓶颈迁移并估硬件下界。", "7B BF16 decode: 14GB/3.35TB/s ≈ 4.2ms/tok"),
    ]},
    {"stage": 2, "name": "Transformer 与推理机制", "range": (15, 28), "topics": [
        ("Decoder 前向 FLOPs 心算", "快速估计任意模型一次前向算力。", "前向约 2N FLOPs/token，训练含反向约 6N。", "flops_fwd ≈ 2 * N_params * seq_len"),
        ("权重与激活显存估算", "上线前先算能不能塞进单卡。", "静态≈参数×字节数；动态含 KV Cache 与激活。", "70B INT4≈35GB; BF16≈140GB"),
        ("Prefill 与 Decode 分离", "前者决定 TTFT，后者决定 TPOT。", "Prefill 并行吃算力；Decode 逐词吃带宽。", "TTFT ≈ prefill; TPOT ≈ decode_step"),
        ("KV Cache 与显存爆炸公式", "用显存换算力避免重复算历史。", "2×层数×KV头数×头维×序列长×batch×字节数。", "kv = 2*L*n_kv*d_h*S*B*sizeof(dtype)"),
        ("MHA 与 MQA：KV 首次瘦身", "多头共享一组 KV 砍掉数十倍缓存。", "MQA 所有 Q 头共享 1 组 KV，略损质量换极速。", "kv_ratio = 1 / n_q_heads"),
        ("GQA 分组查询注意力", "Llama3/Qwen 主流质量速度折中。", "Q 头分组共享 KV（如 32Q:8KV 省 4 倍）。", "kv_ratio = n_kv_heads / n_q_heads"),
        ("MLA 多头潜注意力", "低秩联合压缩把 KV 压到极致。", "DeepSeek 缓存低维潜向量，矩阵吸收减访存。", "latent_dim c << 2 * n_h * d_h"),
        ("RoPE 旋转位置编码与外推", "复数旋转把相对位置注入 QK 内积。", "YaRN/NTK 频率缩放支持外推至 128K+。", "q_m^T k_n = f(m - n)"),
        ("Prefix Caching / RadixAttention", "多轮对话与系统词不重复算 Prefill。", "公共前缀 KV Block 哈希或基数树复用。", "speedup = prefill_total / prefill_suffix"),
        ("Speculative Decoding 投机解码", "小模型猜 k 步，大模型并行验证。", "数学无损下常将 Decode 提速 2–3x。", "E[acc] = (1 - a^(k+1)) / (1 - a)"),
        ("采样：Temp / Top-k / Top-p", "控制输出随机性的分布阀门。", "Temperature 缩放 logits，Top-p 按累计概率截断。", "p = softmax(logits / T)"),
        ("TTFT / TPOT / Goodput 指标", "延迟约束下最大化有效吞吐。", "交互看 TTFT/TPOT，离线看 tok/s 与 $/1M。", "goodput = req_meeting_SLA / total_time"),
        ("Chunked Prefill 分块预填充", "避免超长 Prompt 卡死 Decode 请求。", "把长输入切成固定块与 Decode 混批调度。", "chunk_size = 512 or 2048 tokens"),
        ("复盘：70B 并发容量推算", "算清 8×H100 在 4K 上下文的最大并发。", "总显存扣去权重与余量后除以单请求 KV。", "max_batch = (vram - weights) / kv_per_req"),
    ]},
    {"stage": 3, "name": "量化与推理引擎架构", "range": (29, 42), "topics": [
        ("PTQ 训练后量化与校准集", "免重训部署，校准集分布决定下限。", "用代表性样本统计激活范围定 scale/zp。", "calib = 128..512 representative prompts"),
        ("GPTQ 二阶海森逐层量化", "把量化误差补偿到未量化权重上。", "利用近似逆 Hessian 逐列误差最小化。", "w_err = (w_q - w) / H_inv[q,q]"),
        ("AWQ 激活感知权重量化", "保护 1% 显著权重避免精度崩塌。", "按激活幅值等价缩放权重与输入通道。", "W_s = W * s; X_s = X / s"),
        ("GGUF 与端侧 K-Quants 混合量化", "敏感层留高精度，普通层极致压缩。", "按 block 存 scale，如 Q4_K_M 约 4.85 bpw。", "Q4_K_M ≈ 4.85 bits/weight"),
        ("KV Cache 量化 (FP8/INT8)", "长上下文场景让并发容量直接翻倍。", "FP8 KV 几乎无损，注意 RoPE 前后顺序。", "vllm --kv-cache-dtype fp8"),
        ("PagedAttention 分页显存管理", "像 OS 虚拟内存一样管理 KV Block。", "消除连续预分配碎片，利用率达 95%+。", "logical_block -> physical_block"),
        ("Continuous Batching 连续批处理", "有请求结束立刻插新请求不停顿。", "iteration 级调度取代 request 级补齐等待。", "if finished: evict(); admit_waiting()"),
        ("vLLM 架构与调度器拆解", "工业界标准推理引擎核心模块。", "LLMEngine + Scheduler + BlockSpaceManager。", "running / waiting / swapped queues"),
        ("SGLang 与 RadixAttention 对比", "多轮 Agent 与结构化输出利器。", "基数树复用前缀 + 原生加速正则/JSON。", "radix_tree.match_prefix(token_ids)"),
        ("llama.cpp 端侧推理优化", "跨平台零重依赖极简 C/C++ 底座。", "支持 AVX/NEON/Metal/Vulkan 分层卸载。", "llama-cli -m model.gguf -ngl 99"),
        ("约束解码 Structured Outputs", "用 FSM 保证 100% 合法 JSON 输出。", "每步将非法 token logits 掩蔽为 -inf。", "logits[~fsm_mask] = -inf"),
        ("P/D 分离 Disaggregated Serving", "Prefill 与 Decode 分池避免互相拖累。", "算完经 RDMA/NVLink 传 KV 给 Decode 池。", "prefill_pool -> kv_tx -> decode_pool"),
        ("推理压测 benchmark_serving", "按泊松到达率扫出容量拐点。", "观测不同 QPS 下 P95/P99 TTFT 与 TPOT。", "benchmark_serving.py --request-rate 8"),
        ("复盘：三大推理引擎选型矩阵", "按并发、前缀命中与硬件匹配引擎。", "通用选 vLLM，多轮选 SGLang，端侧选 llama.cpp。", "choose(concurrency, prefix_hit, hw)"),
    ]},
    {"stage": 4, "name": "Triton / CUDA Kernel 融合", "range": (43, 56), "topics": [
        ("CUDA Grid / Block / Thread", "把数组维度映射到 GPU 网格。", "Block 内共享 smem 与同步，Grid 调度至 SM。", "idx = blockIdx.x * blockDim.x + threadIdx.x"),
        ("合并访存 Coalesced Access", "同一 Warp 线程连续读内存。", "对齐合并事务，跨步乱序会成倍浪费带宽。", "good: A[tid]  bad: A[tid * stride]"),
        ("Shared Memory Bank Conflict", "32 Bank 并行，撞 Bank 就排队。", "跨步为 32 倍数冲突，常用 +1 padding 破除。", "__shared__ float tile[32][33];"),
        ("Triton Block 级编程范式", "用 Python 写出接近 CUDA 的性能。", "按 program_id 处理整块 tile，免管单线程。", "pid = tl.program_id(0); offs = pid*B + tl.arange(0,B)"),
        ("Online Softmax 滚动归约", "一遍遍历同时算出 max 与指数和。", "维护滚动 m 与 d，是 FlashAttention 核心。", "d = d*exp(m_old-m_new) + exp(x-m_new)"),
        ("RMSNorm 融合 Kernel", "平方均值开方缩放融进一次读写。", "消除 PyTorch 4–5 次核启动与中间张量落盘。", "y = x * rsqrt(mean(x^2)+eps) * w"),
        ("Fused Add+RMSNorm / SwiGLU", "Transformer 高频免费提速点。", "残差相加与归一化合并减少一次 HBM 往返。", "h = res + x; out = rmsnorm(h) * w"),
        ("Triton MatMul 与 L2 Swizzling", "让相邻 Block 复用 A/B 子块。", "重排 program_id 顺序(group_m)升 L2 命中。", "for k in range(0,K,BK): acc += tl.dot(a,b)"),
        ("Warp Shuffle 寄存器归约", "绕开 smem 直接在 Warp 内通信。", "__shfl_down_sync 归约延迟仅数个周期。", "v += __shfl_down_sync(0xffffffff, v, off)"),
        ("Triton IR 与跨平台移植", "高级 IR 解耦 NVIDIA/AMD 后端。", "同一套 kernel 编译至 PTX 或 AMDGCN。", "Triton IR -> LLVM IR -> PTX/AMDGCN"),
        ("CUDA Graphs 消除 Launch 开销", "Decode 极小时 CPU 下发比 GPU 慢。", "录制静态执行图后一次重放压平空隙。", "with torch.cuda.graph(g): step()"),
        ("Nsight Systems (nsys) 时间线", "先找全局气泡再优化热点。", "关注 CPU-GPU 空隙、NCCL 等待与 H2D 重叠。", "nsys profile -o out python bench.py"),
        ("Nsight Compute (ncu) 剖析", "精准诊断单 Kernel 带宽与瓶颈。", "查 Roofline、DRAM 吞吐、Warp stall 与溢出。", "ncu --set full -k my_kernel bench.py"),
        ("复盘：阿姆达尔定律算融合收益", "单算子快 3x 不代表端到端快 3x。", "优先打占端到端耗时大头的算子。", "speedup = 1 / ((1 - f) + f / s)"),
    ]},
    {"stage": 5, "name": "分布式训练、FlashAttention 与后训练", "range": (57, 70), "topics": [
        ("DP/DDP 与梯度 All-Reduce", "每卡完整模型，反向同步梯度。", "Bucket 机制将梯度通信与反向计算重叠。", "grad = all_reduce(grad, SUM) / world"),
        ("ZeRO-1/2/3 与 FSDP 分片", "切分优化器/梯度/参数破显存墙。", "AdamW FP32 状态占 12B/param + 权重梯度。", "Z1:opt  Z2:opt+grad  Z3:opt+grad+param"),
        ("TP 张量并行 (Megatron-LM)", "按行列切大矩阵，单机 NVLink 协作。", "MLP 列切+行切，每层仅 1 次 All-Reduce。", "Y = (XW_col) W_row -> all_reduce"),
        ("PP 流水线并行与 Bubble Ratio", "不同层放不同节点降跨机通信。", "1F1B 降激活显存；气泡率≈(p-1)/(m+p-1)。", "bubble = (p - 1) / (m + p - 1)"),
        ("EP 专家并行与 MoE All-to-All", "路由器按 token 分发至稀疏专家。", "核心难点在负载均衡与辅助损失。", "dispatch -> expert -> combine"),
        ("FlashAttention 分块原理", "永不把 N×N 注意力矩阵写回 HBM。", "SRAM 内分块算 QK^T+OnlineSoftmax+PV。", "mem O(N^2) -> O(N)"),
        ("Gradient Checkpointing 重算", "用 ~33% 算力换大幅激活显存。", "前向只存层边界，反向临时重算。", "act_mem O(L) -> O(sqrt(L))"),
        ("SFT 监督微调与 Loss Mask", "数据质量与格式一致性决定上限。", "仅对 Assistant 回复计算交叉熵。", "labels[prompt_tokens] = -100"),
        ("LoRA 低秩微调与合并", "冻结主干，只训一对小矩阵 A/B。", "ΔW=B·A，推理前可合并实现零延迟。", "h = Wx + (alpha/r) * B(Ax)"),
        ("QLoRA：NF4 与分页优化器", "单张 24GB 卡微调 30B–70B 模型。", "4-bit 冻结主干 + BF16 LoRA 适配器。", "base=NF4(0.5B/param), lora=BF16"),
        ("DPO 直接偏好优化", "无需单独奖励模型和 PPO 即可对齐。", "最大化 chosen 相对 ref 的对数概率优势。", "L = -log sigmoid(beta * margin)"),
        ("GRPO 与 RLVR 可验证奖励", "去独立 Critic，用组内相对优势。", "代码/数学直接用单测与答案做奖励。", "A_i = (r_i - mean(r)) / (std(r) + eps)"),
        ("知识蒸馏与轨迹蒸馏", "把大模型能力压进 5–10x 快的小模型。", "同时拟合软概率 KL 与完整推理轨迹。", "L = a*CE + (1-a)*T^2*KL(p_t||p_s)"),
        ("复盘：3D 并行组合速查", "按规模与拓扑分配 TP×PP×EP×DP。", "机内 NVLink 用 TP，跨机用 PP/FSDP。", "world_size = TP * PP * EP * DP"),
    ]},
    {"stage": 6, "name": "Rust 推理底座与网关工程", "range": (71, 84), "topics": [
        ("为何 AI 底座开始拥抱 Rust", "无 GC 抖动、零成本抽象与并发安全。", "适合高并发网关、Tokenizer 与调度器。", "predictable p99 + fearless concurrency"),
        ("PyO3 + maturin 写 Python 扩展", "保留 Python 易用，热路径下沉 Rust。", "暴露 #[pyfunction]，一键编成原生 wheel。", "maturin develop --release"),
        ("Candle 极简 Rust ML 框架", "免庞大 PyTorch 运行时，镜像仅几十 MB。", "支持 safetensors/CUDA/Metal/GGUF。", "let dev = Device::new_cuda(0)?;"),
        ("mistral.rs Rust 推理服务", "融合量化、PagedAttention 与多模态。", "支持 OpenAI 兼容 API 与即时量化 ISQ。", "mistralrs-server --port 1234 --isq Q4K"),
        ("Tokio + Axum 流式 SSE 网关", "单机稳扛数万并发长连接转发。", "futures::Stream 零拷贝透传 SSE chunk。", "Sse::new(stream).keep_alive(...)"),
        ("背压 Backpressure 与限流", "防突发流量打垮后端 GPU 池。", "Semaphore 控在途 + Token Bucket 快速失败。", "let _p = sem.acquire_owned().await?;"),
        ("Prefix-Cache 粘性路由", "轮询会打碎各节点前缀缓存命中率。", "按前 N 个 token 哈希做一致性路由。", "node = chash(prefix_hash)"),
        ("请求取消与 Abort 传播", "客户端断开后立刻释放 GPU 槽位。", "监听取消事件并通知推理引擎中止。", "tokio::select! { _ = cancel => abort() }"),
        ("Tool Call 沙箱与安全边界", "Agent 代码执行绝不能裸跑宿主机。", "容器/Firecracker/Wasm 限制资源与网络。", "mem=512MB, timeout=5s, net=none"),
        ("OpenTelemetry 链路与指标", "全链路串联 TTFT/TPOT/缓存命中。", "按 request_id 打点网关→路由→引擎。", "histogram!(\"llm_ttft_ms\").record(ms);"),
        ("Eval 评测流水线与回归防线", "改量化/引擎必须量化验证无回退。", "盯紧正确率、延迟 SLA 与单位成本。", "gate = acc>=base-0.5% and p99<=sla"),
        ("多模型 Fallback 与熔断路由", "主节点异常或排队爆满时平滑降级。", "滑动错误率触发熔断并半开自动探测。", "if open(primary) { route(backup) }"),
        ("Docker 多阶段构建与镜像瘦身", "把 15GB 镜像压到最小可分发体积。", "分离构建/运行阶段，固定 CUDA 层缓存。", "FROM rust:1.83 AS b -> FROM slim"),
        ("结业实战：端到端 AI 系统全景", "打通浏览器 SSE 到 GPU HBM 每层。", "串联网关→Prefix路由→P/D引擎→Eval闭环。", "client->tokio_gw->router->pd_engine->otel"),
    ]},
]

def _load_progress(path: Path = PROGRESS_FILE) -> dict[str, Any]:
    if path.exists():
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(d, dict) and isinstance(d.get("next_day"), int):
                return d
        except Exception:
            pass
    return {"next_day": 1, "cycle": 1, "last_run_at": "", "completed_days": []}


def _save_progress(data: dict[str, Any], path: Path = PROGRESS_FILE) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _get_lesson(day: int) -> dict[str, Any]:
    day = max(1, min(84, day))
    for st in STAGES:
        lo, hi = st["range"]
        if lo <= day <= hi:
            topic, intuition, mechanism, snippet = st["topics"][day - lo]
            return {
                "day": day, "week": (day - 1) // 7 + 1, "stage": st["stage"],
                "stage_name": st["name"], "topic": topic, "intuition": intuition,
                "mechanism": mechanism, "snippet": snippet,
                "questions": [
                    f"结合你的日常推理或训练场景，「{topic}」主要解决哪一类瓶颈（算力/显存/带宽/延迟/稳定性）？",
                    "如果把今天的核心机制去掉或退回朴素方案，系统规模放大 10x 时最先崩溃的指标是什么？",
                ],
            }
    raise ValueError(f"Invalid day: {day}")


def build_course_section(now: dt.datetime, advance: bool = True, progress_path: Path = PROGRESS_FILE) -> tuple[dict[str, Any], dict[str, Any]]:
    prog = _load_progress(progress_path)
    day = int(prog.get("next_day", 1))
    cycle = int(prog.get("cycle", 1))
    if day < 1 or day > 84:
        day = 1
    lesson = _get_lesson(day)
    summary_cn = f"阶段{lesson['stage']}「{lesson['stage_name']}」· {lesson['intuition']} {lesson['mechanism']}"
    title_cn = f"Day {lesson['day']:02d}/84 · {lesson['topic']}"
    body_paragraphs = [
        f"【学习定位】第 {lesson['week']} 周 · 阶段 {lesson['stage']}/6（{lesson['stage_name']}）· Day {lesson['day']}/84（第 {cycle} 轮）",
        f"【直觉理解】{lesson['intuition']}",
        f"【核心机制与公式】{lesson['mechanism']}",
        f"【工程示例 / 心算式】{lesson['snippet']}",
        f"【自检问题 1】{lesson['questions'][0]}",
        f"【自检问题 2】{lesson['questions'][1]}",
        "【下期预告】下一封 6 小时简报将自动推进到下一个知识点，无需手动记录进度。",
    ]
    item: dict[str, Any] = {
        "title": title_cn, "summary": summary_cn,
        "url": "https://uuei.github.io/qq-news-digest/#cat=ai_systems_course",
        "source": f"AI 系统课程 · W{lesson['week']}D{lesson['day']}",
        "region": "intl", "img": "", "pub_ts": now.timestamp(), "score": 999.0,
        "paywalled": False, "fp": f"course-day-{lesson['day']:02d}", "course_day": lesson["day"], "course_cycle": cycle,
        "body_paras": body_paragraphs, "skip_web_fetch": True, "has_full_text": True, "body_paywalled": False,
        "tech_meta": [
            ("进度", f"Day {lesson['day']} / 84（第 {cycle} 轮）"),
            ("阶段", f"Stage {lesson['stage']} · {lesson['stage_name']}"),
            ("周次", f"第 {lesson['week']} 周"),
            ("公式/示例", lesson["snippet"]),
        ],
        "extra_links": [],
    }
    if advance:
        completed = list(prog.get("completed_days", []))
        tag = f"C{cycle}-D{day}"
        if tag not in completed:
            completed.append(tag)
        nxt_d, nxt_c = (1, cycle + 1) if day >= 84 else (day + 1, cycle)
        _save_progress({
            "next_day": nxt_d, "cycle": nxt_c, "last_day_sent": day,
            "last_topic": lesson["topic"], "last_run_at": now.strftime("%Y-%m-%d %H:%M:%S CST"),
            "completed_days": completed[-168:],
        }, progress_path)
    section: dict[str, Any] = {
        "key": "ai_systems_course", "title": "AI 系统课程",
        "accent": "#0D9488", "accent_bg": "#F0FDFA",
        "title_color": "#115E59", "meta_color": "#0F766E",
        "detail_limit": 1, "items": [item],
    }
    return section, lesson

def build_course_item(day: int, cycle: int, now: dt.datetime) -> dict[str, Any]:
    lesson = _get_lesson(day)
    summary_cn = f"阶段{lesson['stage']}「{lesson['stage_name']}」· {lesson['intuition']} {lesson['mechanism']}"
    title_cn = f"Day {lesson['day']:02d}/84 · {lesson['topic']}"
    body_paras = [
        f"【学习定位】第 {lesson['week']} 周 · 阶段 {lesson['stage']}/6（{lesson['stage_name']}）· Day {lesson['day']}/84（第 {cycle} 轮）",
        f"【直觉理解】{lesson['intuition']}",
        f"【核心机制与公式】{lesson['mechanism']}",
        f"【工程示例 / 心算式】{lesson['snippet']}",
        f"【自检问题 1】{lesson['questions'][0]}",
        f"【自检问题 2】{lesson['questions'][1]}",
        "【下期预告】下一封 6 小时简报将自动推进到下一个知识点，无需手动记录进度。",
    ]
    return {
        "title": title_cn,
        "summary": summary_cn,
        "url": "https://uuei.github.io/qq-news-digest/course.html",
        "source": f"AI 系统课程 · W{lesson['week']}D{lesson['day']}",
        "region": "intl",
        "img": "",
        "pub_ts": now.timestamp(),
        "score": 999.0,
        "paywalled": False,
        "fp": f"course-day-{lesson['day']:02d}",
        "course_day": lesson["day"],
        "course_cycle": cycle,
        "body_paras": body_paras,
        "skip_web_fetch": True,
        "has_full_text": True,
        "body_paywalled": False,
        "tech_meta": [
            ("进度", f"Day {lesson['day']} / 84（第 {cycle} 轮）"),
            ("阶段", f"Stage {lesson['stage']} · {lesson['stage_name']}"),
            ("周次", f"第 {lesson['week']} 周"),
            ("公式/示例", lesson["snippet"]),
        ],
        "extra_links": [],
    }


def get_course_catalog(current_day: int) -> list[dict[str, Any]]:
    out = []
    for st in STAGES:
        lo, hi = st["range"]
        days = []
        for idx, (topic, intuition, mechanism, snippet) in enumerate(st["topics"]):
            d = lo + idx
            status = "today" if d == current_day else ("done" if d < current_day else "upcoming")
            days.append({
                "day": d,
                "week": (d - 1) // 7 + 1,
                "slug": f"course-day-{d:02d}",
                "topic": topic,
                "intuition": intuition,
                "status": status,
            })
        out.append({"stage": st["stage"], "name": st["name"], "range": f"Day {lo}–{hi}", "days": days})
    return out
