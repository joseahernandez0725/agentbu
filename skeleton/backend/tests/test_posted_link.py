"""Property P4 (publishing): a posted link is accepted only if it is https and on a domain the pack declares."""
from __future__ import annotations

import httpx
import pytest
from hypothesis import given
from hypothesis import strategies as st

from contentbu.posted_link import (
    MAX_POSTED_LINK_LENGTH,
    InvalidPostedLinkError,
    is_allowed_posted_link,
    require_posted_link,
)

DOMAINS = ("x.com", "twitter.com")

# -- examples ----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "link",
    [
        "https://x.com/someone/status/123",
        "https://twitter.com/someone/status/123",
        "https://www.x.com/someone/status/123",
        "https://mobile.twitter.com/a",
        "https://x.com",
        "https://x.com:443/a",
        "https://x.com:/a",
        "HTTPS://X.COM/a",
        "https://x.com/a?b=c#d",
        "https://x.com/a%20b",
    ],
)
def test_good_links_are_accepted(link):
    assert is_allowed_posted_link(link, DOMAINS)
    assert require_posted_link(link, DOMAINS) == link


@pytest.mark.parametrize(
    "link",
    [
        "",
        "http://x.com/a",
        "ftp://x.com/a",
        "javascript:alert(1)",
        "//x.com/a",
        "x.com/a",
        "https://evilx.com/a",  # ends with the letters, no dot before them
        "https://x.com.evil.com/a",
        "https://evil.com/x.com",
        "https://evil.com/?u=https://x.com",
        "https://x.com@evil.com/a",
        "https://user:pw@x.com/a",
        "https://evil.com\\@x.com/a",  # a browser reads the backslash as a slash: the host is evil.com
        "https://evil.com#@x.com",
        "https://x.com:8443/a",
        "https://x.com:abc/a",
        "https://x.com./a",
        "https://x.com%2eevil.com/a",
        "https://evil.com%2f.x.com/a",
        "https://%2etwitter.com",
        "https://.twitter.com/a",
        "https://a..x.com/a",
        "https://-x.com/a",
        "https://x.com /a",
        "https://x.com/a b",
        "https://x.com/a\n",
        "\thttps://x.com/a",
        "https://x.com/ñ",
        "https://х.com/a",  # Cyrillic x
        "https://x.com/" + "a" * MAX_POSTED_LINK_LENGTH,
        "https://",
        "https:///x.com",
        "https:////x.com/a",
        "https:@x.com/a",
        "https:x.com/a",
    ],
)
def test_bad_links_are_refused(link):
    assert not is_allowed_posted_link(link, DOMAINS)
    with pytest.raises(InvalidPostedLinkError) as info:
        require_posted_link(link, DOMAINS)
    assert link not in str(info.value) or link == ""  # never echoes the value


def test_no_declared_domains_accepts_nothing():
    assert not is_allowed_posted_link("https://x.com/a", ())


def test_the_longest_allowed_link_is_accepted():
    link = "https://x.com/" + "a" * (MAX_POSTED_LINK_LENGTH - len("https://x.com/"))
    assert len(link) == MAX_POSTED_LINK_LENGTH
    assert is_allowed_posted_link(link, DOMAINS)


# -- P4 ----------------------------------------------------------------------------------------------------------------

_pieces = st.sampled_from(
    ["https://", "http://", "HTTPS://", "//", "x.com", "twitter.com", "evil.com", "www.", ".", "..", "@", "\\", ":", ":443", ":80",
     "/", "?", "#", "%2e", "%2f", "%40", " ", "\t", "\n", "ñ", "х", "a", "1", "-", "_", "user", "pw", "status/1"]
)
_assembled = st.lists(_pieces, max_size=10).map("".join)
_realistic = st.builds(
    lambda scheme, sub, domain, port, path: f"{scheme}://{sub}{domain}{port}{path}",
    st.sampled_from(["https", "http", "HTTPS", "ftp"]),
    st.sampled_from(["", "www.", "m.", "a.b.", "evil.", "ww w."]),
    st.sampled_from(["x.com", "twitter.com", "evilx.com", "x.com.evil.com", "X.COM", "x.co", "y.com"]),
    st.sampled_from(["", ":443", ":80", ":8443", ":", "@evil.com", "\\@evil.com"]),
    st.sampled_from(["", "/", "/a/b", "?q=1", "#f", "/a b", "/ñ", "/\\x"]),
)
_links = st.one_of(st.text(max_size=60), _assembled, _realistic)


def _oracle(value: str, domains: tuple[str, ...]) -> bool | None:
    """An independent reading with httpx's parser: True when it is clearly allowed, False when clearly not, None when it cannot tell."""
    if not value or not value.isascii() or any(c in value for c in " \t\r\n\\"):
        return False
    try:
        url = httpx.URL(value)
    except (httpx.InvalidURL, ValueError):
        return False
    if url.scheme != "https" or "@" in url.netloc.decode() or url.port not in (None, 443):
        return False
    host = url.host
    if not host or host.endswith("."):
        return False
    return any(host == d or host.endswith("." + d) for d in domains)


@given(_links)
def test_p4_accepted_only_if_https_on_a_declared_domain(value):
    accepted = is_allowed_posted_link(value, DOMAINS)
    if accepted:
        # Soundness: what we accept is https, has no credentials, and httpx reads the same declared host.
        assert value.startswith(("https://", "HTTPS://", "Https://")) or value[:8].lower() == "https://"
        assert _oracle(value, DOMAINS) is True
    # Refusing more than the oracle does is allowed (empty labels, percent signs, non-ASCII, length): the property is soundness.


@given(st.text(max_size=40), st.lists(st.sampled_from(["x.com", "twitter.com", "a.example"]), max_size=3))
def test_p4_no_domain_match_means_refused(path, domains):
    link = "https://other.example/" + path
    assert not is_allowed_posted_link(link, tuple(domains))


@given(st.sampled_from(DOMAINS), st.lists(st.from_regex(r"[a-z0-9]{1,8}", fullmatch=True), max_size=3), st.from_regex(r"(/[A-Za-z0-9_.~-]{0,12}){0,3}", fullmatch=True))
def test_p4_real_subdomains_of_declared_domains_are_accepted(domain, labels, path):
    host = ".".join([*labels, domain])
    assert is_allowed_posted_link(f"https://{host}{path}", DOMAINS)


@given(st.sampled_from(DOMAINS), st.from_regex(r"[a-z0-9]{1,8}", fullmatch=True))
def test_p4_a_host_that_only_ends_with_the_letters_is_refused(domain, prefix):
    assert not is_allowed_posted_link(f"https://{prefix}{domain}/a", DOMAINS)
