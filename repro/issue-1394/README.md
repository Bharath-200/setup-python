# Reproduce setup-python issue #1394

This experiment checks whether Windows Python 3.15.2 is missing `python3t.dll`
entirely or whether the DLL is present in `abi3t-compat` and overlooked by an
application bundler. It does not change the action's installation code.

## Run on your fork

GitHub Actions must be active on the fork. GitHub may pause a fork's workflows
and show a banner saying they are not running due to the scale of Actions usage.
If dispatch returns `Actions has been disabled for this repository`, a maintainer
must re-enable workflows on the fork's Actions page. The API's repository
permissions can report `enabled: true` while this separate pause remains active.

Push `codex/reproduce-1394-dll-discovery` to the fork. The workflow runs on that
branch's pushes affecting this experiment. It also supports `workflow_dispatch`
when GitHub makes that workflow available for manual dispatch.

If GitHub has not registered the new workflow yet, dispatch the existing
**Validate Python e2e** workflow on this branch with the boolean input
`reproduce-1394: true`. This calls the reproduction workflow and skips its normal
test matrix. The default input is false, preserving normal validation runs.

The two Windows jobs compare `actions/setup-python@v7` with the action checked
out from this branch (`uses: ./`). Each job:

1. Prepares standard x64 Python 3.15.2.
2. Installs `cryptography==50.0.2`, `pyinstaller==6.22.3`, and `pefile==2024.8.26`.
3. Records Python details, recursive DLL locations, and `_rust.pyd`'s actual DLL
   dependencies in `inventory.json`.
4. Runs a small encryption operation directly through Python.
5. Builds and runs an application with the unmodified environment (baseline).
6. Builds again with `abi3t-compat` prepended to only the bundler's `PATH`, then
   runs the resulting application with the original environment.
7. Publishes an evidence summary and diagnostic artifacts.

## Read the results

- Root DLL absent, subfolder DLL present: the DLL is installed, but in a subfolder.
- Baseline `_rust` DLL load error, comparison exit code 0: evidence of a bundler
  discovery problem that the build-time PATH change addresses.
- Baseline exit code 0: the reported packaging failure did not reproduce.
- Setup/install/build failure: investigate that error; it is not proof of the
  reported DLL loading problem.

The baseline step deliberately uses `continue-on-error` so the comparison still
runs. A green overall job does not mean the baseline passed. Read the job summary
and the `baseline.json`, `compat-path.json`, `build.log`, and `run.log` artifacts.

The report mentions py2exe, but its current 0.14.2.0 release declares Python
`>=3.10,<3.15` support. This experiment instead uses the PyInstaller reproduction
documented for the same Python version and extension. It does not claim to
reproduce py2exe specifically.

## References

- https://github.com/actions/setup-python/issues/1394
- https://github.com/pyinstaller/pyinstaller/issues/9562
- https://github.com/pyinstaller/pyinstaller/pull/9563
- https://github.com/python/cpython/pull/149218
