"""The base combines the limits of every installed app (lean-base Question 21), with two fake apps and no database."""
from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import pytest
from fastapi import APIRouter, FastAPI, Request
from starlette.testclient import TestClient

from agentbu.api.app import create_app
from agentbu.limits import AppLimits
from agentbu.plugin import AppContext, combine_limits, plugin_limits
from agentbu.testing.nebius_support import make_settings


@dataclass(frozen=True)
class AlphaLimits(AppLimits):
    alpha_max_items: int = 5
    alpha_secret: str = field(default="", repr=False)


@dataclass(frozen=True)
class BetaLimits(AppLimits):
    beta_max_words: int = 7


class FakeApp:
    def __init__(self, name: str, limits: AppLimits | None, field_name: str | None = None) -> None:
        self.name = name
        self._limits = limits
        self._field = field_name
        if limits is not None:
            self.build_limits = lambda: self._limits  # only apps that offer limits have the method

    def register(self, app: FastAPI, ctx: AppContext) -> None:
        router = APIRouter()
        field_name = self._field

        @router.get(f"/api/{self.name}/limit")
        async def read(request: Request) -> dict[str, object]:
            limits = request.app.state.limits
            return {"value": getattr(limits, field_name) if field_name else None, "per_hour": limits.captures_per_hour}

        app.include_router(router)

    def lifespan(self, app: FastAPI):
        @asynccontextmanager
        async def run():
            yield

        return run()


SETTINGS = make_settings(RATE_LIMIT_CAPTURES_PER_HOUR=12)


def _apps(alpha_items: int = 9, beta_words: int = 11):
    base = AppLimits.from_settings(SETTINGS)
    alpha = FakeApp("alpha", AlphaLimits(**_base_fields(base), alpha_max_items=alpha_items, alpha_secret="s3cret"), "alpha_max_items")
    beta = FakeApp("beta", BetaLimits(**_base_fields(base), beta_max_words=beta_words), "beta_max_words")
    return alpha, beta


def _base_fields(limits: AppLimits) -> dict[str, object]:
    return AppLimits._base_fields(SETTINGS)


def test_two_apps_each_read_their_own_limits_and_the_shared_ones():
    alpha, beta = _apps()
    combined = plugin_limits([alpha, beta], SETTINGS)
    assert isinstance(combined, AlphaLimits) and isinstance(combined, BetaLimits)
    assert (combined.alpha_max_items, combined.beta_max_words, combined.captures_per_hour) == (9, 11, 12)
    assert combined.alpha_secret == "s3cret" and "s3cret" not in repr(combined)

    app = create_app(None, plugins=[alpha, beta], limits=combined)  # type: ignore[arg-type]
    with TestClient(app) as client:
        assert client.get("/api/alpha/limit").json() == {"value": 9, "per_hour": 12}
        assert client.get("/api/beta/limit").json() == {"value": 11, "per_hour": 12}


def test_the_order_of_the_apps_does_not_change_the_values():
    alpha, beta = _apps()
    one, other = plugin_limits([alpha, beta], SETTINGS), plugin_limits([beta, alpha], SETTINGS)
    names = ("alpha_max_items", "beta_max_words", "captures_per_hour", "public_per_ip_per_hour")
    assert [getattr(one, n) for n in names] == [getattr(other, n) for n in names]


def test_with_one_app_the_limits_are_that_apps_own_class_unchanged():
    alpha, _ = _apps()
    limits = plugin_limits([alpha], SETTINGS)
    assert type(limits) is AlphaLimits and limits.alpha_max_items == 9


def test_with_no_app_offering_limits_the_base_limits_come_from_the_settings():
    limits = plugin_limits([FakeApp("plain", None)], SETTINGS)
    assert type(limits) is AppLimits and limits.captures_per_hour == 12
    assert plugin_limits([], SETTINGS) == AppLimits.from_settings(SETTINGS)


def test_an_app_without_limits_beside_one_with_limits_changes_nothing():
    alpha, _ = _apps()
    assert type(plugin_limits([FakeApp("plain", None), alpha], SETTINGS)) is AlphaLimits


def test_two_apps_that_disagree_on_a_shared_limit_stop_the_start_without_printing_the_values():
    base = AppLimits._base_fields(SETTINGS)
    alpha = AlphaLimits(**{**base, "public_ip_hash_key": "key-one"})
    beta = BetaLimits(**{**base, "public_ip_hash_key": "key-two"})
    with pytest.raises(RuntimeError) as stop:
        combine_limits(AppLimits.from_settings(SETTINGS), [("alpha", alpha), ("beta", beta)])
    message = str(stop.value)
    assert "public_ip_hash_key" in message and "alpha" in message and "beta" in message
    assert "key-one" not in message and "key-two" not in message


@pytest.mark.parametrize("plain_first", [True, False])
def test_an_app_with_plain_limits_beside_an_app_with_a_subclass_gives_the_subclass(plain_first):
    # Team A's bug: make_dataclass(bases=(AppLimits, AlphaLimits)) has no consistent method resolution order.
    alpha, _ = _apps()
    plain = FakeApp("plain", AppLimits.from_settings(SETTINGS))
    order = [plain, alpha] if plain_first else [alpha, plain]
    combined = plugin_limits(order, SETTINGS)
    assert type(combined) is AlphaLimits
    assert combined.alpha_max_items == 9 and combined.captures_per_hour == 12
    shared = AppLimits._base_fields(SETTINGS)
    assert {name: getattr(combined, name) for name in shared} == shared


def test_plain_limits_a_subclass_and_a_sub_subclass_combine_with_two_unrelated_subclasses():
    @dataclass(frozen=True)
    class AlphaPlus(AlphaLimits):
        alpha_plus: int = 3

    base = AppLimits._base_fields(SETTINGS)
    offered = [
        ("plain", AppLimits(**base)),
        ("alpha", AlphaLimits(**base, alpha_max_items=9)),
        ("alpha-plus", AlphaPlus(**base, alpha_max_items=9, alpha_plus=4)),
        ("beta", BetaLimits(**base, beta_max_words=11)),
    ]
    combined = combine_limits(AppLimits.from_settings(SETTINGS), offered)
    assert isinstance(combined, AlphaPlus) and isinstance(combined, BetaLimits)
    assert (combined.alpha_plus, combined.alpha_max_items, combined.beta_max_words) == (4, 9, 11)


def test_two_subclasses_with_required_keyword_only_fields_combine():
    @dataclass(frozen=True)
    class GammaLimits(AppLimits):
        gamma_required: int = field(kw_only=True)

    @dataclass(frozen=True)
    class DeltaLimits(AppLimits):
        delta_required: str = field(kw_only=True)

    base = AppLimits._base_fields(SETTINGS)
    combined = combine_limits(
        AppLimits.from_settings(SETTINGS),
        [("gamma", GammaLimits(**base, gamma_required=1)), ("delta", DeltaLimits(**base, delta_required="d"))],
    )
    assert (combined.gamma_required, combined.delta_required) == (1, "d")


def test_limits_that_are_not_app_limits_are_refused():
    with pytest.raises(TypeError):
        combine_limits(AppLimits(), [("odd", object())])  # type: ignore[list-item]
