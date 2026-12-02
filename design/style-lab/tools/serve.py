"""Serve the style lab with caching disabled, so every reload shows the latest files."""

import functools
import http.server
import pathlib
import sys


class NoCacheHandler(http.server.SimpleHTTPRequestHandler):
    """Static file handler that tells the browser never to cache."""

    def end_headers(self) -> None:
        """Add no-store headers before finishing the response headers."""
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def main() -> None:
    """Serve design/style-lab on 127.0.0.1 (port from argv, default 5180)."""
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5180
    root = pathlib.Path(__file__).resolve().parent.parent
    handler = functools.partial(NoCacheHandler, directory=str(root))
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), handler) as server:
        print(f"Serving {root} at http://127.0.0.1:{port}/", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
