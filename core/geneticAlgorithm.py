import random
import time
from dataclasses import dataclass
from typing import List, Optional, Tuple

from core.problemModel import ProblemModel, RouteEvaluation


@dataclass
class SolverResult:
    algorithmName: str
    bestEvaluation: RouteEvaluation
    convergenceHistory: List[float]
    executionTimeSeconds: float
    bestSelectedMask: List[int]
    bestTargetSocs: List[float]


class GeneticAlgorithmSolver:
    def __init__(
        self,
        problemModel: ProblemModel,
        populationSize: int = 60,
        maxIterations: int = 120,
        crossoverRate: float = 0.85,
        mutationRate: float = 0.12,
        tournamentSize: int = 3,
        elitismCount: int = 2,
        randomSeed: Optional[int] = None,
    ):
        self.problemModel = problemModel
        self.populationSize = populationSize
        self.maxIterations = maxIterations
        self.crossoverRate = crossoverRate
        self.mutationRate = mutationRate
        self.tournamentSize = tournamentSize
        self.elitismCount = elitismCount
        self.rng = random.Random(randomSeed)

    def createIndividual(self, stopProbability: float = 0.25) -> Tuple[List[int], List[float]]:
        numStations = self.problemModel.numStations
        selectedMask = [
            1 if self.rng.random() < stopProbability else 0
            for _ in range(numStations)
        ]
        targetSocs = [
            self.rng.uniform(0.35, 0.95)
            for _ in range(numStations)
        ]
        return selectedMask, targetSocs

    def tournamentSelect(
        self,
        population: List[Tuple[List[int], List[float]]],
        fitnessValues: List[float],
    ) -> Tuple[List[int], List[float]]:
        candidates = self.rng.sample(
            range(len(population)),
            min(self.tournamentSize, len(population)),
        )
        bestIdx = min(candidates, key=lambda idx: fitnessValues[idx])
        mask, socs = population[bestIdx]
        return list(mask), list(socs)

    def crossover(
        self,
        parent1: Tuple[List[int], List[float]],
        parent2: Tuple[List[int], List[float]],
    ) -> Tuple[Tuple[List[int], List[float]], Tuple[List[int], List[float]]]:
        mask1, socs1 = parent1
        mask2, socs2 = parent2
        numStations = len(mask1)

        if self.rng.random() > self.crossoverRate or numStations < 2:
            return (list(mask1), list(socs1)), (list(mask2), list(socs2))

        child1Mask: List[int] = []
        child2Mask: List[int] = []
        child1Socs: List[float] = []
        child2Socs: List[float] = []

        alpha = self.rng.random()
        for i in range(numStations):
            if self.rng.random() < 0.5:
                child1Mask.append(mask1[i])
                child2Mask.append(mask2[i])
            else:
                child1Mask.append(mask2[i])
                child2Mask.append(mask1[i])

            c1Soc = alpha * socs1[i] + (1.0 - alpha) * socs2[i]
            c2Soc = (1.0 - alpha) * socs1[i] + alpha * socs2[i]
            child1Socs.append(c1Soc)
            child2Socs.append(c2Soc)

        return (child1Mask, child1Socs), (child2Mask, child2Socs)

    def mutate(
        self,
        individual: Tuple[List[int], List[float]],
    ) -> Tuple[List[int], List[float]]:
        mask, socs = individual
        minTarget = self.problemModel.vehicleConfig.minSoc + 0.05
        maxTarget = self.problemModel.vehicleConfig.maxSoc

        for i in range(len(mask)):
            if self.rng.random() < self.mutationRate:
                mask[i] = 1 - mask[i]
            if self.rng.random() < self.mutationRate:
                delta = self.rng.gauss(0.0, 0.12)
                socs[i] = max(minTarget, min(maxTarget, socs[i] + delta))

        return mask, socs

    def solve(self) -> SolverResult:
        startTime = time.perf_counter()

        population: List[Tuple[List[int], List[float]]] = []
        for idx in range(self.populationSize):
            prob = 0.15 + 0.25 * (idx / max(1, self.populationSize - 1))
            population.append(self.createIndividual(stopProbability=prob))

        evaluations = [
            self.problemModel.evaluateSolution(ind[0], ind[1])
            for ind in population
        ]
        fitnessValues = [ev.fitness for ev in evaluations]

        bestIdx = min(range(len(population)), key=lambda i: fitnessValues[i])
        bestIndividual = (list(population[bestIdx][0]), list(population[bestIdx][1]))
        bestEvaluation = evaluations[bestIdx]

        convergenceHistory: List[float] = [bestEvaluation.fitness]

        for _ in range(self.maxIterations):
            rankedIndices = sorted(range(len(population)), key=lambda i: fitnessValues[i])
            nextPopulation: List[Tuple[List[int], List[float]]] = []

            for eliteIdx in rankedIndices[: self.elitismCount]:
                eMask, eSocs = population[eliteIdx]
                nextPopulation.append((list(eMask), list(eSocs)))

            while len(nextPopulation) < self.populationSize:
                p1 = self.tournamentSelect(population, fitnessValues)
                p2 = self.tournamentSelect(population, fitnessValues)
                c1, c2 = self.crossover(p1, p2)
                c1 = self.mutate(c1)
                c2 = self.mutate(c2)
                nextPopulation.append(c1)
                if len(nextPopulation) < self.populationSize:
                    nextPopulation.append(c2)

            population = nextPopulation
            evaluations = [
                self.problemModel.evaluateSolution(ind[0], ind[1])
                for ind in population
            ]
            fitnessValues = [ev.fitness for ev in evaluations]

            genBestIdx = min(range(len(population)), key=lambda i: fitnessValues[i])
            if fitnessValues[genBestIdx] < bestEvaluation.fitness:
                bestEvaluation = evaluations[genBestIdx]
                bestIndividual = (
                    list(population[genBestIdx][0]),
                    list(population[genBestIdx][1]),
                )

            convergenceHistory.append(bestEvaluation.fitness)

        elapsed = time.perf_counter() - startTime
        return SolverResult(
            algorithmName="Genetik Algoritma (GA)",
            bestEvaluation=bestEvaluation,
            convergenceHistory=convergenceHistory,
            executionTimeSeconds=elapsed,
            bestSelectedMask=bestIndividual[0],
            bestTargetSocs=bestIndividual[1],
        )
