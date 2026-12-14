import json, os, subprocess, sys, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]

def test_build_synthetic(tmp_path):
    # synthetic strava-like export
    src = tmp_path / "export"
    (src / "activities").mkdir(parents=True)
    (src / "activities.csv").write_text(
        '"Activity ID","Activity Date","Activity Name","Activity Type","Activity Description","Elapsed Time","Distance","Max Heart Rate","Relative Effort","Commute","Activity Private Note","Activity Gear","Filename","Athlete Weight","Bike Weight","Elapsed Time","Moving Time","Distance","Max Speed","Average Speed","Elevation Gain","Elevation Loss","Low Elevation","High Elevation","Max Grade","Average Grade","Average Positive Grade","Average Negative Grade","Max Cadence","Average Cadence","Max Heart Rate","Average Heart Rate","Max Watts","Average Watts","Calories"\n'
        '1001,"May 6, 2026, 8:00:00 AM","Morning ride","Ride","","3600","25000","","","","","","activities/ride.fit.gz","","","3600.0","3200.0","25000.0","12.0","7.8","300.0","300.0","","","","","","","","","","","","","600.0"\n'
        '1002,"May 7, 2026, 7:30:00 AM","Pool swim","Swim","","3600","0","","","","","","","","","3600.0","3500.0","0.0","0.0","0.0","0.0","0.0","","","","","","","","","","","","","500.0"\n'
        '1003,"May 10, 2025, 9:00:00 AM","Old run","Run","","1800","5000","","","","","","","","","1800.0","1700.0","5000.0","4.0","2.9","20.0","20.0","","","","","","","","","","","","","200.0"\n',
        encoding='utf-8'
    )
    out = tmp_path / "out"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "packages/core")
    r = subprocess.run([sys.executable, "-m", "wrappear_core", "build", "--in", str(src), "--year", "2026", "--out", str(out), "--name", "Demo", "--lang", "en", "--no-geo"], text=True, capture_output=True, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    ds = json.loads((out/"dataset.json").read_text())
    assert ds["meta"]["year"] == 2026
    assert ds["totals"]["sessions"] == 2
    assert ds["coverage"]["hr"]["available"] is False
    # swim has no distance
    swim = [s for s in ds["sports"] if s["key"] == "swim"][0]
    assert swim["distance_coverage"] == 0.0
    assert swim["km"] is None
    report = json.loads((out/"report.json").read_text())
    assert any(w["code"] == "HR_MISSING" for w in report["warnings"])
