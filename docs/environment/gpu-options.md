# GPU options for SubstituteRank (budget USD 10)

Researched 2026-12-22 from the sources linked below. Prices and quotas change often; re-check
before renting. Workload: about 10–20 GPU-hours in total (bge-small bi-encoder, DeBERTa-v3-base
cross-encoder teacher for 3–6 h, MiniLM student, encoding 1.2M texts), PyTorch + transformers,
driven headlessly by a coding agent.

## Free and credit-based platforms

| Platform | Free amount | GPU | Session limit | Automation / CLI | Fit for our workload | Source |
|---|---|---|---|---|---|---|
| Modal (Starter) | USD 30 of compute per month, no monthly fee | T4 $0.54/h, L4 $0.74/h, A10 $0.99/h (24 GB); CPU and RAM billed on top | Function timeout limit not checked (unverified) | Python SDK + `modal run`; fully headless; spend limits available | **Good.** The free USD 30 covers about 25–30 L4-hours with CPU and RAM included, so the whole workload fits. L4 supports bf16. Whether a card is required was not checked (unverified) | https://modal.com/pricing |
| Kaggle Notebooks | Free; about 30 GPU-h per week (secondary source only) | 2× T4 (default), also L4 and others via `--accelerator`; some only for specific competitions | About 9 h per session (secondary source only) | `kaggle kernels push --accelerator NvidiaTeslaT4`, `kernels status`, `kernels output`; data goes in as a private Kaggle dataset | **Good** for the bi-encoder, encoding and distillation; the teacher works with checkpoint and resume. T4 has no bf16, so run DeBERTa-v3 fp16 with care. Phone verification needed for GPU and internet (secondary source) | https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md ; quota: https://www.facebook.com/fb-answers/how-to-use-kaggle-gpu/ (unofficial, unverified) |
| Lightning AI (Free plan) | 1 free **CPU** Studio; no monthly GPU credits listed for Free (Pro gets 240 per year) | T4 $0.55/h, L4 $0.79/h pay as you go | T4/L4 unlimited; free Studio restarts every 4 h | SSH and local IDE supported; phone number required | Fair. Paid only, and dearer than RunPod community | https://lightning.ai/pricing |
| Google Colab (free) | Free, but GPU "heavily restricted"; limits not published | Varies (not published) | At most 12 h; idle timeout | **SSH and remote control are disallowed** on free runtimes; no official headless CLI | Poor. An agent cannot drive it unattended | https://research.google.com/colaboratory/faq.html |
| SageMaker Studio Lab | Free | T4 (G4dn.xlarge), 16 GB RAM, 15 GB storage | 4 h per session and 4 GPU-h per 24 h | Browser JupyterLab only; "access beyond our standard user interface may result in suspension"; waitlist of 1–5 days; phone needed, and the FAQ says SMS can arrive garbled in Vietnam | Poor. 4 h/day, and no automation | https://studiolab.sagemaker.aws/faq |
| Hugging Face ZeroGPU | Free account: 5 min/day (PRO: 40 min/day) | Half or full RTX Pro 6000 Blackwell (48/96 GB) | 60 s per call by default (you can set a custom `duration`) | Spaces `@spaces.GPU` only, made for inference demos | Not usable for training | https://huggingface.co/docs/hub/spaces-zerogpu |
| Paperspace / DO Gradient | Free notebook tier claimed by a third-party review | unverified | unverified | unverified | Unverified; skipped | https://getdeploying.com/paperspace (snippet only) |
| New 2026 free-GPU programs | None found in this pass beyond the above (Modal also offers academic grants of up to USD 10k by application) | — | — | — | Grant is optional and slow | https://modal.com/pricing |

## What USD 10 buys (on-demand, single GPU, before storage)

| Provider | GPU (VRAM) | USD/h | Hours for USD 10 | Source |
|---|---|---|---|---|
| RunPod community | RTX A5000 (24 GB) | 0.16 | ~62 | RunPod GraphQL pricing via Firecrawl `runpod-io/list_gpu_pricing`, read 2026-12-22 |
| RunPod community | RTX A4000 (16 GB) | 0.17 | ~58 | same |
| RunPod community | RTX 3090 (24 GB) | 0.22 | ~45 | same |
| RunPod community | RTX 4090 (24 GB) | 0.34 | ~29 | same |
| Vast.ai on-demand (min) | RTX A5000 / RTX PRO 4000 / A10 (24 GB) | 0.23 | ~43 | Vast `bundles` API via Firecrawl `vast-ai/gpu_pricing_summary` (only 64 offers sampled) |
| Vast.ai on-demand (min) | T4 (16 GB) / RTX A4000 (16 GB) | 0.15 / 0.11 | ~66 / ~90 | same |
| Thunder Compute | RTX A6000 (48 GB), cheapest option | 0.35 | ~28 | https://www.thundercompute.com/pricing |
| Modal | L4 (24 GB) + 4 cores + 16 GiB RAM | ~1.06 | ~9 (but USD 30/mo free first) | https://modal.com/pricing |

RunPod sells on-demand pods only, billed per second, and has no spot instances
(https://www.runpod.io/pricing). Listed prices do not guarantee stock. The 0.16 A5000 price is a
floor, and actual community stock may cost more.

## Recommendation

1. **Kaggle Notebooks: USD 0, runs the whole workload, already scriptable.** Run the bi-encoder,
   the encoding and the distillation here, plus the teacher with a checkpoint each epoch.
   *Agent:* `kaggle datasets create` (parquet) → `kaggle kernels push -p job/ --accelerator NvidiaTeslaT4`
   → poll `kaggle kernels status` → `kaggle kernels output` to download checkpoints and metrics.
2. **Modal Starter: USD 0 within the USD 30/month credit, with a 24 GB L4 and bf16.** This is the
   best home for the DeBERTa-v3 teacher if signup needs no card, or if a card is acceptable with a
   USD 10 spend limit.
   *Agent:* `pip install modal && modal token new` once; then `modal run --detach train.py` with a
   `modal.Volume` for data and checkpoints; `modal volume get` to fetch the results.
3. **RunPod community RTX A5000 / 3090: paid fallback, about 45–62 h for USD 10.** The key is
   already set up (O-13), and USD 10 covers the whole 20 h workload about twice over.
   *Agent:* `runpodctl` or the REST API to create a pod → SSH/rsync the parquet in → run → rsync the
   results out → stop and terminate the pod, then delete the volume (O-14 cap).

Avoid Colab free, Studio Lab and ZeroGPU: they ban or prevent unattended agent control.

## Unverified items to confirm at signup

- Kaggle's weekly GPU hours and per-session limit (the official docs page returned 404; the figures come from a secondary source).
- Whether Modal Starter needs a payment card before the USD 30 credit applies, and Modal's maximum function timeout.
- Whether the Paperspace/Gradient free tier still exists.
- How much RunPod and Vast stock is actually available at the listed floor prices.
