import ipaddress
import socket
import threading
import time
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import networkx as nx
import requests
from bs4 import BeautifulSoup
from flask import Blueprint, jsonify, render_template, request
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import ConnectTimeoutError, NewConnectionError


MAX_DEPTH = 4
MAX_PAGES = 50
REQUEST_TIMEOUT = 30
MAX_HTML_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
MAX_DISPLAY_WARNINGS = 5

pagerank_bp = Blueprint(
    "pagerank",
    __name__,
    template_folder="templates",
    static_folder="static",
    static_url_path="/static",
    url_prefix="/pagerank",
)

state = {
    "graph": nx.DiGraph(),
    "visited": set(),
    "pages_crawled": 0,
    "links_found": 0,
    "running": False,
    "error": None,
    "warnings": [],
    "warning_count": 0,
    "pagerank": [],
    "progress": 0,
}
state_lock = threading.Lock()


class UnsafeTargetError(ValueError):
    pass


class _PinnedHTTPConnection(HTTPConnection):
    def __init__(self, *args, safe_ip, **kwargs):
        self.safe_ip = safe_ip
        super().__init__(*args, **kwargs)

    def _new_conn(self):
        try:
            return socket.create_connection(
                (self.safe_ip, self.port),
                self.timeout,
                source_address=getattr(self, "source_address", None),
            )
        except socket.timeout as error:
            raise ConnectTimeoutError(
                self,
                f"Connection to {self.host} timed out (connect timeout={self.timeout}).",
            ) from error
        except OSError as error:
            raise NewConnectionError(self, f"Failed to establish a connection: {error}") from error


class _PinnedHTTPSConnection(_PinnedHTTPConnection, HTTPSConnection):
    pass


class _PinnedHTTPConnectionPool(HTTPConnectionPool):
    ConnectionCls = _PinnedHTTPConnection


class _PinnedHTTPSConnectionPool(HTTPSConnectionPool):
    ConnectionCls = _PinnedHTTPSConnection


class _PublicAddressAdapter(HTTPAdapter):
    def _pool_for_url(self, url):
        parsed = urlparse(url)
        hostname = parsed.hostname
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        addresses = _public_addresses(hostname, port)
        if not addresses:
            raise UnsafeTargetError("Akses ke localhost, IP privat, dan jaringan internal ditolak.")
        pool_type = _PinnedHTTPSConnectionPool if parsed.scheme == "https" else _PinnedHTTPConnectionPool
        return pool_type(hostname, port=port, safe_ip=addresses[0])

    def get_connection(self, url, proxies=None):
        if proxies and any(proxies.get(key) for key in ("http", "https", "all")):
            raise UnsafeTargetError("Proxy tidak diizinkan untuk permintaan crawling.")
        return self._pool_for_url(url)

    def get_connection_with_tls_context(self, request, verify, proxies=None, cert=None):
        if proxies and any(proxies.get(key) for key in ("http", "https", "all")):
            raise UnsafeTargetError("Proxy tidak diizinkan untuk permintaan crawling.")
        return self._pool_for_url(request.url)


def is_valid_url(url):
    try:
        parsed = urlparse(url)
        return (
            parsed.scheme in ("http", "https")
            and bool(parsed.hostname)
            and not parsed.username
            and not parsed.password
            and parsed.port in (None, 80, 443)
        )
    except (TypeError, ValueError):
        return False


def _public_addresses(hostname, port):
    if not hostname:
        return []
    hostname = hostname.lower().rstrip(".")
    if hostname == "localhost" or hostname.endswith(".localhost"):
        return []
    try:
        addresses = [ipaddress.ip_address(hostname)]
    except ValueError:
        try:
            addresses = [
                ipaddress.ip_address(item[4][0])
                for item in socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
            ]
        except (OSError, ValueError):
            return []
    if not addresses or not all(address.is_global for address in addresses):
        return []
    return [str(address) for address in addresses]


def is_public_host(hostname):
    return bool(_public_addresses(hostname, 443))


def normalize_url(url):
    parsed = urlparse(url)
    normalized = parsed._replace(fragment="", query="").geturl()
    return normalized.rstrip("/") or normalized


def _safe_get(session, url, max_bytes):
    current_url = url
    for redirect_count in range(MAX_REDIRECTS + 1):
        if not is_valid_url(current_url):
            raise UnsafeTargetError("URL hanya boleh menggunakan HTTP(S) tanpa kredensial.")
        if not is_public_host(urlparse(current_url).hostname):
            raise UnsafeTargetError("Akses ke localhost, IP privat, dan jaringan internal ditolak.")

        response = session.get(
            current_url,
            headers={"User-Agent": "PageRankCrawler/1.0 (educational web crawler)"},
            timeout=REQUEST_TIMEOUT,
            allow_redirects=False,
            stream=True,
        )
        if response.status_code in (301, 302, 303, 307, 308):
            location = response.headers.get("Location")
            response.close()
            if not location or redirect_count >= MAX_REDIRECTS:
                raise requests.RequestException("Batas atau tujuan redirect tidak valid.")
            current_url = urljoin(current_url, location)
            continue

        if response.status_code >= 400:
            response.close()
        response.raise_for_status()
        content = bytearray()
        for chunk in response.iter_content(chunk_size=65536):
            content.extend(chunk)
            if len(content) > max_bytes:
                response.close()
                raise requests.RequestException("Ukuran halaman melebihi batas 2 MiB.")
        result = (current_url, response.headers, bytes(content))
        response.close()
        return result
    raise requests.RequestException("Batas redirect terlampaui.")


def _allowed_by_robots(session, url):
    parsed = urlparse(url)
    robots_url = urljoin(f"{parsed.scheme}://{parsed.netloc}", "/robots.txt")
    try:
        _, _, content = _safe_get(session, robots_url, 128 * 1024)
    except (requests.RequestException, UnsafeTargetError):
        return True
    parser = RobotFileParser()
    parser.set_url(robots_url)
    parser.parse(content.decode("utf-8", errors="replace").splitlines())
    return parser.can_fetch("PageRankCrawler/1.0", url)


def _record_crawl_warning(url, error):
    host = urlparse(url).hostname or url
    if isinstance(error, requests.exceptions.SSLError):
        reason = "verifikasi sertifikat SSL gagal"
    elif isinstance(error, requests.HTTPError):
        status_code = error.response.status_code if error.response is not None else "unknown"
        reason = f"server menolak permintaan (HTTP {status_code})"
    elif isinstance(error, requests.Timeout):
        reason = "waktu koneksi habis"
    else:
        reason = "halaman tidak dapat diakses"
    warning = (
        f"Peringatan crawling: halaman {host} dilewati karena {reason}. "
        "Crawling tetap dilanjutkan."
    )
    with state_lock:
        state["warning_count"] += 1
        if warning not in state["warnings"] and len(state["warnings"]) < MAX_DISPLAY_WARNINGS:
            state["warnings"].append(warning)


def crawl(start_url, max_depth, max_pages):
    with state_lock:
        state["graph"].clear()
        state["visited"].clear()
        state["pages_crawled"] = 0
        state["links_found"] = 0
        state["error"] = None
        state["warnings"] = []
        state["warning_count"] = 0
        state["pagerank"] = []
        state["progress"] = 0

    start_url = normalize_url(start_url)
    queue = [(start_url, 0)]
    robots_cache = {}
    session = requests.Session()
    session.trust_env = False
    session.mount("http://", _PublicAddressAdapter())
    session.mount("https://", _PublicAddressAdapter())

    try:
        while queue and state["pages_crawled"] < max_pages:
            url, depth = queue.pop(0)
            url = normalize_url(url)
            if depth > max_depth or url in state["visited"]:
                continue
            parsed = urlparse(url)
            if not is_valid_url(url) or not is_public_host(parsed.hostname):
                continue

            origin = f"{parsed.scheme}://{parsed.netloc}"
            if origin not in robots_cache:
                robots_cache[origin] = _allowed_by_robots(session, url)
            if not robots_cache[origin]:
                continue

            try:
                final_url, headers, html = _safe_get(session, url, MAX_HTML_BYTES)
            except UnsafeTargetError:
                continue
            except requests.RequestException as exc:
                _record_crawl_warning(url, exc)
                continue

            if "html" not in headers.get("Content-Type", "").lower():
                continue
            final_url = normalize_url(final_url)
            with state_lock:
                state["visited"].add(url)
                state["pages_crawled"] += 1
                state["progress"] = min(100, int(state["pages_crawled"] / max_pages * 100))
                state["graph"].add_node(url)

            soup = BeautifulSoup(html, "html.parser")
            candidates = set()
            for anchor in soup.find_all("a", href=True):
                candidate = normalize_url(urljoin(final_url, anchor["href"]))
                parsed_candidate = urlparse(candidate)
                if (
                    is_valid_url(candidate)
                    and is_public_host(parsed_candidate.hostname)
                ):
                    candidates.add(candidate)

            with state_lock:
                node_slots = max(0, max_pages * 2 - state["graph"].number_of_nodes())
                discovered = set()
                for candidate in candidates:
                    if candidate in state["graph"] or len(discovered) < node_slots:
                        discovered.add(candidate)
                for link in discovered:
                    state["links_found"] += 1
                    state["graph"].add_node(link)
                    state["graph"].add_edge(url, link)

            if depth < max_depth:
                for link in discovered:
                    if (
                        link not in state["visited"]
                        and len(queue) + state["pages_crawled"] < max_pages * 2
                    ):
                        queue.append((link, depth + 1))
            time.sleep(0.3)

        with state_lock:
            pagerank = nx.pagerank(state["graph"], alpha=0.85)
            ranking = [
                {
                    "url": node,
                    "indegree": state["graph"].in_degree(node),
                    "outdegree": state["graph"].out_degree(node),
                    "pagerank": round(score, 6),
                }
                for node, score in pagerank.items()
            ]
            ranking.sort(key=lambda item: item["pagerank"], reverse=True)
            for rank, item in enumerate(ranking, 1):
                item["rank"] = rank
            state["pagerank"] = ranking
            state["progress"] = 100
    except (nx.NetworkXError, ValueError) as exc:
        with state_lock:
            state["error"] = f"PageRank error: {exc}"
    finally:
        session.close()
        with state_lock:
            state["running"] = False


@pagerank_bp.get("/")
def index():
    return render_template("pagerank.html")


@pagerank_bp.post("/api/start_crawl")
def start_crawl():
    with state_lock:
        if state["running"]:
            return jsonify({"status": "already_running"}), 409

    data = request.get_json(silent=True) or {}
    start_url = str(data.get("url", "")).strip()
    try:
        max_depth = int(data.get("max_depth", 2))
        max_pages = int(data.get("max_pages", 20))
    except (TypeError, ValueError):
        return jsonify({"status": "Parameter crawling harus berupa angka."}), 400

    if not is_valid_url(start_url):
        return jsonify({"status": "Masukkan URL publik lengkap dengan http:// atau https://."}), 400
    if not is_public_host(urlparse(start_url).hostname):
        return jsonify({"status": "URL localhost, IP privat, dan jaringan internal tidak diizinkan."}), 400

    max_depth = max(0, min(max_depth, MAX_DEPTH))
    max_pages = max(1, min(max_pages, MAX_PAGES))
    with state_lock:
        if state["running"]:
            return jsonify({"status": "already_running"}), 409
        state["running"] = True
    thread = threading.Thread(
        target=crawl,
        args=(start_url, max_depth, max_pages),
        daemon=True,
        name="web-crawler",
    )
    thread.start()
    return jsonify({"status": "started"})


@pagerank_bp.get("/api/status")
def status():
    with state_lock:
        return jsonify({
            "running": state["running"],
            "pages_crawled": state["pages_crawled"],
            "links_found": state["links_found"],
            "error": state["error"],
            "warnings": list(state["warnings"]),
            "warning_count": state["warning_count"],
            "progress": state["progress"],
        })


@pagerank_bp.get("/api/graph")
def get_graph():
    with state_lock:
        nodes = [
            {"data": {"id": str(index), "url": node, "visited": node in state["visited"]}}
            for index, node in enumerate(state["graph"].nodes())
        ]
        node_id_map = {node: str(index) for index, node in enumerate(state["graph"].nodes())}
        edges = [
            {"data": {"source": node_id_map[source], "target": node_id_map[target]}}
            for source, target in state["graph"].edges()
        ]
    return jsonify({"nodes": nodes, "edges": edges})


@pagerank_bp.get("/api/pagerank")
def get_pagerank():
    with state_lock:
        return jsonify(state["pagerank"])
