"""
Portföy Yönetim Modülü - Portföy analizi ve rebalancing önerileri
"""

from typing import List, Dict, Optional
from services.bybit_service import BybitService
from services.risk_analyzer import RiskAnalyzer


class PortfolioManager:
    """Portföy yönetim ve analiz işlemleri"""
    
    def __init__(self, bybit_service: BybitService, risk_analyzer: RiskAnalyzer):
        self.bybit_service = bybit_service
        self.risk_analyzer = risk_analyzer
    
    def analyze_portfolio(self, portfolio: List[Dict]) -> Dict:
        """
        Portföyün tam analizini yap
        """
        # Güncel fiyatları al
        symbols = [item.get('symbol', '').upper() for item in portfolio]
        prices = self.bybit_service.get_prices(symbols)
        
        # Portföy değerlerini güncelle
        updated_portfolio = []
        total_value = 0
        
        # Aynı coin birden fazla satırda yazıldıysa tek varlık sayılır.
        merged = {}
        for item in portfolio:
            symbol = item['symbol'].upper()
            amount = float(item.get('amount') or 0)
            if not 0 < amount < float('inf'):
                raise ValueError('Miktar sıfırdan büyük bir sayı olmalı.')
            row = merged.setdefault(symbol, {'amount': 0.0, 'price': item.get('price')})
            row['amount'] += amount

        unpriced = []
        for symbol, row in merged.items():
            current_price = prices.get(symbol) or row['price']
            if not current_price:
                unpriced.append(symbol)  # Fiyatı bilinmeyen coin sıfır sayılmaz, dışarıda bırakılır.
                continue
            value = row['amount'] * float(current_price)
            total_value += value
            updated_portfolio.append({
                'symbol': symbol,
                'amount': row['amount'],
                'price': float(current_price),
                'value': value,
                'percentage': 0  # Sonra hesaplanacak
            })

        # Yüzdeleri hesapla
        for item in updated_portfolio:
            if total_value > 0:
                item['percentage'] = (item['value'] / total_value) * 100
        
        # Risk analizi
        risk_analysis = self.risk_analyzer.calculate_overall_risk_score(updated_portfolio)
        
        # Her coin için volatilite
        coin_volatilities = {}
        for item in updated_portfolio:
            symbol = item['symbol']
            vol = self.risk_analyzer._estimate_volatility(symbol)
            coin_volatilities[symbol] = vol
        
        from datetime import datetime
        
        return {
            'portfolio': updated_portfolio,
            'unpriced': unpriced,
            'total_value': round(total_value, 2),
            'risk_analysis': risk_analysis,
            'coin_count': len([p for p in updated_portfolio if p['value'] > 0]),
            'coin_volatilities': coin_volatilities,
            'last_updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S')  # Son güncelleme zamanı
        }
    
    def suggest_rebalancing(
        self, 
        portfolio: List[Dict], 
        risk_profile: str = 'balanced',
        target_allocation: Optional[Dict] = None
    ) -> Dict:
        """
        Rebalancing önerileri üret
        
        risk_profile: 'conservative', 'balanced', 'aggressive'
        """
        # Mevcut analiz
        current_analysis = self.analyze_portfolio(portfolio)
        current_portfolio = current_analysis['portfolio']
        total_value = current_analysis['total_value']
        
        # Hedef allocation belirle
        if target_allocation:
            target = target_allocation
        else:
            target = self._get_target_allocation(risk_profile, current_portfolio)
        
        target = list(target)
        hedefte = {t['symbol'] for t in target}
        target += [{'symbol': p['symbol'], 'percentage': 0} for p in current_portfolio if p['symbol'] not in hedefte]

        # Önerileri hesapla
        suggestions = []
        
        for coin_target in target:
            symbol = coin_target['symbol']
            target_percentage = coin_target['percentage']
            
            # Mevcut pozisyonu bul
            current_item = next(
                (p for p in current_portfolio if p['symbol'] == symbol),
                None
            )
            
            current_percentage = current_item['percentage'] if current_item else 0
            current_value = current_item['value'] if current_item else 0
            target_value = total_value * (target_percentage / 100)
            
            difference = target_value - current_value
            difference_percentage = target_percentage - current_percentage
            
            if abs(difference_percentage) > 2:  # En az %2 fark varsa öner
                action = 'SAT' if difference < 0 else 'AL'
                suggestions.append({
                    'symbol': symbol,
                    'action': action,
                    'current_percentage': round(current_percentage, 2),
                    'target_percentage': round(target_percentage, 2),
                    'current_value': round(current_value, 2),
                    'target_value': round(target_value, 2),
                    'difference': round(abs(difference), 2),
                    'difference_percentage': round(abs(difference_percentage), 2)
                })
        
        return {
            'suggestions': suggestions,
            'risk_profile': risk_profile,
            'current_total': total_value
        }
    
    def _get_target_allocation(
        self,
        risk_profile: str,
        current_portfolio: List[Dict]
    ) -> List[Dict]:
        """
        Profile göre örnek hedef dağılım; toplamı her zaman %100.

        Yüzdeler proje kararıdır, yatırım tavsiyesi veya araştırma sonucu değildir.
        """
        if risk_profile == 'conservative':
            return [
                {'symbol': 'BTC', 'percentage': 60},
                {'symbol': 'ETH', 'percentage': 30},
                {'symbol': 'USDT', 'percentage': 10}
            ]

        btc, eth = (30, 25) if risk_profile == 'aggressive' else (40, 30)
        others = [i['symbol'] for i in current_portfolio if i['symbol'] not in ('BTC', 'ETH')]
        weights = {'BTC': btc, 'ETH': eth}
        weights.update({s: min((100 - btc - eth) / len(others), 15) for s in others})
        total = sum(weights.values())
        return [{'symbol': s, 'percentage': w * 100 / total} for s, w in weights.items()]
