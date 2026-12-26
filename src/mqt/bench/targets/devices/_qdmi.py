# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Adapt a QDMI hardware snapshot for MQT Bench compilation."""

from __future__ import annotations

from copy import copy
from typing import TYPE_CHECKING, Literal

from qiskit.circuit import Parameter
from qiskit.circuit.library import RXGate
from qiskit.transpiler import InstructionProperties, Target

from ..gatesets._compilation import RZZ_INTERVAL
from ..gatesets._gates import fixed_rx_angle, target_instruction

if TYPE_CHECKING:
    from mqt.core.qdmi import Device

# Only packaged IDs imply a provider. Custom manifests can use arbitrary names.
_IQM = {"iqm.default", "iqm.garnet", "iqm.garnet.mock", "iqm.emerald", "iqm.emerald.mock"}
_FORTE = {"amazon.braket.ionq.forte-1", "amazon.braket.ionq.forte-enterprise-1"}
_BRAKET = {"amazon.braket.default", "amazon.braket.aqt.ibex-q1", *_FORTE}
_RIGETTI = {"amazon.braket.rigetti.ankaa-3", "amazon.braket.rigetti.cepheus-1-108q"}


def _with_placements(
    target: Target, name: str, placements: dict[tuple[int, ...], InstructionProperties | None]
) -> Target:
    """Qiskit requires a new target to change the sites of an existing instruction."""
    result = type(target)(
        description=target.description,
        num_qubits=target.num_qubits,
        qubit_properties=target.qubit_properties,
        dt=target.dt,
    )
    if hasattr(target, "variant_keys"):
        result.variant_keys = target.variant_keys
    for key in target.operation_names:
        gate = target.operation_from_name(key)
        if isinstance(gate, type):
            result.add_instruction(gate, name=key)
            continue
        bounds = [RZZ_INTERVAL] if target.gate_has_angle_bounds(key) else None
        result.add_instruction(gate, placements if key == name else target[key], name=key, angle_bounds=bounds)
    return result


def as_qiskit_target(target: Target | Device) -> Target:
    """Take one hardware snapshot per call with an open QDMI device."""
    return target if isinstance(target, Target) else get_target_for_qdmi(target)


def get_target_for_qdmi(device: Device, *, provider: Literal["iqm", "braket"] | None = None) -> Target:
    """Build a Qiskit target from an open QDMI device without submitting a job.

    Args:
        device: An open gate-model device with one site per qubit.
        provider: Select IQM or Braket conventions for a custom device ID.
    """
    from mqt.core.mlir import CompilerTarget  # ruff:ignore[import-outside-top-level]

    if provider not in (None, "iqm", "braket"):
        msg = f"Unknown QDMI provider {provider!r}."
        raise ValueError(msg)
    snapshot = CompilerTarget.from_device(device)
    if snapshot.num_sites != device.qubits_num() or snapshot.max_site_id != snapshot.num_sites - 1:
        msg = "MQT Bench requires one site per qubit numbered from zero."
        raise ValueError(msg)

    target = snapshot.to_qiskit()
    device_id = device.id
    target.description = device_id
    names = target.operation_names
    if not names or names & {"prx_12", "measure_012", "move"}:
        msg = "MQT Bench requires a qubit gate set without resonators or higher energy levels."
        raise ValueError(msg)
    iqm = provider == "iqm" or (provider is None and device_id in _IQM)
    braket = provider == "braket" or (provider is None and device_id in _BRAKET)
    forte = braket and {"gpi", "gpi2", "rzz"} <= names
    virtual_rz = forte or (braket and {"r", "rxx", "rz"} <= names)
    fractional_ibm = device_id in {"ibm.default", "ibm.aachen", "ibm.berlin"} and "rzz" in names
    if target.has_angle_bounds() or forte or device_id in _FORTE or fractional_ibm:
        # A driver can report the same interval separately for each coupling.
        domains = {
            (op.canonical_name, tuple(op.parameter_bounds))
            for op in snapshot.operations
            if op.parameter_bounds or op.canonical_name == "rzz"
        }
        if domains != {("rzz", (RZZ_INTERVAL,))}:
            msg = "MQT Bench supports only the RZZ parameter domain [0, pi/2] for bounded rotations."
            raise ValueError(msg)
    fixed_rx = "rx" in names and not target.operation_from_name("rx").is_parameterized()
    # Check exposed angles only. Native aliases can contain internal constants.
    for gate in target.operations:
        if isinstance(gate, type):
            continue
        if fixed_rx and isinstance(gate, RXGate):
            if fixed_rx_angle(gate.params[0]) is None:
                msg = f"Unsupported fixed RX angle {gate.params[0]}."
                raise ValueError(msg)
            continue
        if gate.name in {"gpi", "gpi2"} and (gate.num_qubits != 1 or len(gate.params) != 1):
            msg = f"Expected a single free phase for {gate.name}."
            raise ValueError(msg)
        if any(not isinstance(param, Parameter) for param in gate.params):
            msg = f"Unsupported fixed parameters for {gate.name!r}."
            raise ValueError(msg)
    if device_id in _RIGETTI and not fixed_rx:
        msg = "Rigetti requires a QDMI driver that reports the fixed RX angles."
        raise ValueError(msg)
    if iqm and "cz" in names and None not in target["cz"]:
        properties = dict(target["cz"])
        for pair, calibration in target["cz"].items():
            if pair[::-1] not in properties:
                properties[pair[::-1]] = copy(calibration)
        if len(properties) != len(target["cz"]):
            return _with_placements(target, "cz", properties)
    if virtual_rz:
        # IBEX reports RZ, while Forte can omit this virtual instruction.
        if "rz" not in names:
            target.add_instruction(
                target_instruction("rz", {}), {(i,): InstructionProperties(0, 0) for i in range(target.num_qubits)}
            )
            return target
        rz = target["rz"]
        if None in rz:
            rz = {(i,): copy(rz.get((i,), rz[None])) for i in range(target.num_qubits)}
        placements = {
            site: props
            if props is not None and (props.duration is not None or props.error is not None)
            else InstructionProperties(duration=0, error=0)
            for site, props in rz.items()
        }
        return _with_placements(target, "rz", placements)
    return target
