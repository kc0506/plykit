# plykit

Lightweight tools for inspecting **PLY point clouds** — a browser-based viewer and an
orbit/rock **GIF renderer**. Both recursively discover `.ply` files and **require no
OpenGL**, so they run fine over SSH, in headless boxes, and on WSL even when WSLg is broken.

- **`ply-viewer`** — one localhost server, rendering happens in your browser (three.js).
  Recursively lists every `.ply` in a sidebar; click / `n` / `p` to switch. All clouds are
  prefetched on startup so switching is instant. Pure stdlib on the server side.
- **`ply-gif`** — turns each cloud into a looping turntable GIF using a pure-NumPy
  rasterizer (orthographic projection + painter's-algorithm splatting). No GPU needed.

## Run without installing (uvx)

```bash
# browser viewer — scans the current dir recursively, opens a localhost server
uvx --from git+https://github.com/kc0506/plykit ply-viewer

# orbit/rock GIFs — one <stem>_orbit.gif next to each .ply
uvx --from git+https://github.com/kc0506/plykit ply-gif
```

Pin a version with `...plykit@v0.1.0`. Install as a persistent tool instead:

```bash
uv tool install git+https://github.com/kc0506/plykit
ply-viewer        # now on PATH
ply-gif
```

## ply-viewer

```bash
ply-viewer                 # scan ./ recursively
ply-viewer clouds results  # specific folders / files
ply-viewer --port 8123 .
```

Open the printed `http://localhost:PORT` in a browser (WSL2 forwards localhost
automatically). In-browser controls:

| key / action        | effect                          |
|---------------------|---------------------------------|
| sidebar click       | switch cloud                    |
| `n` / `→` · `p` / `←` | next / previous               |
| `r`                 | reset view (auto-fit)           |
| `f`                 | flip x/y/z (mirrored convention)|
| drag / wheel        | orbit / zoom                    |
| top-right slider    | point size                      |

A corner gizmo shows the X/Y/Z orientation. Clouds whose path contains `out_calib` are
auto-flipped (negated convention); use `f` for anything else.

## ply-gif

```bash
ply-gif                     # rock (±35°) turntable, 36 frames, 480px
ply-gif --mode orbit .      # full 360° spin
ply-gif --flip-xyz calib/   # for clouds stored with the opposite axis convention
```

Useful flags: `--mode {rock,orbit}`, `--frames`, `--size`, `--fps`, `--amp` (rock degrees),
`--elev` (pitch), `--psize` (splat px), `--max-points` (subsample big clouds), `--bg R G B`,
`--suffix`. `rock` (sine sweep) suits single-view 2.5D stereo clouds whose back side is empty;
`orbit` suits full objects.

## Develop

```bash
git clone https://github.com/kc0506/plykit && cd plykit
uv run ply-viewer .        # runs from source; editing src/plykit/viewer.html hot-reloads on F5
```

## License

MIT
