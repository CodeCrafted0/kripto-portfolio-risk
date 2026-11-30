"""
Bybit Private API Servisi - Kullanıcının API key'leri ile pozisyonlarını çeker
"""

import requests
import hmac
import hashlib
import time
from typing import List, Dict, Optional
from urllib.parse import urlencode


class BybitError(RuntimeError):
    """Kullanıcıya gösterilebilecek Bybit hatası."""


# Kaynak: https://bybit-exchange.github.io/docs/v5/error
ERRORS = {
    10003: 'Geçersiz API anahtarı.',
    10004: 'İmza reddedildi. API Secret değerini kontrol edin.',
    10005: 'API anahtarının izni yetersiz. Salt-okunur (Read) izin yeterlidir.',
    10006: 'Çok fazla istek gönderildi. Biraz sonra tekrar deneyin.',
    10010: 'IP adresi bu API anahtarının izin listesinde değil.',
    33004: 'API anahtarının süresi dolmuş.',
}


def _number(value) -> Optional[float]:
    """Bybit bilinmeyen alanları boş metin döndürür; sıfır sayılmaz."""
    return float(value) if value not in (None, '') else None


class BybitPrivateAPI:
    """Bybit Private API ile kullanıcı pozisyonlarını çeker"""
    
    BASE_URL = "https://api.bybit.com"
    
    def __init__(self, api_key: str, api_secret: str):
        self.api_key = api_key
        self.api_secret = api_secret
        self.session = requests.Session()
    
    def _make_request(self, endpoint: str, params: Dict = None, return_full_response: bool = False) -> Dict:
        """
        Bybit API v5 özel isteği. İmzalanan metin: zaman + anahtar + recv_window + sorgu.
        Kaynak: https://bybit-exchange.github.io/docs/v5/guide
        """
        query = urlencode(params or {})
        timestamp, recv_window = str(int(time.time() * 1000)), '5000'
        signature = hmac.new(
            self.api_secret.encode('utf-8'),
            f'{timestamp}{self.api_key}{recv_window}{query}'.encode('utf-8'),
            hashlib.sha256,
        ).hexdigest()
        headers = {
            'X-BAPI-API-KEY': self.api_key,
            'X-BAPI-TIMESTAMP': timestamp,
            'X-BAPI-RECV-WINDOW': recv_window,
            'X-BAPI-SIGN': signature,
        }

        try:
            response = self.session.get(f'{self.BASE_URL}{endpoint}?{query}', headers=headers, timeout=10)
            response.raise_for_status()
            data = response.json()
        except (requests.exceptions.RequestException, ValueError):
            raise BybitError('Bybit bağlantısı kurulamadı. Lütfen tekrar deneyin.') from None

        if return_full_response:
            return data
        if data.get('retCode') != 0:
            raise BybitError(ERRORS.get(data.get('retCode'), f"Bybit hatası [{data.get('retCode')}]"))
        return data.get('result', {})

    def get_wallet_balance(self, coin: str = None) -> Dict:
        """
        Cüzdan bakiyesini çek
        
        coin: Belirli bir coin için (örn: 'USDT') veya None (tüm coinler)
        """
        params = {'accountType': 'UNIFIED'}  # Unified account
        
        result = self._make_request('/v5/account/wallet-balance', params)
        
        if not result:
            return {}
        
        # Bakiye bilgilerini parse et
        balances = {}
        coin_list = result.get('list', [])
        
        for account in coin_list:
            coins = account.get('coin', [])
            for coin_data in coins:
                coin_symbol = coin_data.get('coin', '')
                available = _number(coin_data.get('availableToWithdraw'))
                total = _number(coin_data.get('walletBalance')) or 0.0
                
                if coin and coin_symbol != coin:
                    continue
                
                if total > 0:
                    balances[coin_symbol] = {
                        'available': available,
                        'total': total,
                        'locked': None if available is None else total - available
                    }
        
        return balances
    
    def get_positions(self, symbol: str = None) -> List[Dict]:
        """
        Açık pozisyonları çek
        
        symbol: Belirli bir coin için (örn: 'BTCUSDT') veya None (tüm pozisyonlar)
        """
        params = {
            'category': 'linear',  # Linear futures
            'settleCoin': 'USDT'
        }
        
        if symbol:
            params['symbol'] = symbol
        
        result = self._make_request('/v5/position/list', params)
        
        if not result:
            return []
        
        positions = []
        position_list = result.get('list', [])
        
        for pos in position_list:
            size = (_number(pos.get('size')) or 0)
            
            # Sadece açık pozisyonları al (size > 0)
            if size > 0:
                symbol_name = pos.get('symbol', '')
                side = pos.get('side', '')  # 'Buy' veya 'Sell'
                leverage = (_number(pos.get('leverage')) or 1)
                entry_price = (_number(pos.get('avgPrice')) or 0)
                mark_price = (_number(pos.get('markPrice')) or 0)
                unrealized_pnl = (_number(pos.get('unrealisedPnl')) or 0)
                
                # Pozisyon boyutu (USD)
                position_value = size * mark_price
                
                # Margin (hesaplamalı)
                margin = position_value / leverage if leverage > 0 else position_value
                
                positions.append({
                    'symbol': symbol_name.replace('USDT', ''),
                    'side': side,
                    'size': position_value,
                    'leverage': leverage,
                    'entry_price': entry_price,
                    'current_price': mark_price,
                    'margin': margin,
                    'unrealized_pnl': unrealized_pnl,
                    'quantity': size
                })
        
        return positions
    
    def get_spot_positions(self) -> List[Dict]:
        """Spot pozisyonları çek (coin miktarları)"""
        balances = self.get_wallet_balance()
        positions = []
        
        for coin, balance_data in balances.items():
            if coin == 'USDT':  # USDT'yi hariç tut
                continue
            
            total = balance_data['total']
            if total > 0:
                positions.append({
                    'symbol': coin,
                    'amount': total,
                    'available': balance_data['available']
                })
        
        return positions
    
    def test_connection(self) -> Dict:
        """API bağlantısını test et"""
        try:
            result = self._make_request(
                '/v5/account/wallet-balance', {'accountType': 'UNIFIED'}, return_full_response=True)
        except BybitError as e:
            return {'success': False, 'message': str(e), 'error_code': 'BAGLANTI'}

        code = result.get('retCode')
        if code == 0:
            return {'success': True, 'message': 'API bağlantısı başarılı!', 'account_type': 'UNIFIED'}
        return {
            'success': False,
            'message': ERRORS.get(code, f'Bybit hatası [{code}]'),
            'error_code': str(code),
        }
