"""
Bybit API servisi - Kripto fiyat verilerini çeker
"""

import numpy as np
import requests
import time
from typing import List, Dict, Optional


class BybitService:
    """Bybit API ile etkileşim"""
    
    BASE_URL = "https://api.bybit.com"
    
    def __init__(self):
        self.session = requests.Session()
        self.cache = {}
    
    def get_price(self, symbol: str) -> Optional[float]:
        """Tek bir coin için fiyat al"""
        try:
            # Bybit format: BTCUSDT
            if not symbol.endswith('USDT'):
                symbol = f"{symbol}USDT"
            
            url = f"{self.BASE_URL}/v5/market/tickers"
            params = {'category': 'spot', 'symbol': symbol}
            
            response = self.session.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            if data.get('retCode') == 0 and data.get('result', {}).get('list'):
                ticker = data['result']['list'][0]
                return float(ticker.get('lastPrice', 0))
            
            return None
        except Exception as e:
            print(f"Hata {symbol} fiyatı alınırken: {e}")
            return None
    
    def get_prices(self, symbols: List[str]) -> Dict[str, float]:
        """Birden fazla coin için fiyat al"""
        prices = {}
        
        # Bybit'te tek sorguda tüm tickerları alabiliriz
        try:
            url = f"{self.BASE_URL}/v5/market/tickers"
            params = {'category': 'spot'}
            
            response = self.session.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            if data.get('retCode') == 0:
                tickers = data.get('result', {}).get('list', [])
                
                for symbol in symbols:
                    # Symbol formatını düzelt
                    search_symbol = symbol
                    if not search_symbol.endswith('USDT'):
                        search_symbol = f"{symbol}USDT"
                    
                    # Ticker listesinde ara
                    for ticker in tickers:
                        if ticker.get('symbol') == search_symbol:
                            prices[symbol] = float(ticker.get('lastPrice', 0))
                            break
                    else:
                        # Bulunamadıysa None ekle
                        prices[symbol] = None
        except Exception as e:
            print(f"Hata fiyatlar alınırken: {e}")
            # Fallback: tek tek al
            for symbol in symbols:
                prices[symbol] = self.get_price(symbol)
        
        return prices
    
    def get_market_data(self, symbol: str) -> Dict:
        """Bir coin için detaylı market verileri"""
        try:
            if not symbol.endswith('USDT'):
                symbol = f"{symbol}USDT"
            
            url = f"{self.BASE_URL}/v5/market/tickers"
            params = {'category': 'spot', 'symbol': symbol}
            
            response = self.session.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            if data.get('retCode') == 0 and data.get('result', {}).get('list'):
                ticker = data['result']['list'][0]
                
                return {
                    'symbol': symbol.replace('USDT', ''),
                    'price': float(ticker.get('lastPrice', 0)),
                    'change24h': float(ticker.get('price24hPcnt', 0)) * 100,
                    'high24h': float(ticker.get('highPrice24h', 0)),
                    'low24h': float(ticker.get('lowPrice24h', 0)),
                    'volume24h': float(ticker.get('volume24h', 0)),
                    'turnover24h': float(ticker.get('turnover24h', 0))
                }
            
            return {}
        except Exception as e:
            print(f"Hata market data alınırken: {e}")
            return {}
    
    def get_historical_volatility(self, symbol: str, days: int = 30) -> Optional[float]:
        """Günlük getirilerin standart sapmasından yıllık volatilite (%). Veri yoksa None."""
        if not symbol.endswith('USDT'):
            symbol = f"{symbol}USDT"

        cached = self.cache.get(symbol)
        if cached and time.time() - cached[0] < 3600:
            return cached[1]

        try:
            response = self.session.get(
                f"{self.BASE_URL}/v5/market/kline",
                params={'category': 'spot', 'symbol': symbol, 'interval': 'D', 'limit': days + 1},
                timeout=10,
            )
            response.raise_for_status()
            data = response.json()
            if data.get('retCode') != 0:
                return None
            # Bybit mumları yeniden eskiye sıralar; getiri için eskiden yeniye çevrilir.
            closes = np.array([float(k[4]) for k in data['result']['list']][::-1])
            if len(closes) < 3 or (closes <= 0).any():
                return None
            returns = np.diff(closes) / closes[:-1]
            volatility = float(np.std(returns, ddof=1) * np.sqrt(365) * 100)
        except Exception as e:
            print(f"Hata volatilite hesaplanırken: {e}")
            return None

        self.cache[symbol] = (time.time(), volatility)
        return volatility
