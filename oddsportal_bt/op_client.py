"""OddsPortal ajax client: fetch + AES-decrypt + on-disk cache + polite rate limit.

Endpoints and key reverse-engineered in scratch/test_oddsportal_*.py.
"""
import base64, gzip, hashlib, json, os, re, ssl, time, threading, urllib.request, urllib.parse
from pathlib import Path
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad

BASE = "https://www.oddsportal.com"
_PASS = base64.b64decode("Sio4c1EhcCQ3YURfZlIyeVdAZ0huKjNiVnAjc0FkTGRfaw==")
_SALT = base64.b64decode("NWI5YThmMmMzZTZkMWE0YjdjOGU5ZDBmMWEyYjNjNGQ=")
AES_KEY = hashlib.pbkdf2_hmac("sha256", _PASS, _SALT, 1000, dklen=32)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "x-requested-with": "XMLHttpRequest",
    "x-client-platform": "next-op",
    "X-language": "en",
    "Referer": "https://www.oddsportal.com/",
    "Accept": "application/json, text/plain, */*",
}
CACHE_DIR = Path(__file__).parent / "cache" / "http"
MIN_INTERVAL = float(os.environ.get("OP_MIN_INTERVAL", "0.6"))  # seconds between live requests

try:  # verified TLS; certifi bundle if available
    import certifi
    _ctx = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    _ctx = ssl.create_default_context()
import socket as _socket
_socket.setdefaulttimeout(40)  # no socket operation may hang forever

# Keep Windows from sleeping while a download runs (it paused the collection twice).
# Only lasts while this process lives; the user's power settings are not changed.
try:
    import ctypes
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
except Exception:
    pass
_lock = threading.Lock()
_last = [0.0]


def _ungzip(b: bytes) -> bytes:
    for _ in range(3):
        if len(b) >= 2 and b[0] == 31 and b[1] == 139:
            b = gzip.decompress(b)
        else:
            break
    return b


def _envelope(cand: str):
    try:
        inner = base64.b64decode(cand).decode("latin1")
    except Exception:
        return None
    sep = inner.rfind(":")
    if sep <= 0:
        return None
    iv = inner[sep + 1:]
    if len(iv) == 32 and re.fullmatch(r"[0-9a-fA-F]{32}", iv):
        return inner[:sep], iv
    return None


def decode(raw: bytes):
    text = _ungzip(raw).decode("utf-8", errors="replace").strip()
    if text[:1] in "{[":
        return json.loads(text)
    env = _envelope(text)
    if not env:
        for m in re.findall(r"[A-Za-z0-9+/=]{32,}", text)[:8]:
            env = _envelope(m)
            if env:
                break
    if not env:
        raise ValueError(f"undecodable response: {text[:200]!r}")
    ct, iv = env
    pt = unpad(AES.new(AES_KEY, AES.MODE_CBC, bytes.fromhex(iv)).decrypt(base64.b64decode(ct)), 16)
    return json.loads(_ungzip(pt).decode("utf-8"))


def _is_network_error(e):
    import socket
    if isinstance(e, urllib.error.HTTPError):
        return False
    return isinstance(e, (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError))


def _wait_online(max_wait=1800):
    """Block (up to max_wait s) until www.oddsportal.com resolves and accepts a TCP connection."""
    import socket
    t0 = time.time()
    while time.time() - t0 < max_wait:
        try:
            socket.create_connection(("www.oddsportal.com", 443), timeout=10).close()
            return True
        except OSError:
            time.sleep(30)
    return False


def _cache_path(path: str, body) -> Path:
    key = hashlib.sha1((path + json.dumps(body, sort_keys=True)).encode()).hexdigest()
    return CACHE_DIR / key[:2] / f"{key}.json"


def fetch(path: str, *, method="GET", body=None, cache=True, retries=5, referer=None):
    """GET/POST an OddsPortal ajax path and return decoded JSON. Cached forever when cache=True."""
    cp = _cache_path(path, body)
    if cache and cp.exists():
        return json.loads(cp.read_text(encoding="utf-8"))
    hdrs = dict(HEADERS)
    if referer:
        hdrs["Referer"] = referer
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        hdrs["Content-Type"] = "application/json"
    err = None
    for attempt in range(retries):
        with _lock:
            wait = MIN_INTERVAL - (time.time() - _last[0])
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.time()
        try:
            req = urllib.request.Request(BASE + path, data=data, headers=hdrs, method=method)
            with urllib.request.urlopen(req, context=_ctx, timeout=25) as r:
                out = decode(r.read())
            if cache:
                cp.parent.mkdir(parents=True, exist_ok=True)
                cp.write_text(json.dumps(out), encoding="utf-8")
            return out
        except urllib.error.HTTPError as e:
            err = e
            if e.code in (403, 404):
                break
            if e.code == 429:  # rate limited: pause every thread, then retry
                with _lock:
                    time.sleep(30 * (attempt + 1))
                continue
            time.sleep(2 * (attempt + 1))
        except Exception as e:  # network / decode
            err = e
            if _is_network_error(e):
                _wait_online()  # ride out connection drops instead of failing the league
            elif isinstance(e, ValueError):  # empty/garbled body - usually soft throttling
                with _lock:
                    time.sleep(15 * (attempt + 1))
            else:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"fetch failed {path}: {err}")


def get_html(url_path: str, retries=4):
    req = urllib.request.Request(BASE + url_path, headers={"User-Agent": HEADERS["User-Agent"]})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, context=_ctx, timeout=25) as r:
                return _ungzip(r.read()).decode("utf-8", errors="replace")
        except Exception as e:
            if attempt == retries - 1 or not _is_network_error(e):
                raise
            _wait_online()
