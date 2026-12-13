# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Export bound Qiskit circuits as CUDA-Q Quake MLIR."""

from __future__ import annotations

from math import isfinite
from typing import TYPE_CHECKING

from qiskit import transpile
from qiskit.circuit import Barrier, Instruction
from qiskit.circuit.library.standard_gates import get_standard_gate_name_mapping

if TYPE_CHECKING:
    from qiskit.circuit import QuantumCircuit

_BASIS = ("h", "x", "y", "z", "s", "sdg", "t", "tdg", "rx", "ry", "rz", "p", "u", "cx", "cz", "swap")
_NAMES = {"p": "r1", "u": "u3", "sdg": "s<adj>", "tdg": "t<adj>", "cx": "x", "cz": "z"}

_STANDARD = {name: op.base_class for name, op in get_standard_gate_name_mapping().items()}
_STANDARD["barrier"] = Barrier


def _check_instruction_names(circuit: QuantumCircuit) -> None:
    """Qiskit selects both basis gates and equivalence rules by name."""
    for inst in circuit:
        if inst.is_standard_gate():
            continue
        op = inst.operation
        expected = _STANDARD.get(inst.name)
        if expected is not None and op.base_class is not expected:
            msg = f"Quake cannot export a custom instruction named {inst.name!r}. Rename it before export."
            raise ValueError(msg)
        if expected is None and isinstance(op, Instruction) and op.definition is not None:
            _check_instruction_names(op.definition)


def circuit_to_quake(circuit: QuantumCircuit) -> str:
    """Lower gates without routing and name measurements by classical bit index."""
    if circuit.num_parameters or circuit.has_control_flow_op():
        msg = "Quake export requires bound parameters and a circuit without control flow."
        raise ValueError(msg)
    _check_instruction_names(circuit)
    lowered = transpile(circuit, basis_gates=list(_BASIS), optimization_level=0)
    vector = f"!quake.veq<{lowered.num_qubits}>"
    lines = [
        "module {",
        '  func.func @__nvqpp__mlirgen__bench() attributes {"cudaq-entrypoint", "cudaq-kernel"} {',
        f"    %q = quake.alloca {vector}",
    ]
    extracted: set[int] = set()
    measured: set[int] = set()
    constants: dict[float, str] = {}
    for inst in lowered:
        name = inst.name
        if name == "barrier":
            continue
        qubits = [lowered.find_bit(q).index for q in inst.qubits]
        for q in qubits:
            if q not in extracted:
                lines.append(f"    %q{q} = quake.extract_ref %q[{q}] : ({vector}) -> !quake.ref")
                extracted.add(q)
        if name == "measure":
            bit = lowered.find_bit(inst.clbits[0]).index
            if bit in measured:
                msg = "Quake export requires a distinct classical bit for each measurement."
                raise ValueError(msg)
            measured.add(bit)
            lines.append(f'    %m{bit} = quake.mz %q{qubits[0]} name "c{bit}" : (!quake.ref) -> !quake.measure')
            continue
        if name not in _BASIS and name != "reset":
            msg = f"Unsupported Quake instruction {name!r}."
            raise ValueError(msg)
        params = []
        for parameter in inst.operation.params:
            angle = float(parameter)
            if not isfinite(angle):
                msg = "Quake rotation angles must be finite."
                raise ValueError(msg)
            if angle not in constants:
                symbol = f"%a{len(constants)}"
                constants[angle] = symbol
                lines.append(f"    {symbol} = arith.constant {angle:.17e} : f64")
            params.append(constants[angle])
        angles = f" ({', '.join(params)})" if params else ""
        operands = ", ".join(f"%q{q}" for q in qubits)
        if name in {"cx", "cz"}:
            operands = f"[%q{qubits[0]}] %q{qubits[1]}"
        types = ", ".join(["f64"] * len(params) + ["!quake.ref"] * len(qubits))
        lines.append(f"    quake.{_NAMES.get(name, name)}{angles} {operands} : ({types}) -> ()")
    lines.extend((f"    quake.dealloc %q : {vector}", "    return", "  }", "}"))
    return "\n".join(lines) + "\n"
