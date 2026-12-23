# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Output functions for the MQT Bench module."""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
from enum import StrEnum
from importlib import metadata
from io import BytesIO, TextIOBase
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Literal, assert_never

from qiskit.qasm2 import dump as dump2
from qiskit.qasm3 import dump as dump3
from qiskit.qasm3 import dumps as dumps3
from qiskit.qpy import dump as dump_qpy
from qiskit.qpy import load as load_qpy
from qiskit.version import __version__ as __qiskit_version__

from .benchmark_generation import BenchmarkLevel

if TYPE_CHECKING:  # pragma: no cover
    from typing import BinaryIO

    from qiskit.circuit import QuantumCircuit
    from qiskit.transpiler import Target


class OutputFormat(StrEnum):
    """Enumeration of supported output formats for circuit export."""

    QASM2 = "qasm2"
    QASM3 = "qasm3"
    QPY = "qpy"
    QIR = "qir"
    QIR_BITCODE = "qir-bitcode"
    QUAKE = "quake"

    @property
    def is_binary(self) -> bool:
        """Whether this format requires a binary stream."""
        return self in (OutputFormat.QPY, OutputFormat.QIR_BITCODE)

    def extension(self) -> str:
        """Return the canonical filename extension for this format."""
        if self in (OutputFormat.QASM2, OutputFormat.QASM3):
            return "qasm"
        if self is OutputFormat.QIR:
            return "ll"
        if self is OutputFormat.QUAKE:
            return "mlir"
        return "bc" if self is OutputFormat.QIR_BITCODE else self.value


class MQTBenchExporterError(Exception):
    """Custom exception for errors arising during MQT Bench exporting operations."""


def _symbolic_qasm3(qc: QuantumCircuit) -> str:
    """Reject unsupported functions in gate arguments before writing any output."""
    # Qiskit prints functions such as atan and abs verbatim. Match calls inside
    # expressions so a gate with the same name still works.
    source = dumps3(qc)
    if match := re.search(r"[(,+*/-]\s*(abs|acos|asin|atan|conj|sign)\(", source):
        msg = f"Unsupported OpenQASM 3 function '{match[1]}'. Bind the parameters or use QPY."
        raise ValueError(msg)
    return source


def _write_qpy(qc: QuantumCircuit, destination: BinaryIO, header: str) -> None:
    """Include the MQT Bench header and verify wide circuits before writing."""
    clone = qc.copy()
    clone.metadata = (clone.metadata or {}) | {"mqt_bench": header}
    if qc.num_qubits <= 32:
        dump_qpy(clone, destination)
        return

    # Qiskit can write gates with more than 31 controls that its reader rejects.
    # Checking the payload also covers gates nested in definitions and loop bodies.
    with BytesIO() as data:
        dump_qpy(clone, data)
        data.seek(0)
        load_qpy(data)
        destination.write(data.getvalue())


def _write_qir(
    qc: QuantumCircuit,
    destination: TextIOBase | BinaryIO,
    header: str,
    *,
    profile: Literal["base", "adaptive"],
) -> None:
    """Lower to QIR and write LLVM text or bitcode to the stream."""
    from ._mqt_compiler import circuit_to_qir  # ruff:ignore[import-outside-top-level]

    program = circuit_to_qir(qc, profile=profile)
    if isinstance(destination, TextIOBase):
        header = re.sub(r"^//", ";", header, flags=re.MULTILINE)
        version = metadata.version("mqt-core")
        destination.write(
            f"{header}; QIR exporter: MQT Core {version}\n; QIR profile: {profile}\n\n{program.to_llvm_ir()}"
        )
    else:
        destination.write(program.to_bitcode())


def _format_coupling_map(target: Target) -> str:
    """Keep the original order of directed links unless every pair is connected."""
    coupling = target.build_coupling_map()
    if coupling is None:
        return "all-to-all"
    graph = coupling.graph
    width = coupling.size()
    if graph.num_edges() == width * (width - 1) and not any(graph.has_edge(q, q) for q in range(width)):
        return "all-to-all"
    return str([list(edge) for edge in coupling.get_edges()])


def generate_header(
    fmt: OutputFormat,
    level: BenchmarkLevel,
    target: Target | None = None,
    *,
    generation_options: dict | None = None,
) -> str:
    """Generate a standardized header for MQT Bench outputs.

    Arguments:
        fmt: The chosen output format enum member
        level: The level of the circuit (e.g., "nativegates", "mapped")
        target: The transpilation target, if any.
        generation_options: Available generation and compilation settings.

    Returns:
        A string containing the formatted header.
    """
    try:
        version = metadata.version("mqt.bench")
    except Exception as exc:
        msg = (
            "The Python package `mqt.bench` is not installed in the current "
            "environment. Install it with\n\n"
            "    pip install mqt.bench\n\n"
            f"and try again. (Original error: {exc})"
        )
        raise MQTBenchExporterError(msg) from exc

    lines: list[str] = []
    lines.extend((
        f"// Benchmark created by MQT Bench on {dt.datetime.now(tz=dt.UTC).date()}",
        "// SPDX-License-Identifier: MIT",
        "// For more info: https://mqt-bench.app/",
        f"// MQT Bench version: {version}",
        f"// Qiskit version: {__qiskit_version__}",
        f"// Output format: {fmt.value}",
        f"// Level: {level.name.lower()}",
    ))

    if generation_options:
        lines.append(f"// Generation options: {json.dumps(generation_options, sort_keys=True)}")

    if level in {BenchmarkLevel.NATIVEGATES, BenchmarkLevel.MAPPED}:
        assert target is not None, "Target must be provided for nativegates or mapped level."
        lines.extend(f"// {line}" for line in f"Target: {target.description}".splitlines())
        lines.append(f"// Used gateset: {list(target.operation_names)}")
        if level == BenchmarkLevel.MAPPED:
            lines.append(f"// Coupling map: {_format_coupling_map(target)}")

    return "\n".join(lines) + "\n\n"


def _write_file_atomically(
    qc: QuantumCircuit,
    destination: Path,
    level: BenchmarkLevel,
    fmt: OutputFormat,
    target: Target | None,
    qir_profile: Literal["base", "adaptive"],
) -> None:
    """Serialize beside the destination, then replace it after a successful write."""
    with TemporaryDirectory(dir=destination.parent) as directory:
        temporary = Path(directory) / destination.name
        with temporary.open("wb") if fmt.is_binary else temporary.open("w", encoding="utf-8") as stream:
            write_circuit(qc, stream, level, fmt, target, qir_profile=qir_profile)
        if destination.exists():
            temporary.chmod(destination.stat().st_mode)
        temporary.replace(destination)


def write_circuit(
    qc: QuantumCircuit,
    destination: Path | TextIOBase | BinaryIO,
    level: BenchmarkLevel,
    fmt: OutputFormat = OutputFormat.QASM3,
    target: Target | None = None,
    *,
    qir_profile: Literal["base", "adaptive"] = "base",
) -> None:
    """Write a circuit to a file or stream.

    Text formats include the MQT Bench header as comments. QPY stores it in
    circuit metadata under ``mqt_bench``. QIR bitcode carries the QIR metadata from MQT Core.

    Arguments:
        qc: The QuantumCircuit to export
        destination: File path including the extension, text stream for OpenQASM, Quake or LLVM text,
            or binary stream for QPY or QIR bitcode.
        level: The level of the circuit (e.g., BenchmarkLevel.MAPPED)
        fmt: Desired output format
        target: Compilation target required for native and mapped circuits.
        qir_profile: Profile for QIR exports. Bind free parameters before exporting.

    Raises:
        MQTBenchExporterError: On unsupported export or I/O errors.
    """
    if not isinstance(fmt, OutputFormat):
        msg = f"Unsupported output format {fmt}. Supported formats are {[m.value for m in OutputFormat]}."
        raise MQTBenchExporterError(msg)

    if isinstance(destination, Path):
        try:
            _write_file_atomically(qc, destination, level, fmt, target, qir_profile)
        except Exception as exc:
            msg = f"Failed to write {fmt.value.upper()} file to {destination}. (Original error: {exc})"
            raise MQTBenchExporterError(msg) from exc
        return

    if isinstance(destination, TextIOBase) == fmt.is_binary:
        mode = "binary" if fmt.is_binary else "text"
        msg = f"{fmt.value.upper()} output requires a *{mode}* stream."
        raise MQTBenchExporterError(msg)

    if fmt is OutputFormat.QIR_BITCODE:
        assert target is not None or level not in {BenchmarkLevel.NATIVEGATES, BenchmarkLevel.MAPPED}, (
            "Target must be provided for nativegates or mapped level."
        )
        header = ""
    else:
        circuit_metadata = qc.metadata or {}
        generation = circuit_metadata.get("mqt_bench_generation")
        header = generate_header(
            fmt, level, target, generation_options=generation if isinstance(generation, dict) else None
        )
        compiler_info = circuit_metadata.get("mqt_bench_compiler")
        if compiler_info is not None:
            compiler = f"Compiler: {compiler_info['name']} {compiler_info['version']}"
            header += "".join(f"// {line}\n" for line in compiler.splitlines())
            if "options" in compiler_info:
                header += f"// Compiler options: {json.dumps(compiler_info['options'], sort_keys=True)}\n"
            header += "\n"

    if fmt is OutputFormat.QIR or fmt is OutputFormat.QIR_BITCODE:
        try:
            _write_qir(qc, destination, header, profile=qir_profile)
        except Exception as exc:
            msg = f"Failed to write {fmt.value.upper()} output ({qir_profile} profile). (Original error: {exc})"
            raise MQTBenchExporterError(msg) from exc
        return

    if fmt is OutputFormat.QPY:
        assert not isinstance(destination, TextIOBase)
        try:
            _write_qpy(qc, destination, header)
        except Exception as exc:
            msg = f"Failed to write QPY stream. (Original error: {exc})"
            raise MQTBenchExporterError(msg) from exc
        return

    assert isinstance(destination, TextIOBase)
    if fmt is OutputFormat.QUAKE:
        from ._quake import circuit_to_quake  # ruff:ignore[import-outside-top-level]

        try:
            destination.write(header + circuit_to_quake(qc))
        except Exception as exc:
            msg = f"Failed to write Quake output. (Original error: {exc})"
            raise MQTBenchExporterError(msg) from exc
        return

    if fmt is OutputFormat.QASM2:
        dump = dump2
    elif fmt is OutputFormat.QASM3:
        dump = dump3
    else:
        assert_never(fmt)  # pragma: no cover - all OutputFormat members are handled above

    try:
        if fmt is OutputFormat.QASM3 and qc.num_parameters:
            destination.writelines((header, _symbolic_qasm3(qc)))
        else:
            destination.write(header)
            dump(qc, destination)
    except Exception as exc:
        msg = f"Failed to write QASM stream. (Original error: {exc})"
        raise MQTBenchExporterError(msg) from exc


def save_circuit(
    qc: QuantumCircuit,
    filename: str,
    level: BenchmarkLevel,
    output_format: OutputFormat = OutputFormat.QASM3,
    target: Target | None = None,
    target_directory: str = "",
    *,
    qir_profile: Literal["base", "adaptive"] = "base",
) -> bool:
    """Save a circuit using the filename extension for the selected format.

    Arguments:
        qc: Circuit to export
        filename: Base filename without extension
        level: Level of the circuit (e.g., BenchmarkLevel.MAPPED)
        output_format: One of the supported format values, as defined in `OutputFormat`
        target: Compilation target required for native and mapped circuits.
        target_directory: Output directory, created if needed.
        qir_profile: QIR profile for QIR exports (default: ``base``).

    Returns:
        True on success, or False if export fails and an error is printed to stderr.
    """
    path = Path(target_directory) / f"{filename}.{output_format.extension()}"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_circuit(qc, path, level, output_format, target, qir_profile=qir_profile)
    except (MQTBenchExporterError, OSError) as e:
        print(e, file=sys.stderr)
        return False

    return True


def generate_filename(
    benchmark_name: str,
    level: BenchmarkLevel,
    num_qubits: int | None,
    target: Target | None = None,
    opt_level: int | None = None,
    generate_mirror_circuit: bool = False,
    *,
    compiler: Literal["qiskit", "mqt"] = "qiskit",
) -> str:
    """Generate a benchmark filename based on the abstraction level and context.

    Arguments:
        benchmark_name: name of the quantum circuit
        level: abstraction level
        num_qubits: number of qubits in the benchmark circuit
        target: target device (e.g., BenchmarkLevel.MAPPED)
        opt_level: Qiskit optimization level for compiled circuits.
        generate_mirror_circuit: Whether this is a mirror circuit.
        compiler: Compiler used at compilation levels.

    Returns:
        A filename without an extension, containing the benchmark name, level,
        size, and compilation settings. Factory options are stored in the circuit
        metadata and export header.
    """
    base = f"{benchmark_name}_{level.name.lower()}{'_mirror' if generate_mirror_circuit else ''}"

    if compiler not in {"qiskit", "mqt"}:
        msg = f"Unknown compiler '{compiler}'. Choose 'qiskit' or 'mqt'."
        raise ValueError(msg)
    if level == BenchmarkLevel.ALG:
        return f"{base}_{num_qubits}"

    if level in {BenchmarkLevel.NATIVEGATES, BenchmarkLevel.MAPPED}:
        assert target is not None, f"target is required for '{level.name.lower()}' level filenames."
        description = (target.description or "").strip().split(" ")[0]
        description = re.sub(r"[^A-Za-z0-9_.+-]+", "_", description) or "custom_target"
        base += f"_{description}"

    if compiler == "mqt":
        return f"{base}_mqt_{num_qubits}"

    assert opt_level is not None, f"opt_level is required for '{level.name.lower()}' level filenames."
    return f"{base}_opt{opt_level}_{num_qubits}"
