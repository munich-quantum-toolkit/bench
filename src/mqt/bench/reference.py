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
from decimal import Context, Decimal, localcontext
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
        ones = outcome.count("1")
        if len(outcome) != self.num_bits or outcome.count("0") + ones != self.num_bits:
            msg = f"Expected a binary string of length {self.num_bits}."
            raise ValueError(msg)
        if self.kind == "wstate":
            return 1 / self.num_bits if ones == 1 else 0.0
        if self.kind == "grover" and outcome[0] == "1":
            return self.entries.get(outcome, self.unmarked_probability)
        return self.entries.get(outcome, 0.0)

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-serializable description of this distribution."""
        return asdict(self)


def _grover_reference(width: int, iterations: int) -> ReferenceSpec:
    """Include the measured flag and the unmarked search outcomes."""
    size = 1 << (width - 1)
    # Scale each amplitude by sqrt(size). A Grover step acts on the pair
    # (unmarked, marked) by the matrix [[a, -b], [(size - 1) * b, a]].
    # Square the step to avoid rounding an angle close to pi/2.
    with localcontext(Context(prec=width + 20)):
        unmarked = marked = Decimal(1)
        b = Decimal(2) / size
        a = 1 - b
        while iterations > 0:
            if iterations & 1:
                unmarked, marked = a * unmarked - b * marked, (size - 1) * b * unmarked + a * marked
            a, b = 2 * a * a - 1, 2 * a * b
            iterations >>= 1
        return ReferenceSpec("grover", width, {"1" * width: float(marked**2 / size)}, float(unmarked**2 / size))


def get_reference_spec(circuit: QuantumCircuit) -> ReferenceSpec:
    """Read the ideal output for an unmodified MQT Bench circuit.

    Use the original measurement order, including for mapped circuits. The
    benchmark factory records the resolved instance so a random choice is
    never repeated. This function does not simulate or inspect the gates.

    Raises:
        ValueError: If the benchmark has no reference or the circuit is
            mirrored, encoded or has a different classical width.
    """
    generation = circuit.metadata.get("mqt_bench_generation")
    if not isinstance(generation, dict):
        generation = {}
    reference = generation.get("reference")
    if not isinstance(reference, dict) or not reference or generation.get("mirror") or generation.get("encoding"):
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
