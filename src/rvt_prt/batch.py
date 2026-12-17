"""Print runs from a job file, for unattended issues: `rvt-prt run job.json`.

A job file is JSON: {"rvt-prt jobs": 1, "settings": ..., "jobs": [job, ...]}. "settings" is the
print settings every job starts from: a settings file's path (`print --save-settings` writes one),
or the settings themselves by name ({"colour": "black", "paper": "A1"}). Each job:

    {"name": "HVAC issue",              (optional: what `run --only` and the summary call it)
     "model": "models/hvac.rvt",
     "set": "HVAC Sheets",              (a View/Sheet Set, or a list of them)
     "sheets": ["M101"], "views": ["Floor Plan - L2"], "where": ["Sheet Group=M*"],
     "formats": ["pdf", "dwfx"],        (default pdf)
     "output": "issue/<pn>/<d>",        (as print -o takes it)
     "settings": {...} or "file.json",  (by name: over the job file's; a file: in their place)
     "jobs": 2}                         (worker processes, as print -j)

Paths are from the job file's folder. Every job's settings are checked before the first prints.
Each job is printed in a process of its own (`rvt-prt print`), one after another, so no two
models are ever in memory together; a job that fails is said and the rest go on.
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field

from .settings import PrintSettings

FILE_VERSION = 1
MARK = "rvt-prt jobs"
JOB_KEYS = {"name", "model", "set", "sheets", "views", "where", "formats", "output", "settings", "jobs"}


@dataclass
class Job:
    name: str
    model: pathlib.Path
    settings: PrintSettings
    sets: list = field(default_factory=list)
    sheets: list = field(default_factory=list)
    views: list = field(default_factory=list)
    where: list = field(default_factory=list)
    formats: list = field(default_factory=lambda: ["pdf"])
    output: str | None = None
    jobs: int | None = None


def _list(value, what, job):
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"job {job!r}: {what} must be a text or a list of texts")
    return value


def _settings(value, base, folder, where):
    """PrintSettings of `value`: a settings file's path, whose settings are all of them (as
    `print --settings` takes it), or settings by name, over `base`."""
    if value is None:
        return base
    if isinstance(value, str):
        return PrintSettings.load(folder / value)
    if isinstance(value, dict):
        try:
            return PrintSettings.of(base if base is not None else PrintSettings(), **value)
        except TypeError as e:
            raise ValueError(f"{where}: {e}") from None
    raise ValueError(f"{where}: settings must be a settings file's path or the settings by name")


def load(path):
    """[Job] of the job file `path`; ValueError for one that is not a job file, a job missing its
    model or naming a key no job has, or settings that cannot be."""
    path = pathlib.Path(path)
    folder = path.resolve().parent
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"{path} is not a job file (not JSON: {e})") from None
    if not isinstance(data, dict) or MARK not in data:
        raise ValueError(f'{path} is not a job file of rvt-prt\'s: it needs "{MARK}": {FILE_VERSION} and "jobs"')
    base = _settings(data.get("settings"), None, folder, f"{path}: settings") or PrintSettings()
    out = []
    for i, j in enumerate(data.get("jobs") or []):
        name = j.get("name") or f"job {i + 1}" if isinstance(j, dict) else f"job {i + 1}"
        if not isinstance(j, dict) or not j.get("model"):
            raise ValueError(f"{path}: {name} names no model")
        unknown = set(j) - JOB_KEYS
        if unknown:
            raise ValueError(f"{path}: {name}: no job key {', '.join(sorted(unknown))} (keys: {', '.join(sorted(JOB_KEYS))})")
        formats = _list(j.get("formats"), "formats", name) or ["pdf"]
        from .api import FORMATS
        bad = [f for f in formats if f not in FORMATS]
        if bad:
            raise ValueError(f"{path}: {name}: no such format {', '.join(bad)} (one or more of {', '.join(FORMATS)})")
        jobs = j.get("jobs")
        if jobs is not None and (not isinstance(jobs, int) or jobs < 1):
            raise ValueError(f"{path}: {name}: jobs must be a whole number of processes, 1 or more")
        out.append(Job(name, (folder / j["model"]).resolve(), _settings(j.get("settings"), base, folder, f"{path}: {name}"),
                       _list(j.get("set"), "set", name), _list(j.get("sheets"), "sheets", name),
                       _list(j.get("views"), "views", name), _list(j.get("where"), "where", name), formats,
                       os.path.normpath(folder / j["output"]) if j.get("output") else None, jobs))
    if not out:
        raise ValueError(f"{path} holds no jobs")
    return out


def command(job, settings_file):
    """The `rvt-prt print` arguments that print `job`, its settings read from `settings_file`."""
    cmd = ["print", str(job.model), "-f", ",".join(job.formats), "--settings", str(settings_file)]
    for flag, values in (("--set", job.sets), ("--sheet", job.sheets), ("--view", job.views), ("--where", job.where)):
        for v in values:
            cmd += [flag, v]
    if job.output:
        cmd += ["-o", job.output]
    if job.jobs:
        cmd += ["-j", str(job.jobs)]
    return cmd


def run(path, only=None, dry_run=False, quiet=False):
    """Print the jobs of the job file `path` (those named in `only`, if given), each in its own
    process: [(job name, exit status, seconds)]. With `dry_run`, only say the commands."""
    jobs = load(path)
    if only:
        missing = [n for n in only if n not in {j.name for j in jobs}]
        if missing:
            raise ValueError(f"{path} has no job named {', '.join(repr(n) for n in missing)}; it has "
                             + ", ".join(repr(j.name) for j in jobs))
        jobs = [j for j in jobs if j.name in only]
    missing = [j for j in jobs if not j.model.is_file()]
    if missing and not dry_run:
        raise ValueError("no such model: " + ", ".join(f"{j.model} ({j.name})" for j in missing))
    done = []
    with tempfile.TemporaryDirectory(prefix=".rvt-prt-run-", dir=pathlib.Path(path).resolve().parent) as tmp:
        for i, job in enumerate(jobs):
            settings_file = pathlib.Path(tmp) / f"{i}.json"
            job.settings.save(settings_file)
            cmd = command(job, settings_file)
            if dry_run:
                print(f"{job.name}: rvt-prt " + " ".join(_quoted(c) for c in cmd))
                continue
            print(f"[{i + 1}/{len(jobs)}] {job.name}: {job.model.name}", file=sys.stderr, flush=True)
            t0 = time.perf_counter()
            status = subprocess.run([sys.executable, "-m", "rvt_prt", *cmd] + (["-q"] if quiet else [])).returncode
            done.append((job.name, status, time.perf_counter() - t0))
            if status:
                print(f"rvt-prt: {job.name} failed (exit status {status}); going on", file=sys.stderr)
    return done


def _quoted(text):
    return text if text and all(c.isalnum() or c in "-_./=,:" for c in text) else json.dumps(text)
