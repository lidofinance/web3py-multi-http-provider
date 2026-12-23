import pytest

from web3_multi_provider import AsyncFallbackProvider, AsyncMultiProvider, FallbackProvider, MultiProvider
from web3_multi_provider.util import normalize_provider


@pytest.mark.parametrize("input_uri,expected", [
    ("http://127.0.0.1", "127.0.0.1"),
    ("127.0.0.1", "127.0.0.1"),
    ("http://127.0.0.1:8545", "127.0.0.1:8545"),
    ("127.0.0.1:8545", "127.0.0.1:8545"),
    ("https://eth-mainnet.alchemy.com/v2/key", "alchemy.com"),
    ("http://rpc.ankr.com/eth", "ankr.com"),
    ("https://my.provider.example.io/path", "example.io"),
    ("my.provider.infura.io", "infura.io"),
    ("abc.co.uk", "co.uk"), # intentionally done this way
    ("localhost:1010", "localhost:1010"),
    ("https://node.example.io:8545/path", "example.io:8545"),
    ("https://node.example.io?id=id123", "example.io"),
    ("https://node.example.io#id123", "example.io"),
    ("https://user:id123@node.example.io/path", "example.io"),
    ("https://user:id.123@example.io", "example.io"),
    ("user:id123@node.example.io", "example.io"),
    ("http://user:id123@127.0.0.1:8545", "127.0.0.1:8545"),
    ("http://lighthouse:5052", "lighthouse:5052"),
    ("http://user:id123@lighthouse:5052", "lighthouse:5052"),
    ("http://[::1]:5052", "[::1]:5052"),
    ("http://[::1]", "[::1]"),
    ("HTTPS://Node.Example.IO.", "example.io"),
])
def test_normalize_provider_valid(input_uri, expected):
    assert normalize_provider(input_uri) == expected


@pytest.mark.parametrize("input_uri", [
    "",
    "http://",
    "http://:8545",
    "http://user:id123@",
    "http://user:id/123@node.example.io",
    "http://user:12/id123@node.example.io",
    "http://user:12#id123@node.example.io",
    "http://id123?@node.example.io",
    "http://node.example.io&id=id123",
    "http://node.example.io%2Fid123",
    "http://user:id123@[node.example.io",
    "http://node.example.io:id123",
])
def test_normalize_provider_without_a_valid_host(input_uri):
    assert normalize_provider(input_uri) == "unknown"


@pytest.mark.parametrize("name", [
    "example.io:8545", "lighthouse:5052", "127.0.0.1:8545", "[::1]:5052", "unknown",
])
def test_normalize_provider_keeps_a_normalized_name(name):
    assert normalize_provider(name) == name


PROVIDERS = [MultiProvider, FallbackProvider, AsyncMultiProvider, AsyncFallbackProvider]


@pytest.mark.parametrize("provider_class", PROVIDERS)
@pytest.mark.parametrize("endpoint,label", [
    ("http://lighthouse:5052", "lighthouse:5052"),
    ("http://[::1]:8545", "[::1]:8545"),
    ("https://user:id123@node.example.io/id123", "example.io"),
    ("https://user:id[123@node.example.io", "unknown"),
    ("http://127.0.0.1:8545 ", "127.0.0.1:8545"),
    ("http://user:id\\123@127.0.0.1:8545", "127.0.0.1:8545"),
])
def test_providers_accept_endpoint(provider_class, endpoint, label):
    provider = provider_class([endpoint])._providers[0]
    assert provider.endpoint_uri == endpoint
    assert provider._uri == label


@pytest.mark.parametrize("provider_class", PROVIDERS)
@pytest.mark.parametrize("endpoint", [
    "http://", "http://:8545", "http://user:id123@", "http:/node.example.io/id123",
])
def test_providers_reject_endpoint_without_a_host(provider_class, endpoint):
    with pytest.raises(ValueError) as error:
        provider_class(["https://node.example.io", endpoint])
    assert str(error.value) == "The endpoint URL has no host."
