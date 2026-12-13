"""HTTP client for the inspection API — the ui service's ONLY way to work.

Spec: `inspection-api` (every endpoint), `welding-inspection` "Deployment".

Design notes
------------
* **Transport is multipart** (design ADR "Image transport"), so every capture
  goes out as a `file` part plus the router's `Form`/`Query` parameters. The
  field names here are the router signatures' field names; the unit tests assert
  the wire format so a rename in `api/routers/` cannot silently break the UI.
* **`httpx`, not `requests`** — it is already pinned in `requirements.txt`
  (Slice 3a added it as the `TestClient` transport), so the ui image gains no new
  dependency.
* **Errors are never swallowed.** Any non-2xx becomes an :class:`ApiError`
  carrying the status code and the API's `detail` string VERBATIM. That matters
  twice over: the 422 golden-pattern ArUco rejection and the 409 locked manual
  entry are both operator-facing messages the UI must show as written.
* **No reply is an error too.** A transport failure (timeout, refused connection)
  or a 2xx whose body is not JSON becomes an :class:`ApiConnectionError`, so the
  UI has ONE exception to handle. After a timeout on a write the server may have
  stored the result; the message says so and nothing is retried automatically.
* **NO MEDIBLE is not an error.** It is a 200 with a `cause`; it flows back as an
  ordinary dict and the recovery UI reads `cause` from it.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Mapping, Optional, Tuple

import httpx

#: Set by docker-compose to `http://api:8000`; localhost is the dev default.
API_URL_ENV = "INSPECTION_API_URL"
DEFAULT_API_URL = "http://localhost:8000"

#: The address the OPERATOR'S BROWSER can reach, used only for links the user
#: clicks (the ficha PDF). Inside compose the service name `api` resolves for
#: this process but NOT for the browser, so the two differ by design.
PUBLIC_API_URL_ENV = "INSPECTION_API_PUBLIC_URL"

#: Timeout in seconds. Inference plus a CV pipeline on a CPU-only container is
#: seconds, not milliseconds, so the default httpx 5 s timeout is too tight.
DEFAULT_TIMEOUT = 120.0

#: Reads that must not stall a page render (status, options, limits).
LIGHT_TIMEOUT = 5.0

INFERENCE_MODELS = ("surface", "weld")

Rect = Tuple[int, int, int, int]


class ApiError(RuntimeError):
    """A non-2xx response. ``detail`` is the API's message, unmodified."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(f"HTTP {status_code}: {detail}")
        self.status_code = status_code
        self.detail = detail


class ApiConnectionError(ApiError):
    """No usable reply: the transport failed, or a 2xx body was not JSON.

    There is no HTTP status to report, so ``status_code`` is 0 and ``detail`` is
    the operator-facing Spanish message.
    """

    def __init__(self, detail: str) -> None:
        super().__init__(0, detail)


def describe(exc: ApiError, lead: Optional[str] = None) -> str:
    """Operator-facing text of an API failure.

    A rejection reads ``"{lead} ({status}): {detail}"`` (``"Error {status}: ..."``
    without a lead); a failure with no HTTP reply is just its message.
    """
    if isinstance(exc, ApiConnectionError):
        return exc.detail
    if lead:
        return f"{lead} ({exc.status_code}): {exc.detail}"
    return f"Error {exc.status_code}: {exc.detail}"


def api_base_url() -> str:
    return os.environ.get(API_URL_ENV, DEFAULT_API_URL)


def public_api_base_url() -> str:
    """Browser-facing API address; empty when it is the same as `api_base_url`."""
    return os.environ.get(PUBLIC_API_URL_ENV, "")


class ApiClient:
    """Every call the Streamlit UI is allowed to make."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        *,
        public_base_url: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT,
        client: Optional[httpx.Client] = None,
    ) -> None:
        self.base_url = (base_url or api_base_url()).rstrip("/")
        self.public_base_url = (
            public_base_url or public_api_base_url() or self.base_url
        ).rstrip("/")
        self._client = client or httpx.Client(base_url=self.base_url, timeout=timeout)

    # -- plumbing ---------------------------------------------------------

    def _send(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        """One round trip; a transport failure or a non-2xx raises :class:`ApiError`."""
        try:
            response = self._client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise ApiConnectionError(_transport_message(exc, method)) from exc
        if response.status_code >= 400:
            raise ApiError(response.status_code, _detail_of(response))
        return response

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self._send(method, path, **kwargs)
        if response.status_code == 204:
            return None
        if not response.content:
            raise ApiConnectionError("La API devolvió una respuesta vacía.")
        try:
            return response.json()
        except ValueError as exc:
            raise ApiConnectionError(
                "La API devolvió una respuesta que no es JSON válido; "
                "compruebe la dirección de la API o el proxy intermedio."
            ) from exc

    @staticmethod
    def _file_part(image_bytes: bytes, filename: str) -> Dict[str, Any]:
        return {"file": (filename, image_bytes, "application/octet-stream")}

    # -- ops --------------------------------------------------------------

    def health(self) -> Dict[str, Any]:
        """Liveness round-trip; the UI shows it in the sidebar."""
        return self._request("GET", "/health", timeout=LIGHT_TIMEOUT)

    # -- Requirement: Golden Pattern Management Endpoints -----------------

    def list_patterns(
        self, material: Optional[str] = None, lote: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        params = {
            name: value
            for name, value in (("material", material), ("lote", lote))
            if value
        }
        return self._request("GET", "/patterns", params=params)

    def create_pattern(
        self,
        *,
        image_bytes: bytes,
        filename: str,
        material: str,
        lote: str,
        roi: Optional[str] = None,
        critical_zone: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Capture a golden pattern.

        Raises :class:`ApiError` with status 422 and the module's message when
        the reference frame carries no ArUco marker. That is a pattern-CREATION
        rejection, explicitly not a NO MEDIBLE measurement, so it never enters
        the recovery flow.
        """
        data = {"material": material, "lote": lote}
        if roi:
            data["roi"] = roi
        if critical_zone:
            data["critical_zone"] = critical_zone
        return self._request(
            "POST", "/patterns", data=data, files=self._file_part(image_bytes, filename)
        )

    # -- Requirement: Module A / Module B endpoints -----------------------

    def inspect_contaminant(
        self,
        *,
        image_bytes: bytes,
        filename: str,
        pattern_id: str,
        joint_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self._request(
            "POST",
            "/contaminant",
            params={"pattern_id": pattern_id},
            data={"joint_id": joint_id} if joint_id else None,
            files=self._file_part(image_bytes, filename),
        )

    def inspect_vgroove(
        self,
        *,
        image_bytes: bytes,
        filename: str,
        bbox: Rect,
        joint_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        data = _bbox_fields(bbox)
        if joint_id:
            data["joint_id"] = joint_id
        return self._request(
            "POST", "/vgroove", data=data, files=self._file_part(image_bytes, filename)
        )

    def infer(self, model: str, *, image_bytes: bytes, filename: str) -> Dict[str, Any]:
        if model not in INFERENCE_MODELS:
            raise ValueError(f"unknown model {model!r}; expected one of {INFERENCE_MODELS}")
        return self._request(
            "POST",
            f"/inference/{model}",
            files=self._file_part(image_bytes, filename),
        )

    # -- Requirement: Guided Recapture on NO MEDIBLE ----------------------

    def recovery_attempt(
        self,
        measurement_id: str,
        *,
        image_bytes: bytes,
        filename: str,
        pattern_id: Optional[str] = None,
        bbox: Optional[Rect] = None,
    ) -> Dict[str, Any]:
        """One guided recapture. The response carries `attempts`, `unlocked_manual`
        and the module's `last_cause` verbatim."""
        data: Dict[str, Any] = {}
        if pattern_id:
            data["pattern_id"] = pattern_id
        if bbox is not None:
            data.update(_bbox_fields(bbox))
        return self._request(
            "POST",
            f"/recovery/{measurement_id}/attempt",
            data=data or None,
            files=self._file_part(image_bytes, filename),
        )

    def recovery_manual(
        self, measurement_id: str, value: Mapping[str, Any]
    ) -> Dict[str, Any]:
        """Inspector-entered value; 409 while recapture attempts remain."""
        return self._request(
            "POST", f"/recovery/{measurement_id}/manual", json={"value": dict(value)}
        )

    # -- pre-weld advisor -------------------------------------------------

    def advisor_options(self) -> Dict[str, Any]:
        """Materials, loads, contaminants and input limits the advisor accepts."""
        return self._request("GET", "/advisor/options", timeout=LIGHT_TIMEOUT)

    def recommend_preweld(
        self,
        *,
        material: str,
        load: str,
        thickness_mm: float,
        base_metal_temp_c: Optional[float] = None,
        low_temperature_service: bool = False,
        contaminant: Optional[str] = None,
        galvanized: bool = False,
    ) -> Dict[str, Any]:
        """Advisory recommendation (JSON body). Never a substitute for a WPS.

        Unknown optionals are omitted, not sent as null: ``base_metal_temp_c=0``
        is a real reading and stays in the body.
        """
        body: Dict[str, Any] = {
            "material": material,
            "load": load,
            "thickness_mm": thickness_mm,
            "low_temperature_service": low_temperature_service,
            "galvanized": galvanized,
        }
        if base_metal_temp_c is not None:
            body["base_metal_temp_c"] = base_metal_temp_c
        if contaminant is not None:
            body["contaminant"] = contaminant
        return self._request("POST", "/advisor/recommendation", json=body)

    # -- acceptance criteria ----------------------------------------------

    def acceptance_criteria(self) -> Dict[str, Any]:
        """Limits Modules A and B evaluate against; the UI never hardcodes them."""
        return self._request("GET", "/acceptance-criteria", timeout=LIGHT_TIMEOUT)

    # -- fichas -----------------------------------------------------------

    def ficha_url(self, joint_id: str) -> str:
        """Browser-facing ficha PDF URL (stored measurements only, no session data)."""
        return f"{self.public_base_url}/fichas/{joint_id}.pdf"

    def build_ficha(self, joint_id: str, context: Mapping[str, Any]) -> bytes:
        """The ficha PDF including the data this session holds (JSON body).

        Returns the PDF bytes. A non-2xx raises :class:`ApiError` with the API's
        `detail` verbatim (404 unknown joint, 503 PDF engine unavailable).
        """
        return self._send("POST", f"/fichas/{joint_id}.pdf", json=dict(context)).content


def _bbox_fields(bbox: Rect) -> Dict[str, Any]:
    x, y, w, h = bbox
    return {"bbox_x": int(x), "bbox_y": int(y), "bbox_w": int(w), "bbox_h": int(h)}


def _transport_message(exc: httpx.HTTPError, method: str) -> str:
    """Spanish text for a failure that produced no HTTP reply."""
    if isinstance(exc, httpx.TimeoutException):
        message = "La API no respondió a tiempo."
        if method.upper() != "GET":
            message += (
                " La operación pudo haberse registrado en el servidor: "
                "compruebe el estado antes de repetirla."
            )
        return message
    if isinstance(exc, httpx.TransportError):
        return "No se pudo contactar la API. Compruebe que el servicio esté activo e inténtelo de nuevo."
    return f"Error de comunicación con la API ({type(exc).__name__})."


#: FastAPI's `loc` starts with the part of the request that failed validation.
_REQUEST_PARTS = {"body", "query", "path", "header", "cookie"}


def _validation_line(item: Any) -> str:
    if not isinstance(item, dict):
        return str(item)
    loc = item.get("loc")
    path = [str(part) for part in loc if str(part) not in _REQUEST_PARTS] if isinstance(loc, list) else []
    message = str(item.get("msg", item))
    return f"{'.'.join(path)}: {message}" if path else message


def _detail_text(detail: Any) -> str:
    """A string detail verbatim; a FastAPI validation list as ``field: message`` lines."""
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list):
        return "; ".join(_validation_line(item) for item in detail)
    return str(detail)


def _detail_of(response: httpx.Response) -> str:
    """The API's `detail`, or the raw body when it is not our envelope."""
    try:
        payload = response.json()
    except ValueError:
        return response.text
    if isinstance(payload, dict) and "detail" in payload:
        return _detail_text(payload["detail"])
    return response.text


__all__ = [
    "API_URL_ENV",
    "DEFAULT_API_URL",
    "DEFAULT_TIMEOUT",
    "INFERENCE_MODELS",
    "LIGHT_TIMEOUT",
    "PUBLIC_API_URL_ENV",
    "ApiClient",
    "ApiConnectionError",
    "ApiError",
    "api_base_url",
    "describe",
    "public_api_base_url",
]
