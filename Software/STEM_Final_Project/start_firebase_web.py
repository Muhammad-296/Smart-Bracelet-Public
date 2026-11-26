"""Serve public dashboard assets on loopback, never private credentials."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import webbrowser

if __name__ == '__main__':
    root = Path(__file__).resolve().parent / 'firebase' / 'web'
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    try:
        server = ThreadingHTTPServer(('127.0.0.1', 8766), handler)
    except OSError:
        raise SystemExit('Port 8766 is busy. Close the previous dashboard server and retry.')
    print('Dashboard: http://127.0.0.1:8766/ — keep this window open. Ctrl+C stops it.')
    webbrowser.open('http://127.0.0.1:8766/')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
