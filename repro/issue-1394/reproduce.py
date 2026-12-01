"""Record actual DLL locations and compare two Windows application bundles."""

import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import platform
import subprocess
import sys


OUTPUT = Path("repro-output/issue-1394").resolve()
APP = Path(__file__).with_name("app.py").resolve()


def save(name, data):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / name).write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(json.dumps(data, indent=2), flush=True)


def inspect():
    import pefile

    prefix = Path(sys.base_prefix)
    extension = importlib.util.find_spec("cryptography.hazmat.bindings._rust")
    if extension is None or extension.origin is None:
        raise RuntimeError("The cryptography native extension was not found")
    with pefile.PE(extension.origin) as binary:
        dependencies = [
            entry.dll.decode("ascii")
            for entry in getattr(binary, "DIRECTORY_ENTRY_IMPORT", [])
        ]
    save("inventory.json", {
        "python": sys.version,
        "executable": sys.executable,
        "base_prefix": str(prefix),
        "platform": platform.platform(),
        "gil_disabled": bool(__import__("sysconfig").get_config_var("Py_GIL_DISABLED")),
        "root_python3_dll": (prefix / "python3.dll").is_file(),
        "root_python3t_dll": (prefix / "python3t.dll").is_file(),
        "compat_python3t_dll": (prefix / "abi3t-compat/python3t.dll").is_file(),
        "all_python3t_dlls": [str(p) for p in prefix.rglob("python3t.dll")],
        "extension": extension.origin,
        "extension_dependencies": dependencies,
        "packages": {
            name: importlib.metadata.version(name)
            for name in ("cryptography", "pyinstaller", "pefile")
        },
    })


def run_logged(command, log_path, env):
    print("Running:", subprocess.list2cmdline(command), flush=True)
    result = subprocess.run(
        command, env=env, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
    )
    log_path.write_text(result.stdout, encoding="utf-8")
    print(result.stdout, flush=True)
    print("Exit code:", result.returncode, flush=True)
    return result


def bundle(mode):
    if sys.platform != "win32":
        raise RuntimeError("Run the packaging reproduction on Windows")
    folder = OUTPUT / mode
    folder.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    if mode == "compat-path":
        compat = Path(sys.base_prefix) / "abi3t-compat"
        if not (compat / "python3t.dll").is_file():
            save(f"{mode}.json", {"error": "No DLL in abi3t-compat; workaround not applicable"})
            return 1
        # Change only this build's environment. Do not copy or delete runtime DLLs.
        env["PATH"] = str(compat) + os.pathsep + env.get("PATH", "")
    build = run_logged([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onedir", "--noupx", "--name", "cryptographytest",
        "--distpath", str(folder / "dist"),
        "--workpath", str(folder / "build"),
        "--specpath", str(folder), str(APP),
    ], folder / "build.log", env)
    result = {
        "mode": mode,
        "build_exit_code": build.returncode,
        "bundled_python3t_dlls": [
            str(p) for p in (folder / "dist").rglob("python3t.dll")
        ],
        "run_exit_code": None,
        "dll_load_error": False,
    }
    if build.returncode == 0:
        executable = folder / "dist/cryptographytest/cryptographytest.exe"
        # Run with the original environment, so the workaround must really
        # collect the dependency rather than merely help the executable find it.
        execution = run_logged([str(executable)], folder / "run.log", os.environ.copy())
        result["run_exit_code"] = execution.returncode
        result["dll_load_error"] = (
            "DLL load failed" in execution.stdout and "_rust" in execution.stdout
        )
    save(f"{mode}.json", result)
    return build.returncode or result["run_exit_code"] or 0


def report():
    def read(name):
        path = OUTPUT / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    inventory = read("inventory.json")
    baseline = read("baseline.json")
    comparison = read("compat-path.json")
    if not inventory:
        conclusion = "Incomplete: inspect the earlier setup or dependency installation failure."
    elif baseline.get("dll_load_error") and comparison.get("run_exit_code") == 0:
        conclusion = "Reproduced the DLL load failure; adding abi3t-compat to the build PATH resolves it."
    elif baseline.get("run_exit_code") == 0:
        conclusion = "The baseline application ran successfully; the reported packaging failure was not reproduced."
    else:
        conclusion = "Inconclusive: inspect build and execution logs before attributing the failure to DLL discovery."
    lines = [
        "# Issue #1394 reproduction",
        "",
        f"Setup source: `{os.getenv('SETUP_SOURCE', 'local')}`",
        "",
        "| Observation | Result |",
        "| --- | --- |",
        f"| python3t.dll in installation root | {inventory.get('root_python3t_dll', 'unknown')} |",
        f"| python3t.dll in abi3t-compat | {inventory.get('compat_python3t_dll', 'unknown')} |",
        f"| Baseline workflow step | {os.getenv('BASELINE_OUTCOME', 'unknown')} |",
        f"| Baseline executable exit code | {baseline.get('run_exit_code')} |",
        f"| Baseline has the _rust DLL load error | {baseline.get('dll_load_error', 'unknown')} |",
        f"| Comparison workflow step | {os.getenv('COMPARISON_OUTCOME', 'unknown')} |",
        f"| Comparison executable exit code | {comparison.get('run_exit_code')} |",
        "",
        conclusion,
        "",
        "The baseline step may fail while the job succeeds: it is allowed to continue so the comparison can run.",
        "This tests PyInstaller 6.22.3, not py2exe, whose current release declares Python <3.15 support.",
        "See the uploaded JSON and logs for evidence; no source fix is applied to setup-python.",
    ]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    markdown = "\n".join(lines) + "\n"
    (OUTPUT / "summary.md").write_text(markdown, encoding="utf-8")
    print(markdown)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(markdown)


if __name__ == "__main__":
    if sys.argv[1:] == ["inspect"]:
        inspect()
    elif sys.argv[1:] in (["bundle", "baseline"], ["bundle", "compat-path"]):
        sys.exit(bundle(sys.argv[2]))
    elif sys.argv[1:] == ["report"]:
        report()
    else:
        raise SystemExit("Usage: reproduce.py inspect | bundle baseline | bundle compat-path | report")
