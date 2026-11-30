import hashlib
import hmac
from types import SimpleNamespace

import numpy as np
import pytest

from services.bybit_private_api import BybitPrivateAPI
from services.bybit_service import BybitService
from services.leverage_analyzer import LeverageAnalyzer
from services.portfolio_manager import PortfolioManager
from services.position_sizer import PositionSizer
from services.risk_analyzer import RiskAnalyzer


def kur(sinif, borsa):
    return sinif(borsa, RiskAnalyzer(borsa))


@pytest.mark.parametrize("kaldirac", [1, 3, 5])
def test_stopta_gercek_zarar_beyan_edilen_risk_kadar(borsa, kaldirac):
    r = kur(PositionSizer, borsa({"BTC": 100.0}, 60)).calculate_optimal_position_size(
        "BTC", 10_000, "aggressive", kaldirac, 20)
    # Pozisyon = risk / stop mesafesi = 200 / 0,20; kaldıraç yalnızca teminatı küçültür.
    assert r["position_size_usd"] == 1000
    assert r["position_size_usd"] * 0.20 == pytest.approx(r["risk_amount"])
    assert r["margin_required"] == pytest.approx(1000 / kaldirac, abs=0.01)
    assert r["risk_percentage"] == 2


def test_tek_coin_siniri_uygulaninca_risk_de_duser(borsa):
    r = kur(PositionSizer, borsa({"BTC": 100.0}, 60)).calculate_optimal_position_size("BTC", 10_000, "moderate", 1, 5)
    assert (r["position_size_usd"], r["risk_amount"], r["risk_percentage"]) == (1500, 75, 0.75)


@pytest.mark.parametrize("kaldirac,stop", [(0, 5), (-1, 5), (1, 0), (1, -2), (1, 100), (10, 5)])
def test_gecersiz_pozisyon_girdisi_hata_doner(borsa, kaldirac, stop):
    assert "error" in kur(PositionSizer, borsa()).calculate_optimal_position_size("BTC", 1000, "moderate", kaldirac, stop)


@pytest.mark.parametrize("giris,stop,hedef,yon,oran", [(100, 90, 120, "Buy", 2), (100, 110, 70, "Sell", 3)])
def test_risk_reward(borsa, giris, stop, hedef, yon, oran):
    assert kur(PositionSizer, borsa()).calculate_risk_reward_ratio(giris, stop, hedef, yon)["risk_reward_ratio"] == oran


def test_risk_reward_ters_stop_hata(borsa):
    assert "error" in kur(PositionSizer, borsa()).calculate_risk_reward_ratio(100, 110, 120, "Buy")


def poz(**kw):
    return {"symbol": "BTC", "side": "Buy", "size": 1000, "leverage": 10, "entry_price": 100, "margin": 100, **kw}


@pytest.mark.parametrize("yon,fiyat,pnl", [("Buy", 105, 50), ("Sell", 105, -50), ("Buy", 95, -50)])
def test_kaldiracli_kar_zarar(borsa, yon, fiyat, pnl):
    r = kur(LeverageAnalyzer, borsa({"BTC": fiyat})).analyze_leverage_positions([poz(side=yon)], 10_000)
    assert r["total_pnl"] == pnl


def test_tasfiye_fiyati_yaklasik(borsa):
    a = kur(LeverageAnalyzer, borsa({"BTC": 100}))
    assert a.analyze_leverage_positions([poz()], 1000)["positions_analysis"][0]["liquidation_price"] == 91
    assert a.analyze_leverage_positions([poz(side="Sell")], 1000)["positions_analysis"][0]["liquidation_price"] == 109


def uyari_turleri(r):
    return {u["type"] for u in r["warnings"]}


def test_tasfiye_uyarisi_yalnizca_yakinken(borsa):
    a = kur(LeverageAnalyzer, borsa({"BTC": 100}))
    assert "LIQUIDATION_RISK" in uyari_turleri(a.analyze_leverage_positions([poz()], 10_000))
    assert "LIQUIDATION_RISK" not in uyari_turleri(a.analyze_leverage_positions([poz(leverage=2, margin=500)], 10_000))


def test_tasfiye_gecilmisse_uyarir(borsa):
    r = kur(LeverageAnalyzer, borsa({"BTC": 50})).analyze_leverage_positions([poz()], 10_000)
    uyari = [u for u in r["warnings"] if u["type"] == "LIQUIDATION_RISK"][0]
    assert "geçilmiş" in uyari["message"]


@pytest.mark.parametrize("alan,deger", [("leverage", 0), ("size", 0), ("entry_price", 0), ("side", "X")])
def test_gecersiz_pozisyon_reddedilir(borsa, alan, deger):
    with pytest.raises(ValueError):
        kur(LeverageAnalyzer, borsa()).analyze_leverage_positions([poz(**{alan: deger})], 1000)


def test_volatilite_bilinmiyorsa_bos_kalir(borsa):
    r = kur(PortfolioManager, borsa({"BTC": 100.0})).analyze_portfolio([{"symbol": "BTC", "amount": 1}])
    assert r["coin_volatilities"]["BTC"] is None
    assert r["risk_analysis"]["volatility_score"] is None
    assert r["risk_analysis"]["missing"] == ["volatility"]


def test_volatilite_borsa_verisinden_gelir(borsa):
    r = kur(PortfolioManager, borsa({"BTC": 100.0}, 42.0)).analyze_portfolio([{"symbol": "BTC", "amount": 1}])
    assert r["risk_analysis"]["volatility_score"] == 42


def test_fiyatsiz_coin_sifir_sayilmaz(borsa):
    r = kur(PortfolioManager, borsa({"BTC": 100.0}, 50)).analyze_portfolio(
        [{"symbol": "BTC", "amount": 2}, {"symbol": "YOK", "amount": 5, "price": None}])
    assert r["total_value"] == 200 and r["unpriced"] == ["YOK"]


def test_ayni_coin_iki_satirda_tek_varlik(borsa):
    pm = kur(PortfolioManager, borsa({"BTC": 100.0}, 50))
    tek = pm.analyze_portfolio([{"symbol": "BTC", "amount": 2}])
    cift = pm.analyze_portfolio([{"symbol": "BTC", "amount": 1}, {"symbol": "BTC", "amount": 1}])
    assert cift["risk_analysis"] == tek["risk_analysis"]


def test_dagilim_skoru():
    r = RiskAnalyzer(None)
    assert r.calculate_diversification_score([{"value": 100}]) == 5
    assert r.calculate_diversification_score([{"value": 1}] * 10) == 100


@pytest.mark.parametrize("profil", ["conservative", "balanced", "aggressive"])
@pytest.mark.parametrize("coinler", [["BTC"], ["BTC", "SOL", "ADA"], ["A", "B", "C", "D", "E", "F"]])
def test_hedef_dagilim_yuzde_yuz_eder(borsa, profil, coinler):
    pm = kur(PortfolioManager, borsa({c: 1.0 for c in coinler}, 50))
    r = pm._get_target_allocation(profil, [{"symbol": c} for c in coinler])
    assert sum(t["percentage"] for t in r) == pytest.approx(100)


def test_hedefte_olmayan_coin_sat_onerilir(borsa):
    pm = kur(PortfolioManager, borsa({"SOL": 1.0}, 50))
    r = pm.suggest_rebalancing([{"symbol": "SOL", "amount": 100}], "conservative")
    assert {"symbol": "SOL", "action": "SAT"}.items() <= [s for s in r["suggestions"] if s["symbol"] == "SOL"][0].items()


class Yanit(SimpleNamespace):
    def raise_for_status(self):
        pass

    def json(self):
        return self.data


def test_volatilite_eskiden_yeniye_hesaplanir(monkeypatch):
    eski_yeni = [100, 110, 99, 120]
    mumlar = [[str(i), 0, 0, 0, str(p)] for i, p in enumerate(eski_yeni)][::-1]  # Bybit yeni→eski döner
    s = BybitService()
    monkeypatch.setattr(s.session, "get", lambda *a, **k: Yanit(data={"retCode": 0, "result": {"list": mumlar}}))
    getiri = np.diff(eski_yeni) / np.array(eski_yeni[:-1])
    assert s.get_historical_volatility("BTC") == pytest.approx(np.std(getiri, ddof=1) * np.sqrt(365) * 100)


def test_bybit_v5_imzasi(monkeypatch):
    api, gorulen = BybitPrivateAPI("ANAHTAR", "SIR"), {}

    def get(url, headers=None, timeout=None, **kw):
        gorulen.update(url=url, headers=headers)
        return Yanit(data={"retCode": 0, "result": {}})

    monkeypatch.setattr(api.session, "get", get)
    api._make_request("/v5/position/list", {"category": "linear", "settleCoin": "USDT"})
    h, sorgu = gorulen["headers"], "category=linear&settleCoin=USDT"
    beklenen = hmac.new(b"SIR", (h["X-BAPI-TIMESTAMP"] + "ANAHTAR5000" + sorgu).encode(), hashlib.sha256).hexdigest()
    assert h["X-BAPI-SIGN"] == beklenen and gorulen["url"].endswith("?" + sorgu)
    assert "SIR" not in gorulen["url"] and "ANAHTAR" not in gorulen["url"]


def test_bybit_hatasi_bos_hesap_gibi_gosterilmez(monkeypatch):
    api = BybitPrivateAPI("K", "S")
    monkeypatch.setattr(api.session, "get", lambda *a, **k: Yanit(data={"retCode": 10010, "retMsg": "ip"}))
    with pytest.raises(RuntimeError):
        api.get_positions()
    assert "IP" in api.test_connection()["message"]


def test_bos_bakiye_alani_cokertmez(monkeypatch):
    api = BybitPrivateAPI("K", "S")
    veri = {"retCode": 0, "result": {"list": [{"coin": [{"coin": "USDT", "walletBalance": "10", "availableToWithdraw": ""}]}]}}
    monkeypatch.setattr(api.session, "get", lambda *a, **k: Yanit(data=veri))
    assert api.get_wallet_balance()["USDT"] == {"available": None, "total": 10.0, "locked": None}
