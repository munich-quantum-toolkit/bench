# Refresh MQT Bench device snapshots

Before a release, run **Refresh device snapshots** on `main` once for each
approved provider. Choose `iqm` for Garnet and Emerald or `braket` for AQT IBEX
Q1, IonQ Forte and IonQ Forte Enterprise. When reports change, the workflow
signs the commit and opens a draft PR or returns the existing PR to draft. If
all reports match `main`, the workflow leaves any existing PR untouched.

The workflow uses `GITHUB_TOKEN` to open or update the PR. A maintainer with
write access must select **Approve workflows to run** on the PR to start CI.

The other models stay fixed. Cepheus keeps its full 108-site grid even when the
provider disables individual sites. Sirius uses logical CZ gates that have no
direct hardware calibration.

## Configure provider access

Create two GitHub environments. Restrict both to `main` and require a release
maintainer to approve each run. Allow GitHub Actions to create pull requests.
Check each provider's terms for redistribution of calibration data before
setting its approval variable.

- In `device-snapshots-iqm`, store a read-only token as the secret `IQM_TOKEN`.
  Set `IQM_REDISTRIBUTION` to `approved`.
- In `device-snapshots-braket`, set `BRAKET_ROLE_ARN` to a read-only AWS role
  that can call `braket:GetDevice` for the three devices. Restrict its GitHub
  OIDC trust to this repository's `device-snapshots-braket` environment. Set
  `BRAKET_REDISTRIBUTION` to `approved`.

The capture job reads the device properties directly from the QDMI provider
pinned in the `snapshots` dependency group. It records the raw values before MQT
Bench builds a Qiskit target. Only the Braket job can request an OIDC token. The
capture job passes only the JSON reports to the job that opens the PR. Provider
output stays out of the workflow log.

## Review a refresh

Check the source, device width, coupling map, gate placements and calibration
values in each `<name>.qdmi.json` report. The reports keep the provider's raw
timings, fidelities and missing values (`null`). Multiply each timing by the
scale factor before converting from the source unit to seconds. The workflow
leaves the static `catalog.json` unchanged.

`source.captured_at` records when MQT Bench queried the device. The calibration
can be older. The workflow skips reports where only the query time changed.
Changes to the calibration set ID or software versions still appear in the PR.

MQT Bench converts each fidelity to an error with `1 - fidelity`. For each
placement, it uses the provider's gate duration and error, then the provider's
device-wide values for that gate. The offline model uses catalog estimates only
for durations and errors that remain unknown. Both pinned providers omit gate
durations. For seeded routing, MQT Bench keeps the catalog placement order and
appends new placements sorted by qubit indices. The offline IQM model adds
classical control (`if_else` and `store`) and treats CZ gates as bidirectional.
Like MQT Core, the release tool skips IQM's `cc_prx` and `measure_ff` feedback
operations.

The pinned IQM driver (`iqm-qdmi` 1.6.1) exposes the calibration set ID but no
calibration timestamp. It reads Ramsey `t2_time` and truncates T1 and T2 to
whole microseconds. Values below 1 µs appear as `null`. It supplies one readout
fidelity per qubit, so the Qiskit target has a single error rate for both
readout directions.

The 15 µs measurement duration for `iqm_crystal_20` is a catalog estimate
inherited from the
[Apollo calibration](https://github.com/munich-quantum-toolkit/bench/blob/96e564a147497ec824e17dbb8feb917dd96b0db9/src/mqt/bench/calibration_files/iqm_apollo_calibration.json#L160-L162).
The original data does not say whether it includes reset or cooldown.

Braket may omit virtual Z rotations on Forte and Forte Enterprise. The catalog
supplies those rotations with zero duration and error. IBEX must report RZ.

Review the capture summary linked in the PR. A new RZZ angle limit of `[0, π/2]`
radians on Forte can change gate counts when the compiler folds angles into this
range. Each refresh checks the offline target, including virtual rotations. The
workflow rejects the loss of existing angle limits, gates or placements and any
change in device width.

On later refreshes, the tool also compares provider reports after applying each
provider's device-wide gate values. It reports and rejects the loss of a known
duration, error or coherence time even if a catalog estimate exists. IQM can
list a symmetric CZ link in either direction. If the two directions had
different calibrations, the next report must list both directions. Review the
diff and run the test suite before merging.

## Diagnose a failed refresh

The workflow checks the remaining devices after a validation error and lists all
affected models in the summary. If any device fails validation, the workflow
publishes no reports. If a provider query stops the run, check the last device
name in the summary. Reproduce the query in a trusted local environment with the
same provider access. Select `iqm` or `braket` and a new directory. Keep
diagnostic output private.

```sh
uv run --locked --group snapshots python .github/scripts/refresh_devices.py iqm /tmp/iqm-snapshots
```

If an IQM device reports `prx_12` or `measure_012`, the refresh stops before
writing any files. These operations use a third energy level. Keep the existing
snapshots until a qubit-only model is available.
