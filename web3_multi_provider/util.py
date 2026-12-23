import logging
import re
from urllib.parse import urlsplit

from eth_typing import URI
from web3._utils.rpc_abi import RPC
from web3.exceptions import ExtraDataLengthError
from web3.middleware.proof_of_authority import extradata_to_poa_cleanup
from web3.middleware.validation import _check_extradata_length
from web3.types import RPCEndpoint, RPCResponse

from web3_multi_provider.exceptions import ProtocolNotSupported

logger = logging.getLogger(__name__)

# Metric label for a provider or a method that cannot be named.
UNKNOWN_LABEL = "unknown"


def ensure_http_endpoint(endpoint_uri: URI | str) -> None:
    """Raise `ProtocolNotSupported` or `ValueError` unless `endpoint_uri` is an HTTP(S) URL."""
    if not endpoint_uri.startswith("http"):
        protocol = endpoint_uri.split("://")[0]
        raise ProtocolNotSupported(f'Protocol "{protocol}" is not supported.')
    try:
        has_host = bool(urlsplit(endpoint_uri).hostname)
    except ValueError:
        # urlsplit is stricter than the HTTP clients, for example with "[" in a password.
        has_host = True
    if not has_host:
        raise ValueError("The endpoint URL has no host.")


def sanitize_poa_response(method: RPCEndpoint, response: RPCResponse) -> None:
    """Modify the response to remove PoA specific data."""
    if method in (RPC.eth_getBlockByHash, RPC.eth_getBlockByNumber):
        if (
            "result" in response
            and isinstance(response["result"], dict)
            and "extraData" in response["result"]
            and "proofOfAuthorityData" not in response["result"]
        ):
            try:
                _check_extradata_length(response["result"]["extraData"])
            except ExtraDataLengthError:
                logger.debug({"msg": "PoA blockchain cleanup response."})
                response["result"] = extradata_to_poa_cleanup(response["result"])


def normalize_provider(uri: URI | str) -> str:
    """
    Short name of an endpoint for metric labels: the host and the port, if there is one.

    A DNS name is cut to its two highest domains, an IP address stays as is. The user info,
    the path, the query and the fragment are dropped. Returns "unknown" if the host or the port
    cannot be read from the URL. Never raises, and a name that is already short does not change.
    """
    text = uri.strip()
    try:
        parts = urlsplit(text if "://" in text else f"//{text}")
        host = (parts.hostname or "").rstrip(".")
        port = parts.port
    except ValueError:
        return UNKNOWN_LABEL
    # An "@" after the host means an unescaped "/", "?" or "#" in the user info, so the parsed
    # host is a part of the user info.
    if not host or "@" in f"{parts.path}{parts.query}{parts.fragment}":
        return UNKNOWN_LABEL

    if ":" in host:
        host = f"[{host}]"
    elif not re.fullmatch(r"[\w.-]+", host):
        return UNKNOWN_LABEL
    elif not re.fullmatch(r"(\d{1,3}\.){3}\d{1,3}", host):
        host = ".".join(host.split(".")[-2:])
    return host if port is None else f"{host}:{port}"
