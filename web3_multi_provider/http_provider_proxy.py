import logging
from typing import Any, List, Optional, Tuple, Union, cast

from eth_typing import URI
from web3 import HTTPProvider
from web3._utils.batching import sort_batch_response_by_response_ids
from web3._utils.empty import Empty, empty
from web3.providers.rpc.utils import ExceptionRetryConfiguration
from web3.types import RPCEndpoint, RPCResponse

from web3_multi_provider import metrics
from web3_multi_provider.http_session_manager_proxy import HTTPSessionManagerProxy
from web3_multi_provider.util import normalize_provider

logger = logging.getLogger(__name__)


class HTTPProviderProxy(HTTPProvider):
    """
    A metrics-aware HTTP JSON-RPC provider for Ethereum-like nodes.

    This class extends `web3.HTTPProvider` and wraps core RPC functionality
    to track performance and usage metrics via Prometheus. It adds support
    for tracking request success/failure rates, payload sizes, and batch statistics.

    Attributes:
        _layer (str): Network layer (e.g. 'el' for Execution Layer).
        _uri (str): Short name of the endpoint for metric labels.
        _chain_id (str): Chain ID retrieved via `eth_chainId`.
        _network (str): Human-readable network name based on chain ID.
        _request_session_manager (HTTPSessionManagerProxy): Manages HTTP sessions per endpoint.
    """

    def __init__(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        endpoint_uri: Optional[Union[URI, str]] = None,
        request_kwargs: Optional[Any] = None,
        session: Optional[Any] = None,
        layer: str = "el",
        exception_retry_configuration: Optional[
            Union[ExceptionRetryConfiguration, Empty]
        ] = empty,
        **kwargs: Any,
    ) -> None:
        """
        Initializes the HTTPProviderProxy instance with lazy chain ID fetching.

        Args:
            endpoint_uri (Optional[Union[URI, str]]): URI of the Ethereum node.
            request_kwargs (Optional[Any]): Additional request parameters.
            session (Optional[Any]): Optional requests.Session object to reuse connections.
            layer (str): Network layer label ('el' by default).
            exception_retry_configuration (Optional[Union[ExceptionRetryConfiguration, Empty]]):
                Configuration for retry logic.
            **kwargs: Additional arguments passed to base class.
        """
        super().__init__(
            endpoint_uri,
            request_kwargs,
            session,
            exception_retry_configuration,
            **kwargs,
        )
        self._layer = layer
        self._uri = normalize_provider(str(self.endpoint_uri))
        self._chain_id: str = ""
        self._network: str = ""
        self._session: Optional[Any] = session
        self._request_session_manager = HTTPSessionManagerProxy(
            chain_id=self._chain_id,
            uri=self._uri,
            network=self._network,
            layer=self._layer,
        )

    def _ensure_chain_info_initialized(self) -> None:
        """
        Lazily fetches chain ID and maps it to a network name for metric labeling.
        Also sets up the request session manager for batch requests.
        """
        if self._chain_id != "":
            return
        self._chain_id = str(self._fetch_chain_id())
        # pylint: disable-next=protected-access
        self._network = metrics._CHAIN_ID_TO_NAME.get(int(self._chain_id), "unknown")
        self._request_session_manager = HTTPSessionManagerProxy(
            chain_id=self._chain_id,
            uri=self._uri,
            network=self._network,
            layer=self._layer,
        )
        if self._session:
            self._request_session_manager.cache_and_return_session(
                cast(URI, self.endpoint_uri), self._session
            )

    def _fetch_chain_id(self) -> int:
        """
        Retrieves the chain ID from the connected Ethereum node.

        Returns:
            int: The chain ID as an integer.

        Raises:
            Exception: If the chain ID could not be retrieved (any exception from the RPC call).
        """
        resp = super().make_request(RPCEndpoint("eth_chainId"), [])
        return int(resp["result"], 16)

    def make_request(self, method: RPCEndpoint, params: Any) -> RPCResponse:
        """
        Makes an RPC request after ensuring chain info is initialized.
        """
        self._ensure_chain_info_initialized()
        return super().make_request(method, params)

    def make_batch_request(
        self, batch_requests: List[Tuple[RPCEndpoint, Any]]
    ) -> Union[List[RPCResponse], RPCResponse]:
        """
        Makes a batch RPC request through the metrics-aware session manager.
        """
        self._ensure_chain_info_initialized()
        self.logger.debug("Making batch request HTTP, uri: `%s`", self.endpoint_uri)
        request_data = self.encode_batch_rpc_request(batch_requests)
        raw_response = self._request_session_manager.make_post_request(
            self.endpoint_uri,  # type: ignore
            request_data,
            _batch_size=len(batch_requests),
            # get_request_kwargs() is wrapped in @to_dict upstream, as web3 itself uses it.
            **self.get_request_kwargs(),  # pylint: disable=not-a-mapping
        )
        self.logger.debug("Received batch response HTTP.")
        response = self.decode_rpc_response(raw_response)
        if not isinstance(response, list):
            # RPC errors return only one response with the error object
            return response
        return sort_batch_response_by_response_ids(cast(List[RPCResponse], response))
