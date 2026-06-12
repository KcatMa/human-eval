"""Functional-correctness executor for both HumanEval (base) and HumanEval+
(EvalPlus OriginFmt) test suites.

Why not human_eval.execution.check_correctness directly: its reliability_guard
nulls out a broad set of os/shutil/subprocess names, which breaks the numpy-based
comparisons in EvalPlus's OriginFmt `test` (verified: those graded 0/164 there).
We run each program in an isolated subprocess with a timeout and a SOFT guard
that nulls only the genuinely destructive calls (process/file mutation), leaving
numpy + tempdir machinery intact. The hidden test suite is trusted (EvalPlus);
the untrusted part is the model's solution, still sandboxed by subprocess+timeout.
"""

from __future__ import annotations

import builtins
import multiprocessing
import os
import shutil
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from human_eval.execution import (TimeoutException, create_tempdir,  # noqa: E402
                                  swallow_io, time_limit)

# Destructive calls nulled in the child only. Left intact: os.chdir/getcwd (the
# tempdir machinery needs them) and everything numpy touches.
_DESTRUCTIVE = ("system", "remove", "removedirs", "rmdir", "unlink", "rename",
                "renames", "replace", "truncate", "kill", "killpg")


def _soft_guard() -> None:
    builtins.exit = None
    builtins.quit = None
    os.environ["OMP_NUM_THREADS"] = "1"
    for name in _DESTRUCTIVE:
        if hasattr(os, name):
            setattr(os, name, None)
    shutil.rmtree = None
    shutil.move = None
    subprocess.Popen = None  # type: ignore


def _build_program(problem: dict, code: str, full: bool) -> str:
    """`full` True: code is a COMPLETE function (agentic harvest) — prompt is
    empty so the signature is not double-prepended. False: code is a bare
    completion appended to problem['prompt']."""
    prompt = "" if full else problem["prompt"]
    return (prompt + code + "\n" + problem["test"] + "\n"
            + f"check({problem['entry_point']})\n")


def _worker(prog: str, timeout: float, result) -> None:
    with create_tempdir():
        # create_tempdir's cleanup needs rmtree/rmdir, which the soft guard nulls.
        # Save them inside the tempdir and restore before the block exits to clean up.
        rmtree, rmdir = shutil.rmtree, os.rmdir
        _soft_guard()
        try:
            with swallow_io():
                with time_limit(timeout):
                    exec(prog, {})
            result.append("passed")
        except TimeoutException:
            result.append("timed out")
        except BaseException as e:  # noqa: BLE001 — any failure is a non-pass
            result.append(f"failed: {type(e).__name__}")
        finally:
            shutil.rmtree = rmtree
            os.rmdir = rmdir


def check_one(problem: dict, code: str, timeout: float = 10.0,
              full: bool = False) -> dict:
    """Run one (problem, code) in an isolated subprocess. Returns
    {passed: bool, result: str}."""
    prog = _build_program(problem, code, full)
    mgr = multiprocessing.Manager()
    result = mgr.list()
    p = multiprocessing.Process(target=_worker, args=(prog, timeout, result))
    p.start()
    p.join(timeout=timeout + 5)
    if p.is_alive():
        p.kill()
        p.join()
    if not result:
        result.append("timed out")
    return {"passed": result[0] == "passed", "result": result[0]}
