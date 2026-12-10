# Changelog

## 0.2.2 — clean-install proof and first-print packet

- Verified the Windows installer in a disposable `MARS5_HOME`: fresh venv, package, pinned
  Encrust and UVtools, config and Hermes skill all installed; `mars5-doctor` reported every check
  passing.
- Added `docs/FIRST_PRINT.md`: operator checklist for calibration, sign-off, USB and touchscreen
  start.
- Clarified the TRELLIS/doctor text; TripoSR public Spaces remain down.

## 0.2.1 — fallback and packaging fixes

- Wired the `trellis-community/TRELLIS` image-to-3D fallback. Anonymous ZeroGPU quota can reject a
  free call; set `HF_TOKEN` or wait for quota. The original Microsoft Space does not accept uploads.
- Kept TripoSR explicitly experimental: its official public Space is currently in `RUNTIME_ERROR`.
- Removed stale “repo is private” installer comments and a duplicated README paragraph.

## 0.2.0 — seamless front half

- Local drag-and-drop intake GUI with a browser two-point measurement picker and background
  pipeline run queue.
- Sign-off, accept-unknown and USB export controls in the GUI and the review page, all bound to
  the exact job and slice hash.
- `mars5-image` free image-to-3D adapter. Hunyuan3D 2.1 shape-only was exercised end to end:
  320,416 faces, watertight, one shell, GLB inspected by the mesh gate. TripoSR and TRELLIS remain
  experimental fallbacks while their public Spaces are unstable.
- `mars5-doctor` preflight for Python, tools, ledger/profile storage and optional image backend.
- Documentation updated for the wired front half and the remaining hardware/calibration limits.

## 0.1.0 — initial public distribution

- Mars 5 Ultra-only offline pipeline: mesh repair/scale, plate fit, Encrust slice, UVtools
  exact-artifact validation.
- Closed-loop failure classifier and safe retry runner with a fresh slice hash and ledger event per
  attempt.
- Reference-object photo measurement with per-dimension provenance and approximate silhouette
  overlay.
- Self-contained rotatable review page and `handoff.md`/`handoff.json`; explicit not-physically-
  validated status.
- Searchable 139-row Elegoo Mars 5 Ultra resin selector and named resin registry with bottle
  metadata.
- Local drag-and-drop intake GUI.
- Manual USB exporter with manifest and hash verification.
- Pinned Encrust/UVtools installer for Windows/macOS/Linux.
- Apache License 2.0, with a NOTICE covering third-party tools and trademarks.
