# ⚡ VoltRoute — Elektrikli Araç Rota & Kısmi Şarj Optimizasyonu

**VoltRoute**, Türkiye'nin 81 ilini kapsayan gerçekçi bir şarj istasyonu ağı üzerinde **Elektrikli Araç Şarj İstasyonu Rota Planlama ve Kısmi Şarj Optimizasyonu (EVRP)** problemini çözen ve iki farklı meta-sezgisel algoritmayı (**Genetik Algoritma** ve **Parçacık Sürü Optimizasyonu**) karşılaştıran interaktif bir Python/Streamlit uygulamasıdır.

## Özellikler

- **81 İl & 113 Şarj İstasyonu:** Türkiye genelinde `Trugo`, `ZES`, `Eşarj` ve `Voltrun` profilleriyle (`60–300 kW` güç ve sıra bekleme süreleri) oluşturulmuş birleşik veri seti (`data/stationsData.json`).
- **Gerçekçi EV Matematiksel Modeli (`core/problemModel.py`):**
  - Haversine + yol katsayısı (`roadFactor=1.20`) ile mesafe matrisi
  - `%10` alt batarya güvenlik sınırı (`SOC >= 0.10`) ve kısıt cezalı amaç fonksiyonu
  - `%80` üzeri yavaşlayan kademeli **CC-CV şarj eğrisi** ve kısmi şarj optimizasyonu
  - Başlangıç ve bitiş ili arasındaki koridoru otomatik filtreleme
- **Meta-Sezgisel Algoritmalar:**
  - `core/geneticAlgorithm.py`: Hibrit kromozom, turnuva seçilimi, elitizm, çaprazlama ve mutasyon içeren **Genetik Algoritma (GA)**
  - `core/particleSwarm.py`: Lineer azalan atalet katsayılı **Parçacık Sürü Optimizasyonu (PSO)**
- **İnteraktif Streamlit Arayüzü (`app.py`):**
  - 81 il için Başlangıç / Bitiş ili seçimi ve anlık güncellenen araç/algoritma parametreleri
  - **Folium** harita üzerinde optimal rota ve istasyon dolum yüzdeleri
  - **Plotly** ile **SOC Testere Dişi Grafiği** (`%10` alt sınır ve `%80` CC-CV eşiği dahil)
  - İterasyon bazlı **Yakınsama Eğrisi (Convergence Curve)** ve performans karşılaştırma tablosu

## Klasör Yapısı

```text
VoltRoute/
├── data/
│   └── stationsData.json      # 81 il merkezi ve 113 şarj istasyonu
├── core/
│   ├── problemModel.py        # Mesafe matrisi, CC-CV şarj modeli ve fitness fonksiyonu
│   ├── geneticAlgorithm.py    # Genetik Algoritma (GA) çözücüsü
│   └── particleSwarm.py       # Parçacık Sürü Optimizasyonu (PSO) çözücüsü
├── app.py                     # Streamlit arayüzü ve görselleştirmeler
└── requirements.txt           # Proje bağımlılıkları
```

## Kurulum ve Çalıştırma

```bash
pip install -r requirements.txt
python -m streamlit run app.py
```

## Amaç Fonksiyonu

$$\text{Minimize } Z = T_{\text{sürüş}} + T_{\text{bekleme}} + T_{\text{şarj}} + \text{Ceza}$$
