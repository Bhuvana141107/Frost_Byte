"""Local HTTP development server on http://localhost:8000 (API_CONTRACT.md).

Adapts standard HTTP GET/OPTIONS requests into AWS API Gateway proxy events
and invokes lambda_handler so the API can be tested locally without AWS.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict
from urllib.parse import parse_qs, urlparse

from .config import load_settings
from .lambda_handler import lambda_handler


class LocalAPIGatewayHandler(BaseHTTPRequestHandler):
    """HTTP request handler mimicking AWS API Gateway proxy integration."""

    server_version = "ClearAirWindowLocal/1.0"

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        raw_qs = parse_qs(parsed.query, keep_blank_values=True)
        query_params: Dict[str, str] = {
            key: values[-1] for key, values in raw_qs.items() if values
        }

        event = {
            "httpMethod": method,
            "path": parsed.path,
            "queryStringParameters": query_params,
            "headers": dict(self.headers),
        }

        result = lambda_handler(event, None)
        status_code = int(result.get("statusCode", 500))
        headers = result.get("headers") or {"Content-Type": "application/json"}
        body_bytes = str(result.get("body", "")).encode("utf-8")

        self.send_response(status_code)
        for header_name, header_val in headers.items():
            self.send_header(header_name, header_val)
        self.send_header("Content-Length", str(len(body_bytes)))
        self.end_headers()
        self.wfile.write(body_bytes)

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_OPTIONS(self) -> None:  # noqa: N802
        self._dispatch("OPTIONS")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def do_PUT(self) -> None:  # noqa: N802
        self._dispatch("PUT")

    def do_DELETE(self) -> None:  # noqa: N802
        self._dispatch("DELETE")

    def do_PATCH(self) -> None:  # noqa: N802
        self._dispatch("PATCH")

    def do_HEAD(self) -> None:  # noqa: N802
        self._dispatch("HEAD")


def run_server() -> None:
    """Start the local development server."""
    settings = load_settings()
    server = ThreadingHTTPServer((settings.local_host, settings.local_port), LocalAPIGatewayHandler)
    print(
        f"CLEAR AIR WINDOW backend running at "
        f"http://{settings.local_host}:{settings.local_port} "
        f"(DATA_BACKEND={settings.data_backend})"
    )
    print("Available endpoints:")
    print(f"  GET http://{settings.local_host}:{settings.local_port}/stations?lat=13.0827&lon=80.2707&location=Chennai")
    print(f"  GET http://{settings.local_host}:{settings.local_port}/recommendations?location=Ground%20A")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down local server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()
