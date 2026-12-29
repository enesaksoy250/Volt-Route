from pathlib import Path
from typing import Dict, List

import folium
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from core.geneticAlgorithm import GeneticAlgorithmSolver, SolverResult
from core.particleSwarm import ParticleSwarmSolver
from core.problemModel import ProblemModel, VehicleConfig, loadAvailableCities


st.set_page_config(
    page_title="VoltRoute — EVRP Rota & Kısmi Şarj Optimizasyonu",
    page_icon="⚡",
    layout="wide",
)


def formatMinutes(minutes: float) -> str:
    hours = int(minutes // 60)
    mins = int(round(minutes % 60))
    return f"{hours} sa {mins} dk ({minutes:.1f} dk)"


def buildRouteMap(
    problemModel: ProblemModel,
    primaryResult: SolverResult,
    secondaryResult: SolverResult,
) -> folium.Map:
    allNodes = problemModel.allNodes
    centerLat = sum(node["lat"] for node in allNodes) / len(allNodes)
    centerLon = sum(node["lon"] for node in allNodes) / len(allNodes)

    routeMap = folium.Map(
        location=[centerLat, centerLon],
        zoom_start=7,
        tiles="OpenStreetMap",
    )

    primaryStopIds = {stop["stationId"]: stop for stop in primaryResult.bestEvaluation.stops}

    # Secondary route polyline (dashed gray/purple) for visual comparison
    secondaryCoords = [
        [node["lat"], node["lon"]]
        for node in secondaryResult.bestEvaluation.routeNodes
    ]
    folium.PolyLine(
        locations=secondaryCoords,
        color="#8b5cf6",
        weight=3,
        opacity=0.55,
        dash_array="8, 6",
        tooltip=f"{secondaryResult.algorithmName} Rotası",
    ).add_to(routeMap)

    # Primary (winning) route polyline
    primaryCoords = [
        [node["lat"], node["lon"]]
        for node in primaryResult.bestEvaluation.routeNodes
    ]
    folium.PolyLine(
        locations=primaryCoords,
        color="#10b981",
        weight=5,
        opacity=0.9,
        tooltip=f"{primaryResult.algorithmName} (En İyi Rota)",
    ).add_to(routeMap)

    # Origin marker
    origin = problemModel.origin
    folium.Marker(
        location=[origin["lat"], origin["lon"]],
        popup=f"<b>{origin['name']}</b><br>Başlangıç SOC: %{problemModel.vehicleConfig.initialSoc * 100:.0f}",
        tooltip=origin["name"],
        icon=folium.Icon(color="blue", icon="play", prefix="fa"),
    ).add_to(routeMap)

    # Destination marker
    dest = problemModel.destination
    destArrivalSoc = primaryResult.bestEvaluation.socTimeline[-1]["socPercent"]
    folium.Marker(
        location=[dest["lat"], dest["lon"]],
        popup=f"<b>{dest['name']}</b><br>Varış SOC: %{destArrivalSoc:.1f}",
        tooltip=dest["name"],
        icon=folium.Icon(color="red", icon="flag-checkered", prefix="fa"),
    ).add_to(routeMap)

    # Charging stations
    for station in problemModel.chargingStations:
        stId = station["stationId"]
        if stId in primaryStopIds:
            stop = primaryStopIds[stId]
            popupHtml = (
                f"<b>{station['name']}</b> ({station['operator']})<br>"
                f"Güç: {station['powerKw']} kW | Sıra: {station['queueWaitMinutes']} dk<br>"
                f"Varış SOC: <b>%{stop['arrivalSocPercent']}</b> → Hedef: <b>%{stop['targetSocPercent']}</b><br>"
                f"Alınan Enerji: {stop['chargedKwh']} kWh ({stop['chargingMinutes']} dk)"
            )
            folium.CircleMarker(
                location=[station["lat"], station["lon"]],
                radius=9,
                color="#047857",
                fill=True,
                fill_color="#10b981",
                fill_opacity=0.95,
                popup=folium.Popup(popupHtml, max_width=280),
                tooltip=f"DURAK: {station['name']} (%{stop['arrivalSocPercent']} → %{stop['targetSocPercent']})",
            ).add_to(routeMap)
        else:
            popupHtml = (
                f"<b>{station['name']}</b> ({station['operator']})<br>"
                f"Güç: {station['powerKw']} kW | Sıra: {station['queueWaitMinutes']} dk<br>"
                f"<i>Bu istasyon pas geçildi.</i>"
            )
            folium.CircleMarker(
                location=[station["lat"], station["lon"]],
                radius=5,
                color="#64748b",
                fill=True,
                fill_color="#cbd5e1",
                fill_opacity=0.75,
                popup=folium.Popup(popupHtml, max_width=240),
                tooltip=f"{station['name']} ({station['powerKw']} kW)",
            ).add_to(routeMap)

    return routeMap


def buildSocSawtoothChart(gaResult: SolverResult, psoResult: SolverResult) -> go.Figure:
    fig = go.Figure()

    gaTimeline = gaResult.bestEvaluation.socTimeline
    fig.add_trace(
        go.Scatter(
            x=[pt["distanceKm"] for pt in gaTimeline],
            y=[pt["socPercent"] for pt in gaTimeline],
            mode="lines+markers",
            name=gaResult.algorithmName,
            line=dict(color="#10b981", width=3),
            marker=dict(size=7),
            text=[f"{pt['nodeName']} ({pt['eventType']})" for pt in gaTimeline],
            hovertemplate="%{text}<br>Mesafe: %{x:.1f} km<br>SOC: %{y:.1f}%<extra></extra>",
        )
    )

    psoTimeline = psoResult.bestEvaluation.socTimeline
    fig.add_trace(
        go.Scatter(
            x=[pt["distanceKm"] for pt in psoTimeline],
            y=[pt["socPercent"] for pt in psoTimeline],
            mode="lines+markers",
            name=psoResult.algorithmName,
            line=dict(color="#6366f1", width=2.5, dash="dot"),
            marker=dict(size=6, symbol="diamond"),
            text=[f"{pt['nodeName']} ({pt['eventType']})" for pt in psoTimeline],
            hovertemplate="%{text}<br>Mesafe: %{x:.1f} km<br>SOC: %{y:.1f}%<extra></extra>",
        )
    )

    fig.add_hline(
        y=10.0,
        line_dash="dash",
        line_color="#ef4444",
        annotation_text="Alt Güvenlik Sınırı (%10)",
        annotation_position="bottom right",
    )
    fig.add_hline(
        y=80.0,
        line_dash="dot",
        line_color="#f59e0b",
        annotation_text="CC-CV Hızlı Şarj Eşiği (%80)",
        annotation_position="top right",
    )

    fig.update_layout(
        title="Yolculuk Boyunca Batarya Doluluk Oranı (SOC Testere Dişi Grafiği)",
        xaxis_title="Kat Edilen Mesafe (km)",
        yaxis_title="Batarya Doluluk Oranı (%)",
        yaxis=dict(range=[0, 105]),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        height=430,
        margin=dict(l=20, r=20, t=60, b=20),
    )
    return fig


def buildConvergenceChart(gaResult: SolverResult, psoResult: SolverResult) -> go.Figure:
    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=list(range(len(gaResult.convergenceHistory))),
            y=gaResult.convergenceHistory,
            mode="lines",
            name=gaResult.algorithmName,
            line=dict(color="#10b981", width=3),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=list(range(len(psoResult.convergenceHistory))),
            y=psoResult.convergenceHistory,
            mode="lines",
            name=psoResult.algorithmName,
            line=dict(color="#6366f1", width=3),
        )
    )

    fig.update_layout(
        title="İterasyon Bazlı Yakınsama Eğrisi (Fitness = Toplam Süre + Ceza)",
        xaxis_title="İterasyon",
        yaxis_title="En İyi Maliyet (dk)",
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        height=400,
        margin=dict(l=20, r=20, t=60, b=20),
    )
    return fig


def buildComparisonTable(results: List[SolverResult]) -> pd.DataFrame:
    rows: List[Dict[str, object]] = []
    for res in results:
        ev = res.bestEvaluation
        rows.append(
            {
                "Algoritma": res.algorithmName,
                "Uygun Çözüm": "Evet" if ev.isFeasible else "Hayır (Ceza)",
                "Toplam Süre (dk)": round(ev.totalTimeMinutes, 2),
                "Sürüş Süresi (dk)": round(ev.drivingMinutes, 2),
                "Sıra Bekleme (dk)": round(ev.queueMinutes, 2),
                "Şarj Dolum (dk)": round(ev.chargingMinutes, 2),
                "Toplam Mesafe (km)": round(ev.totalDistanceKm, 1),
                "Durak Sayısı": len(ev.stops),
                "Çalışma Süresi (sn)": round(res.executionTimeSeconds, 3),
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    dataPath = Path(__file__).resolve().parent / "data" / "stationsData.json"
    availableCities = loadAvailableCities(str(dataPath))
    cityNames = [cityInfo["city"] for cityInfo in availableCities]

    st.title("⚡ VoltRoute: Elektrikli Araç Rota & Kısmi Şarj Optimizasyonu")

    with st.sidebar:
        st.header("🗺️ Güzergah Seçimi")
        originCity = st.selectbox(
            "Başlangıç İli",
            options=cityNames,
            index=0,
        )
        destinationOptions = [c for c in cityNames if c != originCity]
        defaultDestIdx = destinationOptions.index("İstanbul") if "İstanbul" in destinationOptions else 0
        destinationCity = st.selectbox(
            "Bitiş İli",
            options=destinationOptions,
            index=defaultDestIdx,
        )

        st.divider()
        st.header("🚗 Araç & Batarya Parametreleri")
        batteryCapacity = st.slider(
            "Batarya Kapasitesi (kWh)",
            min_value=40,
            max_value=120,
            value=60,
            step=5,
        )
        initialSocPercent = st.slider(
            "Başlangıç Şarjı (%)",
            min_value=20,
            max_value=100,
            value=80,
            step=5,
        )
        consumptionPer100Km = st.slider(
            "Ortalama Tüketim (kWh / 100 km)",
            min_value=12.0,
            max_value=28.0,
            value=18.0,
            step=0.5,
        )
        averageSpeedKmh = st.slider(
            "Ortalama Seyir Hızı (km/sa)",
            min_value=70,
            max_value=130,
            value=100,
            step=5,
        )

        st.divider()
        st.header("🧬 Algoritma Parametreleri")
        populationSize = st.slider(
            "Popülasyon / Sürü Boyutu",
            min_value=20,
            max_value=150,
            value=60,
            step=10,
        )
        maxIterations = st.slider(
            "İterasyon Sayısı",
            min_value=30,
            max_value=300,
            value=120,
            step=10,
        )
        randomSeed = int(
            st.number_input(
                "Rastgelelik Tohumu (Seed)",
                min_value=0,
                max_value=99999,
                value=42,
                step=1,
            )
        )
        runButton = st.button("🚀 Rotayı Optimize Et", type="primary", use_container_width=True)

    vehicleConfig = VehicleConfig(
        batteryCapacity=float(batteryCapacity),
        initialSoc=float(initialSocPercent) / 100.0,
        minSoc=0.10,
        maxSoc=1.00,
        consumptionKwhPerKm=float(consumptionPer100Km) / 100.0,
        averageSpeedKmh=float(averageSpeedKmh),
    )

    currentConfigKey = (
        f"{originCity}:{destinationCity}:{batteryCapacity}:{initialSocPercent}:"
        f"{consumptionPer100Km}:{averageSpeedKmh}:{populationSize}:{maxIterations}:{randomSeed}"
    )
    configChanged = st.session_state.get("lastConfigKey") != currentConfigKey

    if "optimizationResults" not in st.session_state or configChanged or runButton:
        with st.spinner("GA ve PSO algoritmaları en uygun rota ve kısmi şarj planını hesaplıyor..."):
            problemModel = ProblemModel(
                str(dataPath),
                vehicleConfig,
                originCity=originCity,
                destinationCity=destinationCity,
            )
            gaSolver = GeneticAlgorithmSolver(
                problemModel=problemModel,
                populationSize=populationSize,
                maxIterations=maxIterations,
                randomSeed=randomSeed,
            )
            psoSolver = ParticleSwarmSolver(
                problemModel=problemModel,
                swarmSize=populationSize,
                maxIterations=maxIterations,
                randomSeed=randomSeed,
            )
            gaResult = gaSolver.solve()
            psoResult = psoSolver.solve()
            st.session_state["optimizationResults"] = (problemModel, gaResult, psoResult)
            st.session_state["lastConfigKey"] = currentConfigKey

    problemModel, gaResult, psoResult = st.session_state["optimizationResults"]
    st.caption(
        f"**Aktif Güzergah:** {problemModel.origin['city']} → {problemModel.destination['city']} "
        f"({problemModel.numStations} aday istasyon) | Genetik Algoritma (GA) ve Parçacık Sürü Optimizasyonu (PSO) kıyası."
    )

    if gaResult.bestEvaluation.fitness <= psoResult.bestEvaluation.fitness:
        winnerResult = gaResult
        runnerUpResult = psoResult
    else:
        winnerResult = psoResult
        runnerUpResult = gaResult

    winnerEval = winnerResult.bestEvaluation

    if not winnerEval.isFeasible:
        st.error(
            "⚠️ Mevcut araç/batarya parametreleriyle %10 alt güvenlik sınırını koruyan uygun bir rota bulunamadı. "
            "Batarya kapasitesini veya başlangıç şarjını artırmayı deneyin."
        )

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Kazanan Algoritma", winnerResult.algorithmName.split(" (")[0])
    col2.metric("En İyi Toplam Süre", formatMinutes(winnerEval.totalTimeMinutes))
    col3.metric("Toplam Mesafe", f"{winnerEval.totalDistanceKm:.1f} km")
    col4.metric(
        "Şarj Durağı Sayısı",
        f"{len(winnerEval.stops)} durak",
        delta=f"Şarj+Sıra: {winnerEval.chargingMinutes + winnerEval.queueMinutes:.1f} dk",
    )

    st.subheader("🗺️ Optimal Güzergah ve Seçilen Şarj İstasyonları")
    routeMap = buildRouteMap(problemModel, winnerResult, runnerUpResult)
    components.html(routeMap._repr_html_(), height=480)

    chartCol1, chartCol2 = st.columns(2)
    with chartCol1:
        st.plotly_chart(buildSocSawtoothChart(gaResult, psoResult), use_container_width=True)
    with chartCol2:
        st.plotly_chart(buildConvergenceChart(gaResult, psoResult), use_container_width=True)

    st.subheader("📊 Algoritma Performans Karşılaştırması")
    comparisonDf = buildComparisonTable([gaResult, psoResult])
    st.dataframe(comparisonDf, use_container_width=True, hide_index=True)

    st.subheader("🔌 İstasyon Bazlı Kısmi Şarj Planı")
    tabGa, tabPso = st.tabs([gaResult.algorithmName, psoResult.algorithmName])

    with tabGa:
        if gaResult.bestEvaluation.stops:
            st.dataframe(pd.DataFrame(gaResult.bestEvaluation.stops), use_container_width=True, hide_index=True)
        else:
            st.info("GA algoritması hiç şarj durağına uğramadan hedefe ulaştı.")

    with tabPso:
        if psoResult.bestEvaluation.stops:
            st.dataframe(pd.DataFrame(psoResult.bestEvaluation.stops), use_container_width=True, hide_index=True)
        else:
            st.info("PSO algoritması hiç şarj durağına uğramadan hedefe ulaştı.")


if __name__ == "__main__":
    main()
