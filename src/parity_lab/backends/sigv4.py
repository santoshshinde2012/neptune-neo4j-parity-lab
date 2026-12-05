"""SigV4 signing for the Gremlin WebSocket handshake, the way Neptune IAM database authentication expects it."""

from __future__ import annotations

from urllib.parse import urlsplit, urlunsplit

from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials

SERVICE = "neptune-db"


class SigV4HandshakeSigner:
    """Returns fresh signed headers for a GET on the Gremlin path. Call it once per new connection."""

    def __init__(self, url: str, region: str, credentials: Credentials) -> None:
        parts = urlsplit(url)
        scheme = {"ws": "http", "wss": "https"}.get(parts.scheme, parts.scheme)
        self._http_url = urlunsplit((scheme, parts.netloc, parts.path or "/gremlin", "", ""))
        self._region = region
        self._credentials = credentials

    def __call__(self) -> dict[str, str]:
        request = AWSRequest(method="GET", url=self._http_url)
        SigV4Auth(self._credentials, SERVICE, self._region).add_auth(request)
        return {key: str(value) for key, value in request.headers.items()}
