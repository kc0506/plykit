"""Web 版 PLY 瀏覽器 —— 遞迴抓 PLY,瀏覽器內點選切換,完全不碰 OpenGL/VTK。

本機只開一個 localhost server,渲染跑在瀏覽器裡(three.js,走 CDN)。
所以即使 WSLg / X / GL 掛掉也照常運作。

用法:
    ply-viewer                       # 預設遞迴掃 ./out_sift
    ply-viewer . results             # 指定一個或多個資料夾/檔案
    ply-viewer --port 8123 clouds

開啟後把印出的 http://localhost:PORT 貼到瀏覽器即可(WSL2 的 localhost 會自動轉發)。

前端是同目錄的 viewer.html,server 每次請求現讀磁碟 —— 從原始碼跑時改 viewer.html 存檔後
直接 F5 即生效,Python server 不用重啟。

瀏覽器內操作:
    左側清單點選         切換 ply
    n / →  ·  p / ←      下一個 / 上一個
    r                    重設視角(auto-fit)
    滑鼠拖曳 / 滾輪       轉視角 / 縮放
    右上滑桿              調點大小
"""
import json
import sys
import socket
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

BASE = Path.cwd()
VIEWER_HTML = Path(__file__).resolve().parent / "viewer.html"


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


def rel_label(p):
    try:
        return str(p.resolve().relative_to(BASE))
    except ValueError:
        return str(p)


class Handler(BaseHTTPRequestHandler):
    files = []

    def log_message(self, *a):
        pass  # 安靜

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            try:
                html = VIEWER_HTML.read_bytes()  # 每次現讀磁碟 → 改 viewer.html 後 F5 即生效
            except OSError:
                self._send(500, b"viewer.html not found", "text/plain")
                return
            self._send(200, html, "text/html; charset=utf-8")
        elif u.path == "/api/list":
            body = json.dumps([rel_label(f) for f in self.files]).encode("utf-8")
            self._send(200, body, "application/json")
        elif u.path == "/ply":
            q = parse_qs(u.query)
            try:
                i = int(q.get("id", ["-1"])[0])
                data = self.files[i].read_bytes()
            except (ValueError, IndexError, OSError):
                self._send(404, b"not found", "text/plain")
                return
            self._send(200, data, "application/octet-stream")
        else:
            self._send(404, b"not found", "text/plain")


def find_port(start):
    for p in range(start, start + 50):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    return start


def main():
    argv = sys.argv[1:]
    port = 8000
    if "--port" in argv:
        k = argv.index("--port")
        port = int(argv[k + 1])
        argv = argv[:k] + argv[k + 2:]

    files = collect_plys(argv)
    if not files:
        print("找不到任何 .ply 檔案。用法: ply-viewer [資料夾或 .ply ...](預設掃當前目錄)")
        sys.exit(1)

    Handler.files = files
    port = find_port(port)
    url = f"http://localhost:{port}"
    print(f"載入 {len(files)} 個 ply,server 啟動於 {url}")
    print("把上面的網址貼到 Windows 瀏覽器即可(Ctrl-C 結束)。")
    # 試著自動在 Windows 開瀏覽器(失敗就忽略,手動貼即可)
    for opener in (["explorer.exe", url], ["wslview", url]):
        try:
            subprocess.Popen(opener, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            break
        except FileNotFoundError:
            continue

    httpd = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n結束。")
        httpd.shutdown()


if __name__ == "__main__":
    main()
