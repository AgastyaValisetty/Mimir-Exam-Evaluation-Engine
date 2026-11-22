#!/usr/bin/env bash
# ─── High-Performance LLM Server Starter (Auto-detects 1x, 2x, or 4x GPUs) ───────────
# - 4+ GPUs (e.g. 4x A100 / 4x H200):
#     GPU 0,1 -> Qwen3-VL (Port 8080, TP=2, 0.95 VRAM)
#     GPU 2,3 -> Gemma-4-31B (Port 8000, TP=2, 0.95 VRAM)
# - 2 GPUs (e.g. 2x H200 / 2x A100):
#     GPU 0 -> Qwen3-VL (Port 8080, TP=1, 0.95 VRAM)
#     GPU 1 -> Gemma-4-31B (Port 8000, TP=1, 0.95 VRAM)
# - 1 GPU (e.g. 1x H200):
#     GPU 0 -> Both models with 45% VRAM split each (~64GB each)
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="${SCRIPT_DIR}/logs"
mkdir -p "${LOG_DIR}"

echo "============================================================"
echo "  Checking GPU Hardware on this Server..."
echo "============================================================"

if command -v nvidia-smi &>/dev/null; then
    nvidia-smi --query-gpu=index,name,memory.total --format=csv,noheader
    NUM_GPUS=$(nvidia-smi --query-gpu=name --format=csv,noheader | wc -l)
else
    NUM_GPUS=1
    echo "⚠️  nvidia-smi not found. Assuming 1 GPU."
fi

echo "  Detected: ${NUM_GPUS} GPU(s)"
echo "============================================================"

if [ "${NUM_GPUS}" -ge 4 ]; then
    echo "🚀 4+ GPUs Detected! Tensor Parallelism (TP=2) Enabled:"
    echo "   GPUs 0,1 -> Qwen3-VL (Port 8080, TP=2)"
    echo "   GPUs 2,3 -> Gemma-4-31B (Port 8000, TP=2)"

    # GPUs 0,1: Qwen on Port 8080
    if ss -tuln 2>/dev/null | grep -q ":8080 " || netstat -tuln 2>/dev/null | grep -q ":8080 "; then
        echo "⚠️  Port 8080 is already in use. Skipping Qwen startup."
    else
        echo "🔥 Starting Qwen on GPUs 0,1 (Port 8080, TP=2)..."
        nohup env CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0,1 vllm serve Qwen/Qwen3-VL-30B-A3B-Instruct \
            --port 8080 \
            --tensor-parallel-size 2 \
            --max-model-len 32768 \
            --gpu-memory-utilization 0.95 \
            --max-num-batched-tokens 16384 \
            --limit-mm-per-prompt '{"image": 5, "video": 0}' \
            --enable-prefix-caching \
            --trust-remote-code \
            > "${LOG_DIR}/qwen.log" 2>&1 &
        echo "    ✅ Qwen running on GPUs 0,1 (logs: logs/qwen.log)"
    fi

    # GPUs 2,3: Gemma on Port 8000
    if ss -tuln 2>/dev/null | grep -q ":8000 " || netstat -tuln 2>/dev/null | grep -q ":8000 "; then
        echo "⚠️  Port 8000 is already in use. Skipping Gemma startup."
    else
        echo "🔥 Starting Gemma on GPUs 2,3 (Port 8000, TP=2)..."
        nohup env CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=2,3 vllm serve google/gemma-4-31B-it \
            --port 8000 \
            --tensor-parallel-size 2 \
            --max-model-len 32768 \
            --gpu-memory-utilization 0.95 \
            --max-num-batched-tokens 16384 \
            --enable-prefix-caching \
            --trust-remote-code \
            > "${LOG_DIR}/gemma.log" 2>&1 &
        echo "    ✅ Gemma running on GPUs 2,3 (logs: logs/gemma.log)"
    fi

elif [ "${NUM_GPUS}" -ge 2 ]; then
    echo "🚀 2 GPUs Detected! Dedicating 1 full GPU per model (0.95 VRAM each):"
    echo "   GPU 0 -> Qwen3-VL (Port 8080)"
    echo "   GPU 1 -> Gemma-4-31B (Port 8000)"

    # GPU 0: Qwen on Port 8080
    if ss -tuln 2>/dev/null | grep -q ":8080 " || netstat -tuln 2>/dev/null | grep -q ":8080 "; then
        echo "⚠️  Port 8080 is already in use. Skipping Qwen startup."
    else
        echo "🔥 Starting Qwen on GPU 0 (Port 8080)..."
        nohup env CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 vllm serve Qwen/Qwen3-VL-30B-A3B-Instruct \
            --port 8080 \
            --tensor-parallel-size 1 \
            --max-model-len 32768 \
            --gpu-memory-utilization 0.95 \
            --max-num-batched-tokens 16384 \
            --limit-mm-per-prompt '{"image": 5, "video": 0}' \
            --enable-prefix-caching \
            --trust-remote-code \
            > "${LOG_DIR}/qwen.log" 2>&1 &
        echo "    ✅ Qwen running on GPU 0 (logs: logs/qwen.log)"
    fi

    # GPU 1: Gemma on Port 8000
    if ss -tuln 2>/dev/null | grep -q ":8000 " || netstat -tuln 2>/dev/null | grep -q ":8000 "; then
        echo "⚠️  Port 8000 is already in use. Skipping Gemma startup."
    else
        echo "🔥 Starting Gemma on GPU 1 (Port 8000)..."
        nohup env CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=1 vllm serve google/gemma-4-31B-it \
            --port 8000 \
            --tensor-parallel-size 1 \
            --max-model-len 32768 \
            --gpu-memory-utilization 0.95 \
            --max-num-batched-tokens 16384 \
            --enable-prefix-caching \
            --trust-remote-code \
            > "${LOG_DIR}/gemma.log" 2>&1 &
        echo "    ✅ Gemma running on GPU 1 (logs: logs/gemma.log)"
    fi

else
    echo "⚠️  Only 1 GPU detected on this instance (GPU 0)."
    echo "   Running both models on GPU 0 with 45% VRAM split each (~64GB each)."

    # Qwen on GPU 0 (Port 8080)
    if ss -tuln 2>/dev/null | grep -q ":8080 " || netstat -tuln 2>/dev/null | grep -q ":8080 "; then
        echo "⚠️  Port 8080 is already in use. Skipping Qwen startup."
    else
        echo "🔥 Starting Qwen on GPU 0 (Port 8080, 45% VRAM)..."
        nohup env CUDA_VISIBLE_DEVICES=0 vllm serve Qwen/Qwen3-VL-30B-A3B-Instruct \
            --port 8080 \
            --tensor-parallel-size 1 \
            --max-model-len 8192 \
            --gpu-memory-utilization 0.45 \
            --max-num-batched-tokens 8192 \
            --limit-mm-per-prompt '{"image": 1, "video": 0}' \
            --enable-prefix-caching \
            --trust-remote-code \
            > "${LOG_DIR}/qwen.log" 2>&1 &
        echo "    ✅ Qwen running (logs: logs/qwen.log)"
    fi

    # Gemma on GPU 0 (Port 8000)
    if ss -tuln 2>/dev/null | grep -q ":8000 " || netstat -tuln 2>/dev/null | grep -q ":8000 "; then
        echo "⚠️  Port 8000 is already in use. Skipping Gemma startup."
    else
        echo "🔥 Starting Gemma on GPU 0 (Port 8000, 45% VRAM)..."
        nohup env CUDA_VISIBLE_DEVICES=0 vllm serve google/gemma-4-31B-it \
            --port 8000 \
            --tensor-parallel-size 1 \
            --max-model-len 8192 \
            --gpu-memory-utilization 0.45 \
            --max-num-batched-tokens 8192 \
            --enable-prefix-caching \
            --trust-remote-code \
            > "${LOG_DIR}/gemma.log" 2>&1 &
        echo "    ✅ Gemma running (logs: logs/gemma.log)"
    fi
fi

echo ""
echo "============================================================"
echo "  Models launched in background!"
echo "  Monitor logs with:"
echo "    tail -f logs/qwen.log"
echo "    tail -f logs/gemma.log"
echo "============================================================"
