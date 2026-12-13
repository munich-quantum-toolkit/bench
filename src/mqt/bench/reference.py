# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Compact noise-free output distributions in Qiskit count order."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from math import asin, cos, sqrt
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from qiskit.circuit import QuantumCircuit


@dataclass(frozen=True)
class ReferenceSpec:
    """An ideal distribution over the measured classical bits.

    Sparse entries list all outcomes with nonzero probability. A W state is
    uniform over outcomes with one set bit. Grover lists the marked outcome
    and assigns the same probability to every other outcome with flag one.
    """

    kind: Literal["sparse", "wstate", "grover"]
    num_bits: int
    entries: dict[str, float]
    unmarked_probability: float = 0.0

    def probability(self, outcome: str) -> float:
        """Return the probability of one bit string, highest classical bit first."""
        if len(outcome) != self.num_bits or not set(outcome) <= {"0", "1"}:
            msg = f"Expected a binary string of length {self.num_bits}."
            raise ValueError(msg)
        if self.kind == "wstate":
            return 1 / self.num_bits if outcome.count("1") == 1 else 0.0
        if self.kind == "grover" and outcome[0] == "1":
            return self.entries.get(outcome, self.unmarked_probability)
        return self.entries.get(outcome, 0.0)

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-serializable description of this distribution."""
        return asdict(self)


def _grover_reference(width: int, iterations: int) -> ReferenceSpec:
    """Include the measured flag and the unmarked search outcomes."""
    size = 1 << (width - 1)
    angle = (2 * iterations + 1) * asin(1 / sqrt(size))
    # Subtracting the marked probability from one loses the tail on wide
    # inputs. For four search states, one iteration is exact.
    residual = 0.0 if size == 4 else cos(angle) ** 2
    return ReferenceSpec("grover", width, {"1" * width: 1 - residual}, residual / (size - 1))


def get_reference_spec(circuit: QuantumCircuit) -> ReferenceSpec:
    """Read the ideal output for an unmodified MQT Bench circuit.

    Use the original measurement order, including for mapped circuits. The
    benchmark factory records the resolved instance so a random choice is
    never repeated. This function does not simulate or inspect the gates.

    Raises:
        ValueError: If the benchmark has no reference or the circuit is
            mirrored, encoded or has a different classical width.
    """
    generation = circuit.metadata.get("mqt_bench_generation", {})
    reference = generation.get("reference")
    if not reference or generation.get("mirror") or generation.get("encoding"):
        msg = "No ideal reference is available for this circuit."
        raise ValueError(msg)
    width = reference["num_bits"]
    if width != circuit.num_clbits:
        msg = "The circuit's classical width differs from its reference."
        raise ValueError(msg)
    if reference["model"] == "ghz":
        return ReferenceSpec("sparse", width, {"0" * width: 0.5, "1" * width: 0.5})
    if reference["model"] == "wstate":
        return ReferenceSpec("wstate", width, {})
    if reference["model"] == "grover":
        return _grover_reference(width, reference["iterations"])
    if reference["model"] == "exact":
        return ReferenceSpec("sparse", width, {reference["outcome"]: 1.0})
    msg = f"Unsupported ideal reference model {reference['model']!r}."
    raise ValueError(msg)
