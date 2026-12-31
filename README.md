# blowup

Find functions in a Python package that get quadratically slow. No tests, no config: give it a package name.

```console
$ blowup wcwidth
wcwidth: 1 blowups in 37 public parameters (scanned 27, no input fits 7, out of time 2, hung 1)

wcwidth.wrap(text)
    0.81 s, n^1.9
    in iter_sequences at wcwidth/escape_sequences.py:127
    repro: from wcwidth import wrap; wrap(text='a' * 32768)
```

`n^1.9` means doubling the input makes it about 3.7 times slower. Linear code is `n^1`.

## Use

Install it in the same environment as the package you want to scan. Python 3.11+, no dependencies.

```console
pip install blowup
blowup PACKAGE [--jobs N] [--per-function SECONDS] [--budget SECONDS] [--json FILE] [--baseline FILE [--update-baseline]]
```

The default time budget is 300 seconds. The exit code is 1 when something was found and 2 when nothing could be scanned.

**It calls every public function with junk input.** File writes, deletes, subprocesses and network access are blocked by a
Python audit hook, which prevents accidents but does not contain hostile code. Scan packages you do not trust in a container.

## In CI

Record what is slow today, commit the file, and fail the build only when something new appears:

```console
blowup PACKAGE --baseline blowup-baseline.json --update-baseline   # once, and after fixing something
blowup PACKAGE --baseline blowup-baseline.json                     # in CI
```

The baseline holds function names and growth, not timings, so it works across machines. A known blowup stays known when its
line number changes, but not when its function is renamed or moved. A scan that runs out of time can miss things: raise
`--budget` if the first line of the report says it stopped early.

## How it works

1. Import the package and list public functions, classes and methods with a parameter worth growing.
2. Build inputs: repeated characters, literals found in the package's own source and regexes, bytes, lists and dicts.
3. Compare CPU time at 2,048 and 8,192. If it grows too fast, keep doubling until the curve is clear.
4. Profile the slow call and report the line where the time goes.

A call that hangs is killed, then retried from a tiny size to see whether it really grows.

## Reading the results

A hit is a measured curve, not a verdict. Before reporting one upstream, check that:

- the input is something the function is meant to accept (wrong types can produce slow nonsense),
- the output is not meant to be that large,
- it is reachable with input that someone else controls, or that is plausible in practice,
- it is not already reported. If untrusted input can trigger it, report it privately.

## What it misses

- Functions that need a constructed object, a valid document or an option switched on. These count as `no input fits` or `scanned`.
- Slowness that only appears above roughly 100 KB.
- Methods of classes whose constructor needs more than simple values. These are left out, or count as `cannot construct`.
- Anything not reached before the time budget. The first line of the report says when that happened.

## Develop

`tests/sample_pkg` holds functions with known growth; the scanner must flag exactly the `bad_` ones.
`tools/wsl-test.sh` runs the tests in WSL, and `tools/wsl-scan.sh` scans packages in a `bwrap` sandbox.

To scan many packages: `tools/pick_packages.py` lists popular ones, `tools/wsl-install.sh` installs them, `tools/wsl-scan.sh`
scans them and `tools/summarize.py` merges the results.
