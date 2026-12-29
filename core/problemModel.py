import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class VehicleConfig:
    batteryCapacity: float = 60.0
    initialSoc: float = 0.80
    minSoc: float = 0.10
    maxSoc: float = 1.00
    consumptionKwhPerKm: float = 0.18
    averageSpeedKmh: float = 100.0


@dataclass
class RouteEvaluation:
    fitness: float
    isFeasible: bool
    totalTimeMinutes: float
    drivingMinutes: float
    queueMinutes: float
    chargingMinutes: float
    totalDistanceKm: float
    penalty: float
    stops: List[Dict[str, Any]] = field(default_factory=list)
    socTimeline: List[Dict[str, Any]] = field(default_factory=list)
    routeNodes: List[Dict[str, Any]] = field(default_factory=list)


def computeHaversineKm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    earthRadiusKm = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    deltaPhi = math.radians(lat2 - lat1)
    deltaLambda = math.radians(lon2 - lon1)

    a = (
        math.sin(deltaPhi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(deltaLambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return earthRadiusKm * c


def calculateChargingMinutes(
    arrivalSoc: float,
    targetSoc: float,
    batteryCapacity: float,
    powerKw: float,
) -> float:
    if targetSoc <= arrivalSoc or powerKw <= 0.0:
        return 0.0

    startSoc = max(0.0, min(1.0, arrivalSoc))
    endSoc = max(startSoc, min(1.0, targetSoc))

    # Piecewise CC-CV charging curve:
    # 0% - 80%: full nominal power (100%)
    # 80% - 90%: tapered power (45%)
    # 90% - 100%: trickle taper (20%)
    segments = [
        (0.0, 0.80, 1.00),
        (0.80, 0.90, 0.45),
        (0.90, 1.00, 0.20),
    ]

    totalHours = 0.0
    for segLow, segHigh, powerFactor in segments:
        overlapLow = max(startSoc, segLow)
        overlapHigh = min(endSoc, segHigh)
        if overlapHigh > overlapLow:
            energyKwh = (overlapHigh - overlapLow) * batteryCapacity
            effectivePower = powerKw * powerFactor
            totalHours += energyKwh / effectivePower

    return totalHours * 60.0


def loadAvailableCities(dataFilePath: str) -> List[Dict[str, Any]]:
    with open(dataFilePath, "r", encoding="utf-8") as fileHandle:
        raw = json.load(fileHandle)
    return raw.get("cities", [])


class ProblemModel:
    def __init__(
        self,
        dataFilePath: str,
        vehicleConfig: VehicleConfig,
        originCity: str = "Isparta",
        destinationCity: str = "İstanbul",
    ):
        self.dataFilePath = Path(dataFilePath)
        self.vehicleConfig = vehicleConfig
        self.originCity = originCity
        self.destinationCity = destinationCity
        self.routeName = f"{originCity} – {destinationCity}"
        self.roadFactor = 1.20
        self.origin: Dict[str, Any] = {}
        self.destination: Dict[str, Any] = {}
        self.chargingStations: List[Dict[str, Any]] = []
        self.allNodes: List[Dict[str, Any]] = []
        self.distanceMatrix: List[List[float]] = []
        self.stationOrderScore: List[float] = []

        self.loadData()
        self.buildDistanceMatrix()
        self.computeStationOrderScores()

    def filterCorridorStations(
        self,
        allStations: List[Dict[str, Any]],
        origin: Dict[str, Any],
        destination: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        origLat, origLon = origin["lat"], origin["lon"]
        destLat, destLon = destination["lat"], destination["lon"]
        vecLat = destLat - origLat
        vecLon = destLon - origLon
        normSq = vecLat * vecLat + vecLon * vecLon
        if normSq <= 1e-12:
            return allStations

        corridorStations: List[Dict[str, Any]] = []
        scoredAll: List[Tuple[float, Dict[str, Any]]] = []

        for st in allStations:
            dLat = st["lat"] - origLat
            dLon = st["lon"] - origLon
            proj = (dLat * vecLat + dLon * vecLon) / normSq
            clampedProj = max(0.0, min(1.0, proj))
            closestLat = origLat + clampedProj * vecLat
            closestLon = origLon + clampedProj * vecLon
            perpDistKm = computeHaversineKm(st["lat"], st["lon"], closestLat, closestLon)
            scoredAll.append((perpDistKm, st))

            if -0.08 <= proj <= 1.08 and perpDistKm <= 120.0:
                corridorStations.append(st)

        if len(corridorStations) < 6:
            scoredAll.sort(key=lambda item: item[0])
            corridorStations = [item[1] for item in scoredAll[:12]]

        return corridorStations

    def loadData(self) -> None:
        with open(self.dataFilePath, "r", encoding="utf-8") as fileHandle:
            raw = json.load(fileHandle)

        self.roadFactor = float(raw.get("roadFactor", 1.20))
        cities = raw.get("cities", [])
        cityMap = {c["city"]: c for c in cities}

        origInfo = cityMap.get(self.originCity, cities[0])
        destInfo = cityMap.get(self.destinationCity, cities[1] if len(cities) > 1 else cities[0])

        self.origin = {
            "stationId": f"ORIG-{origInfo['city'].upper()}",
            "name": f"{origInfo['name']} (Başlangıç)",
            "city": origInfo["city"],
            "operator": "Başlangıç Noktası",
            "lat": origInfo["lat"],
            "lon": origInfo["lon"],
            "powerKw": 0,
            "queueWaitMinutes": 0,
            "nodeType": "origin",
        }
        self.destination = {
            "stationId": f"DEST-{destInfo['city'].upper()}",
            "name": f"{destInfo['name']} (Varış)",
            "city": destInfo["city"],
            "operator": "Varış Noktası",
            "lat": destInfo["lat"],
            "lon": destInfo["lon"],
            "powerKw": 0,
            "queueWaitMinutes": 0,
            "nodeType": "destination",
        }

        allStations = raw.get("stations", [])
        self.chargingStations = self.filterCorridorStations(
            allStations,
            self.origin,
            self.destination,
        )

        # Node indexing: 0 = origin, 1..N = stations, N+1 = destination
        self.allNodes = [self.origin] + self.chargingStations + [self.destination]
        self.numStations = len(self.chargingStations)
        self.destinationIndex = len(self.allNodes) - 1

    def buildDistanceMatrix(self) -> None:
        nodeCount = len(self.allNodes)
        self.distanceMatrix = [[0.0] * nodeCount for _ in range(nodeCount)]
        for i in range(nodeCount):
            for j in range(i + 1, nodeCount):
                straightKm = computeHaversineKm(
                    self.allNodes[i]["lat"],
                    self.allNodes[i]["lon"],
                    self.allNodes[j]["lat"],
                    self.allNodes[j]["lon"],
                )
                roadKm = straightKm * self.roadFactor
                self.distanceMatrix[i][j] = roadKm
                self.distanceMatrix[j][i] = roadKm

    def computeStationOrderScores(self) -> None:
        # Project each station onto the origin -> destination vector
        # so selected stations are always visited in forward route order.
        origLat = self.origin["lat"]
        origLon = self.origin["lon"]
        vecLat = self.destination["lat"] - origLat
        vecLon = self.destination["lon"] - origLon
        normSq = vecLat * vecLat + vecLon * vecLon
        if normSq <= 1e-12:
            self.stationOrderScore = [float(i) for i in range(self.numStations)]
            return

        scores: List[float] = []
        for st in self.chargingStations:
            dLat = st["lat"] - origLat
            dLon = st["lon"] - origLon
            proj = (dLat * vecLat + dLon * vecLon) / normSq
            scores.append(proj)
        self.stationOrderScore = scores

    def getOrderedSelectedIndices(self, selectedMask: List[int]) -> List[int]:
        selected = [
            idx for idx, flag in enumerate(selectedMask) if flag == 1
        ]
        selected.sort(key=lambda idx: self.stationOrderScore[idx])
        return selected

    def evaluateSolution(
        self,
        selectedMask: List[int],
        targetSocs: List[float],
    ) -> RouteEvaluation:
        cfg = self.vehicleConfig
        orderedStations = self.getOrderedSelectedIndices(selectedMask)

        # Build node sequence in allNodes index space (0 -> stations+1 -> dest)
        nodeSequence = [0] + [idx + 1 for idx in orderedStations] + [self.destinationIndex]

        currentSoc = cfg.initialSoc
        cumulativeDistanceKm = 0.0
        drivingMinutes = 0.0
        queueMinutes = 0.0
        chargingMinutes = 0.0
        penalty = 0.0
        isFeasible = True

        stops: List[Dict[str, Any]] = []
        routeNodes: List[Dict[str, Any]] = [self.origin]
        socTimeline: List[Dict[str, Any]] = [
            {
                "distanceKm": 0.0,
                "socPercent": round(currentSoc * 100.0, 2),
                "nodeName": self.origin["name"],
                "eventType": "Başlangıç",
            }
        ]

        for stepIdx in range(len(nodeSequence) - 1):
            fromNodeIdx = nodeSequence[stepIdx]
            toNodeIdx = nodeSequence[stepIdx + 1]

            legDistanceKm = self.distanceMatrix[fromNodeIdx][toNodeIdx]
            cumulativeDistanceKm += legDistanceKm
            legDrivingMin = (legDistanceKm / cfg.averageSpeedKmh) * 60.0
            drivingMinutes += legDrivingMin

            energyUsedKwh = legDistanceKm * cfg.consumptionKwhPerKm
            socDrop = energyUsedKwh / cfg.batteryCapacity
            arrivalSoc = currentSoc - socDrop

            if arrivalSoc < cfg.minSoc:
                isFeasible = False
                deficit = cfg.minSoc - arrivalSoc
                penalty += 5000.0 + deficit * 20000.0
                arrivalSocClamped = max(0.0, arrivalSoc)
            else:
                arrivalSocClamped = arrivalSoc

            toNode = self.allNodes[toNodeIdx]
            routeNodes.append(toNode)

            socTimeline.append(
                {
                    "distanceKm": round(cumulativeDistanceKm, 2),
                    "socPercent": round(arrivalSoc * 100.0, 2),
                    "nodeName": toNode["name"],
                    "eventType": "Varış" if toNodeIdx == self.destinationIndex else "İstasyona Varış",
                }
            )

            if toNodeIdx != self.destinationIndex:
                stationIdx = toNodeIdx - 1
                desiredTargetSoc = max(cfg.minSoc, min(cfg.maxSoc, targetSocs[stationIdx]))
                waitMin = float(toNode["queueWaitMinutes"])
                queueMinutes += waitMin

                if desiredTargetSoc > arrivalSocClamped:
                    chargeMin = calculateChargingMinutes(
                        arrivalSocClamped,
                        desiredTargetSoc,
                        cfg.batteryCapacity,
                        float(toNode["powerKw"]),
                    )
                    chargingMinutes += chargeMin
                    departureSoc = desiredTargetSoc
                else:
                    chargeMin = 0.0
                    departureSoc = arrivalSocClamped

                chargedKwh = max(0.0, (departureSoc - arrivalSocClamped) * cfg.batteryCapacity)
                currentSoc = departureSoc

                stops.append(
                    {
                        "stationId": toNode["stationId"],
                        "name": toNode["name"],
                        "city": toNode["city"],
                        "operator": toNode["operator"],
                        "powerKw": toNode["powerKw"],
                        "distanceKm": round(cumulativeDistanceKm, 1),
                        "arrivalSocPercent": round(arrivalSoc * 100.0, 1),
                        "targetSocPercent": round(departureSoc * 100.0, 1),
                        "chargedKwh": round(chargedKwh, 2),
                        "queueWaitMinutes": round(waitMin, 1),
                        "chargingMinutes": round(chargeMin, 1),
                    }
                )

                socTimeline.append(
                    {
                        "distanceKm": round(cumulativeDistanceKm, 2),
                        "socPercent": round(departureSoc * 100.0, 2),
                        "nodeName": toNode["name"],
                        "eventType": "Şarj Sonrası",
                    }
                )

        totalTimeMinutes = drivingMinutes + queueMinutes + chargingMinutes
        fitness = totalTimeMinutes + penalty

        return RouteEvaluation(
            fitness=fitness,
            isFeasible=isFeasible,
            totalTimeMinutes=totalTimeMinutes,
            drivingMinutes=drivingMinutes,
            queueMinutes=queueMinutes,
            chargingMinutes=chargingMinutes,
            totalDistanceKm=cumulativeDistanceKm,
            penalty=penalty,
            stops=stops,
            socTimeline=socTimeline,
            routeNodes=routeNodes,
        )
