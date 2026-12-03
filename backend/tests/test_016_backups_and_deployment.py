"""Spec 016. The runs against the whole system (A1, A2, A3's schema check, A5) are in
stack/test_016_stack.py."""

import os
import re
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def due(folder, day, hour):
    script = ROOT / "backup" / "schedule.sh"
    env = {**os.environ, "BACKUPS": str(folder)}
    return subprocess.run(["sh", script, "--due", day, hour], env=env, timeout=10).returncode == 0


def test_a1_a_copy_is_due_every_night(tmp_path):
    assert due(tmp_path, "2026-12-03", "00")  # the very first start
    (tmp_path / "2026-12-02").mkdir()
    assert not due(tmp_path, "2026-12-03", "01")
    assert due(tmp_path, "2026-12-03", "02")
    assert due(tmp_path, "2026-12-03", "09")  # the computer was off at night
    (tmp_path / "2026-12-03").mkdir()
    assert not due(tmp_path, "2026-12-03", "23")
    assert due(tmp_path, "2026-12-04", "08")


def manifests():
    for path in sorted((ROOT / "deploy" / "k8s").glob("*.yaml")):
        if path.name != "kustomization.yaml":
            yield from yaml.safe_load_all(path.read_text())


def test_a3_the_kubernetes_files_describe_every_part_backups_included():
    compose = yaml.safe_load((ROOT / "compose.yaml").read_text())
    found = list(manifests())
    workloads = {
        d["metadata"]["name"]: d
        for d in found
        if d["kind"] in ("Deployment", "StatefulSet", "CronJob")
    }
    assert set(workloads) == set(compose["services"])
    assert workloads["backup"]["kind"] == "CronJob"
    assert workloads["backup"]["spec"]["schedule"] == "0 2 * * *"
    served = {d["metadata"]["name"] for d in found if d["kind"] == "Service"}
    assert served == set(compose["services"]) - {"backup"}

    for name, service in compose["services"].items():
        if name == "backup":
            continue
        container = workloads[name]["spec"]["template"]["spec"]["containers"][0]
        set_here = {e["name"] for e in container.get("env", [])}
        needed = set(service.get("environment", {})) - {"SESSION_SECRET_FILE", "POSTGRES_PASSWORD"}
        assert needed <= set_here, name

    [config] = [d for d in found if d["kind"] == "ConfigMap"]
    template = (ROOT / "gateway" / "default.conf.template").read_text()
    assert config["data"]["default.conf.template"] == template
    kustomization = yaml.safe_load((ROOT / "deploy/k8s/kustomization.yaml").read_text())
    files = {p.name for p in (ROOT / "deploy/k8s").glob("*.yaml")} - {"kustomization.yaml"}
    assert set(kustomization["resources"]) == files
    # No secret value is in the files.
    assert not [d for d in found if d["kind"] == "Secret"]


def test_a4_the_readme_explains_setup_director_sample_data_and_daily_running():
    readme = (ROOT / "README.md").read_text()
    headings = re.findall(r"^## (.+)$", readme, re.MULTILINE)
    for heading in (
        "Before you begin",
        "Start it",
        "The first director account",
        "Sample data",
        "Daily running",
        "Backups",
        "When something is wrong",
    ):
        assert heading in headings
    compose = yaml.safe_load((ROOT / "compose.yaml").read_text())
    commands = "\n".join(re.findall(r"```bash\n(.*?)```", readme, re.DOTALL))
    for script in re.findall(r"scripts/[\w-]+\.sh", commands):
        assert os.access(ROOT / script, os.X_OK), script
    for service in re.findall(r"docker compose (?:exec|logs) (?:--tail \d+ )?(\w+)", commands):
        assert service in compose["services"], service
    for command in ("songthrush-director", "load-sample-data.sh", "restore.sh", "backup.sh"):
        assert command in commands
