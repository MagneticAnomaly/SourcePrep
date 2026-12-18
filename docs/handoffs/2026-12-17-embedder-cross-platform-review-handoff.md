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

## Reviewer feedback and recommendations (2026-12-18)

Reviewed by Claude (Fable 5.2) in a separate session, at `3593f027`. `embedder.py`, `embedder_factory.py`, `embedding_coalescer.py`, `pyproject.toml` and the smoke workflow are unchanged between `5384140d` and `3593f027`, and the line references I checked in the handoff are accurate. The author's text above is untouched. Everything from here down is the review.

How I checked: I read the scoped code and its callers, reran the measurements on this Mac, probed the local Ollama, and had the ONNX Runtime and Ollama documentation fetched on 2026-12-18 instead of relying on memory. Environment: Apple M1 Ultra (16 performance cores, 4 efficiency cores, 128 GB), macOS 27.2.1, Python 3.11.15, `onnxruntime 1.24.3`, Ollama 0.40.23, `nomic-embed-text:latest` (F16).

One caveat applies to every throughput number below. The machine was busy with unrelated work for the whole session (load average between 16 and 58 on 20 cores). My absolute throughput is roughly half the author's, and repeats of the same configuration moved by 20% to 60%. Cosine, shape, HTTP status and memory results do not depend on load.

### Summary

The Phase 1 direction is right, with these changes:

* Gate CoreML and CUDA off for the INT8 model, and gate DirectML off too. On this Mac the CoreML path returns bit-identical vectors to the CPU path, so CoreML does no numeric work for this model.
* Ship the gate together with the thread change. With today's 4 threads, CPU was slower than the CoreML path on the batch shapes I ran.
* Fix a bucket-dispatch bug first (finding 1). `embed_batch` runs every text at the bucket of the longest text in the call, so the length grouping from Phase 139 PR2 never happens with the real tokenizer.
* Drop the "zero vector-space drift" wording (finding 2). INT8 vectors move to cosine ~0.98 when a text's batch-mates change, and the gate changes the macOS batch size from 16 to 8.
* Fix the model-identity checks before Phase 2 (finding 3). The proposed `native:nomic-embed-text-v1.5:fp16` id compares as compatible with the INT8 id, and native and Ollama `nomic-embed-text` already compare as compatible in the knowledge index.
* Declare `psutil` (finding 4). On a clean install the memory guard never trips, and the proposed thread sizing would always take its fallback.
* For Ollama, land array batching without a shared `requests.Session`, cap concurrency at 1, and handle the two kinds of 404 separately.
* I recommend against a native FP16 GPU tier. Keep Ollama as the GPU path.

### Corrections to claims in the handoff

* `create_coalescing_embedder` has no caller in `src/`, and `CoalescingEmbedder` is used only by `tests/test_universal_core_lifts.py`. The four-way `asyncio.to_thread` fan-out in review question 3 is not a live path. The production callers of `embed_batch` are `src/prep/core/knowledge.py:645` (32 texts per call) and `src/prep/core/chunking.py:143`. Concurrency on the singleton comes from request threads calling `embed_query` (`index.py:1316`, `knowledge.py:183`, `api/routers/projects/search.py:1295`) while a build thread is inside `embed_batch`. Each `CoalescingEmbedder` also owns its own semaphore, so the limit of four is per wrapper and two wrappers around one backend allow eight.
* The 96-node figure has a second cause. I reproduced the warning (60 partitions, 96 of 1,422 nodes). With `RequireStaticInputShapes=0` the same model reports 121 partitions and 842 nodes. So the 96 comes from the Phase 139 static-shape option applied to a model with dynamic axes, and the INT8 ops are what split the remainder into 121 pieces. Allowing dynamic shapes is not a fix: load took 21.4 s and `16x128` took 3,312 ms, against 1,099 ms with static shapes and 617 ms on CPU with 8 threads in the same session.
* The 2.88 s CoreML load is a cold-cache figure. With the cache directory warm, which `_coreml_cache_dir()` gives production after the first load, I measured 0.30 to 0.68 s for CoreML and 0.22 to 0.49 s for CPU. Cold was 6.31 s under load.
* The table says CoreML retains memory until process exit, which reads as if CPU releases it. After one pass up to `8x1024`, physical footprint was 2,222 MB on CPU and 2,321 MB on CoreML. After `del session`, `gc.collect()` and a 2 s wait it was 2,028 MB and 2,114 MB. In this short test the CPU path kept about as much. Leave the restart-to-reclaim wording in `CLAUDE.md` alone until someone measures retained footprint after `close()` in the daemon over a longer window.
* DirectML is not broken by the missing `ORT_SEQUENTIAL` line. `execution_mode` defaults to sequential, and current ORT (`RegisterExecutionProvider` in `inference_session.cc`) turns `enable_mem_pattern` off and forces sequential mode itself when the DML provider is registered, logging at INFO. The DirectML docs still say session creation fails otherwise, which is out of date for current ORT. I did not check whether the 1.17 floor in `pyproject.toml` already self-corrects, so setting both explicitly outside the legacy guard is still worth doing.
* `MatMulInteger` does have a CUDA kernel, for int8 x int8 only. `DynamicQuantizeLinear`, `DynamicQuantizeMatMul` and `MatMulIntegerToFloat` have none. The conclusion holds, and the ORT quantization docs say GPU quantization goes through the TensorRT provider.
* The current kernel list has DirectML kernels for all four of those ops. I could not confirm "added in ORT 1.10". The DirectML page also says the provider is in sustained engineering.
* The effective context of Ollama's `nomic-embed-text` is 2,048 tokens, not the 8,192 in `KNOWN_OLLAMA_MODELS`. `/api/show` reports `nomic-bert.context_length: 2048`, and `/api/ps` reports `context_length: 2048` after a request that passed `num_ctx: 8192`. Separately, the docstring at `embedder.py:149` says the character cap defaults to 24 000. The constant is 2,000.
* The IPv6 fallback stall and `TIME_WAIT` exhaustion on Windows sit under "Verified", but nothing in the session ran on Windows. They are plausible hypotheses and belong in the untested list.
* No code is needed to suppress the `provider_downgrade` warning. If the gate filters the provider list before the session is created, `requested_first` is already `CPUExecutionProvider` and the warning at `embedder.py:919-929` cannot fire.
* `16x128` is not a shape the CPU path produces, because `_PHASE139_BATCH_SIZES["CPUExecutionProvider"]` is 8. The synthetic chunks hold 44 real tokens (92 in the 256 case), and a machine with 16 performance cores is the best case for `min(8, physical_cores)`.
* This repo's own index already uses the Ollama path. `.sourceprep/knowledge_manifest.json` records `nomic-embed-text` (13,235 docs, built 2026-12-08), so dogfooding exercises the one-request-per-text loop today.

### New findings

#### 1. Bucket dispatch uses the longest text in the call for every text

`_ensure_loaded` enables tokenizer padding with no fixed length (`embedder.py:862`), so `encode_batch` pads every encoding to the longest one in the call. `_dispatch_token_budget` then reads `len(enc.ids)` as the token count (`embedder.py:1081`), which is the padded length. Every text in one `embed_batch` call lands in the same bucket, and the longest-first sort at L1090 does nothing.

```python
import sys; sys.path.insert(0, "src")
import prep.core.embedder as E
E._detect_onnx_providers = lambda: ["CPUExecutionProvider"]
emb = E.NativeEmbedder(_from_factory=True)
emb._ensure_loaded()
shapes, run = [], emb._embed_token_batch
emb._embed_token_batch = lambda ids, mask: (shapes.append(ids.shape), run(ids, mask))[1]
emb.embed_batch(["short text"] * 30 + ["word " * 150, "word " * 400])
print(shapes)  # [(8, 512), (8, 512), (8, 512), (8, 512)]
```

The 30 eight-token texts run at 512. With only short texts the shapes are `(8, 128)`.

I measured the cost on this repo's 13,235 knowledge docs, in stored order, at the 32 texts per call that `knowledge.py:627` uses. By their own length 10,726 docs fit the 128 bucket, 2,482 fit 256 and 27 fit 512. Of the 414 calls, 270 run at 128, 129 at 256 and 15 at 512. That is 1.19x the padded tokens of per-text bucketing and 1.55x the sum of squared sequence lengths (a proxy for attention cost). A random 600-doc sample passed in one call ran entirely at 512, four times the tokens most of those docs needed.

The fix is one expression: take the length from `sum(enc.attention_mask)`. `_pad_2d` already truncates the padded rows to the bucket. `tests/test_phase139_pr2_batching.py` misses the bug because `_fake_encoding` returns unpadded `ids`, so a regression test needs the real `tokenizers` padding behavior. Like every change to batch composition, the fix moves vectors by the amount described in finding 2.

This affects the handoff's numbers. Throughput measured on fixed shapes does not describe what `embed_batch` does with mixed input, and on mixed input this bug can cost more than the thread count does.

Fixed on 2026-12-18 in `e3b9dae3`, at the user's request. `_dispatch_token_budget` takes each text's length from `sum(enc.attention_mask)` and sorts on the same value. The line references above describe the code before the fix, and the snippet prints `[(8, 128), (8, 128), (8, 128), (6, 128), (1, 256), (1, 512)]` after it. Two tests fail without the fix and pass with it:

* `TestBucketDispatch::test_padded_encodings_bucket_by_own_length` in `tests/test_phase139_pr2_batching.py` builds a `tokenizers.Tokenizer` with the padding settings from `_ensure_loaded` and a three-word vocabulary. It needs no model files, so it runs in the smoke workflow once that workflow includes the file (question 7).
* `TestBatchEmbedding::test_mixed_lengths_run_at_their_own_bucket` in `tests/test_native_embedder.py` uses the model's own tokenizer and needs the model in the Hugging Face cache.

I did not re-measure throughput after the fix.

#### 2. INT8 vectors depend on batch-mates, so Phase 1 does change vectors

All rows are cosine between two embeddings of the same text. The ONNX rows ran on CPU with 8 threads unless stated.

| Comparison | n | mean | min |
|---|---:|---:|---:|
| CoreML path vs CPU path, same feed | 16 | 1.0000 | 1.0000 (largest element difference 0.0) |
| 4 threads vs 8 threads, same feed | 16 | 1.0000 | 1.0000 |
| Alone vs in a batch of 16, both padded to 128 | 16 | 0.9812 | 0.9729 |
| Batch of 8 vs batch of 16, same bucket | 8 | 0.9836 | 0.9817 |
| Bucket 128 vs bucket 256, same 16 texts | 16 | 0.9837 | 0.9789 |
| Alone unpadded vs alone padded to 128 | 16 | 0.9883 | 0.9832 |
| Query unpadded vs padded to 128 (24 gold queries, 12 to 18 tokens) | 24 | 0.9812 | 0.9774 |
| 600 docs dispatched at batch 8 vs batch 16 | 600 | 0.9841 | 0.9691 |
| Ollama F16: item in a batch of 3 vs sent alone | 3 | 1.0000 | 1.0000 |

What follows:

* Removing CoreML and changing the thread count are exactly neutral for a given feed.
* `docs/Phase139_EmbedderMemoryHardening/RESULTS.md:60-67` attributes the ~0.98 variance to padding length. Padding is part of it, but identical padding with different batch-mates gives the same ~0.98. That is what `DynamicQuantizeLinear` would produce, since it derives its scale from the min and max of the whole tensor, other rows and pad positions included. I did not confirm the mechanism against the FP32 model, which is not cached here.
* The gate changes vectors indirectly. With CPU as the active provider, `batch_size` drops from 16 to 8 on macOS. The thread change does not move vectors, but the bucket fix and any change to `_PHASE139_BATCH_SIZES` do. Re-embedded docs will sit near 0.984 from their previous vectors. An incremental rebuild already introduces noise of that size, so I would not block on it, but Phase 1 should say "same model identity, vectors move within the ~0.98 batch noise" in place of "zero drift".
* Read the author's `cos(ONNX_int8, Ollama_F16) = 0.9635` against an INT8-to-INT8 baseline of ~0.98, not against 1.0.

```python
# continues from the snippet in finding 1
import numpy as np
texts = [f"search_document: note {i} on {w}" for i, w in enumerate(
    "retry backoff, cache eviction, token refresh, schema migration, file watcher debounce, "
    "sqlite locking, cors origins, rate limits, log rotation, trace graph edges, chunk overlap, "
    "embedding buckets, idle release, atlas routing, audit findings, launchd restart".split(", "))]
alone = np.vstack([emb._embed_texts([t]) for t in texts])
together = emb._embed_texts(texts)
print((alone * together).sum(1).mean())  # 0.978
```

#### 3. The model-identity checks would not trigger the rebuilds the plan relies on

* `KnowledgeIndex._normalize_model_name` (`knowledge.py:93-119`) strips the provider prefix, any tag and the version suffix. `native:nomic-embed-text-v1.5`, `nomic-embed-text`, `nomic-embed-text:latest` and the proposed `native:nomic-embed-text-v1.5:fp16` all normalize to `nomic-embed-text`, and `_models_compatible` returns True for the INT8 id against both the Ollama id and the proposed FP16 id (I ran it). The comment at `knowledge.py:261-262` says native and Ollama produce identical vectors. The author measured 0.9635. By my reading of `_get_reuse_map`, a native-to-Ollama switch reuses cached knowledge vectors today.
* `NativeEmbedder` has `model_name` but no `model` attribute. `CodeIndex` reads `getattr(self.embedder, "model", "unknown")` (`index.py:320, 779, 850`), so by code reading a native-built code index records `unknown`, and a second native variant would compare equal to the first. `extract_embedding_model_info` (`provenance.py:381`) reads the same missing attribute.
* `_native_key()` (`embedder_factory.py:160-164`) keys the singleton on the repo id only, so an FP16 variant would be handed the cached INT8 instance.

All three need fixing before any Phase 2 item that changes vectors, including suggesting Ollama F16 for new projects.

#### 4. `psutil` is not a declared dependency

`pyproject.toml` does not list `psutil`. In this venv it is present only because `accelerate` requires it. Without it:

* `memory_guard.sample()` returns `rss_bytes=0` (`memory_guard.py:154`), `over_ceiling` is never true, and the shrink-on-trip behavior from Phase 139 is silently off. Total RAM detection (`memory_guard.py:93`) returns 0 as well.
* The proposed `psutil.cpu_count(logical=False)` never runs, and thread sizing always uses the fallback.

The smoke workflow installs `psutil` explicitly, so CI does not see this. Declare it in the base dependencies and in `headless`, or make the guard log once when it is missing.

#### 5. Lazy load and close are not synchronized

These predate the handoff, but the plan adds work to the same object:

* `_ensure_loaded` (`embedder.py:843`) has no lock. Two threads making the first call each build an `InferenceSession`.
* `close()` sets `_session = None` with no coordination. A thread between `_ensure_loaded()` and `self._session.run` then fails on `None`. The idle timer calls `close_shared_embedders()` with no project id (`idle_release.py:90`), which skips the check for another project that is embedding.
* `_last_embed_ts` is updated only in the non-legacy `embed_batch` path (`embedder.py:1063`). `embed`, `embed_query` and legacy `embed_batch` do not touch it, so a daemon that only answers queries looks idle after 600 s.
* `OllamaEmbedder` has no `_last_embed_ts` at all. `_all_embedders_idle` returns False when any cached embedder lacks one (`idle_release.py:70-75`), so while an Ollama embedder is cached the native session is never released.
* After `close_shared_embedders()` clears the cache, an object that kept the old instance reloads a session on its next call while the factory builds a second instance for everyone else. I did not trace which objects hold embedders across builds.
* ORT's DirectML documentation says "only one thread may call Run at a time" on a session. The singleton has no lock around `session.run`.

#### 6. Ollama behavior on 0.40.23

| Probe | Result |
|---|---|
| `/api/embed` with an unknown model | HTTP 404, JSON `{"error": "model '...' not found"}` |
| Unknown path | HTTP 404, plain text `404 page not found` |
| `"input"` list of 3 | 3 vectors in order, already normalized, `model` echoed as `nomic-embed-text` |
| `["abc", "", "def"]` | HTTP 200, 3 vectors |
| 64,000-char token-dense item inside a batch, default `truncate` | HTTP 200, truncated to 2,048 tokens |
| Same with `"truncate": false` | HTTP 400, `the input length exceeds the context length` |
| 2,000 token-dense chars | 1,865 tokens, fits |
| Legacy `/api/embeddings` with `options` | HTTP 200, vector not normalized (norm 22.3) |
| One shared `requests.Session`, 8 batches of 32, from 1 / 2 / 4 threads | 47.6 / 49.7 / 49.3 vectors/s, no errors |
| 64 single-text requests, `requests.post` vs `Session` | 23.0/s vs 25.5/s |

Under load, array batching gave 2.07x over single requests (the handoff has 1.98x). Connection reuse gave 1.11x. Extra client streams gave nothing, so the server is serializing embed requests at its default settings.

### Answers to the seven review questions

#### 1. Provider gating

Yes for CoreML and CUDA. Gate DirectML as well. Nobody has measured it, the provider is in sustained engineering, its one-thread-per-session rule conflicts with the unlocked singleton, and dynamic INT8 is a CPU format. An explicit override can turn it back on.

* Write the rule as an allowlist: GPU providers only for float files (`onnx/model.onnx`, `onnx/model_fp16.onnx`), CPU for everything else. A list of three INT8 filenames lets `model_q4.onnx`, `model_bnb4.onnx` and `model_q4f16.onnx` through.
* Prefer one provider override (`PREP_EMBED_PROVIDER=cpu|coreml|cuda|dml`) to the boolean `PREP_EMBED_ALLOW_GPU_INT8`. Phase 2 benchmarking has to force providers anyway.
* Keep the gate independent of `PREP_EMBED_LEGACY`. Legacy mode restores pre-Phase-139 memory behavior, and putting CoreML back under the INT8 model is a different decision.
* If DirectML stays reachable through the override, take a lock around `session.run` when it is the active provider, and set `enable_mem_pattern=False` and `ORT_SEQUENTIAL` outside the legacy guard.
* Update the text the gate makes false: the "3-5x" and "10-50x" lines at `embedder.py:416-418` and `709-711`, and the embedder section of `CLAUDE.md` (`PREP_COREML_USE_ANE` does nothing once CoreML is gated).

Evidence for shipping the gate and the thread change together. Items per second under load, all sessions in one process, median of 5:

| Config | Query, 13 tokens unpadded | Query padded to 128 | `8x128` | `16x128` | `16x256` | `8x512` |
|---|---:|---:|---:|---:|---:|---:|
| CPU, 4 threads | 80.1 | 12.5 | 12.4 | 9.9 | 4.7 | 2.4 |
| CPU, 8 threads | 83.3 | 19.7 | 26.6 | 25.9 | 14.0 | 6.1 |
| CPU, 12 threads | 115.2 | 25.3 | 35.6 | 35.7 | 17.4 | 6.2 |
| CPU, 16 threads | 76.8 | 13.3 | 24.7 | 21.7 | 13.3 | 4.3 |
| CPU, ORT default (20) | 70.3 | 18.2 | 21.0 | 20.4 | 9.4 | 3.6 |
| CoreML path, Phase 139 options | 38.7 | 7.8 | 12.0 | 14.6 | 8.3 | 4.0 |

CPU with 8 threads beat the CoreML path by 1.5x to 2.5x across these shapes, against 2.51x and 2.67x in the handoff. CPU with 4 threads lost to the CoreML path at batch 16 and at 512.

On 600 real docs with one session per process (all dispatched at 512 because of finding 1) the order was not stable. CPU with 8 threads gave 3.9 then 3.1 docs/s, the CoreML path 4.6 then 3.3, CPU with 4 threads 2.8, and CPU with 12 threads 5.8. Re-measure on an idle machine through `embed_batch`, after the bucket fix, before quoting a speedup. The case for the gate does not depend on the exact factor, because the CoreML path adds a cold compile and partition overhead and returns the same bits.

#### 2. CPU thread sizing

A cap of 8 with an override is a reasonable default. The detection needs work:

* Without `psutil` (finding 4) the fallback `(os.cpu_count() or 2) // 2` is the real code path, and it halves machines that have no SMT, such as Apple Silicon and Graviton. A 4-core ARM box would get 2 threads.
* Neither `psutil.cpu_count(logical=False)` nor `os.cpu_count()` sees CPU affinity or cgroup quotas. A container started with `--cpus=2` on a 32-core host gets 8 threads. On Linux take the minimum of the core count, `len(os.sched_getaffinity(0))`, and the quota from `/sys/fs/cgroup/cpu.max` (cgroup v2) or `cpu.cfs_quota_us / cpu.cfs_period_us` (v1).
* ORT intra-op threads spin while waiting by default (`session.intra_op.allow_spinning`). Under a quota the spinning spends the quota. Set it to `0` when a quota is detected.
* Efficiency cores count as physical cores. On this machine the ORT default of 20 was slower than 8 or 12 threads in every shape in the table above. On macOS read `hw.perflevel0.physicalcpu`. For Intel hybrid parts I have no data. The cap limits the damage there.
* The ORT threading docs say an explicit thread count turns off ORT's default core affinity. That suits containers, and with at most 8 unpinned threads NUMA needs no handling.
* Set the thread options on every session, not only when `providers[0]` is CPU (`embedder.py:886`). Today a CoreML session runs its 1,326 CPU nodes on ORT's default thread count.
* Clamp `PREP_EMBED_CPU_THREADS` to the detected core count.
* Leave `_PHASE139_BATCH_SIZES["CPUExecutionProvider"]` at 8. Batch 16 showed no gain at 512 in either of two runs (4.0 against 3.9 docs/s, and 3.7 against 4.8), and changing it moves vectors (finding 2). Peak memory is set by the `8x1024` case either way.
* Concurrent `run` calls share one intra-op pool, so two callers do not double the thread count. I have no measurements for contention with the Rust engine or a CPU-bound Ollama.

#### 3. Ollama batching and the session

Do the array batching. It is the largest measured gain in the handoff, and this repo's own index goes through that code.

* Leave the shared `requests.Session` out of the first change. Batching cuts the request count 32x, which removes most of the socket churn the handoff worries about, and plain `requests.post` has no shared state and no `close()` lifecycle. `requests` documents no thread-safety guarantee for `Session`, and its maintainers' advice is one session per thread. If a Windows measurement later shows pooling matters, use a `threading.local` session with a registry that `close()` walks. `httpx.Client` is thread-safe by its maintainer's account, but the `headless` extra lists only `requests`, and `headless_runner.py:160` builds `OllamaEmbedder` directly. In both libraries, closing while another thread is mid-request is unsafe, and the idle timer can call `close()` at any time.
* Give `OllamaEmbedder` `batch_size = 32` and `max_concurrent_requests = 1`. `resolve_default_concurrency` and `resolve_max_batch_size` read those attributes, and more streams gained nothing.
* Check `len(embeddings) == len(input)` on every response.
* Handle the two 404s separately. Today `embedder.py:281` treats both as "endpoint missing" and ends in a generic `RuntimeError`. With the proposed fallback, a model that is not pulled would send every text to the legacy endpoint for another 404. On a JSON 404, raise a clear "model not pulled" error once. A plain-text 404 means the endpoint is missing.
* Decide about old servers with a version check, not by probing. `/api/embed` has been in the Ollama code since v0.2.6 (2024-07-18). The v0.3.4 notes (2024-08-06) announce it and fix out-of-order results, which a client cannot detect. Read `GET /api/version` once per embedder and keep the single-request path below a floor of 0.3.4 or higher.
* The proposed 404 fallback to `/api/embeddings` conflicts with `embedder.py:243-254`, which skips the legacy endpoint whenever `num_ctx` is set. Both `nomic-embed-text` presets set it, so the default model has no legacy fallback today. I would not add one.
* Trigger the per-item fallback on any non-transient batch failure, without matching the substring "context length". On 0.40.23 an over-long item is truncated server-side with HTTP 200, so the fallback will rarely run there. It is for servers that reject. Retry connection errors and 5xx as a whole batch with the backoff that `_embed_with_retries` already has.
* `timeout_s=60` was sized for one text. A 32-item batch on a CPU-only Ollama needs more. Scale the timeout with the batch, or shrink the batch after a timeout.
* Leave `_DEFAULT_MAX_INPUT_CHARS` at 2,000 for now. It kept a token-dense test string under the limit (2,000 characters, 1,865 tokens), and it is not binding on this repo, where the longest of 13,235 knowledge docs is 1,247 characters. The chunker can emit up to 2,700 (`chunking.py:201`), so count how many chunks exceed 2,000 on a code-heavy repo before raising it. Fix the docstring and the 8,192 comments.
* `_ensure_model_ready` sets `_readiness_checked` without a lock. Concurrent first calls can each send a preload. It is harmless and cheap to fix.

#### 4. Phase 139 invariants

The gate, the thread change and Ollama batching do not touch the singleton cache, the token budget, the guard call sites, idle release or the legacy switch. The gaps I found predate the handoff: the guard is inert without `psutil`, bucket dispatch does not group, and load and close are unsynchronized (findings 1, 4 and 5).

On the specific question: with DirectML and `PREP_EMBED_LEGACY=1`, current ORT disables memory patterns and forces sequential mode itself, so nothing fails. Set both explicitly anyway so the behavior does not depend on the ORT version. `enable_cpu_mem_arena=False` can stay under the legacy guard.

One thing gets cheaper. After idle release the next call reloads a CPU session in well under a second, where a cold CoreML compile took several seconds.

#### 5. Unpadded single queries on CPU

Measured on CPU with 8 threads:

* An unpadded 13-token query took 12.0 ms against 50.7 ms padded to 128, the same 4.2x ratio as the author's 6.1 and 25.8 ms.
* The two forms of a query differ by cosine 0.9812 on average, the same size as the batch noise documents already carry.
* For 24 gold queries against 600 real docs, the top-1 doc matched between the two forms for 20 of 24, and top-10 overlap was 0.85. For scale, re-embedding the same corpus at batch 16 instead of 8 changed the top-1 doc for 8 of 24 with the query held fixed. This sample has many near-ties (mean top-1 score 0.689), so both numbers overstate the effect on a corpus with clear answers.
* For the 15 ground-truth queries in `tests/test_min_score_threshold.py`, against the benchmark fixture cut into simple 1,500-character windows (54 chunks from 29 files), file R@1 was 11 of 15 and MRR 0.825 for both forms.

I would do it, after a run of the `tests/eval` real-repo suite. The risk is smaller than the 0.98 figure suggests, because queries and documents never shared a bucket or a batch to begin with.

A larger question belongs to the same decision. Once INT8 always runs on CPU, the fixed buckets may have no remaining job. They exist to stop CoreML recompiling per shape. On CPU they only add padding, and the token budget can be computed from the longest text in the batch.

#### 6. Native FP16 GPU tier

I recommend against building it, and for keeping Ollama as the GPU path on all three platforms.

* On CoreML, an FP16 file with dynamic axes will show the same low coverage under `RequireStaticInputShapes=1`, for the reason given in the corrections. A fair benchmark has to fix the input shapes per bucket (free-dimension overrides, which means one session per shape and partial batches padded to the full batch size) or allow dynamic shapes, which Phase 139 turned off because of compile hangs. Each compiled variant adds CoreML memory that is not returned.
* DirectML is in sustained engineering. CUDA needs `onnxruntime-gpu` matched to the local CUDA and cuDNN.
* The `gpu-cuda` and `gpu-directml` extras install a second ONNX Runtime distribution beside the base `onnxruntime` dependency, and both provide the same `onnxruntime` package. From memory, ORT's install guidance is to have only one of them in an environment. I did not re-verify that today. Check which providers are visible after `pip install "prep[gpu-cuda]"` before relying on those extras.
* Ollama F16 was about 2x faster batched than through its own single-request loop, keeps the model out of the daemon's address space, and returned the same vector for a text regardless of its batch-mates. The INT8 file cannot do the last of these.
* Finding 3 has to be fixed before a second native variant can exist safely.

If the Phase 2 benchmark runs anyway, record the partition and node counts from the ORT warning for each configuration, fix shapes as described, and compare cosine against both Ollama F16 and INT8 using texts embedded alone, so batch noise stays out of the comparison.

#### 7. CI

* Add `tests/test_phase139_pr2_batching.py`. Add it, `src/prep/core/embedding_coalescer.py`, `src/prep/services/idle_release.py` and `pyproject.toml` to both `paths:` filters. Today an edit to any of them does not trigger the workflow.
* The batching tests would not have caught finding 1. Add a test that runs `_dispatch_token_budget` with a real `tokenizers` tokenizer that has padding enabled. A small WordPiece tokenizer built inside the test avoids a download.
* Run one matrix leg without `psutil`, or declare it, so the guard is tested the way a wheel install gets it. Raise the workflow's `onnxruntime>=1.16` to match the 1.17 floor.
* Provider gating, session flags and thread sizing can be tested with mocks on both runners. Patch `platform.system`, `ort.get_available_providers` and the CPU, affinity and cgroup readers, then assert on the provider list and `SessionOptions` handed to `InferenceSession`. That covers selection logic only. GitHub-hosted runners have no CUDA or DirectML device, so no job here says anything about how those providers behave.
* Add a macOS arm64 leg. The gate changes the macOS default, and the workflow comment says that path is validated locally.
* No test exercises `OllamaEmbedder`'s HTTP handling today. Nothing under `tests/` references `_try_embed_request` or `_embed_with_retries`, or patches the module's `requests`. Batching needs mocked cases for success, count mismatch, JSON 404, plain-text 404, a 400 followed by per-item fallback, a 5xx retry, and the version floor.

### Suggested order of work

Phase 1, each item its own commit so the changes that move vectors are visible:

1. Bucket dispatch fix, with a real-tokenizer test. Done in `e3b9dae3` (see finding 1).
2. Provider allowlist gate and thread sizing together, with a lock on lazy load.
3. Declare `psutil`, or make its absence loud.
4. Ollama array batching with the 404 split, the version floor, the count check and the concurrency attributes. No shared session.
5. The CI changes from question 7.
6. Doc and docstring corrections, including this handoff's "zero drift" wording.

Before Phase 2, fix the three identity sites in finding 3. After that, take the unpadded-query and bucket question, then Ollama as a suggested default where it is already running. The FP16 benchmark is optional.

### What this review did not verify

* Nothing ran on Linux or Windows, and no CUDA or DirectML session was created. Every statement about those platforms comes from code reading and the ORT documentation.
* Throughput was measured on a loaded machine. Treat the ratios as directional.
* `onnx/model_fp16.onnx` and the FP32 model were not downloaded.
* The shared-session probe was 8 requests per run. It found no failure, which is not evidence of safety.
* ORT 1.17, the floor in `pyproject.toml`, was not tested.
* The retained-memory test was one process, one pass and a 2-second wait.
* The measurement scripts were temporary. The two snippets in findings 1 and 2 reproduce those findings from the repo root with `.venv/bin/python`.
