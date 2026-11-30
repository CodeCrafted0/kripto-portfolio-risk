"""Her API ucuna bozuk girdi: 500 hatası, NaN veya sonsuz sonuç olmamalı."""

import pytest

import app as app_module
from models import SubscriptionPlan

BOZUK = [None, "", "x", 0, -1, 1e308, float("inf"), float("nan"), [], {}, True]
IYI = {
    "/api/analyze": {"portfolio": [{"symbol": "BTC", "amount": 1, "price": 5}]},
    "/api/suggest-rebalancing": {"portfolio": [{"symbol": "BTC", "amount": 1}], "risk_profile": "balanced"},
    "/api/analyze-leverage": {"total_balance": 1000, "positions": [
        {"symbol": "BTC", "size": 100, "leverage": 2, "entry_price": 100, "side": "Buy", "margin": 50}]},
    "/api/position-size": {"symbol": "BTC", "account_balance": 1000, "risk_tolerance": "moderate",
                           "leverage": 1, "stop_loss_percentage": 5},
    "/api/stop-loss": {"position": {"symbol": "BTC", "entry_price": 100, "leverage": 2, "margin": 50,
                                    "side": "Buy"}, "max_loss_percentage": 2},
    "/api/risk-reward": {"entry_price": 100, "stop_loss_price": 90, "take_profit_price": 120, "side": "Buy"},
    "/api/portfolio-allocation": {"account_balance": 1000, "risk_tolerance": "moderate", "number_of_positions": 5},
    "/api/connect-bybit": {"api_key": "", "api_secret": ""},
}


def bozuk_haller(o):
    if isinstance(o, dict):
        for k in o:
            yield {a: b for a, b in o.items() if a != k}
            for b in BOZUK:
                yield {**o, k: b}
            for v in bozuk_haller(o[k]):
                yield {**o, k: v}
    elif isinstance(o, list) and o:
        for v in bozuk_haller(o[0]):
            yield [v]
        for b in BOZUK:
            yield [b]


@pytest.fixture
def giris(client, add_user, borsa, monkeypatch):
    sahte = borsa({"BTC": 100.0}, 50.0)
    for o in (app_module.portfolio_manager, app_module.leverage_analyzer,
              app_module.position_sizer, app_module.risk_analyzer):
        monkeypatch.setattr(o, "bybit_service", sahte)
    add_user(email_verified=True, subscription_plan=SubscriptionPlan.PRO)
    client.post("/login", data={"email": "a@example.com", "password": "dogru-sifre"})
    return client


@pytest.mark.parametrize("url", IYI)
def test_bozuk_girdi(giris, url):
    if url != "/api/connect-bybit":
        assert giris.post(url, json=IYI[url]).status_code == 200
    for govde in BOZUK + list(bozuk_haller(IYI[url])):
        r = giris.post(url, json=govde)
        assert r.status_code < 500, (govde, r.text)
        assert "NaN" not in r.text and "Infinity" not in r.text, govde
    assert giris.post(url, data="{bozuk", content_type="application/json").status_code == 400


def test_bilinmeyen_coin_500_vermez(giris):
    r = giris.post("/api/analyze", json={"portfolio": [{"symbol": "YOK", "amount": 1}]})
    assert r.status_code == 400
