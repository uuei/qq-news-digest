# -*- coding: utf-8 -*-
"""60-day AI Systems & Infra curriculum (Stage 0 foundation + 6 deep-dive stages)."""
from __future__ import annotations

import datetime as dt
import html
import json
from pathlib import Path
from typing import Any

PROGRESS_FILE = Path("course_progress.json")
TOTAL_DAYS = 60

REFS_FOUNDATION: list[tuple[str, str]] = [
    ("NVIDIA CUDA C++ Programming Guide", "https://docs.nvidia.com/cuda/cuda-c-programming-guide/"),
    ("NVIDIA Hopper Architecture In-Depth", "https://developer.nvidia.com/blog/nvidia-hopper-architecture-in-depth/"),
    ("NVIDIA Ada GPU Architecture Whitepaper", "https://images.nvidia.com/aem-dam/Solutions/geforce/ada/nvidia-ada-gpu-architecture.pdf"),
    ("Roofline Model Paper (Williams et al.)", "https://dl.acm.org/doi/10.1145/1498765.1498785"),
    ("NVIDIA Deep Learning Performance Guide", "https://docs.nvidia.com/deeplearning/performance/"),
    ("PyTorch CUDA Semantics", "https://pytorch.org/docs/stable/notes/cuda.html"),
]
REFS_SERVING: list[tuple[str, str]] = [
    ("vLLM PagedAttention Paper", "https://arxiv.org/abs/2309.06180"),
    ("SGLang RadixAttention Paper", "https://arxiv.org/abs/2312.07104"),
    ("Orca: Continuous Batching (OSDI 2022)", "https://www.usenix.org/conference/osdi22/presentation/yu"),
    ("Speculative Decoding (Leviathan et al.)", "https://arxiv.org/abs/2211.17192"),
    ("DeepSeek-V2 MLA Technical Report", "https://arxiv.org/abs/2405.04434"),
]
REFS_QUANT: list[tuple[str, str]] = [
    ("AWQ: Activation-aware Weight Quantization", "https://arxiv.org/abs/2306.00978"),
    ("GPTQ: Post-Training Quantization", "https://arxiv.org/abs/2210.17323"),
    ("SmoothQuant (W8A8)", "https://arxiv.org/abs/2211.10438"),
    ("llama.cpp Repository", "https://github.com/ggml-org/llama.cpp"),
    ("NVIDIA FP8 Transformer Engine Docs", "https://docs.nvidia.com/deeplearning/transformer-engine/user-guide/"),
]
REFS_TRITON: list[tuple[str, str]] = [
    ("Triton Tutorials", "https://triton-lang.org/main/getting-started/tutorials/index.html"),
    ("NVIDIA Nsight Compute CLI Guide", "https://docs.nvidia.com/nsight-compute/NsightComputeCli/index.html"),
    ("CUDA C++ Best Practices Guide", "https://docs.nvidia.com/cuda/cuda-c-best-practices-guide/"),
    ("PyTorch CUDA Graphs", "https://pytorch.org/blog/accelerating-pytorch-with-cuda-graphs/"),
]
REFS_DIST: list[tuple[str, str]] = [
    ("FlashAttention-2 Paper (Tri Dao)", "https://arxiv.org/abs/2307.08691"),
    ("NVIDIA NCCL User Guide", "https://docs.nvidia.com/deeplearning/nccl/user-guide/docs/"),
    ("Megatron-LM Paper (TP/PP)", "https://arxiv.org/abs/1909.08053"),
    ("Ring Attention Paper", "https://arxiv.org/abs/2310.01889"),
    ("DeepSeek-R1 Technical Report (GRPO/RLVR)", "https://arxiv.org/abs/2501.12948"),
]
REFS_RUST: list[tuple[str, str]] = [
    ("Tokio Async Rust Tutorial", "https://tokio.rs/tokio/tutorial"),
    ("Axum Web Framework", "https://docs.rs/axum/latest/axum/"),
    ("SGLang Router (Rust)", "https://github.com/sgl-project/sglang/tree/main/sgl-router"),
    ("Hugging Face candle (Rust ML)", "https://github.com/huggingface/candle"),
    ("mistral.rs Inference Engine", "https://github.com/EricLBuehler/mistral.rs"),
    ("PyO3 Rust-Python Bindings", "https://pyo3.rs/"),
]

STAGE_DEFS: list[dict[str, Any]] = [
    {"stage": 0, "name": "零基础全景地基与术语扫盲", "range": (1, 10), "refs": REFS_FOUNDATION},
    {"stage": 1, "name": "硬件定量心算 + 显存/算力账本 + Roofline 实测", "range": (11, 18), "refs": REFS_FOUNDATION},
    {"stage": 2, "name": "推理机制深潜（KV / GQA / Prefix / 投机）", "range": (19, 27), "refs": REFS_SERVING},
    {"stage": 3, "name": "量化实战 + vLLM / SGLang / llama.cpp 调优", "range": (28, 36), "refs": REFS_QUANT},
    {"stage": 4, "name": "Triton 融合算子 + CUDA + Nsight Profiler", "range": (37, 45), "refs": REFS_TRITON},
    {"stage": 5, "name": "FlashAttention、分布式、PD 分离与 RLVR", "range": (46, 52), "refs": REFS_DIST},
    {"stage": 6, "name": "Rust 运行时 / 控制面与结业复盘", "range": (53, 60), "refs": REFS_RUST},
]

# Helper to build concise structured entries for Days 04-60 while Days 01-03 get full deep guides.
def _mk(topic: str, intuition: str, mechanism: str, snippet: str,
        glossary: list[tuple[str, str, str]], recap: list[str],
        pitfalls: list[str], qs: list[str]) -> dict[str, Any]:
    return {
        "topic": topic, "intuition": intuition, "mechanism": mechanism, "snippet": snippet,
        "glossary": glossary, "recap_points": recap, "pitfalls": pitfalls, "questions": qs,
    }

LESSONS: dict[int, dict[str, Any]] = {}
# ── 阶段 0（Day 01–10）：零基础全景地基与术语扫盲 ──────────────────────────────
LESSONS.update({
1: _mk(
    "全局视角与度量单位（CPU vs GPU、推理链路与精度字节）",
    "CPU 像几位全能教授，擅长快速处理复杂串行逻辑与分支；GPU 像上万名专注算术的工人，牺牲单线程延迟来换取极高的并行吞吐。",
    "LLM 推理完整链路：Tokenization（文本→Token ID）→ Prefill（并行吃完整段 Prompt，偏算力密集）→ Decode（逐个 Token 自回归生成，偏带宽密集）→ Sampling（logits→概率→采样）。度量单位先对齐：FLOPs=计算总量，FLOPS=每秒计算次数；1 TB/s = 1000 GB/s；1 GiB = 1024³ B ≈ 1.074 GB。纯权重显存 = 参数量 × 每参数字节数（FP32=4B，BF16/FP16=2B，FP8/INT8=1B，INT4=0.5B）。",
    "weight_bytes = params * bytes_per_param  # Llama-3-8B (8.03B) BF16 ≈ 16.06 GB ≈ 14.96 GiB",
    [
        ("FLOPs vs FLOPS", "次 / 次每秒", "FLOPs 指总计算量，FLOPS 指每秒算力速率；性能报告与面试中不可混用。"),
        ("TFLOPS / PFLOPS", "10¹² / 10¹⁵ 次/秒", "GPU 峰值算力单位；H100 SXM5 BF16 Dense ≈ 989 TFLOPS。"),
        ("TB/s（显存带宽）", "10¹² B/s", "每秒从显存搬运字节上限，直接决定 Decode 吐字速度。"),
        ("GB vs GiB", "10⁹ B vs 1024³ B", "显卡标称常写 GB，nvidia-smi/PyTorch 常用 GiB，80 GB ≈ 74.5 GiB。"),
        ("FP32/BF16/FP8/INT4", "4/2/1/0.5 B", "每个参数占用字节数，决定权重显存与搬运带宽。"),
        ("Prefill / Decode", "推理两阶段", "Prefill 并行读 Prompt（决定 TTFT）；Decode 逐字生成（决定吐字速度 TPS）。"),
    ],
    [
        "CPU 优化单线程低延迟，GPU 优化大规模并行高吞吐。",
        "推理全链路：Tokenization → Prefill（算力）→ Decode（带宽）→ Sampling。",
        "先统一单位（FLOPs≠FLOPS，1 GiB≈1.074 GB），再用「参数量×字节数」算权重显存。",
    ],
    [
        "只算「纯权重显存」忽略 KV Cache、激活缓冲、CUDA Graph 与通信显存导致上线 OOM。",
        "混用 GB 与 GiB：在 80 GB 卡上会产生约 5.5 GiB 的估算误差。",
        "把宣传口径的「2:4 稀疏算力」（如 H100 1979 TFLOPS）误当 Dense 实测可用算力（989 TFLOPS）。",
    ],
    [
        "7B（7×10⁹ 参数）模型在 FP32、BF16、FP8、INT4 下纯权重各占多少 GB 与 GiB？",
        "为什么 Chat 接口里「首字延迟 TTFT」主要由 Prefill 决定，而「吐字速度」主要由 Decode 决定？",
        "为什么把 BF16 模型装进单张 24 GB RTX 4090 时，即便 8B 权重只有 16 GB，长上下文仍可能 OOM？",
    ],
),
2: _mk(
    "内存层次与传输瓶颈（VRAM/HBM/SRAM/PCIe 与 Roofline）",
    "算力像切菜刀速，显存带宽像端菜速度；端菜太慢时刀再快也只能干等——这就是 Roofline 图最直观的含义。",
    "存储金字塔从快到慢：Register（~1 cycle）→ SRAM/Shared Memory（~20-30 cycles）→ L2 Cache（~200 cycles）→ HBM/VRAM（~400-600 cycles）→ PCIe/NVLink。算术强度 AI = FLOPs / 搬运 Bytes。屋脊点（Ridge Point）= 峰值算力 / 显存带宽：H100 SXM5 BF16 Dense 989 / 3.35 ≈ 295 FLOPs/B；RTX 4090 FP16 Dense 165.2 / 1.008 ≈ 164 FLOPs/B。AI < 脊点为 Memory-Bound，反之 Compute-Bound。",
    "H100_ridge = 989e12 / 3.35e12 ≈ 295.2 FLOPs/B | 4090_ridge = 165.2e12 / 1.008e12 ≈ 163.9 FLOPs/B",
    [
        ("HBM / GDDR6X", "显存（TB/s 级）", "H100 用 HBM3（3.35 TB/s）；RTX 4090 用 GDDR6X（1.008 TB/s）。"),
        ("SRAM / L2 Cache", "片上高速缓存", "容量小（KB~MB 级）但带宽远超 HBM，是算子融合与 FlashAttention 的舞台。"),
        ("PCIe / NVLink", "互联总线", "PCIe Gen4 x16 双向约 64 GB/s；H100 NVLink 双向达 900 GB/s。"),
        ("算术强度 (AI)", "FLOPs / Byte", "每搬运 1 字节显存数据能完成多少次浮点运算。"),
        ("Roofline 脊点", "FLOPs / Byte", "峰值算力÷显存带宽，区分带宽瓶颈与算力瓶颈的拐点。"),
    ],
    [
        "存储速度跨 2–3 个数量级：SRAM/L2 ≫ HBM ≫ PCIe。",
        "AI = FLOPs/Byte；H100 SXM5 脊点≈295，RTX 4090 脊点≈164。",
        "AI 低于脊点看带宽（融合/量化），高于脊点看算力（Tensor Core/低精度）。",
    ],
    [
        "测 GPU 耗时不加 `torch.cuda.synchronize()`，误把异步下发时间当真实计算时间。",
        "假设能跑满 100% 理论带宽（实际多在 70%–85%），导致实际脊点偏高。",
    ],
    [
        "逐元素加法 `c = a + b`（BF16）的算术强度 AI 是多少？在 4090 上属于哪种瓶颈？",
        "H100 算力约是 4090 的 6 倍，但显存带宽约 3.3 倍——这对单请求 Decode 提速有何启发？",
        "为什么把两个 Memory-Bound 算子融合成一个 kernel 通常能直接提速？",
    ],
),
3: _mk(
    "GPU 执行模型与并行术语（Thread/Warp/Block/Grid/SM/SIMT）",
    "把 GPU 想成超级工厂：Grid 是整份订单，Block 是车间班组，SM 是车间，Warp（32 线程）才是齐步做同一个动作的最小执行小队。",
    "硬件层级：SM（H100 SXM5 共 132 个，4090 共 128 个）内含 CUDA Core、Tensor Core、寄存器与 SRAM。软件层级：Thread → Warp（32 线程，SIMT 锁步）→ Block（共享 SRAM）→ Grid。分支发散（Warp Divergence）会让同 Warp 的 if/else 串行跑；访存合并（Memory Coalescing）要求相邻线程读写连续对齐地址。",
    "warps_per_block = (block_size + 31) // 32  # 100 threads -> 4 warps (浪费 28 槽位)",
    [
        ("SM", "流式多处理器", "GPU 核心算力单元；每个 Block 只能调度到单个 SM 上运行。"),
        ("Warp", "32 个 Thread", "SM 调度和发射指令的最小硬件单位。"),
        ("SIMT", "单指令多线程", "同 Warp 32 线程同拍执行同指令处理不同数据。"),
        ("Warp Divergence", "分支发散", "同 Warp 内走不同分支导致串行回放，有效吞吐下降。"),
        ("Occupancy", "活跃 Warp 占比", "驻留 Warp 数÷硬件上限，用来隐藏 HBM 访存延迟。"),
        ("Memory Coalescing", "访存合并", "连续对齐访存可合并为更少的 128B 缓存行事务。"),
        ("Bank Conflict", "SRAM 冲突", "同 Warp 多线程撞到同一 Shared Memory Bank 导致串行化。"),
    ],
    [
        "SM 按 Warp（32 线程）调度；Block 大小最好是 32 的倍数。",
        "分支发散会串行化 if/else；访存合并决定能否跑满 HBM 带宽。",
        "Bank Conflict 发生在 Shared Memory（32 个 4B Bank）上，常用 padding 避开。",
    ],
    [
        "盲目追求 100% Occupancy：有时多用寄存器减少 HBM 访问反而更快。",
        "按列跨步读取行优先张量，破坏访存合并导致有效带宽骤降。",
    ],
    [
        "`block_size=100` 会分配多少个 Warp？浪费了多少线程槽位？",
        "为什么相邻线程按行读取矩阵比按列读取快很多？",
        "Occupancy 只有 33% 但 HBM 带宽利用率达 82% 时，还该硬拉 Occupancy 吗？",
    ],
),
4: _mk(
    "Transformer 推理数学底座（GEMM/GEMV/QKV/RoPE/SwiGLU/MoE）",
    "大模型推理 95% 的时间其实都花在两类事上：大大小小的矩阵乘（GEMM/GEMV）和归一化/激活/位置编码这些「逐行/逐元素小加工」。",
    "Decode（M=1）时 Linear 退化为 GEMV（矩阵乘向量，带宽受限）；Prefill（M 大）为 GEMM（算力受限）。典型 Decoder Layer：RMSNorm → QKV 投影 → RoPE → Attention → O 投影 → Residual → RMSNorm → FFN/SwiGLU（或 MoE Top-K 路由，区分总参数与激活参数）。",
    "total_flops_per_token ≈ 2 * active_params  # 如 Llama-3-8B 前向约 16 GFLOPs/token",
    [
        ("GEMM / GEMV", "矩阵乘/矩阵向量乘", "Prefill 是 GEMM（吃算力），单请求 Decode 接近 GEMV（吃带宽）。"),
        ("RoPE", "旋转位置编码", "把 Q/K 成对维度做二维旋转注入相对位置信息。"),
        ("RMSNorm", "均方根归一化", "省掉 LayerNorm 的减均值步骤，LLM 标配。"),
        ("SwiGLU", "门控 FFN", "SiLU(xW_gate) ⊙ (xW_up)，参数和中间激活较传统 FFN 更大。"),
        ("MoE 激活参数", "稀疏专家", "总参数大但每 Token 只激活 Top-K 专家，决定实际 FLOPs 与显存之差。"),
    ],
    [
        "大模型单 Token 前向总 FLOPs ≈ 2 × 激活参数量（不含长上下文 O(S²) 注意力项）。",
        "MoE 模型显存看总参数，单步 FLOPs 看激活参数。",
    ],
    [
        "算 MoE 的算力需求时误用总参数（如 671B）而不是激活参数（如 37B）。",
        "忽视超长上下文（>32k）下 Attention QK^T 的 O(S²) 项逐渐反超 Linear 层。",
    ],
    [
        "一个 8B Dense 模型处理 1024 个 Prefill Token 大约需要多少 TFLOPs？",
        "为什么 RoPE 只作用在 Q 和 K 上，不作用在 V 上？",
        "同样 30B 总参数，Dense 30B 与 MoE（30B 总/3B 激活）在显存与单 Token 算力上有何不同？",
    ],
),
5: _mk(
    "显存、批处理与服务核心指标（KV Cache/GQA/MLA/TTFT/TPOT）",
    "在线推理服务的核心账本只有三样东西：显存装什么（权重+KV+激活）、怎么拼批跑满卡（Batching），以及用什么指标衡量用户体感（TTFT/TPOT/ITL）。",
    "每 Token KV（Bytes）= 2 × L × n_kv_heads × head_dim × elem_bytes。MHA→GQA→MQA→MLA 不断压缩 KV 体积。Continuous Batching 按步动态调度；TTFT=首字延迟，TPOT=平均每输出 Token 耗时，ITL=相邻 Token 真实间隔（捕获卡顿），P99 看长尾。",
    "Llama3_8B_KV = 2 * 32 * 8 * 128 * 2B = 128 KiB/token  (32k 上下文 = 4 GiB/req)",
    [
        ("KV Cache", "历史状态缓存", "缓存已算的 K/V 避免 Decode 每步重算全序列。"),
        ("MHA/GQA/MLA", "注意力变体", "GQA 减少 KV 头数，MLA 用低秩潜向量大幅压缩 KV 显存。"),
        ("Continuous Batching", "连续批处理", "每个 decode step 动态踢出已完成请求、塞入新请求。"),
        ("TTFT / TPOT / ITL", "三大延迟指标", "TTFT 看首字，TPOT 看均速，ITL 看流式顿挫。"),
    ],
    [
        "KV Cache 随「并发 × 上下文长度」线性暴涨，常在长文本时反超权重显存。",
        "线上必须同时看 TTFT、TPOT、ITL 的 P95/P99 分位值，不能只看平均 TPS。",
    ],
    [
        "用 Q Head 数而不是 KV Head 数算 GQA 的 KV 显存，高估 4–8 倍。",
        "只看平均 TPOT 忽略 ITL P99，漏掉长 Prefill 阻塞导致的流式卡顿。",
    ],
    [
        "估算 Llama-3-8B 在 BF16 下 16 并发、每条 8k 上下文仅 KV Cache 需要多少 GiB？",
        "Continuous Batching 相比 Static Batching 主要消除了什么资源浪费？",
        "TTFT 达标但用户反馈「文字经常卡一下然后喷出一堆」，该盯哪个指标？",
    ],
),
})
LESSONS.update({
6: _mk(
    "量化、编译与算子栈术语（PTQ/QAT/AWQ/GPTQ/Fusion/PTX/Triton）",
    "写完 PyTorch 模型到真正跑到硬件极限之间，隔着「压缩精度（量化）」和「减少中间读写（融合与编译）」两座桥梁。",
    "PTQ（训练后量化，用少量校准集）vs QAT（量化感知训练）。Weight-Only（W4A16，如 AWQ/GPTQ/GGUF）主打单并发 Decode 带宽减负；W8A8/FP8 主打高并发 Prefill 算力翻倍。软件栈层级：PyTorch → Triton / `torch.compile` → CUDA C++ → PTX（虚拟汇编）→ SASS（GPU 真机指令）。",
    "PyTorch -> torch.compile/Triton -> CUDA C++ -> PTX -> SASS (SM 原生执行)",
    [
        ("PTQ / QAT", "量化时机", "PTQ 只需少量样本校准部署快；QAT 边训练边模拟量化精度更高。"),
        ("反量化 (Dequant)", "INT→FP 还原", "W4A16 需把 INT4 权重在寄存器里就地转回 FP16 乘激活。"),
        ("Operator Fusion", "算子融合", "把多个小算子合成一个 kernel，省掉中间结果往返 HBM。"),
        ("PTX / SASS", "GPU 中间/机器码", "PTX 可跨代 JIT，SASS 是特定架构（如 sm_90）的真实机器指令。"),
    ],
    [
        "PTQ 常用 AWQ/GPTQ/GGUF（W4A16）或 FP8（W8A8），核心是省显存和带宽。",
        "算子栈从上到下：PyTorch → Triton → CUDA C++ → PTX → SASS。",
    ],
    [
        "把未融合的反量化当成加速：先全矩阵解压写回 HBM 再乘，反而更慢。",
        "混淆 `sm_89`（RTX 4090）与 `sm_90`（H100）指令集，忽视原生 FP8 支持差异。",
    ],
    [
        "什么时候优先选 W4A16（AWQ/GGUF），什么时候优先选 FP8（W8A8）？",
        "算子融合主要优化的是 Roofline 上哪一侧的瓶颈？",
        "为什么 Triton 编写的 kernel 通常比手写 CUDA 更容易跨代 GPU 迁移？",
    ],
),
7: _mk(
    "分布式并行术语（DP/TP/PP/EP/CP/ZeRO 与集合通信）",
    "一张卡装不下或跑不够快时，就要让多张卡分工：复制模型（DP）、每层劈开（TP）、按层接力（PP）、专家分卡（EP）或切长文本（CP）。",
    "四大集合通信原语：AllReduce（求和并广播，TP 出口用）、AllGather（拼完整分片，FSDP/ZeRO 用）、ReduceScatter（求和再分片）、AllToAll（全交换，MoE EP 用）。经验法则：高通信放机内 NVLink（TP），低通信放机间 IB/RoCE（PP/DP）。",
    "Ring AllReduce 通信量 ≈ 2 * (N - 1) / N * M   # N=8 时约 1.75 * M",
    [
        ("DP / TP / PP", "三大基础并行", "DP 复制模型提吞吐；TP 劈单层降延迟；PP 按层流水跨机扩容。"),
        ("EP / CP / ZeRO", "进阶并行", "EP 针对 MoE 专家；CP 针对超长序列；ZeRO 分片优化器/参数省显存。"),
        ("AllReduce / AllToAll", "集合通信原语", "AllReduce 用于同步求和；AllToAll 用于 MoE Token 分发与回收。"),
    ],
    [
        "TP 通信频率高放机内 NVLink；PP 通信量小适合跨节点扩展。",
        "AllReduce = ReduceScatter + AllGather，8 卡总通信量约 1.75×张量大小。",
    ],
    [
        "把 TP=8 跨普通以太网节点部署，每层同步延迟拖垮整体吞吐。",
        "显存够用时对小模型强开高 TP，导致通信开销高于多副本 DP。",
    ],
    [
        "4 张 80 GB H100 部署一个 8B BF16 模型，选 4 副本 TP=1 还是 1 副本 TP=4？",
        "MoE 推理最重度依赖哪个集合通信原语？为什么？",
        "ZeRO-3 和 TP 各自解决的核心问题有什么不同？",
    ],
),
8: _mk(
    "后训练与对齐术语（SFT/LoRA/DPO/GRPO/RLVR/蒸馏）",
    "预训练让模型「读遍万卷书」；后训练让它「听懂指令、学会推理、守规矩」——也是决定 Infra 需要同时支撑训练/采样/奖励评估的原因。",
    "SFT（监督微调指令格式）→ LoRA（低秩适配器省显存微调）→ DPO（无奖励模型偏好对齐）→ GRPO / RLVR（组内相对优势 + 可验证奖励如数学/代码单测，DeepSeek-R1 核心路线）→ 蒸馏（小模型学习大模型输出/轨迹）。",
    "GRPO_adv_i = (r_i - mean(r_group)) / (std(r_group) + eps)  # 省去 Critic 网络",
    [
        ("SFT / LoRA", "微调基础", "SFT 教对话格式；LoRA 只训练低秩矩阵 A/B，大幅省显存。"),
        ("DPO", "直接偏好优化", "用成对「好/坏回答」直接优化策略，省去单独训练 Reward Model。"),
        ("GRPO / RLVR", "可验证强化学习", "不用 Critic 模型，用规则/单测作为客观奖励驱动推理能力涌现。"),
        ("Distillation", "知识蒸馏", "将大模型的 CoT 轨迹或 logits 迁移到部署成本低得多的小模型。"),
    ],
    [
        "后训练路线：SFT → DPO / GRPO(RLVR) → 蒸馏落地高性价比小模型。",
        "RLVR 依赖高吞吐 Rollout 推理引擎，因此推理速度直接决定强化学习训练成本。",
    ],
    [
        "做 RLVR 训练时把全部 GPU 预算都砸给训练端，忽视了采样（Rollout）阶段占 70%+ 时间。",
        "混淆 LoRA 的推理延迟与训练省显存：动态多 LoRA 需专用 kernel（如 S-LoRA）。",
    ],
    [
        "GRPO 相比传统 PPO 省掉了哪一个网络组件，从而节省了大量显存？",
        "为什么在代码/数学任务上 RLVR 比纯人工偏好打分更容易规模化？",
        "做多租户微调服务时，LoRA 相比全量微调在显存管理上有什么巨大优势？",
    ],
),
9: _mk(
    "PD 分离、控制面与 Rust 基础设施术语",
    "生产级 AI 系统不止是 GPU 上的 Python 进程，还包括扛住万级长连接、做前缀路由、限流、流式 SSE 转发与安全沙箱的 Rust 控制面。",
    "PD 分离（Prefill-Decode Disaggregated Serving）把算力密集和带宽密集拆到独立节点池；Control Plane（控制面）负责 Tokenizer、Prefix-Aware 路由（sgl-router）、SSE 反压、取消传播与监控；Data Plane（数据面）负责 GPU 推理与 KV 传输；Agent 工具执行运行在隔离沙箱中。",
    "Client -> Rust Gateway (Auth/TPM/Prefix-Route/SSE) -> Prefill Pool -> KV(RDMA) -> Decode Pool",
    [
        ("PD 分离", "读写解耦架构", "Prefill 集群专攻低 TTFT，Decode 集群专攻低 TPOT，互不干扰。"),
        ("Control / Data Plane", "控制/数据平面", "Rust 擅长低抖动无 GC 控制面，CUDA/Triton 擅长高吞吐数据面。"),
        ("SSE (流式传输)", "HTTP 长连接推送", "OpenAI 兼容接口标准，客户端断开需立即向 GPU 发 abort。"),
        ("Sandbox (沙箱)", "隔离执行环境", "运行 Agent 生成的代码或工具调用，防资源挤占与安全逃逸。"),
    ],
    [
        "现代 AI 平台分层清晰：Rust 控制面（路由/网关/分词/沙箱）+ GPU 数据面（算子/引擎）。",
        "PD 分离适合大规模异构负载；小规模优先用单机 Chunked Prefill。",
    ],
    [
        "在网关层不传递客户端断开信号，导致 GPU 白白把没人看的 2000 个 Token 算完。",
        "在 Python 推理 Worker 同进程内直接跑重型工具脚本，拖垮主调度循环。",
    ],
    [
        "为什么越来越多人用 Rust 重写推理网关、路由器（如 sgl-router）和 Tokenizer？",
        "在什么流量规模和输入输出比例下，PD 分离开始显著优于单机 Chunked Prefill？",
        "SSE 流式输出时为什么要避免在反向代理（如 Nginx）中开启 response buffering？",
    ],
),
10: _mk(
    "阶段 0 结业自检：用一张图串起从文字到 GPU 的全链路",
    "前 10 天你已经扫清了 90% 的 AI Systems 黑话。今天不做新术语堆砌，而是把从输入文字到吐出首个 Token 的物理账本完整串起来。",
    "全链路走查：① Rust Tokenizer 把文本切成 Token ID；② Prefix-Aware 网关路由至命中最高的 Worker；③ GPU 执行 Prefill（GEMM/Tensor Core/Roofline）；④ 写入 Paged KV Cache；⑤ Continuous Batching 逐字 Decode（GEMV/HBM 带宽）；⑥ GPU Fused Sampling 返回 Token ID；⑦ SSE 推回用户，监控记录 TTFT/TPOT/ITL/Goodput。",
    "E2E_Latency ≈ Gateway_Overhead + Queue_Wait + TTFT_Prefill + (Out_Tokens - 1) * TPOT_Decode",
    [
        ("全链路心智地图", "端到端视角", "任何性能问题都能定位到：网关/队列/Prefill/KV/Decode/采样 6 段之一。"),
        ("阿姆达尔定律", "瓶颈优先级", "优化必须瞄准占比最大的一段（Hot-Path），而不是随手优化 1% 的边角。"),
    ],
    [
        "阶段 0 达成：已掌握单位、Roofline、SM/Warp、Transformer、KV、量化、并行与控制面术语。",
        "从 Day 11 开始进入阶段一：用真实脚本做定量心算、显存账本与 Roofline 压测。",
    ],
    [
        "跳过测量凭直觉优化：比如在 Decode 阶段拼命调 Prefill 分块，结果收效甚微。",
        "混淆离线理论极限（单算子峰值）和在线服务真实 SLA（P99 Goodput）。",
    ],
    [
        "画出或口述：用户发送一条 4k Prompt 并生成 500 字，依次经过哪 6 个关键系统环节？",
        "在阶段 0 学到的所有术语里，哪 3 个直接决定了单并发吐字速度上限？",
        "如果老板问「能不能把 70B 部署成本砍半」，你第一时间会向他追问哪 3 个业务指标？",
    ],
),
})
# ── 阶段一（Day 11–18）：硬件定量心算 + 显存/算力账本 + Roofline 实测 ──────────────
LESSONS.update({
11: _mk("H100 vs RTX 4090 真实硬件账本与理论极限心算",
    "学会看 GPU 规格表里真正决定速度的 4 个数字：Dense 算力、显存带宽、显存容量、卡间互联。",
    "H100 SXM5: 80GB HBM3, 3.35 TB/s, BF16 Dense 989 TFLOPS, NVLink 900 GB/s, 脊点≈295。RTX 4090: 24GB GDDR6X, 1.008 TB/s, FP16 Dense 165.2 TFLOPS, PCIe Gen4 64 GB/s, 脊点≈164。",
    "decode_ceiling_tps ≈ HBM_BW_TBps * 1e12 / weight_bytes_per_step",
    [("Dense vs Sparse", "实测 vs 2:4 营销", "只有启用 2:4 结构化稀疏才可达标称翻倍算力。"), ("有效带宽系数", "0.70–0.85", "现实 kernel 通常跑满理论峰值 70%–85%。")],
    ["H100/4090 算力差 ~6x，显存带宽差 ~3.3x。", "单请求 Decode 上限 ≈ 带宽 / 权重字节数。"],
    ["用 2:4 稀疏算力算普通 BF16 模型 Prefill 时间。"],
    ["单卡 4090 理论最快跑 8B INT4（4GB）单请求 Decode 多少 tokens/s？", "为什么 80GB H100 标称 80GB 实测约 74.5 GiB？", "同样预算下，4×4090 与 1×H100 各适合什么负载？"]),
12: _mk("Transformer 参数量与权重显存精确账本（7B/32B/70B）",
    "不靠猜，直接用 config.json 里的 hidden_size、intermediate_size、layers 和 vocab_size 算出精确参数量。",
    "每层 Params ≈ Attention(QKV+O) + FFN(3×H×I for SwiGLU) + 2×H。总参数 = 层数×单层 + Embedding + lm_head（是否 tie_word_embeddings）。",
    "ffn_params = 3 * hidden * intermediate  # SwiGLU 三个线性层 gate/up/down",
    [("tied embedding", "词表权重共享", "Embedding 与 lm_head 共享可省去 V×H 参数。"), ("intermediate_size", "FFN 中间维", "通常占 Transformer 单层总参数 60%+。")],
    ["FFN(SwiGLU) 占每层主要参数，大词表模型的 lm_head 在小模型中占比显著。"],
    ["估算 Qwen/Llama 参数量时漏算 SwiGLU 第 3 个矩阵。"],
    ["给定 H=4096, I=14336, L=32，单层 FFN 占多少亿参数？", "词表从 32k 扩到 152k（H=3584），未 tie 时多出多少 GB（BF16）？", "为什么 70B BF16 模型必须 ≥2×80GB GPU 才能启动？"]),
13: _mk("KV Cache 与激活显存预算表（并发 × 上下文矩阵）",
    "权重是固定房租，KV Cache 是随人数和对话长度暴涨的水电费。",
    "Total_VRAM = Weights + KV_per_tok × B × S + Activation_Peak + CUDA_Graph_Buffer + 碎片余量(10-15%)。",
    "max_batch = floor((vram_bytes * 0.9 - weight_bytes) / (kv_bytes_per_tok * seq_len))",
    [("Activation Peak", "中间激活峰值", "Prefill 长输入时临时显存暴涨，常需 Chunked Prefill 削峰。")],
    ["总显存 = 权重 + KV + 激活 + Graph + 余量；长文本高并发由 KV 主导。"],
    ["只按权重+KV 算满 100% 显存导致突发长输入 OOM。"],
    ["单卡 80GB 跑 8B BF16（权重 16GB），16k 上下文最多并发多少条请求？", "上下文翻倍到 32k，最大并发如何变化？", "如何用 1 条公式判断某卡该用 BF16 还是 FP8 KV？"]),
14: _mk("算术强度 (AI) 实算：GEMM、GEMV 与 Attention 对比",
    "同一个 Linear 层，Batch Size 从 1 变到 256，它会从纯带宽瓶颈滑过脊点变成纯算力瓶颈。",
    "Linear(M,K,N) BF16: AI ≈ M·N·K / (M·K + K·N + M·N)。M 远小于 N,K 时 AI ≈ M。",
    "M_ridge ≈ ridge_point  # BF16 H100 约需 M≈295 才吃满 Tensor Core",
    [("M_ridge", "拐点批大小", "使 Linear 进入 Compute-Bound 的最小 Token 总数。")],
    ["Linear 小 M 时 AI≈M，因此 H100 上大约需要 batch/seq ≥ 295 才打满 BF16 算力。"],
    ["忽略 K,N 不对称时近似公式的误差。"],
    ["在 RTX 4090（脊点 164）上，BF16 Linear 达到算力饱和约需多大 M？", "为什么 Attention QK^T 在 Decode 时 AI 极低？", "如何用算术强度解释「大 Prompt Prefill 容易打满 GPU%」？"]),
15: _mk("PyTorch 实测脚本：带宽测试与 Matrix Mul Roofline 打点",
    "纸上算完必须上卡跑真实数字，画出属于自己显卡的「实测天花板」。",
    "用 `torch.cuda.Event` 计时，先 warmup 10 次再测 50 次取中位数；分别测 Vector Copy（求实测 HBM 带宽）和不同 M 的 MatMul（求实测 TFLOPS 曲线）。",
    "start.record(); fn(); end.record(); torch.cuda.synchronize(); ms = start.elapsed_time(end)",
    [("torch.cuda.Event", "GPU 硬件计时器", "直接在 GPU stream 打时间戳，比 Python `time.perf_counter` 更准。")],
    ["实测 GPU 必用 CUDA Event + warmup + synchronize + 取中位数。"],
    ["把第一次调用的 cuBLAS/CUDA 初始化时间算进基准结果。"],
    ["为什么 Vector Copy（a=b.clone()）测的是 2×tensor_bytes / time？", "为什么小张量（1 MB）测出来的带宽远低于大张量（1 GB）？", "对比实测 TFLOPS 与官方规格差距通常来自哪 3 个原因？"]),
16: _mk("Prefill TTFT 与 Decode TPOT 定量延迟建模",
    "把 Roofline 变成能预测线上 SLA 的公式：输入 4000 字大概几毫秒出首字？吐字最快几毫秒一字？",
    "TTFT ≈ 2·P·S_in / (Peak_TFLOPS·η_compute) + Queue；TPOT ≈ Bytes_read / (HBM_BW·η_bw)。",
    "est_ttft_ms = (2 * params * s_in) / (tflops * 1e12 * 0.5) * 1e3",
    [("MFU / MBU", "算力/带宽利用率", "实际达到理论峰值的比例，生产常见 MFU 35%-55%，MBU 65%-80%。")],
    ["TTFT 估计算力（MFU），TPOT 估计带宽（MBU）。"],
    ["算 TPOT 时漏加 KV Cache 读取流量，在长上下文严重低估延迟。"],
    ["8B BF16（H100 MFU=50%）4k Prompt 理论 TTFT 约多少 ms？", "并发 B=32、上下文 8k 时，KV 读取占 Decode 总带宽的比例是多少？", "什么时候增大 Batch 不再免费提升吞吐？"]),
17: _mk("Memory-Bound 算子融合收益定量实验",
    "连续 3 个小算子（Add + Mul + SiLU）拆开写要读写 6–9 次显存；融合后只读写 2–3 次，实测直接快 2–3 倍。",
    "对比 PyTorch Eager、`torch.compile` 与理论带宽下限，测出算子融合在 `[1024, 4096]` 和 `[4096, 14336]` 上的加速比。",
    "speedup = eager_bytes / fused_bytes  # 前提: 均处于 Memory-Bound 区间",
    [("torch.compile", "图编译器", "PyTorch 2.x 自动把连续逐元素算子融合成 Triton kernel。")],
    ["融合的本质是把中间张量留在片上寄存器，削减 HBM 读写总字节。"],
    ["对已经 Compute-Bound 的大矩阵乘指望融合小 bias 获得 2x 加速。"],
    ["写出 `torch.compile(fn)` 前后用 CUDA Event 测出的预期加速范围。", "为什么第一次运行 `torch.compile` 很慢？", "哪些算子融合最难被通用编译器自动发现？"]),
18: _mk("阶段一复盘：提交你的 7B/70B 显存与 Roofline 建模脚本",
    "把 Day 11–17 沉淀成一个参数化 Python 工具，以后每次选型或评审只需输入模型和显卡就能秒出预算表。",
    "工具输入：`model_cfg, dtype, kv_dtype, gpu, batch, in_len, out_len`；输出：权重/KV/最大并发/理论 TTFT/理论 TPOT/瓶颈判定。",
    "python cap_model.py --model llama3-70b --gpu h100 --tp 4 --kv fp8 --in 8192",
    [("容量模型", "工程选型工具", "用第一性原理把拍脑袋采购变成可验证量化决策。")],
    ["阶段一收官：能用手算+脚本在部署前预判显存上限与延迟瓶颈。"],
    ["跨卡模型漏加 TP AllReduce 同步开销（每层 2 次）。"],
    ["用你的脚本对比 H100 vs 4090 部署 8B/70B 的每百万 Token 硬件成本差异。", "预测误差 >25% 时先校准哪两个系数？", "哪项假设在 MoE 模型上必须单独改写？"]),
})
# ── 阶段二（Day 19–27）：推理机制深潜（KV / GQA / Prefix / 投机） ─────────────
LESSONS.update({
19: _mk("KV Cache 生命周期与 PagedAttention 页表深入",
    "把 GPU 显存当成操作系统物理内存：按固定大小（如 16 Token）切 Block，用 Block Table 实现零碎片动态映射。",
    "逻辑块→物理块查表 + 引用计数（Copy-on-Write 共享前缀）+ Free Block 队列管理。",
    "phys_blk = block_table[req_id][tok_idx // block_size]",
    [("Copy-on-Write", "写时复制", "多请求共享前缀块只读一份，分支写入时才复制新块。")],
    ["PagedAttention 把 KV 浪费压到 <4%，是 Prefix Caching 与抢占的底座。"],
    ["Block Size 过大增加尾块浪费，过小增加页表与访存开销。"],
    ["block_size=16 时，100 Token 的请求最后一个块浪费几个槽位？", "物理块耗尽时 Swap 与 Recompute 各自适合什么场景？", "为什么显存利用率提升会直接带动吞吐上涨？"]),
20: _mk("MHA / GQA / MQA / MLA 显存与解码带宽对比",
    "从每头独享 KV（MHA）到分组共享（GQA）再到低秩压缩潜向量（MLA），核心目标只有一个：砍死 Decode 的 KV 搬运量。",
    "MLA 将 K/V 投影压缩到低秩 `c_KV`（如 512 维）缓存进 KV Pool，矩阵吸收避免 Decode 时解压回全维度。",
    "KV_compression_ratio(MLA vs MHA) ≈ (2 * n_h * d_h) / d_c",
    [("矩阵吸收", "MLA 优化技巧", "把上投影矩阵预先并入 W_Q / W_O，直接对压缩潜向量算注意力。")],
    ["MLA 用少量额外计算换来数倍至十倍的 KV 显存与带宽压缩。"],
    ["按未吸收版本实现 MLA 导致 Decode 阶段临时解压反而吃爆带宽。"],
    ["GQA 32:8 相比 MHA 省了多少 KV 显存与带宽？", "MLA 的 `d_c` 维度越小越好吗？", "什么并发下 MLA 的矩阵吸收收益最明显？"]),
21: _mk("Continuous Batching 与迭代级调度器状态机",
    "静态批处理按「最慢请求」结算；连续批处理每个 decode step 都重新撮合，把 GPU 槽位塞满。",
    "维护 `waiting / running / swapped` 三队列，每步按显存余量与 token budget 执行 finish / preempt / admit。",
    "while running or waiting: step_scheduler(free_blocks, max_batched_tokens)",
    [("Preemption", "抢占", "KV 块耗尽时暂时挂起低优/最新请求保住主批推进。")],
    ["连续批处理消除长短请求混跑的气泡，配合 PagedAttention 发挥最大威力。"],
    ["不做准入背压导致 waiting 队列堆积，TTFT 失控。"],
    ["7 短(20 tok)+1 长(2000 tok) 静态批浪费了多少槽位？", "Preempt 选 Recompute 还是 Swap 到 CPU？", "为什么高并发下吞吐升但 TPOT 会缓慢变慢？"]),
22: _mk("Chunked Prefill 参数调优（TTFT vs TPOT 权衡）",
    "把长 Prompt 切成小块穿插进 Decode 批次，让大卡车分箱过站不堵死小轿车。",
    "通过 `max_num_batched_tokens` 控制单步总 Token 上限（如 512/1024/2048/4096）。",
    "budget = max_batched_tokens - len(active_decode_reqs)",
    [("Token Budget", "单步令牌预算", "限制每步 Prefill 分块与 Decode 合计处理的总 Token 数。")],
    ["小 budget 稳 ITL/TPOT；大 budget 稳 TTFT/吞吐。"],
    ["budget 过小导致超长 Prompt 被切成几十步拉高 TTFT。"],
    ["16k Prompt + 512 chunk 需要多少个 decode step 才算完 Prefill？", "为什么 Chunked Prefill 还能提升小 batch Decode 时的硬件利用率？", "上线后怎么通过 ITL P99 反推合适 chunk 大小？"]),
23: _mk("Prefix Caching 与 RadixAttention（SGLang 基数树）",
    "多轮对话和 Agent 重复发长 System Prompt，用前缀树挂住已算好的 KV Block 直接秒跳 Prefill。",
    "按 Token 前缀哈希/树节点匹配最长公共前缀，命中节点引用计数 +1，LRU 仅淘汰叶子节点。",
    "hit_rate = sum(matched_tokens) / sum(total_prompt_tokens)",
    [("LRU 叶子淘汰", "安全驱逐", "先驱逐无引用计数且最近未用的树叶节点，保留高频公共根。")],
    ["在多轮对话/RAG/Agent 场景，Prefix Caching 可将 TTFT 砍掉 50%–80%。"],
    ["在 System Prompt 最开头插入每秒变化的时间戳，导致命中率归零！"],
    ["动态时间戳放末尾 vs 放开头对 Prefix Cache 有何天壤之别？", "纯随机 Round-Robin 路由为什么会破坏前缀缓存？", "10 轮 Agent 每轮追加 500 字，理论省掉多少 Prefill？"]),
24: _mk("投机解码（Speculative Decoding）数学与无损验证",
    "小模型连猜 K 步，大模型一次并行前向「批改作业」——数学严格无损，单并发常见 2–3x 加速。",
    "拒绝采样保证最终分布与 Target 严格一致；预期产出 `(1 - α^(K+1)) / (1 - α)` 个 Token。",
    "E_tok = (1 - alpha**(k+1)) / (1 - alpha)  # alpha=0.8, k=4 -> 3.36 tok/step",
    [("接受率 α", "核心命中指标", "草稿 Token 被目标模型采纳的概率，代码/JSON 通常最高。")],
    ["低并发 Memory-Bound 收益极大；高并发 Compute-Bound 反而可能拖慢。"],
    ["草稿与目标词表不一致或在高满载集群强开投机。"],
    ["α=0.6, K=4 时预期每步接受多少 Token？", "为什么代码补全比写小说更适合投机解码？", "投机解码如何做到「不掉一点质量」？"]),
25: _mk("MTP / EAGLE 投机变体与草稿头设计",
    "与其单独部署一个外部小模型，不如直接复用目标模型的隐状态挂轻量化预测头（MTP / EAGLE）。",
    "EAGLE 在特征层做自回归预测再经共享 lm_head 输出；DeepSeek MTP 训练原生多步预测头。",
    "feat_{t+1} = draft_head(hidden_state_t, embed_{t+1})",
    [("Feature-level Draft", "特征级草稿", "相比独立小模型，显存极省且对齐主模型语义更好。")],
    ["MTP/EAGLE 省去独立草稿模型运维成本，通常比纯小模型接受率更高。"],
    ["树状验证（Tree Attention）分支过多导致验证步 Compute-Bound。"],
    ["MTP 相比传统 Draft+Target 双模型架构在显存和调度上省了什么？", "树状草稿验证为何需要自定义 Attention Mask？", "并发拉高后什么时候该自动关闭投机？"]),
26: _mk("Constrained Decoding（JSON Schema / FSM / Jump-Forward）",
    "把语法规则编成状态机，每步把非法 Token logit 设成 `-inf`，100% 保证合法 JSON/SQL 输出。",
    "预编译 Grammar → Token Bitmask 缓存；遇到唯一确定字符段用 Jump-Forward 直接跳过前向。",
    "logits[~valid_mask] = float('-inf')",
    [("Bitmask Cache", "掩码缓存", "按 Schema 哈希缓存编译好的自动机，避免重复 CPU 耗时。")],
    ["结构化输出解决语法合法性，但语义正确仍需校验或后处理。"],
    ["每请求现编译复杂正则阻塞主线程，拉高 TTFT。"],
    ["Jump-Forward 为什么能加速固定 JSON key 输出？", "如果 Schema 含超深递归，对掩码耗时有何影响？", "结构化输出是否会降低模型的推理自由度/正确率？"]),
27: _mk("阶段二复盘：高并发推理机制选型矩阵",
    "把 PagedAttention、GQA/MLA、Prefix Caching、Chunked Prefill、投机解码放进一张决策表。",
    "按业务画像（短问答 / 长 RAG / 多轮 Agent / 离线批处理）勾选必开与慎开特性。",
    "Agent 场景必开: Paged + PrefixCache + ChunkedPrefill + PrefixAwareRouter",
    [("机制叠加", "组合收益", "并非所有优化都能无脑同开，需注意算力与显存此消彼长。")],
    ["阶段二收官：能针对具体业务流量选出最匹配的引擎机制组合。"],
    ["忽略高并发下投机解码与正常批次抢算力的负收益。"],
    ["为「代码补全 IDE 插件」与「百万文档摘要」分别给出必开优化清单。", "哪两项机制组合对多轮 Agent TTFT 改善最大？", "上线 Prefix Caching 需同步调整网关哪项策略？"]),
})
# ── 阶段三（Day 28–36）：量化实战 + vLLM / SGLang / llama.cpp 调优 ─────────────
LESSONS.update({
28: _mk("量化数学基础：对称/非对称与 Per-Group 缩放",
    "把精密浮点尺子换成短整数尺子，核心难点在于怎么隔离极少数离群值（Outlier）。",
    "对称：`q = round(x/s)`；Group=128 时每参数仅增 `16/128 = 0.125 bit` 的 FP16 scale 开销。",
    "eff_bits = 4 + 16 / 128  # INT4 + FP16 scale (Group=128) = 4.125 bits/param",
    [("Per-Group 量化", "分组缩放", "每 64/128 个权重共享 scale，是 INT4 保持精度的关键。")],
    ["Group 越小精度越高但 metadata 越重；Group=128 是常见工程甜点。"],
    ["用 Per-Tensor 量化含离群值矩阵，导致正常权重几乎全归零。"],
    ["8B 模型使用 INT4 + G128 + FP16 scale 总权重占多少 GB？", "对称量化相比非对称量化省了哪步计算？", "为什么激活值通常比权重更难量化？"]),
29: _mk("Weight-Only 量化：AWQ、GPTQ 与 Marlin Kernel",
    "W4A16 专攻 Memory-Bound 的单/中并发 Decode：显存里存 4-bit，寄存器里边解压边乘。",
    "AWQ 保护约 1% 显著权重通道；GPTQ 用海森矩阵误差补偿；Marlin 融合 kernel 跑满 4× HBM 红利。",
    "W4A16_speedup ≈ min(4.0, effective_bw_ratio)  # 仅在 Memory-Bound 区间生效",
    [("Marlin", "高性能 INT4 Kernel", "将 INT4 反量化深度融合进 Tensor Core MMA 指令流水。")],
    ["W4A16 必须配融合反量化 kernel，否则无法兑现带宽红利。"],
    ["在大 batch Compute-Bound 场景用 W4A16，速度反不如 FP8。"],
    ["AWQ 为什么缩放显著通道不改变 Linear 数学输出？", "什么并发区间 W4A16 会被 FP8 反超？", "校准集分布偏差会带来什么风险？"]),
30: _mk("W8A8 / FP8 量化（SmoothQuant 与动态缩放）",
    "高并发 Prefill 吃算力，必须把权重和激活同时压到 8-bit 才能解锁 2× Tensor Core 算力。",
    "H100/L40S/Blackwell 原生支持 FP8（E4M3 权重激活，E5M2 梯度）+ per-token/per-block 动态缩放。",
    "Y = (X @ diag(s^-1)) @ (diag(s) @ W)  # SmoothQuant 迁移激活尖峰",
    [("Dynamic Scaling", "动态缩放", "推理时按 Token 或 Block 实时算 FP8 scale，抗分布漂移。")],
    ["H100+ 生产高并发部署首选 FP8（E4M3），兼顾 Prefill 算力与 Decode 带宽。"],
    ["在不支持原生 FP8 的 A100 上强制开 FP8 导致软件回退更慢。"],
    ["FP8 与 W4A16 分别在什么硬件与并发下占优？", "为什么 MoE Router 通常保留 BF16/FP32？", "静态 vs 动态 FP8 scaling 怎么选？"]),
31: _mk("KV Cache 量化（FP8 / INT8 KV）与长文本回归评测",
    "长上下文高并发时 KV 体积比权重还大，压到 FP8 可让同样显存多扛一倍并发。",
    "写入 Paged Block 时量化、读取时在 Attention Kernel 内就地反量化；上线前必跑 NIAH 与业务 Eval。",
    "kv_bytes_fp8 = kv_bytes_bf16 / 2  # 单卡最大并发或上下文长度近似翻倍",
    [("NIAH", "大海捞针测试", "检验长文本关键信息在 KV 量化后是否丢失的必测项。")],
    ["FP8 KV 在 H100 上几乎无损，是长文本降本神器。"],
    ["只测短文本 PPL 就直接上 KV 量化，忽视长上下文召回退化。"],
    ["70B 32k 上下文并发 8 请求，BF16→FP8 KV 省多少 GiB？", "为什么 Key 的离群值比 Value 更难量化？", "设计 3 项 KV 量化上线前回归测试。"]),
32: _mk("llama.cpp 与 GGUF 本地部署/K-Quant 体系",
    "没有数据中心显卡时，GGUF（Q4_K_M/Q5_K_M/Q8_0）+ Metal/CUDA 混合卸载是单机本地最强利器。",
    "GGUF 单文件打包权重/词表/元数据并支持 mmap 秒加载；K-Quant 给不同敏感层分配混合 bit 宽度。",
    "llama-server -m model-Q4_K_M.gguf -ngl 99 -c 8192 --flash-attn",
    [("K-Quant (Q4_K_M)", "混合位宽量化", "对 Attention/输出等敏感层保留更高 bit，平衡体积与质量。")],
    ["GGUF 适合消费卡/Mac 统一内存与 CPU+GPU 混合卸载部署。"],
    ["把 `-c` 上下文设过大挤占 GPU 层数 `-ngl`，导致频繁回退 CPU 降速。"],
    ["Q4_K_M 和 Q8_0 相比各自适合什么显存预算？", "mmap 加载相比传统 read 有何优点？", "什么时候用 llama.cpp 而不是 vLLM？"]),
33: _mk("vLLM 生产启动参数与显存/并发调优",
    "vLLM 性能翻倍往往不在换显卡，而在配准 `gpu-memory-utilization`、`max-model-len`、`max-num-batched-tokens`。",
    "开启 `--enable-prefix-caching`、`--enable-chunked-prefill` 与合适 `tensor-parallel-size`。",
    "vllm serve <model> --gpu-memory-utilization 0.92 --enable-prefix-caching",
    [("gpu-memory-utilization", "显存水位", "预留给权重+KV+CUDA Graph 的比例，通常设 0.90–0.92。")],
    ["先锁好 `max-model-len` 与显存水位，再调 `max-num-batched-tokens` 压 ITL。"],
    ["盲目把 `max-model-len` 设到 128k 但业务最多 8k，白白挤压 CUDA Graph/缓冲。"],
    ["为什么 `gpu-memory-utilization=0.99` 容易偶发 OOM？", "哪两个参数最直接影响 TTFT vs TPOT 权衡？", "如何确认 CUDA Graph 已成功启用？"]),
34: _mk("SGLang RadixAttention 部署与高命中调优",
    "在多轮对话、Few-shot 与 Agent 工具调用场景下，SGLang 靠 RadixAttention 和零开销调度器常比默认配置低一大截 TTFT。",
    "关注 cache hit rate 指标、调整 `--mem-fraction-static` 与 `--schedule-conservativeness`。",
    "python -m sglang.launch_server --model-path <model> --mem-fraction-static 0.88",
    [("mem-fraction-static", "静态显存比例", "决定留给权重与 KV 池的显存比例，剩余给动态激活。")],
    ["高前缀复用场景配合 Prefix-Aware 路由能吃满 SGLang 优势。"],
    ["多副本前未配亲和路由，导致单机命中率被随机流量稀释。"],
    ["SGLang 的 RadixAttention 与 vLLM APC 在数据结构上有何异同？", "观察到 cache hit rate 突然跌到 5% 怎么排查？", "什么时候用 vLLM 更稳、什么时候用 SGLang 更香？"]),
35: _mk("标准压测：泊松到达、Goodput 与 vLLM/SGLang 对比",
    "跑分脚本不看固定 128/128，要用真实长度分布 + 开环泊松到达扫出延迟-吞吐拐点曲线。",
    "固定同一硬件与模型，对比不同 QPS 下的 TTFT P99、TPOT P99、ITL P99 与满足 SLA 的 Goodput。",
    "python benchmark_serving.py --request-rate 8 --dataset-name sharegpt",
    [("Open-Loop Poisson", "开环泊松发压", "模拟真实随机到达请求，比闭环固定并发更能暴露排队雪崩。")],
    ["只看 SLA 达标下的 Goodput / $/hr，而不是单点极限吞吐。"],
    ["拿 100% 重复静态 Prompt 压测，误把 cache hit 吞吐当真实容量。"],
    ["为什么闭环压测经常把 TTFT P99 测得过于乐观？", "如何画出一张老板一眼看懂的「成本-延迟帕累托图」？", "压测结果抖动大时先检查哪 3 个环境因素？"]),
36: _mk("阶段三复盘：精度-延迟-成本三维决策报告",
    "整合 BF16 / W4A16 / FP8 + FP8 KV 在 vLLM / SGLang / llama.cpp 上的选型结论。",
    "明确不同业务线（实时对话/RAG/Agent/离线摘要）的默认引擎与量化档位。",
    "Optimal = argmax(Goodput / $/hr) s.t. Eval_drop <= δ & P99_SLA satisfied",
    [("帕累托最优", "多目标权衡", "找不到同时更快、更准、更便宜的配置时就是前沿点。")],
    ["阶段三收官：能独立完成量化选型、引擎部署与可信压测。"],
    ["只看单模型 PPL 下降忽略垂直业务（如 JSON/代码/工具调用）掉点。"],
    ["给 3 条不同 SLA 的业务线分别拍板引擎+量化组合。", "上线量化模型前必过的质量门禁有哪些？", "什么时候值得自己重新做业务校准集？"]),
})
# ── 阶段四（Day 37–45）：Triton 融合算子 + CUDA + Nsight Profiler ──────────────
LESSONS.update({
37: _mk("Triton 编程模型与第一个 Vector Add Kernel",
    "CUDA 要你管单个线程索引，Triton 让你以 Block 向量视角编程，自动帮你做好合并访存。",
    "`tl.program_id(0)` + `tl.arange(0, BLOCK)` + `mask = offs < n` + `tl.load`/`tl.store`。",
    "offs = tl.program_id(0) * BLOCK + tl.arange(0, BLOCK); m = offs < n",
    [("program_id", "Triton 块 ID", "类比 CUDA 的 `blockIdx`，标识当前并行块。")],
    ["Triton 写 Memory-Bound 算子效率极高，必须加 `mask` 防越界。"],
    ["未做 warmup 就测速，把 JIT 编译时间算入延迟。"],
    ["怎么用实测 GB/s 验证 Vector Add 是否接近硬件带宽上限？", "`BLOCK` 选太大或太小各有何副作用？", "哪些底层特性仍需下沉 CUDA C++？"]),
38: _mk("Fused Softmax：Online Softmax 与 Warp Shuffle",
    "把 3 遍显存读写压成 1 遍：整行进片上 SRAM/寄存器，单遍数值稳定归约。",
    "`m_new = max(m_old, m_blk)`，`d_new = d_old * exp(m_old - m_new) + sum(exp(x - m_new))`。",
    "d_new = d_old * exp(m_old - m_new) + sum(exp(x - m_new))",
    [("Warp Shuffle", "寄存器直传", "`__shfl_xor_sync` 在同 Warp 内交换寄存器值，跳过 SRAM。")],
    ["Online Softmax 是 FlashAttention 分块不落盘的数学基石。"],
    ["忘记减最大值 `x - m` 导致 `exp(x)` 溢出 `Inf`。"],
    ["为什么旧分母必须乘 `exp(m_old - m_new)`？", "4096 宽行（BF16）融合前后理论 HBM 流量差几倍？", "何时需退回两遍/多块 Softmax？"]),
39: _mk("RMSNorm + Residual Add 融合 Kernel 实战",
    "把上一层的残差相加与下一层的归一化放进同一次 HBM 读写，白省一整次激活搬运。",
    "平方和与 `rsqrt` 在 FP32 中累加防精度丢失，写回时再 cast 回 BF16/FP16。",
    "rstd = tl.rsqrt(tl.sum(x_f32 * x_f32, axis=0) / D + eps)",
    [("rsqrt", "倒数平方根", "GPU 有硬件近似加速指令，快于 `1.0 / sqrt(...)`。")],
    ["RMSNorm+Residual 融合是 LLM 每层高收益 Memory-Bound 优化。"],
    ["直接 BF16 累加平方和导致溢出或严重尾数舍入误差。"],
    ["融合前后 HBM 读写次数各是多少次？", "为什么必须同步写回更新后的 `residual`？", "怎么写单元测试验证融合 Kernel 与参考实现误差？"]),
40: _mk("RoPE 与 SwiGLU 融合 Kernel",
    "RoPE 与 SwiGLU 都是纯带宽密集操作，适合就地融合进 QK 写入与 FFN 中间层。",
    "RoPE 旋转 `(x1*cos - x2*sin, x1*sin + x2*cos)`；SwiGLU 在 SRAM 内一次完成 `silu(gate) * up`。",
    "o1 = x1 * cos - x2 * sin; o2 = x1 * sin + x2 * cos",
    [("Interleaved vs Split", "RoPE 配对布局", "两种常见维度配对约定，实现前务必对照模型权重格式。")],
    ["融合 SwiGLU 可削减巨大的 FFN 中间维度 HBM 流量。"],
    ["搞错 RoPE 的维度配对顺序导致生成乱码。"],
    ["RoPE 为什么不作用在 V 上？", "FFN 中间维 14336 融合后每 token 省多少字节读写（BF16）？", "如何缓存 cos/sin 避免重复算三角函数？"]),
41: _mk("Tiled MatMul：分块、Shared Memory 与流水线",
    "把 A/B 小方块搬进片上 SRAM 反复复用，才能把 GEMM 的算术强度推过 Roofline 脊点。",
    "切分 `BM×BN×BK`，用 Double Buffering / `num_stages` 让异步搬运与计算重叠。",
    "acc += tl.dot(a_tile, b_tile)  # acc 必须初始化为 tl.float32",
    [("L2 Swizzle", "分组访存", "重排 block 执行顺序提高 L2 Cache 命中率。")],
    ["Tiling 提升复用系数，多级流水线掩盖 HBM 加载延迟。"],
    ["块尺寸过大导致 Shared Memory/寄存器溢出，Occupancy 骤降。"],
    ["BM=BN=128, BK=32（BF16）时 A+B 子块占多少 KB SRAM？", "为何 `acc` 要用 FP32？", "M=1 Decode 时 Tiled MatMul 为何仍吃带宽？"]),
42: _mk("CUDA C++ 入门与 Shared Memory Bank Conflict 消除",
    "理解底层 `__global__`、线程索引、`__syncthreads()` 与 Padding 消除 32 路 Bank Conflict。",
    "`bank_id = (byte_addr // 4) % 32`；二维数组常用 `tile[32][33]` 错开列访问冲突。",
    "__shared__ float tile[32][33];  // +1 列 padding 消除按列读取冲突",
    [("Bank Conflict", "SRAM 串行化", "同 Warp 多线程访问同一 Bank 不同地址触发回放。")],
    ["CUDA C++ 提供对共享内存、异步拷贝与 Warp 级原语的极致控制。"],
    ["在分支内调用 `__syncthreads()` 导致整个 Block 死锁。"],
    ["为何同 Warp 读同一地址不算 Bank Conflict？", "`tile[32][33]` 按列读时各线程落哪些 Bank？", "`ncu` 报 Local Memory 流量飙升通常是何原因？"]),
43: _mk("CUDA Graphs 消除 CPU Launch Overhead",
    "把小 batch Decode 的数百次 Kernel 下发录制为一张图，每步一键回放。",
    "在固定形状静态 buffer 上 capture，循环内只拷入新输入并 `graph.replay()`。",
    "with torch.cuda.graph(g): static_out = fn(static_in); g.replay()",
    [("Launch Overhead", "CPU 发射开销", "单次 kernel 启动数微秒，小算子时 GPU 会大量空等。")],
    ["CUDA Graph 拯救小 batch Decode，对大 Prefill 收益很小。"],
    ["录制期间混入 `.item()` 或动态 shape 分配导致 capture 失败。"],
    ["如何在 Trace 中判断值不值得开 CUDA Graph？", "多档位预录 Graph 会增加什么成本？", "忘记拷入新输入会出什么 bug？"]),
44: _mk("PyTorch Profiler 与 Nsight Compute (ncu) 实战",
    "性能优化先测后改：Profiler 抓时间线气泡，ncu 抓单个 Kernel 的 SOL SM% 与 SOL Memory%。",
    "关注 Warp Stall 原因、Coalescing 效率、Register Spilling 与理论 Roofline 距离。",
    "ncu --set full -o report python bench.py",
    [("SOL %", "理论峰值比例", "Speed Of Light 直接告诉你撞在算力还是带宽天花板。")],
    ["先用 `torch.profiler` 定位 Top-3 热点，再用 `ncu` 深入单 Kernel。"],
    ["无 warmup 直接抓取，混入初始化和编译噪声。"],
    ["SOL SM=18%、SOL Mem=86% 该怎么优化？", "时间线大片空白但单算子很快说明什么？", "抗噪 GPU Benchmark 需要哪 4 个要素？"]),
45: _mk("阶段四复盘：CUDA C++ vs Triton 工程选型指南",
    "80% 融合算子先用 `torch.compile`/Triton 快速闭环，仅对极限热点下沉 CUDA/CUTLASS。",
    "完整验收标准：FP32 参考对齐 + 边界长度测试 + Roofline SOL% + 端到端加速占比。",
    "torch.compile / Triton -> Profile 定位 -> Hot-Path 极少数 kernel 下沉 CUDA/CUTLASS",
    [("CUTLASS", "高性能模板库", "Hopper/Blackwell 极限 GEMM/Attention C++ 基石。")],
    ["阶段四收官：具备手写融合算子与底层 Profiler 定位能力。"],
    ["忽视端到端占比，花一周把仅占总耗时 1% 的算子优化了 10 倍。"],
    ["何时优先 Triton、何时用 FlashInfer/CUTLASS？", "融合 Triton 比 Eager 慢先查哪 3 项？", "给出你的算子验收 Checklist。"]),
})
# ── 阶段五（Day 46–52）：FlashAttention、分布式、PD 分离与后训练/RLVR ──────────
LESSONS.update({
46: _mk("FlashAttention-1/2/3 IO-Aware 原理与 Split-KV 解码",
    "永远不把巨大的 `[S, S]` 注意力分数矩阵写回 HBM，只把小块搬进 SRAM 用 Online Softmax 算完。",
    "FA-1/2 用 Tiling + Online Softmax 将显存从 O(S²) 压到 O(S)；FA-3 在 H100 利用 TMA + WGMMA 重叠搬运与计算；Decode 用 FlashDecoding (Split-KV)。",
    "Standard Attention HBM: O(S²)  ->  FlashAttention HBM: O(S)",
    [("IO-Aware", "访存感知算法", "以最小化慢速 HBM 读写为核心优化目标，而非单纯减 FLOPs。")],
    ["FlashAttention 是精确算法（仅浮点误差），提速完全来自减少 HBM 往返。"],
    ["Decode（q_len=1）长上下文不切 Split-KV，导致绝大多数 SM 空转。"],
    ["S=32768 单头 BF16 `[S, S]` 矩阵占多少 GiB？", "FlashAttention 的 FLOPs 比标准版少还是多？", "为什么 FA-3 在 H100 上收益显著大于老架构？"]),
47: _mk("互联拓扑与集合通信（NVLink / IB / NCCL busbw）",
    "多卡扩展效率的物理底线由拓扑决定：机内 NVLink，机间 IB/RoCE GPUDirect RDMA。",
    "Ring AllReduce 通信量 `2(N-1)/N × M`；用 `nccl-tests` 看 `busbw` 校验是否跑满物理峰值。",
    "busbw = algbw * 2 * (N - 1) / N  # N=8 时约为 algbw * 1.75",
    [("busbw", "总线带宽", "折算多步通信系数后的真实有效链路带宽。"), ("GPUDirect RDMA", "零拷贝跨机", "网卡直读远端 GPU 显存，绕过 CPU 内存拷贝。")],
    ["上线多卡集群必先跑 `nccl-tests` 与 `nvidia-smi topo -m`。"],
    ["误把 `algbw` 当物理带宽，或者忽视跨 NUMA 桥接降速。"],
    ["8 卡 H100 `algbw=200 GB/s` 时 `busbw` 是多少？", "为什么 TP 必须尽量锁在机内 NVLink？", "GPUDirect RDMA 省了哪两次拷贝？"]),
48: _mk("Tensor Parallelism（Megatron TP）与 Pipeline Parallelism",
    "TP 把每层竖着劈开降延迟，PP 把不同层横着接力跨节点扩容。",
    "TP 每层 2 次 AllReduce（Attention + FFN 出口）；PP 气泡率 `(p-1)/(m+p-1)`，用 1F1B 降激活显存。",
    "TP_comm/layer = 2 × AllReduce([B, S, H]) | PP_bubble ≈ (p-1)/(m+p-1)",
    [("Col/Row Parallel", "列切/行切配对", "消除 FFN/Attention 中间的多余同步通信。"), ("1F1B", "流水线调度", "稳态一前向一反向，压低激活显存峰值。")],
    ["推理低延迟看 TP（机内），显存跨机扩容看 PP。"],
    ["小模型显存够用却强开 TP=8，通信延迟压垮吞吐。"],
    ["70B 模型 80 层 B=1 Decode，160 次 AllReduce 同步地板大概多少 ms？", "PP p=4, m=4 vs m=32 气泡率各是多少？", "为何 PP 首尾两段常少分 1–2 层？"]),
49: _mk("Ring Attention 长上下文与 MoE 专家并行（EP）",
    "超长序列切给多卡环形传 KV（CP），超大规模稀疏专家分卡走 AllToAll（EP）。",
    "Causal Mask 需 Zigzag 负载均衡；MoE 核心链路为 Gate → Dispatch(AllToAll) → Grouped GEMM → Combine(AllToAll)。",
    "MoE: Gate Top-K -> AllToAll Dispatch -> Grouped GEMM -> AllToAll Combine",
    [("Zigzag 切分", "因果负载均衡", "避免负责长后缀的卡计算量远大于前段卡。"), ("Grouped GEMM", "分组矩阵乘", "一次 Launch 算完多专家不等长矩阵。")],
    ["长序列 CP 易隐藏通信；MoE EP 需严防热点专家拖慢全局。"],
    ["对 MoE 强开高 TP 而不开 EP，导致未激活专家空转。"],
    ["为什么 128k 序列下 Ring Attention 容易隐藏通信？", "热点专家占 40% 流量时有哪些均衡手段？", "CP 切分短序列为何反而变慢？"]),
50: _mk("Prefill-Decode 分离（PD 分离）架构与 KV 传输",
    "卡车（算力密集 Prefill）和小轿车（带宽密集 Decode）分走两条独立高速，互不拖累尾延迟。",
    "Prefill 池算完 KV 经 RDMA/NVLink 推给 Decode 池，两端可独立扩缩容与选不同 TP 度。",
    "P_Pool(高并发TP) --[KV Cache via RDMA/IB]--> D_Pool(低延迟Decode)",
    [("KV Transfer", "跨池传输", "PD 分离成败关键在于传输延迟是否远小于计算时间。")],
    ["大规模异构负载优先 PD 分离；中小规模优先单机 Chunked Prefill。"],
    ["没有高速 IB/RDMA 硬做跨机 PD 分离，TCP 传 KV 反成新瓶颈。"],
    ["估算 70B 16k 上下文单次 PD 传输 KV 的 GB 数及 400G 网络下限耗时。", "P/D 节点配比失衡会怎样？", "什么流量比例下 PD 分离最划算？"]),
51: _mk("通信-计算重叠（Overlap）与 NCCL 调优",
    "别让昂贵的 GPU 等网络：把通信拆进双微批（TBO）或独立流与计算并排跑。",
    "对比 Nsight Systems 时间线，结合 `NCCL_BUFFSIZE` 与拓扑亲和绑核，把多卡效率从 65% 提到 85%+。",
    "TBO: split batch -> (compute A || comm B) -> (comm A || compute B)",
    [("Two-Batch Overlap", "双批重叠", "两半微批交错计算与 AllReduce/AllToAll，隐藏网络等待。")],
    ["只有先在时间线上确认存在通信空洞，Overlap 调优才有效。"],
    ["多进程共用 GPU 未绑核导致严重抖动与长尾延迟。"],
    ["怎么在 Nsight Systems 里肉眼判断通信有没有重叠成功？", "拆成双微批是否总是比单大批更快？", "NCCL 超时排查先看哪 3 项日志？"]),
52: _mk("后训练与 RLVR/蒸馏 Infra（Rollout 瓶颈与 GRPO）",
    "在 DeepSeek-R1 范式的 RLVR 训练里，高吞吐采样（Rollout）往往吃掉 70%+ GPU 时间——推理引擎快慢直接决定强化学习成本。",
    "GRPO 用组内相对优势替代 Critic 网络；训练↔推理引擎需高频同步权重（广播/NCCL）并管理长思考 CoT 尾延迟。",
    "adv_i = (r_i - mean(r_group)) / (std(r_group) + 1e-6)",
    [("Rollout", "强化学习采样", "用当前策略模型批量生成推理轨迹供奖励器打分。"), ("Weight Sync", "权重热同步", "将训练步更新后的参数快速同步回 vLLM/SGLang 推理池。")],
    ["RLVR 时代训练 Infra 与推理 Infra 深度合流，长 CoT 尾请求是核心痛点。"],
    ["所有卡都配成训练框架，忽视采样引擎吞吐导致 GPU 严重饥饿。"],
    ["为什么长思维链（CoT）会放大 RLVR 同步采样批次的气泡？", "GRPO 相比 PPO 省了哪份显存？", "蒸馏小模型上线前怎么评估与教师模型的能力差距？"]),
})
# ── 阶段六（Day 53–60）：Rust 运行时 / 控制面与结业复盘 ────────────────────────
LESSONS.update({
53: _mk("Rust 异步推理网关（Tokio / Axum / SSE 反压）",
    "用 Rust 扛住万级并发 SSE 长连接与鉴权/限流/熔断，把零 GC 抖动和内存安全带进控制面。",
    "有界 channel 做背压；`tokio::select!` 监听客户端断开并立即向上游 GPU Worker 发 abort 释放 KV。",
    "tokio::select! { _ = drop_sig => abort_gpu(), msg = rx.recv() => sse(msg) }",
    [("Backpressure", "背压", "下游慢时限制上游生产速度，防止内存无限增长 OOM。"), ("Cancellation Safety", "取消安全", "客户端断连后异步任务安全退出且不泄漏连接/槽位。")],
    ["Rust 控制面 + GPU 数据面是目前生产级 LLM 平台的主流分层架构。"],
    ["用无界 channel 接慢客户端或直接在 async fn 里跑阻塞 CPU 代码。"],
    ["用户点击「停止生成」到 GPU 停算的完整取消链路怎么打通？", "无界 vs 有界队列在突发流量下的故障形态有何不同？", "SSE 流式网关为何要关掉缓冲？"]),
54: _mk("Prefix-Aware 路由（sgl-router 思路）与负载均衡",
    "传统 Round-Robin 把同一多轮对话乱打到不同机器，亲手毁掉 Prefix Caching；Prefix-Aware 路由让请求追着缓存跑。",
    "在网关维护轻量近似 Radix Tree，优先路由至前缀命中最高节点；超载时平滑溢出至最闲 Worker。",
    "target = hit_worker if hit_worker.q < threshold else least_loaded_worker",
    [("Load Threshold", "失衡阈值", "在缓存命中率与排队公平性之间自动切换的开关。")],
    ["网关与引擎层协同（Prefix-Aware Router + RadixAttention）可显著降低集群 TTFT。"],
    ["死绑热门租户导致单节点打满 100% 而其他卡闲置。"],
    ["对比 Round-Robin、Least-Loaded、Prefix-Aware 在多轮 Agent 下的表现。", "热门节点故障摘除时如何防止瞬时雪崩？", "为何网关侧只需维护近似前缀树？"]),
55: _mk("PyO3、candle 与 mistral.rs：Rust 运行时生态实战",
    "不止写网关，Rust 也能直接做无 GIL 高速分词（tokenizers）、轻量化推理（candle/mistral.rs）和 Python 扩展（PyO3）。",
    "高频 CPU 逻辑（分词/路由/JSON 校验）用 PyO3 暴露给 Python，或直接用 candle/mistral.rs 编译单二进制推理服务。",
    "use pyo3::prelude::*;  // 把热点 CPU 前/后处理无 GIL 下沉到 Rust",
    [("PyO3", "Rust↔Python 桥接", "几乎零拷贝暴露 Rust 高并发函数给 Python 调用。"), ("candle / mistral.rs", "Rust 推理框架", "摆脱重型 Python 环境依赖，适合边缘与轻量部署。")],
    ["用 Rust 吃掉 Python 生态里的 GIL/CPU 瓶颈与部署复杂性。"],
    ["跨语言边界高频传大张量引发多余拷贝。"],
    ["什么时候用 PyO3 渐进替换，什么时候直接用 mistral.rs 独立部署？", "5000 QPS 短文本分词为何首选 Rust `tokenizers`？", "如何评估单二进制部署的运维收益？"]),
56: _mk("Tokenizer 服务、多级优先级队列与 TPM 限流",
    "只按 QPS 限流遇到 10 个 64k Prompt 就会被打爆；生产限流必须按估算 Token（TPM）与优先级分层。",
    "拆分交互式（P0）、普通 API（P1）、离线批处理（P2）队列，结合 Token Bucket 限流。",
    "allow = bucket.take(estimated_input_tokens + max_output_tokens)",
    [("TPM / RPM", "令牌/请求配额", "比单纯 QPS 更真实反映 GPU 显存与算力消耗。")],
    ["隔离高低优先级流量，防止离线批任务把实时聊天 TTFT 拖崩。"],
    ["网关与 Worker 重复做两次完整长文本分词消耗 CPU。"],
    ["按 QPS 限流在长文本场景有什么致命漏洞？", "多租户混部时怎么防止单租户饿死其他租户？", "估算 token 准入时如何兼顾速度与准确度？"]),
57: _mk("Agentic 长工具调用、KV 调度与隔离沙箱",
    "Agent 调工具等待 5 秒期间若一直死占 GPU KV Cache，并发瞬间枯竭；同时工具代码必须在隔离沙箱运行。",
    "工具执行放独立微虚拟机/容器/Wasm 沙箱；GPU 侧配合 Session Affinity + Prefix Cache/KV Offload 复用历史。",
    "turn: llm_infer() -> [sandbox_exec(tool)] -> prefix_hit_resume()",
    [("Session Affinity", "会话亲和", "让同一多轮 Agent 轨迹持续落在同一推理节点复用缓存。"), ("Sandbox Isolation", "沙箱隔离", "防止工具脚本恶意代码或 CPU 飙升拖垮推理 Worker。")],
    ["把「推理」和「工具执行」解耦隔离，并用缓存亲和吸收工具等待空窗。"],
    ["在推理节点 CPU 同进程跑重型沙箱任务导致 ITL 抖动。"],
    ["20 轮工具调用每轮等 3 秒，最痛的是算力还是 KV 驻留？", "工具返回 30k 原始日志时网关应做什么保护？", "对比 Prefix Cache 自然淘汰与显式 CPU KV Offload。"]),
58: _mk("生产级可观测性、XID 故障与容灾降级 Runbook",
    "GPU 集群一定会坏卡、出慢节点、报 OOM。靠自动化活性探针与分层降级，而不是半夜靠人 SSH 救火。",
    "监控 XID（如 48/79/95）、ECC、NCCL 超时、ITL P99 与真实 Token 推进心跳；CUDA sticky error 必须重启容器。",
    "detect(XID / NCCL_timeout / stall) -> drain_worker -> restart_pod -> alert",
    [("Straggler", "慢节点", "因降频/散热/重传变慢但未宕机，会拖慢整个并行组。"), ("NVIDIA XID", "底层故障码", "通过 `dmesg` 捕获显存、掉卡、总线异常。")],
    ["健康检查必须验证真实推理活性，不能只查 HTTP `/health` 200。"],
    ["捕获 `illegal memory access` 后不重启进程继续接流量。"],
    ["为什么 CUDA sticky error 后必须销毁并重启 Worker？", "如何设计低成本的真活性探针？", "10 倍突发流量打满显存时的三级降级顺序是什么？"]),
59: _mk("Capstone 综合项目：端到端 Rust 网关 + 压测与 Roofline 报告",
    "把 58 天学到的核心模块串成一个可展示的工程作品：容量建模表 + 压测对比曲线 + Rust 路由网关 Demo。",
    "交付 3 件套：① 7B/70B Roofline & 显存预算脚本；② vLLM/SGLang 量化前后 Goodput 报告；③ Prefix-Aware Rust SSE 网关与 P99 压测数据。",
    "Deliverables: cap_model.py + bench_report.md + rust-prefix-gateway (Prometheus + SSE)",
    [("End-to-End 闭环", "系统级作品", "同时覆盖算力/显存建模、引擎调优与生产控制面。")],
    ["用实测数据验证「模型 → 引擎 → 网关」每一层的理论估算与优化收益。"],
    ["只交代码不交压测基准与瓶颈分析结论。"],
    ["你的 Rust 网关在 1000 并发 SSE 下增加了多少 ms P99 延迟？", "哪个优化带来最大的单位成本 Goodput 提升？", "如果流量翻 10 倍，下一步最先扩哪一层？"]),
60: _mk("Day 60 结业复盘：AI Systems 架构评审 Checklist",
    "走完 60 天，你已建立起从基础单位/Roofline、GPU 执行、推理引擎、量化、分布式到 Rust 控制面的完整工程体系。",
    "架构评审五问：① 瓶颈在哪（Roofline/ncu）？② 显存账算清没（GB/GiB+KV+碎片）？③ 量化与引擎匹配流量吗？④ 多节点拓扑与容灾有退路吗？⑤ 有无开环压测与 Goodput 告警？",
    "Analyze -> Quantify -> Fuse/Compress -> Scale -> Serve & Observe (60-day loop)",
    [("第一性原理评审", "工程直觉", "遇到任何新论文/框架，先问它省 FLOPs、省 HBM IO、省显存还是省通信。")],
    ["60 天完整闭环！保留这套 Checklist 用于日常架构评审与技术面试。"],
    ["陷入框架追新，跳过 Profile 与业务指标直接盲调。"],
    ["从零设计支持 10k 日活 Agent 的推理平台，画出核心分层与选型依据。", "对比 Day 01，你现在最能一眼看穿哪三个「神秘术语」？", "接下来 30 天你想在算子、引擎源码还是 Rust 控制面继续深潜？"]),
})
def _esc(s: str) -> str:
    return html.escape(str(s), quote=True)


def _glossary_table_html(glossary: list[tuple[str, str, str]]) -> str:
    rows = "".join(
        f"<tr><td class='cs-td-term'>{_esc(t)}</td><td class='cs-td-unit'>{_esc(u)}</td><td>{_esc(d)}</td></tr>"
        for t, u, d in glossary
    )
    return (
        "<div class='cs-card cs-glossary'>"
        "<div class='cs-card-title'>前置术语速查</div>"
        "<div class='cs-table-wrap'><table class='cs-table'>"
        "<thead><tr><th>术语</th><th>单位 / 量级</th><th>通俗含义与作用</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></div></div>"
    )


def _recap_box_html(day: int) -> str:
    if day <= 1:
        return ""
    prev_days = [d for d in (day - 2, day - 1) if d >= 1]
    blocks = []
    for pd in prev_days:
        pl = LESSONS[pd]
        pts = "".join(f"<li>{_esc(x)}</li>" for x in pl["recap_points"])
        blocks.append(f"<div class='cs-recap-day'><strong>Day {pd:02d} · {_esc(pl['topic'])}</strong><ul>{pts}</ul></div>")
    return f"<div class='cs-card cs-recap'><div class='cs-card-title'>前两日要点回顾</div>{''.join(blocks)}</div>"


def _refs_box_html(refs: list[tuple[str, str]]) -> str:
    links = "".join(
        f"<li><a href='{_esc(u)}' target='_blank' rel='noopener'>{_esc(lbl)} &rarr;</a></li>"
        for lbl, u in refs
    )
    return f"<div class='cs-card cs-refs'><div class='cs-card-title'>官方参考文档与论文</div><ul>{links}</ul></div>"


def _day01_deep_html() -> str:
    code = _esc("""# Day 01 实操：计算常见 LLM 在不同精度下的纯权重显存（区分 GB 与 GiB）
GB = 10**9
GiB = 1024**3

models = {
    "Qwen2.5-7B": 7.61e9,
    "Llama-3-8B": 8.03e9,
    "Llama-3-70B": 70.6e9,
}
dtypes = [
    ("FP32", 4.0),
    ("BF16 / FP16", 2.0),
    ("FP8 / INT8", 1.0),
    ("INT4 (纯权重)", 0.5),
]

for name, params in models.items():
    print(f"\\n=== {name} ({params/1e9:.2f}B 参数) ===")
    for dt_name, bpp in dtypes:
        raw_bytes = params * bpp
        print(f"  {dt_name:<14} | {raw_bytes/GB:6.2f} GB | {raw_bytes/GiB:6.2f} GiB")

# 预期输出参考（Llama-3-8B）:
#   FP32           |  32.12 GB |  29.91 GiB
#   BF16 / FP16    |  16.06 GB |  14.96 GiB
#   FP8 / INT8     |   8.03 GB |   7.48 GiB
#   INT4 (纯权重)   |   4.02 GB |   3.74 GiB""")
    return f"""
<h2 class='cs-h2'>1. 从零理解：CPU 与 GPU 的本质区别</h2>
<p class='cs-p'>刚接触 AI Systems 时，最容易困惑的问题是：「CPU 主频那么高，为什么大模型非要用 GPU？」</p>
<div class='cs-table-wrap'><table class='cs-table'>
<thead><tr><th>维度</th><th>CPU（中央处理器）</th><th>GPU（图形/并行处理器）</th></tr></thead>
<tbody>
<tr><td class='cs-td-term'>设计目标</td><td>优化单线程<strong>低延迟</strong></td><td>优化大规模并行<strong>高吞吐</strong></td></tr>
<tr><td class='cs-td-term'>核心构成</td><td>少量超强核心（复杂分支预测+大缓存）</td><td>上万个轻量算术核心（面积全给算力）</td></tr>
<tr><td class='cs-td-term'>类比</td><td>几名全能教授快速解难题</td><td>一万名工人同时批改选择题</td></tr>
<tr><td class='cs-td-term'>AI 里的角色</td><td>HTTP 网关、调度、Tokenizer、沙箱</td><td>矩阵乘、Attention、采样计算</td></tr>
</tbody></table></div>

<h2 class='cs-h2'>2. 一次 LLM 推理请求的完整链路</h2>
<div class='cs-callout'><strong>4 个阶段一眼看清：</strong><br/>
<strong>① Tokenization：</strong>把中文/英文字符串切成整数 Token ID 序列。<br/>
<strong>② Prefill（预填充）：</strong>一次并行吃下全部 Prompt，计算所有输入的初始状态与 KV Cache。典型<strong>算力密集（Compute-Bound）</strong>，直接决定首字延迟 <strong>TTFT</strong>。<br/>
<strong>③ Decode（解码）：</strong>每次只吐出 1 个新 Token，却必须反复读取整个模型权重和历史 KV Cache。典型<strong>带宽密集（Memory-Bound）</strong>，直接决定吐字速度 <strong>TPS / TPOT</strong>。<br/>
<strong>④ Sampling（采样）：</strong>把模型输出的词表分数（logits）经 Temperature / Top-p 变成概率，抽出下一个 Token ID 推回用户。</div>

<h2 class='cs-h2'>3. 核心计量单位与精度字节账本</h2>
<p class='cs-p'>算账前必须统一两套单位，否则 80 GB 显存很容易算错成 OOM：</p>
<div class='cs-table-wrap'><table class='cs-table'>
<thead><tr><th>精度格式</th><th>每参数字节数</th><th>1B 参数体积 (GB)</th><th>典型用途</th></tr></thead>
<tbody>
<tr><td class='cs-td-term'>FP32</td><td>4 B</td><td>4.00 GB</td><td>累加器、数值参考、敏感路由层</td></tr>
<tr><td class='cs-td-term'>BF16 / FP16</td><td>2 B</td><td>2.00 GB</td><td>默认训练与高质量推理</td></tr>
<tr><td class='cs-td-term'>FP8 / INT8</td><td>1 B</td><td>1.00 GB</td><td>高并发 Prefill/Decode 与 KV 量化</td></tr>
<tr><td class='cs-td-term'>INT4</td><td>0.5 B</td><td>0.50 GB</td><td>Weight-Only 单机/消费卡部署</td></tr>
</tbody></table></div>
<div class='cs-callout cs-callout-info'><strong>单位换算铁律：</strong><code>FLOPs</code> 是总计算量（次），<code>FLOPS</code> 是算力速率（次/秒）；<code>1 TB/s = 1000 GB/s</code>；<code>1 GiB = 1024³ B ≈ 1.074 GB</code>。标称 80 GB 的 H100 实际约 <strong>74.5 GiB</strong>。</div>

<h2 class='cs-h2'>4. 动手实操（Python 直接可跑）</h2>
<ol class='cs-steps'>
<li>本地打开终端（无需 GPU 即可运行），保存下方脚本为 <code>day01_mem.py</code> 并执行 <code>python3 day01_mem.py</code>。</li>
<li>对照输出结果，手算确认「Llama-3-70B 在 BF16 下为什么单张 80 GB 显卡装不下」。</li>
<li>试着加入一个新模型 <code>Qwen2.5-32B (32.8e9)</code>，计算它放进单张 24 GB RTX 4090（约 22.3 GiB）最低需要什么量化精度。</li>
</ol>
<pre class='cs-code'><code>{code}</code></pre>
"""
def _day02_deep_html() -> str:
    code = _esc("""# Day 02 实操：对比 H100 SXM5 vs RTX 4090 的 Roofline 脊点与常见算子算术强度
gpus = [
    ("H100 SXM5 (BF16 Dense)", 989.0, 3.35),   # TFLOPS, TB/s
    ("RTX 4090 (FP16 Dense)", 165.2, 1.008),
]
for name, tflops, bw_tbps in gpus:
    ridge = tflops / bw_tbps
    print(f"{name:<26} | 峰值 {tflops:6.1f} TFLOPS | 带宽 {bw_tbps:5.3f} TB/s | 脊点 ≈ {ridge:5.1f} FLOPs/B")

# 逐元素加法 c = a + b (BF16: 读a + 读b + 写c = 6 Bytes/elem, 1 FLOP/elem)
ai_add = 1.0 / (3 * 2)
print(f"\\nVector Add (BF16) AI = {ai_add:.3f} FLOPs/B  -> 远低于脊点，纯 Memory-Bound")

# 线性层 Y = XW (BF16, K=N=4096) 不同 M (Batch/Seq Token 数)
K = N = 4096
for M in [1, 16, 128, 256, 512, 2048]:
    flops = 2 * M * K * N
    bytes_rw = 2 * (M * K + K * N + M * N)
    ai = flops / bytes_rw
    print(f"Linear M={M:<4} | AI={ai:6.1f} FLOPs/B | H100:{'Compute' if ai>=295 else 'Memory':<7} | 4090:{'Compute' if ai>=164 else 'Memory'}")""")
    return f"""
<h2 class='cs-h2'>1. GPU 存储金字塔（快 100 倍的代价是小 1000 倍）</h2>
<div class='cs-table-wrap'><table class='cs-table'>
<thead><tr><th>层级</th><th>典型容量</th><th>典型延迟</th><th>工程意义</th></tr></thead>
<tbody>
<tr><td class='cs-td-term'>Register</td><td>~256 KB / SM</td><td>~1 cycle</td><td>线程私有变量，溢出则暴跌</td></tr>
<tr><td class='cs-td-term'>SRAM / Shared Mem</td><td>~228 KB / SM (H100)</td><td>~20–30 cycles</td><td>算子融合与 FlashAttention 舞台</td></tr>
<tr><td class='cs-td-term'>L2 Cache</td><td>50 MB (H100) / 72 MB (4090)</td><td>~200 cycles</td><td>跨 SM 数据共享缓冲</td></tr>
<tr><td class='cs-td-term'>HBM / VRAM</td><td>80 GB (H100) / 24 GB (4090)</td><td>~400–600 cycles</td><td>权重与 KV Cache 主战场</td></tr>
<tr><td class='cs-td-term'>PCIe / NVLink</td><td>跨卡 / 主机</td><td>数 μs</td><td>多卡并行与模型加载瓶颈</td></tr>
</tbody></table></div>

<h2 class='cs-h2'>2. Roofline 模型与 H100 vs 4090 真实脊点</h2>
<p class='cs-p'><strong>算术强度 (AI) = 总 FLOPs ÷ 显存搬运总 Bytes</strong>。硬件屋脊点（Ridge Point）= <strong>峰值算力 ÷ 显存带宽</strong>：</p>
<div class='cs-table-wrap'><table class='cs-table'>
<thead><tr><th>GPU 型号</th><th>Dense 算力</th><th>显存带宽</th><th>理论脊点 (AI)</th></tr></thead>
<tbody>
<tr><td class='cs-td-term'>H100 SXM5 (BF16)</td><td>989 TFLOPS</td><td>3.35 TB/s</td><td><strong>≈ 295 FLOPs/B</strong></td></tr>
<tr><td class='cs-td-term'>RTX 4090 (FP16)</td><td>165.2 TFLOPS</td><td>1.008 TB/s</td><td><strong>≈ 164 FLOPs/B</strong></td></tr>
</tbody></table></div>
<pre class='cs-code'><code>{code}</code></pre>
"""


def _day03_deep_html() -> str:
    code = _esc("""# Day 03 实操：用 PyTorch 体验连续访存 vs 跨步访存（Memory Coalescing）差距
import torch

def bench_sum(x, warmup=10, iters=50):
    for _ in range(warmup):
        _ = x.sum(dim=-1)
    torch.cuda.synchronize()
    s, e = torch.cuda.Event(True), torch.cuda.Event(True)
    s.record()
    for _ in range(iters):
        _ = x.sum(dim=-1)
    e.record()
    torch.cuda.synchronize()
    return s.elapsed_time(e) / iters

if torch.cuda.is_available():
    x = torch.randn(4096, 4096, device="cuda", dtype=torch.bfloat16)
    t_row = bench_sum(x)       # 行连续 -> 合并访存
    t_col = bench_sum(x.T)     # 列视图跨步 -> 非合并访存
    print(f"Row-contiguous: {t_row:.3f} ms | Transposed view: {t_col:.3f} ms | Ratio: {t_col/t_row:.2f}x")
else:
    print("无 CUDA 设备时也可心算 Warp 浪费:")
    for bs in [100, 128, 256]:
        warps = (bs + 31) // 32
        print(f"block_size={bs} -> {warps} warps ({warps*32} slots, idle={warps*32-bs})")""")
    return f"""
<h2 class='cs-h2'>1. 硬件与软件两套层级一一对应</h2>
<div class='cs-table-wrap'><table class='cs-table'>
<thead><tr><th>层级</th><th>角色与数量</th><th>关键约束</th></tr></thead>
<tbody>
<tr><td class='cs-td-term'>Thread</td><td>单个执行流</td><td>拥有私有寄存器</td></tr>
<tr><td class='cs-td-term'>Warp (32 Threads)</td><td>SM 调度最小硬件单位</td><td>SIMT 锁步执行，遇分支发散串行化</td></tr>
<tr><td class='cs-td-term'>Block (CTA)</td><td>线程块，调度至单个 SM</td><td>可共享 Shared Memory 与 <code>__syncthreads()</code></td></tr>
<tr><td class='cs-td-term'>Grid</td><td>一次 Kernel 启动全部 Block</td><td>跨 SM 并行，默认无全局同步</td></tr>
</tbody></table></div>
<div class='cs-callout cs-callout-warn'><strong>三个最容易踩的性能坑：</strong><br/>
1. <code>block_size</code> 非 32 倍数（如 100）会分配 4 个 Warp，空转 28 个槽位。<br/>
2. 同 Warp 内走不同 <code>if/else</code> 分支触发 <strong>Warp Divergence</strong>，吞吐减半。<br/>
3. 相邻线程跨步读内存破坏 <strong>Memory Coalescing</strong>，浪费 128B 缓存行事务。</div>
<h2 class='cs-h2'>2. 实测脚本（PyTorch CUDA）</h2>
<pre class='cs-code'><code>{code}</code></pre>
"""
def _render_lesson_rich_html(lesson: dict[str, Any], cycle: int) -> str:
    day = lesson["day"]
    recap_html = _recap_box_html(day)
    glossary_html = _glossary_table_html(lesson["glossary"])
    if day == 1:
        main_html = _day01_deep_html()
    elif day == 2:
        main_html = _day02_deep_html()
    elif day == 3:
        main_html = _day03_deep_html()
    else:
        main_html = (
            f"<h2 class='cs-h2'>1. 直觉理解</h2><p class='cs-p'>{_esc(lesson['intuition'])}</p>"
            f"<h2 class='cs-h2'>2. 核心机制与定量公式</h2><p class='cs-p'>{_esc(lesson['mechanism'])}</p>"
            f"<pre class='cs-code'><code>{_esc(lesson['snippet'])}</code></pre>"
        )
    pit_items = "".join(f"<li>{_esc(x)}</li>" for x in lesson["pitfalls"])
    pit_html = (
        f"<div class='cs-card cs-pitfalls'><div class='cs-card-title'>常见误区与踩坑</div><ul>{pit_items}</ul></div>"
        if pit_items else ""
    )
    q_items = "".join(f"<li>{_esc(q)}</li>" for q in lesson["questions"])
    q_html = f"<div class='cs-card cs-questions'><div class='cs-card-title'>自检问题</div><ol>{q_items}</ol></div>"
    refs_html = _refs_box_html(lesson["refs"])
    schedule_note = (
        "<div class='cs-schedule-note'>更新节奏：新闻每 6 小时刷新；课程独立于新闻，每天仅在 06:00 PT（北京时间 22:00）解锁 1 节。"
        "没空学习时可通过 <code>course_progress.json</code> 的 <code>paused</code> 字段暂停顺延。</div>"
    )
    return (
        f"<div class='cs-course-body'>"
        f"{recap_html}{glossary_html}{main_html}{pit_html}{q_html}{refs_html}{schedule_note}"
        f"</div>"
    )


def _load_progress(path: Path = PROGRESS_FILE) -> dict[str, Any]:
    if not path.exists():
        return {"next_day": 1, "cycle": 1, "paused": False, "advance_on_next_run": True, "completed_days": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {"next_day": 1, "cycle": 1, "paused": False, "advance_on_next_run": True, "completed_days": []}


def _save_progress(data: dict[str, Any], path: Path = PROGRESS_FILE) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _get_lesson(day: int) -> dict[str, Any]:
    day = max(1, min(TOTAL_DAYS, int(day)))
    st_info = STAGE_DEFS[0]
    for st in STAGE_DEFS:
        lo, hi = st["range"]
        if lo <= day <= hi:
            st_info = st
            break
    raw = LESSONS[day]
    return {
        "day": day, "week": (day - 1) // 7 + 1, "stage": st_info["stage"],
        "stage_name": st_info["name"], "topic": raw["topic"], "intuition": raw["intuition"],
        "mechanism": raw["mechanism"], "snippet": raw["snippet"], "glossary": raw["glossary"],
        "recap_points": raw["recap_points"], "pitfalls": raw["pitfalls"],
        "questions": raw["questions"], "refs": st_info["refs"],
    }


def _build_recap_text_lines(day: int) -> list[str]:
    if day <= 1:
        return []
    out: list[str] = []
    for pd in (day - 2, day - 1):
        if pd >= 1:
            pl = LESSONS[pd]
            out.append(f"Day {pd:02d} {pl['topic']}：" + "；".join(pl["recap_points"][:2]))
    return out
def _build_item_dict(lesson: dict[str, Any], cycle: int, now: dt.datetime) -> dict[str, Any]:
    day = lesson["day"]
    summary_cn = f"阶段{lesson['stage']}「{lesson['stage_name']}」· {lesson['intuition']}"
    title_cn = f"Day {day:02d}/{TOTAL_DAYS} · {lesson['topic']}"
    recap_lines = _build_recap_text_lines(day)
    body_paras = [f"【学习定位】阶段 {lesson['stage']}（{lesson['stage_name']}）· Day {day}/{TOTAL_DAYS}（第 {cycle} 轮）"]
    if recap_lines:
        body_paras.append("【前两日要点回顾】" + " | ".join(recap_lines))
    body_paras.extend([
        "【前置术语速查】" + "；".join(f"{t}（{u}）：{d}" for t, u, d in lesson["glossary"][:5]),
        f"【直觉理解】{lesson['intuition']}",
        f"【核心机制与公式】{lesson['mechanism']}",
        f"【实操 / 心算式】{lesson['snippet']}",
    ])
    for idx, q in enumerate(lesson["questions"], 1):
        body_paras.append(f"【自检问题 {idx}】{q}")
    body_paras.append("【更新节奏】每 6 小时（08:17 / 14:17 / 20:17 / 02:17 北京时间）；课程每日仅推进 1 节；没空学习时可设 defer_course=true 顺延。")
    return {
        "title": title_cn, "summary": summary_cn,
        "url": f"https://uuei.github.io/qq-news-digest/course.html#item-course-day-{day:02d}",
        "source": f"AI 系统课程 · S{lesson['stage']}D{day:02d}", "region": "intl", "img": "",
        "pub_ts": now.timestamp(), "score": 999.0, "paywalled": False,
        "fp": f"course-day-{day:02d}", "course_day": day, "course_cycle": cycle,
        "course_total_days": TOTAL_DAYS, "course_recap": recap_lines,
        "course_glossary": [f"{t}（{u}）" for t, u, _ in lesson["glossary"][:6]],
        "body_paras": body_paras, "body_html_rich": _render_lesson_rich_html(lesson, cycle),
        "skip_web_fetch": True, "has_full_text": True, "body_paywalled": False,
        "tech_meta": [
            ("进度", f"Day {day} / {TOTAL_DAYS}（第 {cycle} 轮）"),
            ("阶段", f"阶段 {lesson['stage']} · {lesson['stage_name']}"),
            ("公式/速查", lesson["snippet"]),
        ],
        "extra_links": [],
    }


def build_course_section(
    now: dt.datetime, advance: bool = True, defer: bool = False, progress_path: Path = PROGRESS_FILE,
) -> tuple[dict[str, Any], dict[str, Any]]:
    prog = _load_progress(progress_path)
    day = int(prog.get("next_day", 1) or 1)
    cycle = int(prog.get("cycle", 1) or 1)
    if day < 1 or day > TOTAL_DAYS:
        day = 1
    today_str = now.strftime("%Y-%m-%d")
    last_adv_date = str(prog.get("last_advance_date", "") or "")
    already_advanced_today = (last_adv_date == today_str)
    within_20h_lock = False
    last_ts_raw = str(prog.get("last_advance_ts", "") or prog.get("last_run_at", "") or "").replace(" CST", "").strip()
    if last_ts_raw:
        try:
            last_dt = dt.datetime.strptime(last_ts_raw, "%Y-%m-%d %H:%M:%S")
            now_naive = now.replace(tzinfo=None)
            elapsed_hours = (now_naive - last_dt).total_seconds() / 3600.0
            if 0 <= elapsed_hours < 20.0:
                within_20h_lock = True
        except ValueError:
            pass
    paused = bool(prog.get("paused", False))
    adv_flag = bool(prog.get("advance_on_next_run", True))
    should_advance = bool(
        advance and (not defer) and (not paused) and adv_flag
        and (not already_advanced_today) and (not within_20h_lock)
    )
    lesson = _get_lesson(day)
    item = _build_item_dict(lesson, cycle, now)
    if should_advance:
        completed = list(prog.get("completed_days", []))
        tag = f"C{cycle}-D{day}"
        if tag not in completed:
            completed.append(tag)
        nxt_d, nxt_c = (1, cycle + 1) if day >= TOTAL_DAYS else (day + 1, cycle)
        _save_progress({
            "next_day": nxt_d, "cycle": nxt_c, "last_day_sent": day,
            "last_topic": lesson["topic"], "last_run_at": now.strftime("%Y-%m-%d %H:%M:%S CST"),
            "last_advance_date": today_str,
            "last_advance_ts": now.strftime("%Y-%m-%d %H:%M:%S CST"),
            "paused": False, "advance_on_next_run": True, "completed_days": completed[-180:],
        }, progress_path)
    elif defer:
        prog.update({
            "next_day": day, "cycle": cycle,
            "deferred_at": now.strftime("%Y-%m-%d %H:%M:%S CST"),
            "last_topic": lesson["topic"], "paused": paused, "advance_on_next_run": adv_flag,
        })
        _save_progress(prog, progress_path)
    section: dict[str, Any] = {
        "key": "ai_systems_course", "title": "AI 系统课程",
        "accent": "#0D9488", "accent_bg": "#F0FDFA",
        "title_color": "#115E59", "meta_color": "#0F766E",
        "detail_limit": 1, "items": [item],
    }
    return section, lesson


def build_course_item(day: int, cycle: int, now: dt.datetime) -> dict[str, Any]:
    return _build_item_dict(_get_lesson(day), cycle, now)


def get_course_catalog(current_day: int) -> list[dict[str, Any]]:
    out = []
    for st in STAGE_DEFS:
        lo, hi = st["range"]
        days = []
        for d in range(lo, hi + 1):
            raw = LESSONS[d]
            status = "today" if d == current_day else ("done" if d < current_day else "upcoming")
            days.append({
                "day": d, "week": (d - 1) // 7 + 1, "slug": f"course-day-{d:02d}",
                "topic": raw["topic"], "intuition": raw["intuition"], "status": status,
            })
        out.append({"stage": st["stage"], "name": st["name"], "range": f"Day {lo:02d}–{hi:02d}", "days": days})
    return out

def advance_daily_progress(now: dt.datetime, progress_path: Path = PROGRESS_FILE) -> tuple[bool, dict[str, Any]]:
    """Dedicated once-per-day course unlock with same-day + 20h cross-midnight lock."""
    prog = _load_progress(progress_path)
    day = int(prog.get("next_day", 1) or 1)
    cycle = int(prog.get("cycle", 1) or 1)
    if day < 1 or day > TOTAL_DAYS:
        day = 1
    if bool(prog.get("paused", False)) or not bool(prog.get("advance_on_next_run", True)):
        return False, prog

    today_str = now.strftime("%Y-%m-%d")
    if str(prog.get("last_advance_date", "") or "") == today_str:
        return False, prog

    last_ts_raw = str(prog.get("last_advance_ts", "") or prog.get("last_run_at", "") or "").replace(" CST", "").strip()
    if last_ts_raw:
        try:
            last_dt = dt.datetime.strptime(last_ts_raw, "%Y-%m-%d %H:%M:%S")
            now_naive = now.replace(tzinfo=None)
            elapsed_hours = (now_naive - last_dt).total_seconds() / 3600.0
            if 0 <= elapsed_hours < 20.0:
                return False, prog
        except ValueError:
            pass

    lesson = _get_lesson(day)
    completed = list(prog.get("completed_days", []))
    tag = f"C{cycle}-D{day}"
    if tag not in completed:
        completed.append(tag)
    nxt_d, nxt_c = (1, cycle + 1) if day >= TOTAL_DAYS else (day + 1, cycle)
    new_prog = {
        "next_day": nxt_d,
        "cycle": nxt_c,
        "last_day_sent": day,
        "last_topic": lesson["topic"],
        "last_run_at": now.strftime("%Y-%m-%d %H:%M:%S CST"),
        "last_advance_date": today_str,
        "last_advance_ts": now.strftime("%Y-%m-%d %H:%M:%S CST"),
        "paused": False,
        "advance_on_next_run": True,
        "completed_days": completed[-180:],
    }
    _save_progress(new_prog, progress_path)
    return True, new_prog


if __name__ == "__main__":
    import argparse as _argparse
    from zoneinfo import ZoneInfo as _ZoneInfo

    ap = _argparse.ArgumentParser(description="AI Systems daily course progress manager")
    ap.add_argument("--advance-daily", action="store_true", help="Advance course by 1 day if not already unlocked today")
    ns = ap.parse_args()
    if ns.advance_daily:
        now_cst = dt.datetime.now(_ZoneInfo("Asia/Shanghai"))
        advanced, state = advance_daily_progress(now_cst)
        if advanced:
            print(f"[INFO] 每日课程已解锁下一节: Day {state['next_day']:02d}/{TOTAL_DAYS} (已完成至 Day {state['last_day_sent']:02d})")
        else:
            print(f"[INFO] 今日课程已锁或已暂停，保持 Day {int(state.get('next_day', 1)):02d}/{TOTAL_DAYS} 不变。")

