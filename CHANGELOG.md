# Changelog

## 0.1.0 (unreleased)

First release.

- Scan a package's public functions and methods for quadratic or worse growth, with a repro for each hit.
- `--baseline FILE` fails only on blowups that are not in the file, and `--update-baseline` writes it.
- Methods of classes that need constructor arguments are scanned when plausible values can be made up.
- Exit code 2 when there was nothing to scan, so a package that fails to import does not pass in CI.
- Workers share one queue, so a scan no longer waits for the slowest worker's fixed share.
- A slow call on a busy machine is no longer mistaken for a hang.
- Functions that fail early on larger inputs are no longer skipped when the smaller input was slow.
