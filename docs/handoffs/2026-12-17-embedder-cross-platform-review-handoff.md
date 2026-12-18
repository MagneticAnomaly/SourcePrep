# Handoff for review: cross-platform embedder execution, CoreML/CUDA INT8 gating, and Ollama batching

For: an external reviewer who has not seen the session that produced this analysis. Read it as the author's account and check every claim against the codebase.
Date: 2026-12-17
Repository: `/Volumes/4TB-BAD/HumanAI/CoDRAG` (SourcePrep, branch `main`, inspected at `5384140d`)
Status: investigation and design proposal only; no source or test edits have been made.
Upstream trigger: `/Volumes/Thunderbolt/AI/epistemologie/HANDOFF-TO-SOURCEPREP-EMBEDDER-COREML-OLLAMA-METAL-2026-12-17.md`

Primary files in scope:
* `src/prep/core/embedder.py` (`KNOWN_OLLAMA_MODELS` L53-93, `OllamaEmbedder` L117-407, `_detect_onnx_providers` L409-445, `_apply_phase139_provider_opts` L468-524, `_PHASE139_BATCH_SIZES` L534-539, `NativeEmbedder` L701-1206)
* `src/prep/services/embedder_factory.py` (resolution priority and process-wide singleton cache, L1-321)
* `src/prep/core/embedding_coalescer.py` (`CoalescingEmbedder`, `resolve_default_concurrency` L69-83)
* `pyproject.toml` (base deps L44-46, `gpu-cuda` L84-86, `gpu-directml` L87-89, `headless` L90-104)
* `.github/workflows/phase139-embedder-smoke.yml` (`ubuntu-latest` and `windows-latest` smoke matrix)
* `tests/test_phase139_embedder_memory.py`, `tests/test_phase139_pr2_batching.py`, `tests/test_embedder_factory.py`
* Historical records: `docs/Phase28_ContextWindowResearch/EMBEDDING_MODEL_RESEARCH.md`, `docs/Phase33_embed-tests/README.md`, `docs/Phase139_EmbedderMemoryHardening/RESEARCH.md`, `docs/Phase139_EmbedderMemoryHardening/RESULTS.md`

## What you are asked to review

In order of impact:

1. Whether skipping `CoreMLExecutionProvider` and `CUDAExecutionProvider` for dynamic-INT8 ONNX models (`model_quantized.onnx`, `model_int8.onnx`, `model_uint8.onnx`) is the right default rule, and whether `DmlExecutionProvider` on Windows should also be gated off or kept enabled with mandatory `ORT_SEQUENTIAL` and `enable_mem_pattern=False`.
2. Whether CPU thread auto-sizing (`min(8, max(1, physical_cores))` with a `PREP_EMBED_CPU_THREADS` override) has edge cases on Windows or Linux, including Linux containers under cgroup CPU quotas, hyperthreaded hosts, NUMA servers, low-core laptops, and concurrent pipeline workers.
3. Whether `OllamaEmbedder.embed_batch()` array batching (`"input": [...]` to `POST /api/embed`) and a persistent `requests.Session()` introduce thread-safety or error-handling gaps. A singleton `OllamaEmbedder` from `embedder_factory.py` can receive up to four concurrent `asyncio.to_thread` dispatches via `CoalescingEmbedder` (`src/prep/core/embedding_coalescer.py:33, 69-83`), so `requests.Session()` concurrency, partial batch failures, context-length overflow isolation, `num_ctx` handling, and the Ollama `< 0.4` `/api/embeddings` fallback all need review.
4. Whether Phase 139 memory invariants stay intact: singleton cache, token-budget batching (`PREP_EMBED_MAX_BATCH_TOKENS=8192`), `memory_guard` shrink-on-trip, idle release, and `PREP_EMBED_LEGACY=1` rollback. Specifically, verify whether `enable_mem_pattern=False` and `execution_mode=ORT_SEQUENTIAL` must stay forced for `DmlExecutionProvider` even when `PREP_EMBED_LEGACY=1` is set.
5. Whether `NativeEmbedder` should skip 128-token bucket padding for single-item queries on `CPUExecutionProvider` (measured at 6.1 ms unpadded vs 25.8 ms padded), given the ~0.98 cross-bucket cosine variance documented in `docs/Phase139_EmbedderMemoryHardening/RESULTS.md:60-67`.
6. Whether `onnx/model_fp16.onnx` (273.9 MB) is worth supporting as a separate native GPU tier (`native:nomic-embed-text-v1.5:fp16`) for `gpu-cuda`, `CoreML`, and `gpu-directml`, or whether Ollama should remain the recommended GPU embedding path on macOS, Windows, and Linux to avoid Python GPU wheel/driver issues and in-process memory retention.
7. Whether the Windows and Linux CI plan in `.github/workflows/phase139-embedder-smoke.yml` catches real regressions, including adding `tests/test_phase139_pr2_batching.py` (which is omitted from that workflow today).

## How the earlier assumption formed

Reconciling the February 2026 and May 2026 records explains why SourcePrep treats CPU ONNX as faster than Ollama:

* In February 2026 (`docs/Phase28_ContextWindowResearch/EMBEDDING_MODEL_RESEARCH.md:312-370` and `docs/Phase33_embed-tests/README.md:19-36`), benchmarks compared single-query p50 latency. `nomic-embed-text-v1.5` ONNX measured 6.2-7.1 ms per query against Ollama `nomic-embed-text` at 20-22 ms (1-by-1 HTTP), `nomic-embed-text-v2-moe` at 97.2 ms, and `nomic-embed-code` (7B) at 122-179 ms.
* Even in that February table (`EMBEDDING_MODEL_RESEARCH.md:317-318`), a 20-chunk index build took 0.7 s on Ollama `nomic-embed-text` vs 2.9 s on ONNX, but the model selection prioritized single-query latency, retrieval metrics, and zero external dependencies.
* In May 2026 (`docs/Phase139_EmbedderMemoryHardening/RESULTS.md:151-154, 171-176`), the ONNX Runtime capability log showed CoreML supported only 96 of 1,422 nodes in `model_quantized.onnx`. Measuring a clean CPU-only baseline was deferred to a PR 3 follow-up and never executed.
* Phase 139 also added `[128, 256, 512, 1024]` fixed-bucket padding (`src/prep/core/embedder.py:590, 972-980`) to prevent CoreML shape recompilations, which increased single-query latency on both CoreML and CPU.

## Live measurements on macOS Apple Silicon

Environment: macOS Apple Silicon, `.venv/bin/python`, `onnxruntime 1.24.3`, cached `onnx/model_quantized.onnx` (137.3 MB dynamic INT8), and local Ollama `nomic-embed-text:latest` (F16 Metal, `GET /api/ps` empty before the run, unloaded with `keep_alive="0"` at the end of the run).

Exact ORT warning emitted on CoreML session creation:

```text
[W:onnxruntime:, coreml_execution_provider.cc:113 GetCapability] CoreMLExecutionProvider::GetCapability, number of partitions supported by CoreML: 60 number of nodes in the graph: 1422 number of nodes supported by CoreML: 96
```

Only 96 of 1,422 nodes (6.8%) run on CoreML, split across 60 partitions with CPU-to-CoreML tensor round-trips per forward pass.

| Backend / config | Load | Query (16 tok) | Query (128 tok) | Batch `16x128` | Batch `16x256` | Notes |
|---|---:|---:|---:|---:|---:|---|
| `NativeEmbedder` INT8 + `CoreML CPUAndGPU` (default) | 2.88 s | 14.0 ms | 59.4 ms | 21.5 ch/s (745 ms) | 11.6 ch/s (1,382 ms) | Retains CoreML memory until process exit (`ORT #26831`) |
| `NativeEmbedder` INT8 + `CPU_4t` (no arena, fallback) | 0.18 s | 7.2 ms | 36.1 ms | 31.2 ch/s (512 ms) | 15.5 ch/s (1,034 ms) | Matches `embedder.py:888` thread count |
| `NativeEmbedder` INT8 + `CPU_8t` (no arena) | 0.15 s | 6.1 ms | 25.8 ms | 57.4 ch/s (279 ms) | 29.1 ch/s (549 ms) | 2.67x (`16x128`) and 2.51x (`16x256`) faster than CoreML |
| `NativeEmbedder` INT8 + `CPU_8t` (with arena) | 0.14 s | 6.1 ms | 25.2 ms | 56.9 ch/s (281 ms) | 29.4 ch/s (544 ms) | Confirms `enable_cpu_mem_arena=False` costs ~0% throughput |
| `OllamaEmbedder` Metal F16, single query | -- | 13.3 ms | -- | -- | -- | Out-of-process daemon |
| `OllamaEmbedder` Metal F16, 1-by-1 HTTP (~128 tok) | -- | -- | -- | 51.1 ch/s (1,253 ms / 64) | -- | Current `OllamaEmbedder.embed_batch()` loop |
| `OllamaEmbedder` Metal F16, `/api/embed` `batch=32` (~128 tok) | -- | -- | -- | 101.0 ch/s (634 ms / 64) | -- | 4.70x faster than CoreML INT8 |
| `OllamaEmbedder` Metal F16, `/api/embed` `batch=32` (~256 tok) | -- | -- | -- | -- | 95.8 ch/s (668 ms / 64) | 8.26x faster than CoreML INT8; 3.29x faster than CPU 8t |

Vector-space compatibility check on `chunk_128[0]`: `cos(ONNX_int8, Ollama_F16) = 0.9635` (the Epistemologie handoff measured `0.9673`). Existing indexes cannot silently switch between INT8 ONNX and F16 vectors without re-embedding. SourcePrep already stores distinct model identities (`native:nomic-embed-text-v1.5` vs `nomic-embed-text`), and any future native FP16 option must use its own distinct model identity.

## Cross-platform analysis

This section separates direct measurements from code/documentation verification and untested hardware paths.

### Verified from codebase and ONNX Runtime platform docs

* `CUDAExecutionProvider` on Linux and Windows (`pyproject.toml:84-86`, `gpu-cuda` extra): ONNX Runtime has no native CUDA kernels for `DynamicQuantizeLinear` and related dynamic-INT8 integer matmul ops. Running `onnx/model_quantized.onnx` with CUDA causes graph partitioning and CPU fallback across quantization boundaries, trading GPU compute for CPU-GPU transfer overhead.
* `DmlExecutionProvider` on Windows (`pyproject.toml:87-89`, `gpu-directml` extra): DirectML added `DynamicQuantizeLinear` support in ORT 1.10, so `model_quantized.onnx` can run on Windows GPUs. However, ORT requires `execution_mode = ORT_SEQUENTIAL` and `enable_mem_pattern = False` for DirectML. Today `src/prep/core/embedder.py:870-873` disables `enable_mem_pattern` only when `not _legacy_mode()`, and never sets `execution_mode = ORT_SEQUENTIAL` explicitly.
* Hardcoded CPU thread count (`src/prep/core/embedder.py:888, 904`): `intra_op_num_threads = 4` under-utilizes 8-16 core workstations and oversubscribes 2-core CI or Docker containers. Also note that `embedder.py:886` only tunes threads when `_provider_name(providers[0]) == "CPUExecutionProvider"`; if CoreML or CUDA silently downgrades at session creation (when no exception is raised), the retry block at L903-904 does not run and `intra_op_num_threads` stays at ORT's default.
* Unpooled HTTP requests in `OllamaEmbedder` (`src/prep/core/embedder.py:259, 404-406`): `_try_embed_request` calls top-level `requests.post(...)` once per text inside `embed_batch`. On Windows, opening thousands of short-lived `localhost` TCP sockets risks IPv6 `::1` fallback stalls (when Ollama binds IPv4 `127.0.0.1`) and ephemeral port exhaustion (`TIME_WAIT`) during large index rebuilds.
* Cross-platform CI gap (`.github/workflows/phase139-embedder-smoke.yml`): the workflow runs `tests/test_phase139_embedder_memory.py` and `tests/test_embedder_factory.py` on `ubuntu-latest` and `windows-latest`, but omits `tests/test_phase139_pr2_batching.py` and does not cover provider gating, DirectML session flags, CPU thread sizing, or `OllamaEmbedder` batching.

### Not tested on hardware in this session

* `onnx/model_fp16.onnx` (273.9 MB) was not downloaded or benchmarked locally. Its CoreML partition count, CoreML throughput, peak RSS under Phase 139, and cosine similarity against Ollama F16 remain unmeasured.
* Linux x86_64 CPU/CUDA and Windows CPU/CUDA/DirectML benchmarks were not run on physical hardware.
* Retrieval quality impact of serving unpadded single queries on CPU against 128-bucket document vectors was not measured on a benchmark corpus.
* Multi-threaded behavior of a shared `requests.Session()` inside `OllamaEmbedder` under `CoalescingEmbedder` (up to 4 worker threads) was not load-tested.

## Proposed two-phase implementation

### Phase 1: zero vector-space drift, all platforms

1. Gate dynamic-INT8 models away from incompatible GPU providers in `NativeEmbedder` (`src/prep/core/embedder.py`): when `self.onnx_file` is dynamic-quantized (`model_quantized.onnx`, `model_int8.onnx`, `model_uint8.onnx`), exclude `CoreMLExecutionProvider` and `CUDAExecutionProvider` unless an explicit override (`PREP_EMBED_ALLOW_GPU_INT8=1`) is set. Keep `DmlExecutionProvider` on Windows (subject to review on whether DML INT8 beats CPU in practice) and always set `execution_mode = ORT_SEQUENTIAL` and `enable_mem_pattern = False` whenever `DmlExecutionProvider` is in the provider list, including under `PREP_EMBED_LEGACY=1`. Suppress the PR2 T5.3 `provider_downgrade` warning (`embedder.py:919-929`) when CPU was selected intentionally by this gate.
2. Add adaptive CPU thread sizing in `NativeEmbedder`: support `PREP_EMBED_CPU_THREADS` override, otherwise pick `min(8, max(1, physical_cores))` (via `psutil.cpu_count(logical=False)` with fallback to `(os.cpu_count() or 2) // 2`). Revisit `_PHASE139_BATCH_SIZES["CPUExecutionProvider"]` (`8` vs `16` under the 8,192-token budget).
3. Add native `/api/embed` array batching and connection pooling to `OllamaEmbedder.embed_batch()`: send `"input": [...]` in batches (default size 32, bounded by a per-batch character budget), use a thread-safe persistent HTTP session (or per-thread session / pool sizing) closed in `OllamaEmbedder.close()`, catch batch `400`/`500` context-length errors and fall back to per-item `_embed_with_retries` (preserving progressive `75% -> 56% -> 42%` truncation) for only the failing batch, and fall back cleanly to 1-by-1 `/api/embeddings` on `404` for Ollama `< 0.4`. Check whether `KNOWN_OLLAMA_MODELS["nomic-embed-text"]` should keep `_DEFAULT_MAX_INPUT_CHARS = 2_000` (`embedder.py:123`) or align closer to `NativeEmbedder.MAX_LENGTH = 1024` tokens.
4. Expand `.github/workflows/phase139-embedder-smoke.yml` to run `tests/test_phase139_pr2_batching.py` plus unit tests for mocked provider gating across Darwin/Linux/Windows, DirectML `SessionOptions` enforcement, CPU thread sizing, and `OllamaEmbedder` batching and error fallbacks.

### Phase 2: separate decision (changes vectors or query behavior)

1. Benchmark `onnx/model_fp16.onnx` on macOS CoreML (`MLProgram` partition count, throughput, peak RSS, and cosine similarity vs Ollama F16) and, if available, Linux/Windows CUDA and DirectML. Any native FP16 option must use a distinct model identity (such as `native:nomic-embed-text-v1.5:fp16`) so existing INT8 indexes trigger a rebuild instead of mixing vector spaces.
2. Measure cosine/ranking impact of skipping 128-token bucket padding on single-item CPU queries (`6.1 ms` vs `25.8 ms`).
3. Decide whether to offer Ollama F16 preference on new projects when Ollama is already running locally with `nomic-embed-text` pulled.

## Reproducible verification commands

Run from `/Volumes/4TB-BAD/HumanAI/CoDRAG` with `.venv/bin/python` (read-only against cached `onnx/model_quantized.onnx` and optional local Ollama; works on macOS, Linux, and Windows by adjusting `providers`):

```python
import time
import numpy as np
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer

print("ORT:", ort.__version__, "providers:", ort.get_available_providers())
tok = Tokenizer.from_file(
    hf_hub_download("nomic-ai/nomic-embed-text-v1.5", "tokenizer.json", local_files_only=True)
)
model_path = hf_hub_download("nomic-ai/nomic-embed-text-v1.5", "onnx/model_quantized.onnx", local_files_only=True)

def make_feed(texts, seq_len):
    tok.enable_truncation(max_length=seq_len)
    tok.enable_padding(length=seq_len, pad_id=0, pad_token="[PAD]")
    encs = tok.encode_batch(texts)
    ids = np.array([e.ids for e in encs], dtype=np.int64)
    mask = np.array([e.attention_mask for e in encs], dtype=np.int64)
    return {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}

chunks = [f"search_document: Chunk {i} " + ("Retrieval augmented generation combines memory. " * 6) for i in range(16)]
feed_128 = make_feed(chunks, 128)

for label, provs, threads in [
    ("CPU_4t", ["CPUExecutionProvider"], 4),
    ("CPU_8t", ["CPUExecutionProvider"], 8),
]:
    opts = ort.SessionOptions()
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    opts.enable_cpu_mem_arena = False
    opts.enable_mem_pattern = False
    opts.inter_op_num_threads = 1
    opts.intra_op_num_threads = threads
    t0 = time.perf_counter()
    sess = ort.InferenceSession(model_path, sess_options=opts, providers=provs)
    t_load = time.perf_counter() - t0
    _ = sess.run(None, feed_128)
    t1 = time.perf_counter()
    for _ in range(5):
        _ = sess.run(None, feed_128)
    dt = (time.perf_counter() - t1) / 5
    print(f"{label}: load={t_load:.2f}s, 16x128={16/dt:.1f} ch/s ({dt*1000:.1f}ms)")
```

Workspace notes for anyone continuing on this branch: `git status` on `main` currently holds unrelated uncommitted Phase 155 ContextMax edits; leave those untouched, do not run `git push`, and never add `Co-Authored-By` trailers to commits.
