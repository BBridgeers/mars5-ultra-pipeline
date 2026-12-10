# Zero-cost image-to-3D options

The pipeline deliberately does not bundle a paid image generator. A flat image needs a separate
image-to-3D step before the mesh gate.

| Option | Cost / key | Quality | Requirements and caveats |
|---|---|---|---|
| **Hunyuan3D 2.1 — shape only** | Free HF Space / free Colab; no API key | High-detail open model | 10 GB VRAM for shape; texture is not needed for resin. Tencent community terms; not MIT; check current license and regional restrictions |
| **TRELLIS v1** | Free HF Space / free GPU; MIT | High quality | About 16 GB VRAM; Linux-tested, Windows less proven; free T4 is borderline |
| **TripoSR** | Free HF Space; MIT | Fast drafts, lower detail | About 6 GB VRAM; CPU fallback works but is slow; simple objects fare best |
| **Meshy Free** | 100 credits/month; no API key | Meshy quality | No API key; API/CLI still require Pro. Remote MCP can generate on Free; roughly 3 image jobs/month; CC BY 4.0 |
| **Local MX230** | “Free” | Not viable | 2 GB GPU cannot host these models; CPU TripoSR is a draft path only |

## Recommended zero-cash route

1. Prefer **`mars5-image --backend hunyuan`** (shape-only, free HF Space, no API key). It downloads
   the GLB into a per-request folder and writes `image-to-3d.json`.
2. The GUI **Run pipeline** path calls the same adapter when the image stage has a confirmed
   measurement and cloud consent.
3. TRELLIS is wired to the running `trellis-community/TRELLIS` Space. Anonymous ZeroGPU quota
   can reject a job (`exceeded your ZeroGPU quota`); set `HF_TOKEN` or wait for the quota window.
   The original `microsoft/TRELLIS` Space does not accept uploads.
4. TripoSR is a fallback only when its public Space is healthy. Its official Space has been
   observed in `RUNTIME_ERROR`; use `--space` with a verified replacement.
5. Meshy Free remains manual; it is not an API-key-free automation promise.
6. The generated mesh still goes through repair, scale, supports and UVtools. The image model
   does not guarantee a print-ready mesh.

## Hard gate

A `.glb`/`.gltf` from an image generator is **blocked** by `mars5-run` unless a confirmed
reference-object measurement is supplied. The model does not infer scale from a single image.

## Why not runtime web scraping

The workflow uses curated, versioned resin data and explicit calibration. It does not fetch
random printer settings from the web during a job: that would make output non-reproducible and
could bypass the validation/sign-off gates.
