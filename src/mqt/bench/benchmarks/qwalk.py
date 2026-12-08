# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Qwalk benchmark definition."""

from __future__ import annotations

from qiskit.circuit import ForLoopOp, QuantumCircuit, QuantumRegister

from ._registry import register_benchmark


@register_benchmark("qwalk", description="Quantum Walk")
def create_circuit(
    num_qubits: int,
    depth: int = 3,
    coin_state_preparation: QuantumCircuit | None = None,
    *,
    for_loop: bool = False,
) -> QuantumCircuit:
    """Build a discrete-time quantum walk with a Hadamard coin.

    Args:
        num_qubits: Total width, including one coin qubit. Must be at least 2.
        depth: Number of walk steps. Must be nonnegative.
        coin_state_preparation: Optional one-qubit circuit applied to the coin before the walk.
        for_loop: Use a structured loop for the walk steps.

    Returns:
        A circuit that measures the node register and the coin after the walk.
    """
    if num_qubits < 2:
        msg = "num_qubits must be at least 2 for quantum walks."
        raise ValueError(msg)

    if depth < 0:
        msg = "depth must be nonnegative."
        raise ValueError(msg)

    num_qubits = num_qubits - 1  # because one qubit is needed for the coin
    coin = QuantumRegister(1, "coin")
    node = QuantumRegister(num_qubits, "node")

    qc = QuantumCircuit(node, coin, name="qwalk")

    # coin state preparation
    if coin_state_preparation is not None:
        qc.append(coin_state_preparation, coin[:])

    steps = range(depth)
    if steps or for_loop:
        walk = QuantumCircuit(node, coin) if for_loop or depth > 1 else qc
        walk.h(coin)

        # controlled increment
        for i in range(num_qubits - 1):
            walk.mcx(coin[:] + node[i + 1 :], node[i])
        walk.cx(coin, node[num_qubits - 1])

        # controlled decrement
        walk.x(coin)
        if num_qubits > 1:
            walk.x(node[1:])
        for i in range(num_qubits - 1):
            walk.mcx(coin[:] + node[i + 1 :], node[i])
        walk.cx(coin, node[num_qubits - 1])
        if num_qubits > 1:
            walk.x(node[1:])
        walk.x(coin)

        if for_loop:
            qc.append(ForLoopOp(steps, None, walk), qc.qubits)
        elif depth > 1:
            for _ in steps:
                qc.compose(walk, inplace=True)

    qc.measure_all()

    return qc
