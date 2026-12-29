import os
from urllib.parse import quote


def proxy_url() -> str | None:
    ready = os.getenv("HTTPS_PROXY") or os.getenv("HTTP_PROXY") or os.getenv("ALL_PROXY")
    if ready:
        return ready.strip() or None

    host = os.getenv("PROXY_HOST", "").strip()
    if not host:
        return None

    scheme = os.getenv("PROXY_SCHEME", "http").strip() or "http"
    port = os.getenv("PROXY_PORT", "").strip()
    user = os.getenv("PROXY_USER", "").strip()
    password = os.getenv("PROXY_PASSWORD", "").strip()
    auth = ""
    if user:
        auth = f"{quote(user, safe='')}:{quote(password, safe='')}@"
    netloc = f"{host}:{port}" if port else host
    return f"{scheme}://{auth}{netloc}"
