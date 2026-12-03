"""Test de bout en bout du jeu 3D : nécessite un affichage (ou Xvfb)."""
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.skipif(not os.environ.get("DISPLAY") and not shutil.which("xvfb-run"), reason="pas d'affichage")
def test_autoplay(tmp_path):
    cmd = [sys.executable, os.path.join(ROOT, "tools", "autoplay.py"), str(tmp_path)]
    if not os.environ.get("DISPLAY"):
        cmd = ["xvfb-run", "-a", "-s", "-screen 0 1280x720x24"] + cmd
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=900, env={**os.environ, "LIVINGCITY_AI_PROVIDER": "offline"})
    assert out.returncode == 0, out.stderr[-3000:]
    import json
    report = json.loads(out.stdout[out.stdout.index("{"):])
    assert report["dialogue_started"]
    assert report["npc_knows_name"] == "Alex"
    assert report["in_car"]
    assert len(report["replies"]) == 3 and all(" : …" not in r for r in report["replies"])
    for shot in report["shots"]:
        assert os.path.getsize(shot) > 20000
    # Version 2 : interactions, conversations entre habitants, intérieurs, emploi, logement, police.
    assert len(report["interaction_menu"]) == 7
    assert all(report["interactions"].values()), report["interactions"]
    assert report["director"]["local"] + report["director"]["claude"] >= 1
    assert len(report["npc_conversation"]["lines"]) >= 2
    assert report["entered_cafe"]
    assert "Embauché" in report["job_apply"] and "Service commencé" in report["shift_start"]
    assert report["served"] >= 1 and report["wage_earned"] > 0
    assert report["exited_by_door"]
    assert report["entered_home"] and report["slept_minutes"] == 480
    assert report["police_car_spawned"] and report["police_car_shot"]
