# Install

**Supported printer:** Elegoo Mars 5 Ultra only. Other printers are on the roadmap.
**Supported hosts:** Windows 10/11, macOS 12+, Linux with glibc 2.35+ (Ubuntu 22.04+ class).
**Python:** 3.11 or newer.

## One-line install

```sh
# macOS / Linux
curl -fsSL https://raw.githubusercontent.com/BBridgeers/mars5-ultra-pipeline/main/install.sh | bash
```

```powershell
# Windows PowerShell
irm https://raw.githubusercontent.com/BBridgeers/mars5-ultra-pipeline/main/install.ps1 | iex
```

The installer is per-user and does not use `sudo`/Administrator. It installs under
`MARS5_HOME`:

- macOS/Linux: `~/.mars5`
- Windows: `%LOCALAPPDATA%\mars5`

It creates a Python environment, installs the package, downloads the pinned Encrust 0.9.0 and
UVtools 7.2.0 builds for the host, verifies their SHA-256, writes the resin config, and installs
the Hermes skill if `hermes` is on PATH. The tools are not bundled in the repo.

## Manual install

```sh
git clone https://github.com/BBridgeers/mars5-ultra-pipeline.git
cd mars5-ultra-pipeline
python3 -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
python -m pip install .
```

Install Encrust and UVtools from their release pages:

- Encrust: <https://github.com/vvvlladimir/Encrust/releases/tag/v0.9.0>
- UVtools: <https://github.com/sn4k3/UVtools/releases/tag/v7.2.0>

Place them under `MARS5_HOME/tools` or set:

```sh
export MARS5_ENCRUST=/path/to/encrust
export MARS5_UVTOOLS=/path/to/UVtoolsCmd
```

Copy `profiles/bench_resin.toml` to `MARS5_HOME/profiles/bench_resin.toml` and initialize the
resin registry:

```sh
mars5-resin init
```

## Verify

```sh
python -m unittest discover -s tests -v
mars5-resin list
mars5-intake --no-browser
```

The GUI binds to `127.0.0.1:8765` by default. Do not expose it to a network; it has no
authentication.

## Platform notes

### macOS

Encrust is not code-signed; the upstream installer instructions require clearing quarantine:

```sh
xattr -dr com.apple.quarantine /Applications/Encrust.app
```

UVtools ships an app bundle; the installer locates `UVtoolsCmd` inside it. macOS 13 Monterey or
newer is recommended for UVtools.

### Linux

UVtools may require its documented native dependencies. Use the upstream installer if the
portable zip does not start. Encrust needs Vulkan-capable graphics; a headless server can run the
CLI pipeline but not the GUI.

pymeshlab needs the OpenGL runtime on headless Ubuntu/Debian:

```sh
sudo apt-get update && sudo apt-get install -y libopengl0
```

### Windows

The installer uses PowerShell 5+ and `Expand-Archive`. Python from python.org or the Microsoft
Store works. Add `%LOCALAPPDATA%\mars5\venv\Scripts` to PATH for the `mars5-*` commands.

## Uninstall

The project never writes outside `MARS5_HOME` (except an optional Hermes skill). Remove the data
directory and the skill:

```sh
rm -rf "$MARS5_HOME"
rm -rf "${HERMES_HOME:-$HOME/.hermes}/skills/mars5-ultra-pipeline"
```

Windows:

```powershell
Remove-Item -Recurse -Force "$env:LOCALAPPDATA\mars5"
Remove-Item -Recurse -Force "$HOME\.hermes\skills\mars5-ultra-pipeline"
```

No printer state is changed by uninstalling.
