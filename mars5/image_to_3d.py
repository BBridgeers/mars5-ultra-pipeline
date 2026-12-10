"""Free/consented image-to-3D backends.

The pipeline does not bundle a paid image generator. This module calls public Gradio Spaces
through ``gradio_client``; it never uses an API key. The caller must pass explicit consent because
the image leaves the machine.

Supported:
  hunyuan  — tencent/Hunyuan3D-2.1, shape-only / GLB
  triposr  — stabilityai/TripoSR, fast draft; public Space currently unstable
  trellis  — trellis-community/TRELLIS; anonymous ZeroGPU quota applies
  meshy-free — not automated; returns instructions

No backend guarantees a print-ready mesh. The output always goes through the local mesh gate.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
import urllib.request
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

from .artifacts import sha256_file
from .paths import data_root

BACKENDS = ("hunyuan", "triposr", "trellis", "meshy-free")
MESH_SUFFIXES = {".glb", ".gltf", ".obj", ".stl", ".ply", ".3mf"}
HUNYUAN_SPACE = "tencent/Hunyuan3D-2.1"
TRELLIS_SPACE = "trellis-community/TRELLIS"
TRIPOSR_SPACE = "stabilityai/TripoSR"


class ImageBackendError(RuntimeError):
    pass


@dataclass
class ImageResult:
    backend: str
    vendor: str
    space: str
    endpoint: str
    image_path: str
    image_sha256: str
    mesh_path: str
    mesh_sha256: str
    generated_at: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _find_mesh(value: Any) -> str | None:
    """Find the preferred mesh path/URL anywhere in a Gradio result."""
    found: list[str] = []

    def walk(item: Any) -> None:
        if isinstance(item, str):
            path = item.split("?", 1)[0]
            if Path(path).suffix.lower() in MESH_SUFFIXES:
                found.append(item)
        elif isinstance(item, dict):
            for child in item.values():
                walk(child)
        elif isinstance(item, (list, tuple)):
            for child in item:
                walk(child)

    walk(value)
    if not found:
        return None
    order = {".glb": 0, ".gltf": 1, ".stl": 2, ".obj": 3, ".ply": 4, ".3mf": 5}
    return sorted(found, key=lambda p: order.get(Path(p.split("?", 1)[0]).suffix.lower(), 99))[0]


def _copy_mesh(source: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    source_path = Path(source)
    suffix = source_path.suffix.lower()
    if suffix not in MESH_SUFFIXES:
        # Gradio sometimes gives a path with no suffix; sniff the magic/headers.
        raise ImageBackendError(f"image backend returned an unsupported mesh: {source}")
    target = out_dir / f"generated{suffix}"
    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source, timeout=120) as response, target.open("wb") as fh:
            shutil.copyfileobj(response, fh)
    else:
        if not source_path.is_file():
            raise ImageBackendError(f"image backend returned a missing file: {source}")
        shutil.copy2(source_path, target)
    return target


def _client(space: str):
    try:
        from gradio_client import Client
    except Exception as exc:
        raise ImageBackendError(
            "gradio_client is not installed. Install the image extra: "
            "python -m pip install 'mars5-ultra-pipeline[image]'"
        ) from exc
    return Client(space)


def _hunyuan(image: Path, out_dir: Path, space: str) -> tuple[Path, str, str]:
    from gradio_client import handle_file
    client = _client(space)
    result = client.predict(
        image=handle_file(str(image)),
        steps=30,
        guidance_scale=5.0,
        seed=1234,
        octree_resolution=256,
        check_box_rembg=True,
        num_chunks=8000,
        randomize_seed=True,
        api_name="/shape_generation",
    )
    found = _find_mesh(result)
    if not found:
        raise ImageBackendError("Hunyuan returned no mesh path")
    return _copy_mesh(found, out_dir), space, "/shape_generation"


def _triposr(image: Path, out_dir: Path, space: str) -> tuple[Path, str, str]:
    from gradio_client import handle_file
    client = _client(space)
    processed = client.predict(
        image=handle_file(str(image)),
        do_remove_background=True,
        foreground_ratio=0.85,
        api_name="/preprocess",
    )
    source = processed[0] if isinstance(processed, (list, tuple)) else processed
    result = client.predict(source, 256, api_name="/generate")
    found = _find_mesh(result)
    if not found:
        raise ImageBackendError("TripoSR returned no mesh path")
    return _copy_mesh(found, out_dir), space, "/generate"


def _trellis(image: Path, out_dir: Path, space: str) -> tuple[Path, str, str]:
    space = os.environ.get("MARS5_TRELLIS_SPACE", space or TRELLIS_SPACE)
    if not space or space == "microsoft/TRELLIS":
        raise ImageBackendError(
            "The original microsoft/TRELLIS Space does not accept user uploads. "
            "Use the default trellis-community/TRELLIS Space or set MARS5_TRELLIS_SPACE."
        )
    from gradio_client import handle_file
    client = _client(space)
    # API confirmed from trellis-community/TRELLIS: image + empty gallery + sampling params.
    result = client.predict(
        image=handle_file(str(image)),
        multiimages=[],
        seed=42,
        ss_guidance_strength=7.5,
        ss_sampling_steps=12,
        slat_guidance_strength=3.0,
        slat_sampling_steps=12,
        multiimage_algo="stochastic",
        mesh_simplify=0.95,
        texture_size=1024,
        api_name="/generate_and_extract_glb",
    )
    found = _find_mesh(result)
    if not found:
        raise ImageBackendError("TRELLIS returned no mesh path")
    return _copy_mesh(found, out_dir), space, "/generate_and_extract_glb"


def generate(
    image: str | Path,
    *,
    backend: str = "hunyuan",
    out_dir: str | Path | None = None,
    consent: bool = False,
    space: str | None = None,
) -> ImageResult:
    if backend not in BACKENDS:
        raise ImageBackendError(f"unknown backend {backend!r}; choose {', '.join(BACKENDS)}")
    if not consent:
        raise ImageBackendError("cloud image generation requires explicit --consent")
    image_path = Path(image).expanduser()
    if not image_path.is_file():
        raise ImageBackendError(f"image does not exist: {image_path}")
    if image_path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}:
        raise ImageBackendError(f"unsupported image type: {image_path.suffix}")
    if backend == "meshy-free":
        raise ImageBackendError(
            "Meshy Free is not an automated backend here. Use the remote Meshy MCP or web app, "
            "download the GLB, then re-enter it as a mesh."
        )
    out_dir = Path(out_dir) if out_dir else data_root() / "image-to-3d" / str(int(time.time()))
    if backend == "hunyuan":
        mesh, used_space, endpoint = _hunyuan(image_path, out_dir, space or HUNYUAN_SPACE)
    elif backend == "triposr":
        mesh, used_space, endpoint = _triposr(image_path, out_dir, space or TRIPOSR_SPACE)
    else:
        mesh, used_space, endpoint = _trellis(image_path, out_dir, space or TRELLIS_SPACE)
    result = ImageResult(
        backend=backend,
        vendor="Tencent" if backend == "hunyuan" else ("Stability AI / Tripo" if backend == "triposr" else "Microsoft"),
        space=used_space,
        endpoint=endpoint,
        image_path=str(image_path.resolve()),
        image_sha256=sha256_file(image_path),
        mesh_path=str(mesh.resolve()),
        mesh_sha256=sha256_file(mesh),
        generated_at=__import__("datetime").datetime.now(
            __import__("datetime").timezone.utc).isoformat(timespec="seconds"),
    )
    (out_dir / "image-to-3d.json").write_text(
        json.dumps(result.as_dict(), indent=2, sort_keys=True), encoding="utf-8"
    )
    return result


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(prog="mars5-image", description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--backend", choices=BACKENDS, default="hunyuan")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--space", help="override the Gradio Space id")
    parser.add_argument("--consent", action="store_true",
                        help="required: the image will be uploaded to the selected public Space")
    args = parser.parse_args(argv)
    try:
        result = generate(args.image, backend=args.backend, out_dir=args.out,
                          consent=args.consent, space=args.space)
    except (ImageBackendError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result.as_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
