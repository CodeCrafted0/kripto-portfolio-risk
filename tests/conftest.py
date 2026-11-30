import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# load_dotenv mevcut değişkenleri ezmez; testler gerçek veritabanına/servise gitmez.
os.environ.update(
    DATABASE_URL="sqlite:///:memory:",
    SECRET_KEY="yalnizca-test",
    STRIPE_SECRET_KEY="",
    STRIPE_WEBHOOK_SECRET="",
    MAIL_USERNAME="",
    MAIL_PASSWORD="",
)

import app as app_module  # noqa: E402
import auth  # noqa: E402
from models import User, db  # noqa: E402


class SahteBorsa:
    """Ağa çıkmayan fiyat kaynağı."""

    def __init__(self, prices=None, vol=None):
        self.prices, self.vol = prices or {}, vol

    def get_price(self, symbol):
        return self.prices.get(symbol)

    def get_prices(self, symbols):
        return {s: self.prices.get(s) for s in symbols}

    def get_historical_volatility(self, symbol, days=30):
        return self.vol


@pytest.fixture
def borsa():
    return SahteBorsa


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(auth.EmailService, "send_verification_email", staticmethod(lambda user: True))
    app_module.app.config["TESTING"] = True
    with app_module.app.app_context():
        db.drop_all()
        db.create_all()
    return app_module.app.test_client()


@pytest.fixture
def add_user():
    def _add(**kw):
        password = kw.pop("password", "dogru-sifre")
        with app_module.app.app_context():
            user = User(
                email=kw.pop("email", "a@example.com"),
                password_hash=auth.bcrypt.generate_password_hash(password).decode(),
                **kw,
            )
            db.session.add(user)
            db.session.commit()
            return user.id

    return _add


@pytest.fixture
def get_user():
    def _get(user_id):
        with app_module.app.app_context():
            return db.session.get(User, user_id)

    return _get
