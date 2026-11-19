#!/usr/bin/env python3
"""Serve a local browser build.

With --game, the extracted folder is also available at /__game__/ on this
same loopback origin, so the page can copy it into browser storage without a
folder picker. Nothing is exposed off this machine.
"""

import argparse
import functools
import http.server
import json
import os
from pathlib import Path
from urllib.parse import unquote, urlsplit


class Handler(http.server.SimpleHTTPRequestHandler):
    game_root = None
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".wasm": "application/wasm",
        ".js": "text/javascript",
        ".json": "application/json",
    }

    def send_game(self, url_path):
        root = self.game_root
        if root is None:
            self.send_error(404, "No local game folder")
            return None
        if url_path == "/__game__/manifest.json":
            paths = sorted(
                path.relative_to(root).as_posix()
                for path in root.rglob("*")
                if path.is_file()
            )
            payload = json.dumps(paths).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return None
        relative = url_path.removeprefix("/__game__/")
        parts = Path(relative).parts
        if not relative or relative.startswith("/") or any(part in ("", ".", "..") for part in parts):
            self.send_error(403, "Path outside game folder")
            return None
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            self.send_error(404, "File not found")
            return None
        try:
            stream = path.open("rb")
        except OSError:
            self.send_error(404, "File not found")
            return None
        stat = os.fstat(stream.fileno())
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(stat.st_size))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        return stream

    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    token = None

    def parse_request(self):
        # With --token, only /<token>/... is served, with the prefix taken
        # off; any other path is a 404. The page's own URLs are relative, so
        # it keeps working under the prefix.
        if not super().parse_request():
            return False
        if self.token is not None:
            prefix = f"/{self.token}/"
            if not self.path.startswith(prefix):
                self.send_error(404, "File not found")
                return False
            self.path = self.path[len(prefix) - 1:]
        return True

    def list_directory(self, path):
        self.send_error(404, "Directory listing disabled")
        return None

    def translate_path(self, path):
        translated = Path(super().translate_path(path)).resolve()
        root = Path(self.directory).resolve()
        if not translated.is_relative_to(root):
            return str(root / "__outside__")
        return str(translated)

    def send_head(self):
        url_path = unquote(urlsplit(self.path).path)
        if url_path == "/__game__/manifest.json" or url_path.startswith("/__game__/"):
            return self.send_game(url_path)
        path = Path(self.translate_path(self.path))
        root = Path(self.directory).resolve()
        if not path.is_relative_to(root):
            self.send_error(403, "Path outside build directory")
            return None
        if path.is_dir():
            index = path / "broken_bond.html"
            if not index.is_file() or not index.resolve().is_relative_to(root):
                self.send_error(404, "File not found")
                return None
            if not urlsplit(self.path).path.endswith("/"):
                return super().send_head()
            path = index
        try:
            stream = path.open("rb")
        except OSError:
            self.send_error(404, "File not found")
            return None
        stat = os.fstat(stream.fileno())
        # An unchanged file answers 304, so the browser keeps its cached copy.
        # Chrome keeps the optimized machine code of a cached .wasm with it;
        # sent again in full, the module starts over on the baseline
        # compiler, and fights ran at ~25 ms a frame for their first ~40 s.
        etag = f'"{stat.st_size:x}-{stat.st_mtime_ns:x}"'
        if self.headers.get("If-None-Match") == etag:
            stream.close()
            self.send_response(304)
            self.send_header("ETag", etag)
            self.end_headers()
            return None
        self.send_response(200)
        self.send_header("Content-Type", self.guess_type(str(path)))
        self.send_header("Content-Length", str(stat.st_size))
        self.send_header("Last-Modified", self.date_time_string(stat.st_mtime))
        self.send_header("ETag", etag)
        self.end_headers()
        return stream


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", default="out/build/web-wasm64-release/web")
    parser.add_argument("--game", type=Path, help="extracted game folder, served at /__game__/")
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--token", help="with --lan: the secret path prefix every URL must start with")
    parser.add_argument("--lan", action="store_true",
                        help="allow --bind to a local-network address, to play from another PC on this network")
    args = parser.parse_args()
    if args.bind not in ("127.0.0.1", "localhost", "::1") and not args.lan:
        parser.error("refusing a non-loopback address; this build stays on this machine (--lan allows the local network)")
    if args.lan:
        if not args.token:
            parser.error("--lan needs --token, a secret path prefix")
        if args.game is not None:
            parser.error("--lan does not serve the game folder; the other PC picks its own copy")
        Handler.token = args.token
        print(f"Network mode: only /{args.token}/ is served, without game files.", flush=True)
    directory = Path(args.directory).resolve()
    if not directory.is_dir():
        parser.error(f"build directory does not exist: {directory}")
    if args.game is not None:
        game = args.game.resolve()
        if not (game / "default.xex").is_file():
            parser.error(f"game folder has no default.xex: {game}")
        Handler.game_root = game
    handler = functools.partial(Handler, directory=str(directory))
    with http.server.ThreadingHTTPServer((args.bind, args.port), handler) as server:
        print(f"Serving {directory}", flush=True)
        if Handler.game_root is not None:
            print(f"Game files at /__game__/ from {Handler.game_root}", flush=True)
        print(f"Open http://{args.bind}:{server.server_port}/", flush=True)
        print("Local only. The page keeps the game in this browser.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
