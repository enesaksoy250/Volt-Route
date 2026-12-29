<div align="center">

# ⚡ VoltRoute

**Zeki Optimizasyon Algoritmaları ile Elektrikli Araç Şarj İstasyonu Rota Planlama ve Kısmi Şarj Optimizasyonu (EVRP)**

*Zeki Optimizasyon / Meta-Sezgisel Algoritmalar Dönem Projesi*

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.68-FF4B4B?logo=streamlit&logoColor=white)
![Plotly](https://img.shields.io/badge/Plotly-7.2-3F4F75?logo=plotly&logoColor=white)
![Folium](https://img.shields.io/badge/Folium-1.0-77B829?logo=leaflet&logoColor=white)
![Kapsam](https://img.shields.io/badge/Kapsam-81%20%C4%B0l%20%7C%20113%20%C4%B0stasyon-10b981)

</div>

---

## 📌 1. Proje Özeti ve Problem Tanımı

**VoltRoute**, başlangıç ilinden (`A`) varış iline (`B`) seyahat eden bir elektrikli aracın batarya menzili ve şarj kısıtları altında:

1. Hangi şarj istasyonlarına uğrayacağını (alt küme seçimi),
2. Her uğradığı istasyonda bataryasını **yüzde kaç seviyesine kadar** dolduracağını (kısmi şarj optimizasyonu)

birlikte belirleyerek **toplam seyahat süresini minimize eden** interaktif bir karar destek uygulamasıdır.

Problem, literatürdeki **Electric Vehicle Routing Problem with Partial Recharging (EVRP)** sınıfında yer alır ve hem **Genetik Algoritma (GA)** hem de **Parçacık Sürü Optimizasyonu (PSO)** ile aynı amaç fonksiyonu üzerinde çözülüp kıyaslanır.

---

## 🗺️ 2. Türkiye Geneli Şarj Ağı ve Örnek Rotalar

Uygulama Türkiye'nin **81 ilini** ve toplam **113 DC hızlı şarj istasyonunu** kapsar. Kullanıcı herhangi iki ili seçtiğinde `filterCorridorStations` mekanizması ilgili koridordaki aday istasyonları otomatik olarak filtreler ve optimizasyonu çalıştırır.

![Türkiye 81 İl ve 113 Şarj İstasyonu Haritası](docs/images/routeMap.png)

### Veri Seti Dağılımı (`data/stationsData.json`)

| Özellik | Değer |
| :--- | :--- |
| Toplam İl Sayısı | **81** (`Adana` – `Zonguldak`) |
| Toplam Şarj İstasyonu | **113** |
| Operatör Dağılımı | `Trugo`: 42 · `ZES`: 41 · `Eşarj`: 27 · `Voltrun`: 3 |
| Güç Seviyeleri (kW) | `60 kW`: 3 · `120 kW`: 23 · `180 kW`: 59 · `300 kW`: 28 |
| Sıra Bekleme Süresi | Min: `0 dk` · Ortalama: `6.03 dk` · Maks: `18 dk` |
| Yol Mesafe Katsayısı | `roadFactor = 1.20` (Haversine kuş uçuşu × 1.20) |

> **Not:** İstasyon verileri gerçek Türkiye il/güzergah koordinatlarına dayalı gerçekçi bir simülasyon veri setidir; canlı EPDK veya harita API'si kullanılmaz.

---

## 🧮 3. Matematiksel Model

### 3.1. Karar Değişkenleri (Hibrit Temsil)

Her aday çözüm, güzergah koridorundaki `N` adet istasyon için iki vektörden oluşur:

- **İstasyon Seçim Vektörü:** $x_i \in \{0, 1\}$, $i = 1, \dots, N$ (`1`: dur, `0`: pas geç)
- **Hedef Şarj Oranı Vektörü:** $s_i \in [0.15, 1.00]$, $i = 1, \dots, N$ (durulan istasyondan çıkış SOC değeri)

Seçilen istasyonlar başlangıç → varış vektörü üzerindeki izdüşüm skorlarına (`stationOrderScore`) göre sıralanarak gereksiz geri dönüşler engellenir.

### 3.2. Amaç Fonksiyonu

$$\text{Minimize } Z = T_{\text{sürüş}} + T_{\text{bekleme}} + T_{\text{şarj}} + P_{\text{ceza}}$$

- **$T_{\text{sürüş}}$:** $\sum (d_{u,v} / v_{\text{ort}}) \times 60$ (dk)
- **$T_{\text{bekleme}}$:** Uğranan istasyonların sıra bekleme süreleri toplamı (dk)
- **$T_{\text{şarj}}$:** Parçalı **CC-CV şarj eğrisi** üzerinden hesaplanan dolum süreleri toplamı (dk)
- **$P_{\text{ceza}}$:** Alt batarya sınırı ihlal edildiğinde eklenen ceza puanı

### 3.3. Kısıtlar ve Ceza Fonksiyonu

- **Alt Güvenlik Sınırı:** Hiçbir bacakta ve varışta batarya doluluk oranı `%10`'un altına düşemez: $\text{SOC}_{\text{varış}} \ge 0.10$
- **Üst Kapasite Sınırı:** Batarya kapasitesi aşılamaz: $\text{SOC} \le 1.00$
- **Enerji Tüketimi:** $\Delta E_{u,v} = d_{u,v} \times c_{\text{kWh/km}}$
- **Ceza Terimi:** İhlal durumunda ($\text{SOC}_{\text{varış}} < 0.10$), $\text{açık} = 0.10 - \text{SOC}_{\text{varış}}$ için:
  $$P_{\text{ceza}} \mathrel{+}= 5000 + 20000 \times \text{açık}$$

### 3.4. CC-CV Şarj Eğrisi Modellemesi

Gerçek elektrikli araçlarda batarya `%80` doluluğa ulaştıktan sonra kimyasal ısınmayı önlemek için şarj gücü kademeli olarak düşürülür. Bu davranış [problemModel.py](core/problemModel.py) içinde parçalı sabit güç katsayılarıyla modellenmiştir:

| SOC Aralığı | Güç Katsayısı | Örnek (180 kW İstasyon) |
| :---: | :---: | :---: |
| `%0 – %80` | `%100` (`1.00`) | `180 kW` |
| `%80 – %90` | `%45` (`0.45`) | `81 kW` |
| `%90 – %100` | `%20` (`0.20`) | `36 kW` |

![CC-CV Kısmi Şarj Eğrisi ve Süre Karşılaştırması](docs/images/ccCvCurve.png)

Bu model sayesinde algoritmalar **%100 doldurmak yerine** genellikle `%60–%80` aralığında optimum kısmi şarj yüzdeleri seçerek toplam süreyi belirgin şekilde düşürür.

---

## 🤖 4. Kullanılan Meta-Sezgisel Algoritmalar

Her iki algoritma da aynı `ProblemModel.evaluateSolution` fonksiyonunu kullanır ve her iterasyondaki en iyi maliyeti `convergenceHistory` listesi olarak döndürür.

### 4.1. Genetik Algoritma (GA) — `core/geneticAlgorithm.py`

- **Kromozom:** İkili istasyon maskesi (`selectedMask`) + sürekli hedef şarj oranları (`targetSocs`)
- **Seçilim:** Turnuva seçilimi (`tournamentSize = 3`)
- **Elitizm:** Her nesilde en iyi `2` birey doğrudan korunur (`elitismCount = 2`)
- **Çaprazlama:** Maskede tekdüze (uniform), SOC değerlerinde aritmetik çaprazlama (`crossoverRate = 0.85`)
- **Mutasyon:** Maskede bit çevirme (bit-flip), SOC değerlerinde Gauss gürültüsü (`mutationRate = 0.12`)

### 4.2. Parçacık Sürü Optimizasyonu (PSO) — `core/particleSwarm.py`

- **Konum Temsili:** Sürekli seçim vektörü $x \in [0, 1]^N$ (`x >= 0.5` → durak aktif) ve hedef SOC vektörü $s \in [0.15, 1.00]^N$
- **Hız Güncellemesi:** Lineer azalan atalet katsayısı ($w: 0.85 \to 0.40$), bilişsel katsayı ($c_1 = 1.6$), sosyal katsayı ($c_2 = 1.6$)
- **Hız Sınırlaması (Clamping):** Seçim ekseninde `[-0.35, 0.35]`, SOC ekseninde `[-0.20, 0.20]`

---

## 🖥️ 5. Uygulama Arayüzü Ekran Görüntüleri

Çalışan Streamlit uygulamasından alınan örnek ekran görüntüleri (`Isparta → İstanbul`, `60 kWh`, `%80` başlangıç şarjı):

### Harita, KPI Özeti ve Güzergah Seçimi

![VoltRoute Arayüz - Harita ve Özet Kartları](docs/images/appMap.jpg)

### SOC Testere Dişi Grafiği, Yakınsama Eğrisi ve Performans Tabloları

![VoltRoute Arayüz - Grafikler ve Karşılaştırma Tabloları](docs/images/appCharts.png)

---

## 📊 6. Deneysel Sonuçlar ve Görsel Çıktılar

Aşağıdaki tüm grafikler ve tablo değerleri doğrudan proje kodunun çalıştırılmasıyla üretilmiştir.

**Ortak Test Parametreleri:** Batarya `60 kWh`, Başlangıç SOC `%80`, Tüketim `18 kWh / 100 km`, Hız `100 km/sa`, Popülasyon/Sürü `60`, İterasyon `120`, Seed `42`.

### 6.1. SOC Testere Dişi Grafiği (Kısmi Şarj Davranışı)

Her iki algoritmanın da bataryayı `%10` alt sınırının üzerinde tuttuğu ve `%80` CC-CV eşiğini aşmadan optimum kısmi şarj kararları aldığı görülmektedir:

![SOC Testere Dişi Grafiği - İzmir Ankara](docs/images/socSawtooth.png)

### 6.2. İterasyon Bazlı Yakınsama Eğrileri

![GA ve PSO Yakınsama Eğrileri](docs/images/convergenceCurve.png)

### 6.3. Çoklu Güzergah Karşılaştırma Tablosu

| Güzergah | Aday İstasyon | GA Toplam Süre (dk) | GA Durak | GA Süre (sn) | PSO Toplam Süre (dk) | PSO Durak | PSO Süre (sn) | Kazanan |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Isparta → İstanbul | 29 | 307.6 | 2 | 0.63 | **289.5** | 1 | 0.44 | **PSO** |
| İzmir → Ankara | 33 | 443.3 | 7 | 0.79 | **418.2** | 3 | 0.57 | **PSO** |
| İstanbul → Ankara | 28 | 280.0 | 2 | 0.56 | **274.4** | 1 | 0.43 | **PSO** |
| Antalya → Samsun | 15 | **559.5** | 3 | 0.41 | 594.8 | 4 | 0.40 | **GA** |
| Adana → Çanakkale | 32 | 758.9 | 7 | 0.92 | **756.3** | 6 | 0.76 | **PSO** |
| Trabzon → İzmir | 47 | 1019.6 | 12 | 1.33 | **952.8** | 10 | 1.14 | **PSO** |

---

## 📁 7. Klasör Yapısı

```text
VoltRoute/
├── data/
│   └── stationsData.json          # 81 il merkezi ve 113 şarj istasyonu
├── core/
│   ├── problemModel.py            # Mesafe matrisi, CC-CV şarj modeli ve fitness fonksiyonu
│   ├── geneticAlgorithm.py        # Çözücü 1: Genetik Algoritma (GA)
│   └── particleSwarm.py           # Çözücü 2: Parçacık Sürü Optimizasyonu (PSO)
├── docs/
│   └── images/                    # README görselleri ve grafik çıktıları
├── app.py                         # Streamlit arayüzü, Folium harita ve Plotly grafikleri
└── requirements.txt               # Proje bağımlılıkları
```

---

## 🚀 8. Kurulum ve Çalıştırma

```bash
# 1. Depoyu klonlayın
git clone https://github.com/enesaksoy250/Volt-Route.git
cd Volt-Route

# 2. Gerekli paketleri kurun
pip install -r requirements.txt

# 3. Streamlit uygulamasını başlatın
python -m streamlit run app.py
```

Uygulama açıldığında sol panelden **Başlangıç İli**, **Bitiş İli**, araç/batarya parametreleri (`kWh`, başlangıç `%SOC`, tüketim, hız) ve algoritma parametreleri (popülasyon/sürü boyutu, iterasyon sayısı, `seed`) anlık olarak değiştirilebilir; harita, SOC grafiği ve yakınsama eğrisi otomatik güncellenir.
