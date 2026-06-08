"""把每個 PLY 算成一段環繞/擺動的 GIF —— 純 CPU rasterizer,不碰 OpenGL/three。

讀 PLY → 正交投影 + z-buffer(painter's algorithm)splat → 逐幀 → 組 GIF。
因為不用 OpenGL,WSLg / headless 環境都照跑。

用法:
    ply-gif                            # 遞迴掃當前目錄,每個 ply 旁邊輸出 <stem>_orbit.gif
    ply-gif clouds results             # 指定資料夾/檔案
    ply-gif --mode orbit clouds        # 轉整圈(預設 rock 來回擺)
    ply-gif --frames 48 --size 600 --fps 24 --amp 40 --elev 12 --psize 2

說明:單視角 stereo 點雲(2.5D)背面是空的,所以預設 rock(±amp° 來回擺)比 orbit 整圈耐看。
"""
import argparse
import sys
import math
from pathlib import Path

import numpy as np
from PIL import Image
from plyfile import PlyData

BASE = Path.cwd()


def collect_plys(args):
    roots = [Path(a) for a in args] or [Path(".")]
    files = []
    for r in roots:
        if r.is_file() and r.suffix.lower() == ".ply":
            files.append(r)
        elif r.is_dir():
            files += sorted(r.rglob("*.ply"))
    seen, out = set(), []
    for f in files:
        rp = f.resolve()
        if rp not in seen:
            seen.add(rp)
            out.append(f)
    return out


def load_ply(path):
    """回傳 (xyz float32 [N,3], rgb uint8 [N,3])。沒有顏色就給中性灰。"""
    v = PlyData.read(str(path))["vertex"].data
    names = v.dtype.names
    xyz = np.stack([v["x"], v["y"], v["z"]], axis=1).astype(np.float32)
    if {"red", "green", "blue"} <= set(names):
        rgb = np.stack([v["red"], v["green"], v["blue"]], axis=1).astype(np.uint8)
    else:
        rgb = np.full((len(xyz), 3), 160, np.uint8)
    return xyz, rgb


def render_frame(Xc, Yc, Zc, rgb, W, H, s, cx, cy, az, elev, psize, bg):
    """正交投影 + painter's algorithm splat,回傳 H×W×3 uint8。"""
    ca, sa = math.cos(az), math.sin(az)
    # 繞垂直(y)軸轉
    Xr = Xc * ca + Zc * sa
    Zr = -Xc * sa + Zc * ca
    Yr = Yc
    if elev:
        ce, se = math.cos(elev), math.sin(elev)
        Yr, Zr = Yr * ce - Zr * se, Yr * se + Zr * ce
    col = (cx + s * Xr)
    row = (cy - s * Yr)            # +y 朝上(與 web viewer 一致)
    depth = Zr                     # 相機在 +Z:深度越大越近,最後畫(蓋住遠的)

    # 把 psize×psize 的 splat 偏移先攤平,再做一次全域深度排序,避免 splat 跨點蓋錯
    offs = [(dx, dy) for dy in range(psize) for dx in range(psize)]
    k = len(offs)
    COL = np.concatenate([col + dx for dx, _ in offs]).astype(np.int32)
    ROW = np.concatenate([row + dy for _, dy in offs]).astype(np.int32)
    DEP = np.tile(depth, k)
    C = np.tile(rgb, (k, 1))

    order = np.argsort(DEP, kind="stable")   # 由遠到近;近的排後面 → 後畫 → 蓋住遠的
    ro, co, cc = ROW[order], COL[order], C[order]
    m = (ro >= 0) & (ro < H) & (co >= 0) & (co < W)

    img = np.empty((H, W, 3), np.uint8)
    img[:] = bg
    img[ro[m], co[m]] = cc[m]
    return img


def make_gif(path, args):
    xyz, rgb = load_ply(path)
    n = len(xyz)
    if n == 0:
        return None, 0   # 空雲(0 點),交給 main 標「跳過」
    if args.flip_xyz:
        xyz = -xyz       # calib 雲的座標慣例跟 out_sift 相反(x,y,z 全反),繞質心點反演校正
    if args.max_points and n > args.max_points:
        stride = int(math.ceil(n / args.max_points))   # 等距抽樣(可重現,不靠亂數)
        xyz, rgb = xyz[::stride], rgb[::stride]

    center = xyz.mean(axis=0)
    Xc, Yc, Zc = (xyz[:, 0] - center[0]), (xyz[:, 1] - center[1]), (xyz[:, 2] - center[2])

    # 取涵蓋半徑(用百分位數擋離群點),保證任何旋轉角都不會被裁切
    rad_xz = np.sqrt(Xc * Xc + Zc * Zc)
    R = max(np.percentile(rad_xz, 99.5), np.percentile(np.abs(Yc), 99.5), 1e-6)
    W = H = args.size
    margin = 0.06 * args.size
    s = (min(W, H) / 2 - margin) / R
    cx, cy = W / 2.0, H / 2.0
    bg = np.array(args.bg, np.uint8)
    amp = math.radians(args.amp)
    elev = math.radians(args.elev)

    frames = []
    for f in range(args.frames):
        t = f / args.frames
        if args.mode == "orbit":
            az = 2 * math.pi * t                 # 整圈,線性 → 無縫循環
        else:
            az = amp * math.sin(2 * math.pi * t)  # 來回擺,正弦一個週期 → 無縫循環
        img = render_frame(Xc, Yc, Zc, rgb, W, H, s, cx, cy, az, elev, args.psize, bg)
        frames.append(Image.fromarray(img).convert("P", palette=Image.ADAPTIVE, colors=256))

    out = path.with_name(path.stem + args.suffix + ".gif")
    frames[0].save(
        out, save_all=True, append_images=frames[1:], loop=0,
        duration=int(1000 / args.fps), disposal=2, optimize=True,
    )
    return out, len(xyz)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*", help="資料夾或 .ply(預設當前目錄)")
    ap.add_argument("--mode", choices=["rock", "orbit"], default="rock", help="rock=來回擺(預設) / orbit=轉整圈")
    ap.add_argument("--frames", type=int, default=36)
    ap.add_argument("--size", type=int, default=480, help="輸出邊長(px)")
    ap.add_argument("--fps", type=float, default=20.0)
    ap.add_argument("--amp", type=float, default=35.0, help="rock 模式的擺動幅度(度)")
    ap.add_argument("--elev", type=float, default=0.0, help="俯仰角(度,正=從上往下看)")
    ap.add_argument("--psize", type=int, default=2, help="點的 splat 邊長(px)")
    ap.add_argument("--max-points", type=int, default=0, help=">0 時等距抽樣到上限,加速")
    ap.add_argument("--flip-xyz", action="store_true", help="x,y,z 全反(calib 雲座標慣例與 out_sift 相反時用)")
    ap.add_argument("--bg", type=int, nargs=3, default=[11, 13, 16], help="背景 RGB")
    ap.add_argument("--suffix", default="_orbit", help="輸出檔名後綴")
    args = ap.parse_args()

    files = collect_plys(args.paths)
    if not files:
        print("找不到任何 .ply 檔案。")
        sys.exit(1)
    print(f"共 {len(files)} 個 ply,mode={args.mode} frames={args.frames} size={args.size}")
    for i, f in enumerate(files, 1):
        try:
            out, npts = make_gif(f, args)
            if out is None:
                print(f"  [{i}/{len(files)}] {f}  ⊘ 跳過(空雲,0 點)")
                continue
            mb = out.stat().st_size / 1e6
            print(f"  [{i}/{len(files)}] {f}  →  {out.name}  ({npts:,} pts, {mb:.1f} MB)")
        except Exception as e:
            print(f"  [{i}/{len(files)}] {f}  ✗ 失敗: {e}")


if __name__ == "__main__":
    main()
