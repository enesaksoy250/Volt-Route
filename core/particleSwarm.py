import random
import time
from typing import List, Optional

from core.geneticAlgorithm import SolverResult
from core.problemModel import ProblemModel, RouteEvaluation


class ParticleSwarmSolver:
    def __init__(
        self,
        problemModel: ProblemModel,
        swarmSize: int = 60,
        maxIterations: int = 120,
        inertiaMax: float = 0.85,
        inertiaMin: float = 0.40,
        cognitiveWeight: float = 1.6,
        socialWeight: float = 1.6,
        randomSeed: Optional[int] = None,
    ):
        self.problemModel = problemModel
        self.swarmSize = swarmSize
        self.maxIterations = maxIterations
        self.inertiaMax = inertiaMax
        self.inertiaMin = inertiaMin
        self.cognitiveWeight = cognitiveWeight
        self.socialWeight = socialWeight
        self.rng = random.Random(randomSeed)

    def decodeMask(self, selectionPosition: List[float]) -> List[int]:
        return [1 if val >= 0.5 else 0 for val in selectionPosition]

    def solve(self) -> SolverResult:
        startTime = time.perf_counter()
        numStations = self.problemModel.numStations
        minTarget = self.problemModel.vehicleConfig.minSoc + 0.05
        maxTarget = self.problemModel.vehicleConfig.maxSoc

        selectionPositions: List[List[float]] = []
        socPositions: List[List[float]] = []
        selectionVelocities: List[List[float]] = []
        socVelocities: List[List[float]] = []

        personalBestSel: List[List[float]] = []
        personalBestSoc: List[List[float]] = []
        personalBestEval: List[RouteEvaluation] = []

        globalBestSel: List[float] = []
        globalBestSoc: List[float] = []
        globalBestEval: Optional[RouteEvaluation] = None

        for idx in range(self.swarmSize):
            # Vary initial station activation bias across particles for diverse exploration
            bias = 0.25 + 0.35 * (idx / max(1, self.swarmSize - 1))
            selPos = [
                self.rng.uniform(0.0, bias + 0.35)
                for _ in range(numStations)
            ]
            selPos = [max(0.0, min(1.0, val)) for val in selPos]
            socPos = [
                self.rng.uniform(0.35, 0.95)
                for _ in range(numStations)
            ]
            selVel = [self.rng.uniform(-0.2, 0.2) for _ in range(numStations)]
            socVel = [self.rng.uniform(-0.1, 0.1) for _ in range(numStations)]

            evaluation = self.problemModel.evaluateSolution(
                self.decodeMask(selPos),
                socPos,
            )

            selectionPositions.append(selPos)
            socPositions.append(socPos)
            selectionVelocities.append(selVel)
            socVelocities.append(socVel)

            personalBestSel.append(list(selPos))
            personalBestSoc.append(list(socPos))
            personalBestEval.append(evaluation)

            if globalBestEval is None or evaluation.fitness < globalBestEval.fitness:
                globalBestEval = evaluation
                globalBestSel = list(selPos)
                globalBestSoc = list(socPos)

        assert globalBestEval is not None
        convergenceHistory: List[float] = [globalBestEval.fitness]

        for iteration in range(self.maxIterations):
            progress = iteration / max(1, self.maxIterations - 1)
            inertia = self.inertiaMax - progress * (self.inertiaMax - self.inertiaMin)

            for pIdx in range(self.swarmSize):
                selPos = selectionPositions[pIdx]
                socPos = socPositions[pIdx]
                selVel = selectionVelocities[pIdx]
                socVel = socVelocities[pIdx]
                pBestSel = personalBestSel[pIdx]
                pBestSoc = personalBestSoc[pIdx]

                for d in range(numStations):
                    r1 = self.rng.random()
                    r2 = self.rng.random()

                    newSelVel = (
                        inertia * selVel[d]
                        + self.cognitiveWeight * r1 * (pBestSel[d] - selPos[d])
                        + self.socialWeight * r2 * (globalBestSel[d] - selPos[d])
                    )
                    newSelVel = max(-0.35, min(0.35, newSelVel))
                    selVel[d] = newSelVel
                    selPos[d] = max(0.0, min(1.0, selPos[d] + newSelVel))

                    r3 = self.rng.random()
                    r4 = self.rng.random()
                    newSocVel = (
                        inertia * socVel[d]
                        + self.cognitiveWeight * r3 * (pBestSoc[d] - socPos[d])
                        + self.socialWeight * r4 * (globalBestSoc[d] - socPos[d])
                    )
                    newSocVel = max(-0.20, min(0.20, newSocVel))
                    socVel[d] = newSocVel
                    socPos[d] = max(minTarget, min(maxTarget, socPos[d] + newSocVel))

                evaluation = self.problemModel.evaluateSolution(
                    self.decodeMask(selPos),
                    socPos,
                )

                if evaluation.fitness < personalBestEval[pIdx].fitness:
                    personalBestEval[pIdx] = evaluation
                    personalBestSel[pIdx] = list(selPos)
                    personalBestSoc[pIdx] = list(socPos)

                if evaluation.fitness < globalBestEval.fitness:
                    globalBestEval = evaluation
                    globalBestSel = list(selPos)
                    globalBestSoc = list(socPos)

            convergenceHistory.append(globalBestEval.fitness)

        elapsed = time.perf_counter() - startTime
        return SolverResult(
            algorithmName="Parçacık Sürü Optimizasyonu (PSO)",
            bestEvaluation=globalBestEval,
            convergenceHistory=convergenceHistory,
            executionTimeSeconds=elapsed,
            bestSelectedMask=self.decodeMask(globalBestSel),
            bestTargetSocs=globalBestSoc,
        )
