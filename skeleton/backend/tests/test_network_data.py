"""Publishing task 1: the publishing data of a pack's networks (open_url, text_param, post_domains)."""
from __future__ import annotations

import httpx
import pytest
from api_env import Env

from contentbu.style import load_style_pack
from contentbu.style.types import Network

# -- the dataclass -----------------------------------------------------------------------------------------------------


def test_old_calls_stay_valid():
    n = Network(slug="a", max_length=10, display_name="A")
    assert (n.open_url, n.text_param, n.post_domains) == ("", "", ())


def test_a_full_declaration_is_accepted():
    n = Network("a", 10, "A", open_url="https://a.example/compose?x=1", text_param="text", post_domains=("a.example", "b-c.example.org"))
    assert n.text_param == "text"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"open_url": "http://a.example/"},  # not https
        {"open_url": "https:///nohost"},  # no host
        {"open_url": "javascript:alert(1)"},
        {"text_param": "text"},  # a parameter without a url
        {"open_url": "https://a.example/", "text_param": "te xt"},  # not a plain parameter name
        {"open_url": "https://a.example/", "text_param": "a=b"},
        {"post_domains": ("A.example",)},  # upper case
        {"post_domains": ("localhost",)},  # no dot
        {"post_domains": ("a.example/path",)},
        {"post_domains": ("a.example:443",)},
        {"post_domains": ("a..example",)},
        {"post_domains": ("-a.example",)},
        {"post_domains": ("bücher.example",)},
        {"post_domains": ("",)},
    ],
)
def test_invalid_declarations_are_refused(kwargs):
    with pytest.raises(ValueError):
        Network(slug="a", max_length=10, display_name="A", **kwargs)


# -- the two packs, from the documentation ------------------------------------------------------------------------------


@pytest.mark.parametrize("slug", ["professional-services", "construction"])
def test_every_declared_network_has_an_https_open_url_and_domains(slug):
    networks = load_style_pack(slug).networks()
    assert networks
    for n in networks.values():
        assert n.open_url.startswith("https://"), n.slug
        assert n.post_domains, n.slug


def test_only_the_documented_network_prefills_text():
    prefilling = {
        n.slug: n.text_param
        for slug in ("professional-services", "construction")
        for n in load_style_pack(slug).networks().values()
        if n.text_param
    }
    # X documents `text` on its Post web intent; the other three document no way to prefill text.
    assert prefilling == {"x": "text"}


def test_the_open_url_host_is_one_of_the_declared_post_domains():
    for slug in ("professional-services", "construction"):
        for n in load_style_pack(slug).networks().values():
            host = httpx.URL(n.open_url).host
            assert any(host == d or host.endswith("." + d) for d in n.post_domains), (slug, n.slug)


# -- the routes ----------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
async def env(session_factory):
    e = Env(session_factory)
    await e.setup()
    yield e
    await e.teardown()


@pytest.mark.integration
async def test_networks_and_app_return_the_publishing_data(env):
    async with env.client() as client:
        networks = (await client.get(f"/api/businesses/{env.a}/networks")).json()
        setup = (await client.get(f"/api/businesses/{env.a}/app")).json()
    assert networks == setup["networks"]
    by_slug = {n["slug"]: n for n in networks}
    assert by_slug["x"]["open_url"] == "https://x.com/intent/tweet"
    assert by_slug["x"]["text_param"] == "text"
    assert by_slug["x"]["post_domains"] == ["x.com", "twitter.com"]
    assert by_slug["linkedin"]["text_param"] == ""
    assert set(by_slug["linkedin"]) == {"slug", "display_name", "max_length", "open_url", "text_param", "post_domains"}
