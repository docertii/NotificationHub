"""Start the local server and open the browser once it responds."""
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.request import build_opener, ProxyHandler
import webbrowser

root = Path(__file__).resolve().parent
url = 'http://127.0.0.1:8001/'
if not (root / 'config.local.json').exists():
    shutil.copyfile(root / 'config.example.json', root / 'config.local.json')
with socket.socket() as sock:
    if sock.connect_ex(('127.0.0.1', 8001)) == 0:
        print('Port 8001 is already in use. Close the previous server or open ' + url)
        raise SystemExit(1)
process = subprocess.Popen([sys.executable, 'manage.py', 'runserver', '127.0.0.1:8001', '--noreload', '--insecure'], cwd=root)
try:
    opener = build_opener(ProxyHandler({}))
    for _ in range(60):
        if process.poll() is not None:
            raise SystemExit(process.returncode)
        try:
            with opener.open(url, timeout=1) as response:
                if response.status == 200:
                    webbrowser.open(url)
                    break
        except OSError:
            time.sleep(.25)
    print('Open ' + url + ' | Keep this window open. Ctrl+C stops the server.')
    process.wait()
except KeyboardInterrupt:
    pass
finally:
    if process.poll() is None:
        process.terminate()
        process.wait(timeout=10)
