import base64
import hashlib
import hmac
import json
import time
import zlib
from datetime import datetime, timedelta

import pytest

import app as app_module
import payment
from models import SubscriptionPlan, db


def post_code(client, code, email="a@example.com"):
    return client.post("/verify-email-code", data={"email": email, "code": code})


def login(client, query=""):
    return client.post("/login" + query, data={"email": "a@example.com", "password": "dogru-sifre"})


def test_dogrulanmis_hesaba_kodla_girilemez(client, add_user):
    add_user(email_verified=True)
    post_code(client, "000000")
    assert client.get("/api/user-info").status_code == 302


def test_dogru_kod_hesabi_dogrular(client, add_user, get_user):
    uid = add_user(email_verification_code="123456", email_verification_sent_at=datetime.utcnow())
    post_code(client, "123456")
    assert get_user(uid).email_verified is True
    assert client.get("/api/user-info").status_code == 200


@pytest.mark.parametrize("sent", [None, datetime(2020, 1, 1)])
def test_suresi_gecmis_veya_zamansiz_kod_reddedilir(client, add_user, get_user, sent):
    uid = add_user(email_verification_code="123456", email_verification_sent_at=sent)
    post_code(client, "123456")
    assert get_user(uid).email_verified is False


def test_bes_yanlis_denemeden_sonra_kod_gecersiz(client, add_user, get_user):
    uid = add_user(email_verification_code="123456", email_verification_sent_at=datetime.utcnow())
    for _ in range(5):
        post_code(client, "000000")
    post_code(client, "123456")
    assert get_user(uid).email_verified is False


def test_yeni_kod_bir_dakikadan_once_gonderilmez(client, add_user, monkeypatch):
    add_user(email_verification_code="123456", email_verification_sent_at=datetime.utcnow() - timedelta(seconds=10))
    calls = []
    monkeypatch.setattr("auth.EmailService.send_verification_email", staticmethod(lambda u: calls.append(u) or True))
    client.post("/resend-verification", data={"email": "a@example.com"})
    assert calls == []


@pytest.mark.parametrize("next_url", ["https://kotu.example", "//kotu.example", "/\\kotu.example", "/%09/kotu.example"])
def test_giris_dis_siteye_yonlendirmez(client, add_user, next_url):
    add_user(email_verified=True)
    assert login(client, "?next=" + next_url).headers["Location"] == "/"


def test_giris_ic_sayfaya_doner(client, add_user):
    add_user(email_verified=True)
    assert login(client, "?next=/profile").headers["Location"] == "/profile"


def test_yanlis_sifre_girmez(client, add_user):
    add_user(email_verified=True)
    client.post("/login", data={"email": "a@example.com", "password": "yanlis"})
    assert client.get("/api/user-info").status_code == 302


def sahte_olay(secret, user_id):
    body = json.dumps({
        "id": "evt_1", "object": "event", "type": "checkout.session.completed",
        "data": {"object": {"object": "checkout.session", "subscription": "sub_1",
                            "metadata": {"user_id": str(user_id), "plan": "pro"}}},
    })
    ts = int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest()
    return body, {"Stripe-Signature": f"t={ts},v1={sig}"}


def test_webhook_sirri_bosken_bildirim_kabul_edilmez(client, add_user, get_user, monkeypatch):
    uid = add_user()
    monkeypatch.setattr(payment.stripe.Subscription, "retrieve", lambda *_: type("S", (), {"current_period_end": 2e9})())
    body, headers = sahte_olay("", uid)
    assert client.post("/webhook", data=body, headers=headers).status_code == 503
    assert get_user(uid).subscription_plan == SubscriptionPlan.FREE


def test_webhook_imzali_bildirimi_isler_yanlisi_reddeder(client, add_user, get_user, monkeypatch):
    uid = add_user()
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test")
    monkeypatch.setattr(payment.stripe.Subscription, "retrieve", lambda *_: type("S", (), {"current_period_end": 2e9})())
    body, headers = sahte_olay("baska", uid)
    assert client.post("/webhook", data=body, headers=headers).status_code == 400
    body, headers = sahte_olay("whsec_test", uid)
    assert client.post("/webhook", data=body, headers=headers).status_code == 200
    assert get_user(uid).subscription_plan == SubscriptionPlan.PRO


def test_odeme_donus_adresleri_var(client):
    assert client.get("/payment/success").status_code == 302
    assert client.get("/payment/cancel").status_code == 302


def test_bybit_anahtari_cerezde_okunamaz(client, add_user, monkeypatch):
    add_user(email_verified=True)
    login(client)
    monkeypatch.setattr(app_module.BybitPrivateAPI, "test_connection", lambda self: {"success": True})
    r = client.post("/api/connect-bybit", json={"api_key": "ANAHTARIM", "api_secret": "COKGIZLI"})
    assert r.status_code == 200
    cookie = client.get_cookie("session").value
    payload = cookie.lstrip(".").split(".")[0]
    raw = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
    if cookie.startswith("."):
        raw = zlib.decompress(raw)
    assert b"COKGIZLI" not in raw and b"ANAHTARIM" not in raw
    assert client.get("/api/bybit-status").json["connected"] is True
    client.post("/api/disconnect-bybit")
    assert client.get("/api/bybit-status").json["connected"] is False


def test_bybit_ve_analiz_uclari_giris_ister(client):
    assert client.post("/api/connect-bybit", json={}).status_code == 302
    assert client.get("/api/sync-positions").status_code == 302
    assert client.post("/api/analyze", json={}).status_code == 302


def test_cikista_bybit_anahtari_silinir(client, add_user, monkeypatch):
    add_user(email_verified=True)
    login(client)
    monkeypatch.setattr(app_module.BybitPrivateAPI, "test_connection", lambda self: {"success": True})
    client.post("/api/connect-bybit", json={"api_key": "K", "api_secret": "S"})
    client.get("/logout")
    assert client.get("/api/bybit-status").json["connected"] is False


def test_hata_ayrintisi_disari_sizmaz(client, monkeypatch):
    def patla(*_):
        raise RuntimeError("veritabani-adresi")
    monkeypatch.setattr(app_module.bybit_service, "get_prices", patla)
    r = client.get("/api/prices")
    assert r.status_code == 500 and "veritabani-adresi" not in r.text


def test_gecersiz_sembol_reddedilir(client, add_user):
    add_user(email_verified=True)
    login(client)
    r = client.post("/api/analyze", json={"portfolio": [{"symbol": "<img src=x>", "amount": 1}]})
    assert r.status_code == 400


@pytest.mark.parametrize("plan,used,ok", [("FREE", 4, True), ("FREE", 5, False), ("STARTER", 49, True),
                                          ("STARTER", 50, False), ("PRO", 9999, True)])
def test_gunluk_limit(client, add_user, get_user, plan, used, ok):
    uid = add_user(subscription_plan=SubscriptionPlan[plan], daily_analyses=used,
                   last_analysis_date=datetime.utcnow().date())
    assert get_user(uid).can_use_feature("portfolio_analysis") is ok


def test_limit_ertesi_gun_sifirlanir(client, add_user, get_user):
    uid = add_user(daily_analyses=5, last_analysis_date=datetime.utcnow().date() - timedelta(days=1))
    assert get_user(uid).can_use_feature("portfolio_analysis") is True


def test_sayfalar_aciliyor(client, add_user):
    for path in ("/", "/pricing", "/login", "/register", "/verify-email-code", "/email-verification-required"):
        assert client.get(path).status_code == 200, path
    add_user(email_verified=True, subscription_plan=SubscriptionPlan.FREE)
    login(client)
    assert client.get("/profile").status_code == 200
