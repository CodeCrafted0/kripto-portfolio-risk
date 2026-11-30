"""E-posta doğrulama kodu: üretme, gönderme, kontrol."""

import hmac
import logging
import secrets
import smtplib
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from html import escape

from flask import current_app

from models import User, db

logger = logging.getLogger(__name__)

CODE_LIFETIME = timedelta(minutes=10)
RESEND_INTERVAL = timedelta(minutes=1)
MAX_ATTEMPTS = 5

# Yanlış deneme sayısı (kullanıcı, kodun gönderildiği an). Bellekte tutulur: her sunucu
# süreci kendi sayacını tutar, sınıra ulaşan süreç kodu veritabanından siler.
_attempts = {}


class EmailService:
    @staticmethod
    def sent_recently(user):
        sent = user.email_verification_sent_at
        return bool(sent and datetime.utcnow() - sent < RESEND_INTERVAL)

    @staticmethod
    def send_verification_email(user):
        """6 haneli kodu kaydedip gönderir. Kod ve e-posta adresi günlüğe yazılmaz."""
        code = f'{secrets.randbelow(10 ** 6):06d}'
        user.email_verification_code = code
        user.email_verification_sent_at = datetime.utcnow()
        db.session.commit()

        cfg = current_app.config
        username, password = cfg.get('MAIL_USERNAME'), cfg.get('MAIL_PASSWORD')
        if not cfg.get('MAIL_SERVER') or not username or not password:
            logger.error('E-posta ayarları eksik; doğrulama kodu gönderilemedi.')
            return False

        name = user.name or user.email
        msg = MIMEMultipart('alternative')
        msg['Subject'] = 'E-posta doğrulama kodu - Kripto Portföy Risk Analiz'
        msg['From'] = cfg.get('MAIL_DEFAULT_SENDER') or username
        msg['To'] = user.email
        msg.attach(MIMEText(
            f'Merhaba {name},\n\nDoğrulama kodunuz: {code}\n\n'
            'Kod 10 dakika geçerlidir. Bu işlemi siz yapmadıysanız bu e-postayı yok sayın.\n',
            'plain', 'utf-8'))
        msg.attach(MIMEText(
            f'<p>Merhaba {escape(name)},</p><p>Doğrulama kodunuz:</p>'
            f'<p style="font-size:32px;letter-spacing:8px"><b>{code}</b></p>'
            '<p>Kod 10 dakika geçerlidir. Bu işlemi siz yapmadıysanız bu e-postayı yok sayın.</p>',
            'html', 'utf-8'))

        try:
            smtp = smtplib.SMTP_SSL if cfg.get('MAIL_USE_SSL') else smtplib.SMTP
            with smtp(cfg['MAIL_SERVER'], cfg['MAIL_PORT'], timeout=10) as server:
                if cfg.get('MAIL_USE_TLS') and not cfg.get('MAIL_USE_SSL'):
                    server.starttls()
                server.login(username, password)
                server.send_message(msg)
            return True
        except (smtplib.SMTPException, OSError) as error:
            logger.error('E-posta gönderilemedi: %s', type(error).__name__)
            return False

    @staticmethod
    def verify_code(email, code):
        """(kullanıcı, None) ya da (None, hata) döndürür."""
        invalid = 'Kod geçersiz veya süresi dolmuş. Yeni kod isteyebilirsiniz.'
        code = code.strip().replace(' ', '').replace('-', '')
        user = User.query.filter_by(email=email.lower()).first()

        # Doğrulanmış hesaba bu yoldan ASLA giriş yapılmaz; giriş şifreyle olur.
        if not user or user.email_verified or not user.email_verification_code:
            return None, invalid

        sent = user.email_verification_sent_at
        if not sent or datetime.utcnow() - sent > CODE_LIFETIME:
            return None, invalid

        if not hmac.compare_digest(user.email_verification_code.encode(), code.encode()):
            key = (user.id, sent)
            _attempts[key] = _attempts.get(key, 0) + 1
            if _attempts[key] >= MAX_ATTEMPTS:
                _attempts.pop(key)
                user.email_verification_code = None
                db.session.commit()
            return None, invalid

        user.email_verified = True
        user.email_verification_code = None
        user.email_verification_token = None
        user.email_verification_sent_at = None
        db.session.commit()
        return user, None
