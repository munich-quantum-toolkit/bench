# Refresh MQT Bench device snapshots

Before a release, run **Refresh device snapshots** on `main` for each approved
provider. The workflow opens a signed draft PR for review. Run it once for IQM
Garnet and Emerald and once for Amazon Braket (AQT IBEX Q1, IonQ Forte and IonQ
Forte Enterprise). The other models stay fixed. The Cepheus snapshot represents
the full 108-site grid even when the provider disables individual sites. Sirius
uses logical CZ gates that have no direct hardware calibration.

## Configure provider access

Restrict the `device-snapshots` GitHub environment to `main` and require a
release maintainer to approve each run. Grant the workflow permission to create
pull requests. Check each provider's terms for redistribution of calibration
data before setting the corresponding environment variable.

- For IQM, store the read-only token as the environment secret `IQM_TOKEN`. Set
  `IQM_REDISTRIBUTION` to `approved`.
- For Amazon Braket, set `BRAKET_ROLE_ARN` to a read-only role that can call
  `braket:GetDevice` for the three devices. Restrict its GitHub OIDC trust to
  the repository's `device-snapshots` environment. Set `BRAKET_REDISTRIBUTION`
  to `approved`.

The capture job reads the native operations through the QDMI providers pinned in
the `snapshots` dependency group. Only the JSON files pass to the job that opens
the PR. Provider output stays out of the workflow log.

## Review a refresh

The workflow rejects a change in width or the loss of any native gate or
placement. A refresh also stops if a known gate duration, error or coherence
time would become unknown. The capture summary lists the affected values. After
reviewing the loss, select
**Allow missing calibration data to replace existing values** to permit it for
this run. The snapshot records missing data as `null`. This option cannot
override a missing gate or placement.

Check the source, device width, coupling map, operation placements and
calibration values. The format stores timing values in the source unit with a
scale factor. Multiply the value by the scale factor before converting to
seconds. A missing value is `null`. The built-in mean calibrations store errors
and list symmetric edges once. QDMI snapshots store fidelities and ordered
placements. MQT Bench models virtual Z rotations for IonQ and AQT, and
bidirectional CZ gates and classical control for the built-in IQM models.

If the refresh fails, reproduce the query in a trusted local environment with
the same provider access. Select `iqm` or `braket` and a new directory. Keep
diagnostic output private.

```sh
uv run --locked --group snapshots python .github/scripts/refresh_devices.py iqm /tmp/iqm-snapshots
```

Use `--allow-calibration-loss` to accept a reviewed loss of calibration data
when running the tool locally.

A missing operation, unsupported parameter domain or change in device width
requires review before you can update the catalog. If an IQM device reports
`prx_12` or `measure_012`, the refresh stops before writing any files. These
operations use a third energy level. Keep the existing snapshots until a
qubit-only model is available. Review the generated diff and run the test suite
before merging.
