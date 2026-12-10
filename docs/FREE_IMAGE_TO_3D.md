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

1. Generate a **shape-only** GLB/STL with Hunyuan3D 2.1 on a free HF Space or free Colab T4.
2. Download the mesh immediately; do not rely on the Space retaining it.
3. Run `mars5-measure` with a reference-object photo to establish scale.
4. Re-enter the mesh in `mars5-intake` (stage: mesh) or run `mars5-run --measurement ...`.

TRELLIS is the MIT-licensed fallback. TripoSR is the quick draft. Meshy Free is an occasional
fallback, not a production API.

## Hard gate

A `.glb`/`.gltf` from an image generator is **blocked** by `mars5-run` unless a confirmed
reference-object measurement is supplied. The model does not infer scale from a single image.

## Why not runtime web scraping

The workflow uses curated, versioned resin data and explicit calibration. It does not fetch
random printer settings from the web during a job: that would make output non-reproducible and
could bypass the validation/sign-off gates.
