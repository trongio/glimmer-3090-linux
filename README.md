# Muse Glimmer 1.5 30B on one RTX 3090 (Linux): 185 tok/s at 512K context

Field report from a single 24 GB RTX 3090 on Ubuntu, December 2026, two days after the Muse Glimmer 1.5 release.
It compares three ways of running Glimmer locally (plus Qwen4-35B-A3B as a baseline), with one benchmark
script, hidden-test coding tasks and long-context needle tests. Raw JSON for every run is in `results/`.

**Short version:** [glimmer-turbo](https://github.com/NevermindNilas/glimmer-turbo) (a patch on llama.cpp) is the fastest
practical setup on one 3090: **185 tok/s average decode, 8/8 hidden-test coding tasks, 512K context in 20.8 GB VRAM**,
and a 449K-token needle test passed at 150 tok/s decode. It builds on Linux without root (CUDA toolkit installed into
the home directory, no Docker).

## Hardware and software

- RTX 3090 24 GB, stock 370 W power limit, driver 595.112 (CUDA 13.2), Ubuntu, kernel 7.0
- i9-14900F, 64 GB RAM (the model runs fully on the GPU; RAM does not matter here)
- Models: Meta's [INT4-QAT GGUF](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF) `Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf`
  (15.7 GB) and its DFlash-2 drafter `dflash-Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf` (1.9 GB)
- Uncensoring: [AtomicChat's](https://huggingface.co/AtomicChat/Muse-Glimmer-1.5-30B-Uncensored-GGUF) rank-1 LoRA
  (8.6 MB) loaded with `--lora` on top of Meta's untouched INT4 weights. It loads and runs on all three engines, with no
  measurable speed cost. Refusal rates were not tested here; that is AtomicChat's claim.

## Results

All Glimmer runs: reasoning effort `medium` for the bench (`chat_template_kwargs.reasoning_effort`), 16K token cap on
coding answers, temperature 0. Decode = server-reported generation tok/s, averaged over three 600-token prompts
(technical prose, a Laravel controller + tests, a short story).

| Setup | Context / KV | Avg decode | Code tasks | Coding wall time | 38K needle decode / prefill |
|---|---|---|---|---|---|
| **glimmer-turbo** (tree drafts, n-max 15), INT4 + LoRA | 256K / q8_0 | **185 tok/s** | **8/8** | **58 s** | **268 / 1762 tok/s** |
| [llamAmpere](https://github.com/JakeATX/llamAmpere) v0.8.2.3 + DFlash-2 (n-max 7), AtomicChat baked Q4_K_M | 512K / q8_0 | 78 tok/s | 8/8 | 183 s | 96 / 1565 tok/s |
| llamAmpere + DFlash-2, INT4 + LoRA | 1M / q4_1 | 75 tok/s | 7/8 | 109 s | n/a |
| llamAmpere, no drafter (effort xhigh, 8K cap) | 128K / q8_0 | 42 tok/s | 6/8 (2 hit the cap) | 639 s | 32 / 1596 tok/s |
| *Baseline: Qwen4-35B-A3B uncensored Q4_K_M, llamAmpere + MTP* | 256K | 160 tok/s | 6/8 | 111 s | 158 / 3520 tok/s |

Coding tasks: roman numerals, interval merge, LRU cache, Dijkstra, tokenizer, regex matcher, sudoku solver,
longest palindromic subsequence. Each answer is run against hidden asserts; the model's own asserts and `__main__`
block are stripped first. Qwen4 consistently failed sudoku and palindromic subsequence with real bugs.

### Long context (needle in a haystack)

`scripts/llm-needle.py` repeats the GPL-3 text (~7.5K tokens per copy) and hides two facts at 1/4 and 3/4 depth.

| Engine | Prompt | Prefill | Decode | Wall | Both needles |
|---|---|---|---|---|---|
| glimmer-turbo, 512K q8_0 | 448,646 tok | 763 tok/s | 150 tok/s | 589 s | yes |
| llamAmpere, 1M q4_1 | 448,646 tok | 613 tok/s | 58 tok/s | 733 s | yes |

VRAM: turbo 512K = 20.8 GB, turbo 256K = 19.3 GB, llamAmpere 1M q4_1 = 23.6-24.0 GB (close the browser first).
1M context with turbo does not fit: its fast path needs q8_0 KV.

### W8 attention patch

[ApatheticMioz's W8 patch](https://github.com/ApatheticMioz/glimmer-turbo-win) (`patches/glimmer-w8-attn.patch`, one
dispatch change in `smallops.cu`: 8 query rows per attention block instead of 4 once the context is past ~7.7K tokens)
applies cleanly on top of glimmer-turbo on Linux too. Its author reports bit-identical outputs; here both builds also
gave the same answers. A/B with alternating old/new servers, two rounds each, 512K q8_0 KV, temperature 0
(raw output in `results/w8-ab-needle.txt`):

| Prompt | Prefill old -> W8 | Decode old -> W8 |
|---|---|---|
| 30,102 tok | 1768 -> 1809 tok/s (+2.3%) | 274.1 -> 276.6 tok/s (+0.9%) |
| 119,645 tok | 1378 -> 1414 tok/s (+2.6%) | 310.4 -> 314.3 tok/s (+1.3%) |

Small, but consistent in every pair and free, so it stays in. The author measured +4-7% decode at 119K-512K. (At
120K the default `xhigh` effort spent the whole 1024-token reply budget reasoning, on both builds, so that row has no
answer; the 449K needle above used effort `low` and a larger budget.)

## How others' numbers compare

Numbers posted in the first days after release vary a lot, mostly because of workload and hardware, not engine:

- Draft acceptance (and so speed) depends on the content. Code and tool calls accept 45-60% of drafted tokens
  (200-260 tok/s), plain prose 12-14% (~90 tok/s). A "300 tok/s" claim on code is consistent with ~185 on mixed prompts.
- Several fast results are on **two** 3090s ([llama.cpp recipe](https://github.com/tonyd2wild/Muse-Glimmer-1.5-30B-2x-RTX3090),
  [mgx](https://huggingface.co/lxe/Muse-Glimmer-1.5-30B-mgx)).
- The [Windows glimmer-turbo report](https://github.com/NevermindNilas/glimmer-turbo/issues/1) on one 3090 at 262.5 W
  matches these numbers (code ~198, prose 122-139 tok/s).
- The custom-kernel [Strata branch](https://github.com/alesha-pro/Strata/tree/muse-glimmer15-sm86) reports 317 tok/s
  on one 3090, but per its own README: context defaults to 12K with a 64K maximum, output is capped at 16K tokens
  including reasoning, the fast path is greedy (temperature 0) only, and the default effort is `low`. Fine for a demo,
  not for long-context agent work.
- **Low reasoning effort is the cheapest speed knob** (fewer tokens to wait for), but it costs answer quality. These
  benches use `medium`; the server default is `xhigh`.

## Building glimmer-turbo on Linux without root

The CUDA toolkit only needs to match the driver's CUDA major version; the driver itself is not touched.

```bash
# 1. CUDA 13.2 toolkit into the home directory (runfile from developer.nvidia.com, ~5 GB)
sh cuda_13.2.1_595.58.03_linux.run --nox11 -- --silent --toolkit --toolkitpath=$HOME/.local/opt/cuda-13.2
C=$HOME/.local/opt/cuda-13.2

# 2. glimmer-turbo (clones the pinned llama.cpp commit, applies the patch, downloads the models)
git clone https://github.com/NevermindNilas/glimmer-turbo && cd glimmer-turbo
PATH=$C/bin:$PATH LD_LIBRARY_PATH=$C/lib64 LIBRARY_PATH=$C/lib64 NVCC=$C/bin/nvcc JOBS=16 ./install.sh

# 3. run (LD_LIBRARY_PATH is needed at runtime too)
LD_LIBRARY_PATH=$C/lib64 CTX=524288 ./run.sh --lora /path/to/Muse-Glimmer-1.5-30B-Uncensored-LoRA.gguf
```

Gotchas hit along the way:

- The runfile fails with `exec: -title: not found` on a desktop session: pass `--nox11`, and put installer options after `--`.
- Linking fails with undefined `libcudart.so.13` symbols unless `LIBRARY_PATH` and `LD_LIBRARY_PATH` point at `$C/lib64`.
- llamAmpere's `sjkvarn4` KV cache does not work with Glimmer ("requires equal 256- or 512-channel K/V heads");
  use q8_0 or q4_1.
- At effort `xhigh` (the default), hard coding tasks can spend 8K+ tokens reasoning; set a large `max_tokens`.

`scripts/glimmer.sh` is the launcher used for all runs (`start [512k|256k|1m]`, turbo for 256K/512K, llamAmpere for 1M).

## Reproducing the benchmark

```bash
uv run scripts/llm-bench.py 8092 my-label --effort=medium --code-max=16384   # writes ~/.local/state/llm-bench/my-label.json
python3 scripts/llm-needle.py 8092 60 low                                    # ~449K-token needle
```

Works against any llama.cpp-compatible server (OpenAI API with `timings`). Needs `/usr/share/common-licenses/GPL-3`
(present on Debian/Ubuntu) for the long-context filler.

## Caveats

- One machine, one run per configuration; expect roughly ±10% run-to-run variance on speculative decoding.
- The hidden-test coding set is small (8 tasks) and checks correctness only.
- The GPU ran at the stock 370 W limit; core reached 73 °C at 352 W with fans at 65%.

## Credits

Meta (model, INT4 QAT, DFlash-2 drafter), NevermindNilas (glimmer-turbo), ApatheticMioz (W8 attention patch and the
Windows port), JakeATX (llamAmpere), AtomicChat (uncensor LoRA), the llama.cpp project.
