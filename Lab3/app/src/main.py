import json
import os
import random
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SERVICE_ROLE = os.environ.get("SERVICE_ROLE", "api-gateway")
PORT = int(os.environ.get("PORT", "8080"))
PRODUCT_SERVICE_URL = os.environ.get("PRODUCT_SERVICE_URL", "http://product-service:8080")
ORDER_SERVICE_URL = os.environ.get("ORDER_SERVICE_URL", "http://order-service:8080")

PRODUCTS = [
    {"id": 1, "name": "Kubernetes Handbook", "price": 250000},
    {"id": 2, "name": "Prometheus & Grafana Guide", "price": 300000},
    {"id": 3, "name": "Cilium eBPF Networking", "price": 350000},
]

ORDERS = [
    {"id": 1, "product_id": 1, "quantity": 2, "total": 500000},
]

LATENCY_BUCKETS = [0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0]
METRICS_LOCK = threading.Lock()
REQUEST_COUNT = {}
DURATION_SUM = {}
DURATION_COUNT = {}
DURATION_BUCKETS = {}


def normalize_path(path: str) -> str:
    clean = path.split("?")[0]
    if clean in ("/", "/health", "/metrics", "/api/products", "/api/orders", "/api/slow", "/api/error", "/products", "/orders"):
        return clean
    if clean.startswith("/api/products/"):
        return "/api/products/{id}"
    if clean.startswith("/products/"):
        return "/products/{id}"
    return "other"


def record_metric(method: str, path: str, status: int, duration: float) -> None:
    if path in ("/health", "/metrics"):
        return
    key = (method, normalize_path(path), str(status))
    with METRICS_LOCK:
        REQUEST_COUNT[key] = REQUEST_COUNT.get(key, 0) + 1
        DURATION_SUM[key] = DURATION_SUM.get(key, 0.0) + duration
        DURATION_COUNT[key] = DURATION_COUNT.get(key, 0) + 1
        if key not in DURATION_BUCKETS:
            DURATION_BUCKETS[key] = {b: 0 for b in LATENCY_BUCKETS}
        for b in LATENCY_BUCKETS:
            if duration <= b:
                DURATION_BUCKETS[key][b] += 1


def render_metrics() -> str:
    lines = [
        "# HELP http_requests_total Total number of HTTP requests processed",
        "# TYPE http_requests_total counter",
    ]
    with METRICS_LOCK:
        for (method, path, status), count in sorted(REQUEST_COUNT.items()):
            lines.append(
                f'http_requests_total{{method="{method}",path="{path}",status="{status}"}} {count}'
            )

        lines.extend([
            "# HELP http_request_duration_seconds HTTP request latency in seconds",
            "# TYPE http_request_duration_seconds histogram",
        ])
        for (method, path, status), buckets in sorted(DURATION_BUCKETS.items()):
            base_labels = f'method="{method}",path="{path}",status="{status}"'
            for b in LATENCY_BUCKETS:
                lines.append(
                    f'http_request_duration_seconds_bucket{{{base_labels},le="{b}"}} {buckets[b]}'
                )
            total_count = DURATION_COUNT[(method, path, status)]
            total_sum = DURATION_SUM[(method, path, status)]
            lines.append(
                f'http_request_duration_seconds_bucket{{{base_labels},le="+Inf"}} {total_count}'
            )
            lines.append(f'http_request_duration_seconds_sum{{{base_labels}}} {total_sum:.6f}')
            lines.append(f'http_request_duration_seconds_count{{{base_labels}}} {total_count}')
    return "\n".join(lines) + "\n"


def call_upstream(url: str, method: str = "GET", body: bytes = None):
    req = urllib.request.Request(url, data=body, method=method)
    if body is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=3) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))
    except Exception as exc:
        return 502, {"error": f"Upstream error: {exc}"}


class MicroserviceHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def send_json(self, status: int, payload: dict):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_request(self, method: str):
        start = time.perf_counter()
        path = self.path.split("?")[0]
        status = 200

        if path == "/health":
            self.send_json(200, {"status": "ok", "service": SERVICE_ROLE})
            return

        if path == "/metrics":
            data = render_metrics().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        try:
            if SERVICE_ROLE == "product-service":
                if path == "/products" and method == "GET":
                    self.send_json(200, {"items": PRODUCTS})
                elif path.startswith("/products/") and method == "GET":
                    try:
                        pid = int(path.split("/")[-1])
                        item = next((p for p in PRODUCTS if p["id"] == pid), None)
                        if item:
                            self.send_json(200, item)
                        else:
                            status = 404
                            self.send_json(404, {"error": "Product not found"})
                    except ValueError:
                        status = 400
                        self.send_json(400, {"error": "Invalid product id"})
                else:
                    status = 404
                    self.send_json(404, {"error": "Not found"})

            elif SERVICE_ROLE == "order-service":
                if path == "/orders" and method == "GET":
                    self.send_json(200, {"orders": ORDERS})
                elif path == "/orders" and method == "POST":
                    length = int(self.headers.get("Content-Length", "0"))
                    raw = self.rfile.read(length) if length > 0 else b"{}"
                    data = json.loads(raw.decode("utf-8"))
                    pid = int(data.get("product_id", 1))
                    qty = int(data.get("quantity", 1))
                    p_status, p_body = call_upstream(f"{PRODUCT_SERVICE_URL}/products/{pid}")
                    if p_status != 200:
                        status = p_status
                        self.send_json(p_status, p_body)
                    else:
                        order = {
                            "id": len(ORDERS) + 1,
                            "product_id": pid,
                            "quantity": qty,
                            "total": p_body["price"] * qty,
                        }
                        ORDERS.append(order)
                        status = 201
                        self.send_json(201, order)
                else:
                    status = 404
                    self.send_json(404, {"error": "Not found"})

            else:  # api-gateway
                if path == "/":
                    self.send_json(200, {"service": "api-gateway", "status": "running"})
                elif path == "/api/products":
                    status, body = call_upstream(f"{PRODUCT_SERVICE_URL}/products")
                    self.send_json(status, body)
                elif path.startswith("/api/products/"):
                    pid = path.split("/")[-1]
                    status, body = call_upstream(f"{PRODUCT_SERVICE_URL}/products/{pid}")
                    self.send_json(status, body)
                elif path == "/api/orders":
                    raw = None
                    if method == "POST":
                        length = int(self.headers.get("Content-Length", "0"))
                        raw = self.rfile.read(length) if length > 0 else b"{}"
                    status, body = call_upstream(f"{ORDER_SERVICE_URL}/orders", method=method, body=raw)
                    self.send_json(status, body)
                elif path == "/api/slow":
                    delay = random.uniform(0.3, 1.0)
                    time.sleep(delay)
                    self.send_json(200, {"status": "slow-ok", "delay_seconds": round(delay, 3)})
                elif path == "/api/error":
                    status = 500
                    self.send_json(500, {"error": "Simulated internal server error"})
                else:
                    status = 404
                    self.send_json(404, {"error": "Not found"})
        finally:
            record_metric(method, path, status, time.perf_counter() - start)

    def do_GET(self):
        self.handle_request("GET")

    def do_POST(self):
        self.handle_request("POST")


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), MicroserviceHandler)
    print(f"[{SERVICE_ROLE}] listening on port {PORT}", flush=True)
    server.serve_forever()
