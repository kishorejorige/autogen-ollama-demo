import ast
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

DENY_IMPORTS = {
    "os",
    "subprocess",
    "shutil",
    "socket",
    "requests",
    "httpx",
    "urllib",
    "ctypes",
    "pathlib",
    "importlib",
    "http",
    "ftplib",
    "smtplib",
    "multiprocessing",
    "pty",
    "signal",
}
DENY_CALLS = {"eval", "exec", "open", "compile", "__import__", "input"}

CODE_BLOCK_RE = re.compile(r"```(?:python|py)[ \t]*\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)
FILE_NAME_RE = re.compile(r"`([\w./-]+\.py)`")


def extract_files(text: str) -> dict[str, str]:
    files: dict[str, str] = {}
    for index, match in enumerate(CODE_BLOCK_RE.finditer(text)):
        before = text[max(0, match.start() - 200):match.start()]
        names = FILE_NAME_RE.findall(before)
        if names:
            name = Path(names[-1]).name
        else:
            name = "main.py" if index == 0 else f"part{index}.py"
        files[name] = match.group(1)
    return files


def _check_code(code: str) -> tuple[str, str]:
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return "syntax", f"syntax error: {exc.msg}"

    for node in ast.walk(tree):
        modules: list[str] = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ""]

        for module in modules:
            if module.split(".")[0] in DENY_IMPORTS:
                return "blocked", f"import {module}"

        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in DENY_CALLS:
                return "blocked", f"call {node.func.id}"

    return "ok", ""


def _make_limits(timeout: int):
    def _limits() -> None:
        try:
            import resource

            cpu_limit = max(1, int(timeout) + 1)
            resource.setrlimit(resource.RLIMIT_CPU, (cpu_limit, cpu_limit + 1))
            resource.setrlimit(resource.RLIMIT_FSIZE, (1_000_000, 1_000_000))
        except Exception:
            pass

    return _limits


def execute(text: str, timeout: int = 20) -> dict:
    files = extract_files(text)
    if not files:
        return {
            "evidence": "NOT_EXECUTED",
            "reason": "no code blocks found",
            "output": "",
        }

    for name, code in files.items():
        verdict, why = _check_code(code)
        if verdict == "blocked":
            return {
                "evidence": "NOT_EXECUTED",
                "reason": f"blocked: {name} {why}",
                "output": "",
            }
        if verdict == "syntax":
            return {
                "evidence": "EXECUTED_FAILED",
                "reason": f"{name}: {why}",
                "output": "",
            }

    with tempfile.TemporaryDirectory() as tmp:
        for name, code in files.items():
            Path(tmp, name).write_text(code, encoding="utf-8")

        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": tmp,
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        try:
            result = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", ".", "-p", "*.py", "-v"],
                cwd=tmp,
                capture_output=True,
                text=True,
                timeout=timeout,
                preexec_fn=_make_limits(timeout),
                env=env,
            )
        except subprocess.TimeoutExpired:
            return {
                "evidence": "EXECUTED_FAILED",
                "reason": "timeout",
                "output": "",
            }

    stderr = result.stderr or ""
    stdout = result.stdout or ""
    combined = stderr + stdout
    output = combined[-1500:]

    matches = re.findall(r"Ran (\d+) tests?", stderr)
    if not matches:
        matches = re.findall(r"Ran (\d+) tests?", combined)
    test_count = int(matches[-1]) if matches else 0

    if test_count == 0:
        return {
            "evidence": "NOT_EXECUTED",
            "reason": "no unittest tests found",
            "output": output,
        }
    if result.returncode == 0:
        return {
            "evidence": "EXECUTED_PASSED",
            "reason": f"{test_count} tests passed",
            "output": output,
        }
    return {
        "evidence": "EXECUTED_FAILED",
        "reason": f"{test_count} tests ran, some failed",
        "output": output,
    }
