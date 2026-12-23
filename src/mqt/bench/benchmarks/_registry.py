# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Benchmark registry."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from qiskit import QuantumCircuit

    from . import _BenchmarkFactory


@dataclass(frozen=True)
class BenchmarkInfo:
    """Benchmark information."""

    factory: _BenchmarkFactory
    description: str = ""


_REGISTRY: dict[str, BenchmarkInfo] = {}


def record_reference(circuit: QuantumCircuit, model: str, **parameters: int | str) -> None:
    """Keep the resolved logical output with the benchmark through compilation."""
    circuit.metadata.setdefault("mqt_bench_generation", {})["reference"] = {
        "model": model,
        "num_bits": circuit.num_clbits,
        **parameters,
    }


def register_benchmark(benchmark_name: str, description: str = "") -> Callable[[_BenchmarkFactory], _BenchmarkFactory]:
    """Register a benchmark factory under a unique name."""

    def _decorator(func: _BenchmarkFactory) -> _BenchmarkFactory:
        if benchmark_name in _REGISTRY:
            msg = f"Benchmark name '{benchmark_name}' already registered"
            raise ValueError(msg)
        _REGISTRY[benchmark_name] = BenchmarkInfo(func, description)
        return func

    return _decorator


def registered_benchmarks() -> Mapping[str, BenchmarkInfo]:
    """Return a read-only live view of registered factories and their descriptions."""
    return MappingProxyType(_REGISTRY)
