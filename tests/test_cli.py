import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import showpiece
from showpiece import cli

ROOT = Path(__file__).resolve().parents[1]


def test_a_missing_or_broken_spec_is_a_spec_problem_not_a_check_failure(tmp_path, capsys):
    assert cli.main(["build", str(tmp_path / "nope.json")]) == cli.SPEC_PROBLEM
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert cli.main(["build", str(bad)]) == cli.SPEC_PROBLEM
    assert "not valid JSON" in capsys.readouterr().out


def test_check_json_has_the_same_result_fields_for_every_kind(tmp_path):
    spec = {"name": "t", "slides": [{"layout": "statement", "text": "One clear point."}]}
    f = tmp_path / "t.json"
    f.write_text(json.dumps(spec), encoding="utf-8")
    assert cli.main(["build", str(f), "--out", str(tmp_path / "out"), "--no-browser"]) == cli.PASS
    res = json.loads((tmp_path / "out" / "check.json").read_text(encoding="utf-8"))
    assert res["result"] == "PASS" and res["kind"] == "deck" and res["fails"] == 0 and "findings" in res


def test_doctor_passes_here_and_names_the_engine_version(capsys):
    assert cli.main(["doctor"]) == cli.PASS
    assert f"ok showpiece {showpiece.__version__}" in capsys.readouterr().out


def test_the_package_version_is_the_one_pyproject_reads():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = { attr = "showpiece.__version__" }' in text
    assert re.fullmatch(r"\d+\.\d+\.\d+", showpiece.__version__)


def test_python_dash_m_showpiece_runs_the_cli():
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    r = subprocess.run([sys.executable, "-m", "showpiece", "layouts"], capture_output=True, text=True, env=env,
                       cwd=ROOT, timeout=60)
    assert r.returncode == 0 and "statement" in r.stdout
    r = subprocess.run([sys.executable, "-m", "showpiece"], capture_output=True, text=True, env=env, cwd=ROOT,
                       timeout=60)
    assert r.returncode == 2 and "usage: showpiece" in r.stderr


def test_a_finding_in_any_script_prints_through_a_pipe_on_windows(tmp_path):
    """Windows prints to a pipe (an agent reading the build) in its ANSI code page, cp1252 here: no Devanagari, no
    Japanese, no arrows. A spec problem quoting such text crashed the printing with a traceback and exit 1."""
    spec = {"name": "t", "ui": {"site": {"name": "T"}, "screens": [
        {"layout": "pricing", "title": "दाम", "plans": [{"name": "A", "price": "₹1"}, {"name": "B", "price": "₹2"}],
         "billing": ["Monthly", "Yearly"], "billing_on": "毎月 → हर महीने"}]}}
    f = tmp_path / "t.json"
    f.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "cp1252"}
    r = subprocess.run([sys.executable, "-m", "showpiece", "build", str(f), "--no-browser"], capture_output=True,
                       env=env, cwd=tmp_path, timeout=60)
    out, err = r.stdout.decode("utf-8"), r.stderr.decode("utf-8", "replace")
    assert "Traceback" not in err, err
    assert r.returncode == cli.SPEC_PROBLEM and "'毎月 → हर महीने' is not one of billing" in out, out


needs_chrome = pytest.mark.skipif(__import__("showpiece.check").check.find_chrome() is None,
                                  reason="needs Chrome, Edge or Chromium")


@needs_chrome
def test_a_new_round_of_shots_replaces_the_last(tmp_path):
    spec = {"name": "t", "slides": [{"layout": "statement", "text": "One clear point."},
                                    {"layout": "statement", "text": "A second clear point."}]}
    f = tmp_path / "t.json"
    f.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "out"
    assert cli.main(["build", str(f), "--out", str(out), "--formats", "html", "--shots", "1"]) == cli.PASS
    assert (out / "slide-01.png").exists()
    assert cli.main(["build", str(f), "--out", str(out), "--formats", "html", "--shots", "2"]) == cli.PASS
    assert (out / "slide-02.png").exists() and not (out / "slide-01.png").exists()


@needs_chrome
def test_a_poster_check_records_each_size_in_the_browser(tmp_path):
    spec = {"name": "p", "sizes": ["a4", "instagram"], "poster": {"layout": "headline", "title": "Open day"}}
    f = tmp_path / "p.json"
    f.write_text(json.dumps(spec), encoding="utf-8")
    assert cli.main(["build", str(f), "--out", str(tmp_path / "out"), "--formats", "html,png"]) == cli.PASS
    res = json.loads((tmp_path / "out" / "check.json").read_text(encoding="utf-8"))
    assert set(res["browser"]) == {"a4", "instagram"}
    assert all(b["fonts"] and all(b["fonts"].values()) and b["overflow"] == [] for b in res["browser"].values())
