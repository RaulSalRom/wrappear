import json
import os
import pathlib
import subprocess
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[3]

GPX = """<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">
  <trk>
    <name>Morning run</name>
    <type>running</type>
    <trkseg>
      <trkpt lat="40.000" lon="-3.000"><ele>600</ele><time>2026-05-06T08:00:00Z</time><extensions><hr>130</hr></extensions></trkpt>
      <trkpt lat="40.005" lon="-3.000"><ele>620</ele><time>2026-05-06T08:05:00Z</time><extensions><hr>140</hr></extensions></trkpt>
      <trkpt lat="40.010" lon="-3.000"><ele>610</ele><time>2026-05-06T08:10:00Z</time><extensions><hr>150</hr></extensions></trkpt>
    </trkseg>
  </trk>
</gpx>
"""

TCX = """<?xml version="1.0" encoding="UTF-8"?>
<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">
  <Activities>
    <Activity Sport="Biking">
      <Id>2026-05-07T09:00:00Z</Id>
      <Lap StartTime="2026-05-07T09:00:00Z">
        <TotalTimeSeconds>600</TotalTimeSeconds>
        <DistanceMeters>5000</DistanceMeters>
        <Calories>200</Calories>
        <AverageHeartRateBpm><Value>145</Value></AverageHeartRateBpm>
        <MaximumHeartRateBpm><Value>165</Value></MaximumHeartRateBpm>
        <Track>
          <Trackpoint>
            <Time>2026-05-07T09:00:00Z</Time>
            <Position><LatitudeDegrees>40.0</LatitudeDegrees><LongitudeDegrees>-3.0</LongitudeDegrees></Position>
            <AltitudeMeters>650</AltitudeMeters><HeartRateBpm><Value>140</Value></HeartRateBpm>
          </Trackpoint>
          <Trackpoint>
            <Time>2026-05-07T09:10:00Z</Time>
            <Position><LatitudeDegrees>40.02</LatitudeDegrees><LongitudeDegrees>-3.0</LongitudeDegrees></Position>
            <AltitudeMeters>680</AltitudeMeters><HeartRateBpm><Value>150</Value></HeartRateBpm>
          </Trackpoint>
        </Track>
      </Lap>
    </Activity>
  </Activities>
</TrainingCenterDatabase>
"""


def _run(args):
    env = os.environ.copy()
    env['PYTHONPATH'] = str(ROOT / 'packages/core')
    return subprocess.run(
        [sys.executable, '-m', 'wrappear_core', *args],
        text=True, capture_output=True, env=env,
    )


def _build(src, out, *extra):
    return _run(['build', '--in', str(src), '--out', str(out), '--no-geo', *extra])


def _write_zip(path, entries):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)


def test_build_from_gpx_folder(tmp_path):
    src = tmp_path / 'gpx'
    src.mkdir()
    (src / 'run.gpx').write_text(GPX, encoding='utf-8')
    out = tmp_path / 'out'

    r = _build(src, out)
    assert r.returncode == 0, r.stdout + r.stderr
    ds = json.loads((out / 'dataset.json').read_text())
    assert ds['meta']['source_detected'] == 'files'
    assert ds['totals']['sessions'] == 1
    assert ds['coverage']['gps']['with_track'] == 1
    assert ds['coverage']['hr']['activities_with_hr'] == 1
    assert ds['totals']['distance_km'] > 1
    report = json.loads((out / 'report.json').read_text())
    assert report['source_detected']['source'] == 'files'
    assert report['parsed_by_type'] == {'gpx': 1}
    assert report['manifest']['counts']['.gpx'] == 1


def test_build_from_tcx_folder(tmp_path):
    src = tmp_path / 'tcx'
    src.mkdir()
    (src / 'ride.tcx').write_text(TCX, encoding='utf-8')
    out = tmp_path / 'out'

    r = _build(src, out)
    assert r.returncode == 0, r.stdout + r.stderr
    ds = json.loads((out / 'dataset.json').read_text())
    assert ds['totals']['sessions'] == 1
    assert ds['totals']['distance_km'] == 5.0
    ride = [s for s in ds['sports'] if s['key'] == 'ride'][0]
    assert ride['km'] == 5.0
    assert ds['coverage']['hr']['activities_with_hr'] == 1


def test_build_from_single_gpx_file(tmp_path):
    src = tmp_path / 'single.gpx'
    src.write_text(GPX, encoding='utf-8')
    out = tmp_path / 'out'

    r = _build(src, out)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads((out / 'dataset.json').read_text())['totals']['sessions'] == 1


def test_mixed_zip_ignores_junk_and_zip_slip(tmp_path):
    src = tmp_path / 'mixed.zip'
    _write_zip(src, {
        'actividades/run.gpx': GPX,
        'README.txt': 'hola',
        '../evil.gpx': GPX,
    })
    out = tmp_path / 'out'

    r = _build(src, out)
    assert r.returncode == 0, r.stdout + r.stderr
    ds = json.loads((out / 'dataset.json').read_text())
    assert ds['totals']['sessions'] == 1
    report = json.loads((out / 'report.json').read_text())
    reasons = report['manifest']['skipped']['by_reason']
    assert reasons.get('unsafe_path') == 1
    assert report['manifest']['skipped']['by_reason'].get('not_needed') == 1


def test_zip_skips_symlink_entries(tmp_path):
    src = tmp_path / 'links.zip'
    with zipfile.ZipFile(src, 'w') as z:
        z.writestr('run.gpx', GPX)
        link = zipfile.ZipInfo('link.gpx')
        link.create_system = 3
        link.external_attr = 0o120777 << 16
        z.writestr(link, 'run.gpx')
    out = tmp_path / 'out'

    r = _build(src, out)
    assert r.returncode == 0, r.stdout + r.stderr
    report = json.loads((out / 'report.json').read_text())
    assert report['manifest']['skipped']['by_reason'].get('symlink') == 1


def test_zip_marks_too_big_files(tmp_path, monkeypatch):
    from wrappear_core.ingest import fs

    monkeypatch.setattr(fs, 'MAX_EXTRACT_BYTES', 5)
    src = tmp_path / 'big.zip'
    _write_zip(src, {'run.gpx': GPX})
    with fs.open_source(str(src)) as tree:
        summary = tree.manifest.summary()
        assert summary['skipped']['by_reason'].get('too_big') == 1
        assert tree.files == []


def test_unknown_zip_fails_with_actionable_message(tmp_path):
    src = tmp_path / 'random.zip'
    _write_zip(src, {'notes.txt': 'nada', 'photo.jpg': 'x'})
    out = tmp_path / 'out'

    r = _build(src, out)
    assert r.returncode == 2
    assert 'no encontré actividades' in r.stderr
    assert not (out / 'dataset.json').exists()


def test_list_does_not_generate(tmp_path):
    src = tmp_path / 'gpx'
    src.mkdir()
    (src / 'run.gpx').write_text(GPX, encoding='utf-8')
    out = tmp_path / 'out'

    r = _build(src, out, '--list')
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'source: files' in r.stdout
    assert not out.exists()


def test_strict_fails_on_unparsed_file(tmp_path):
    src = tmp_path / 'mixed'
    src.mkdir()
    (src / 'ok.gpx').write_text(GPX, encoding='utf-8')
    (src / 'bad.gpx').write_text('<gpx><trk><name>empty</name></trk></gpx>', encoding='utf-8')
    out = tmp_path / 'out'

    assert _build(src, out).returncode == 0
    assert _build(src, tmp_path / 'out2', '--strict').returncode == 3


def test_strava_zip_without_fit_files(tmp_path):
    csv_text = (
        '"Activity ID","Activity Date","Activity Name","Activity Type","Filename","Moving Time","Distance"\n'
        '1001,"May 6, 2026, 8:00:00 AM","Morning ride","Ride","activities/1.fit.gz","3600","25000"\n'
        '1002,"May 7, 2026, 7:30:00 AM","Pool swim","Swim","","3500","0"\n'
    )
    src = tmp_path / 'strava.zip'
    _write_zip(src, {'activities.csv': csv_text})
    out = tmp_path / 'out'

    r = _build(src, out, '--lang', 'en')
    assert r.returncode == 0, r.stdout + r.stderr
    ds = json.loads((out / 'dataset.json').read_text())
    assert ds['meta']['source_detected'] == 'strava'
    assert ds['totals']['sessions'] == 2
    report = json.loads((out / 'report.json').read_text())
    assert report['source_detected']['source'] == 'strava'
    assert report['parsed_by_type'] == {'strava_csv': 2}


def test_private_hides_activity_names(tmp_path):
    src = tmp_path / 'gpx'
    src.mkdir()
    (src / 'run.gpx').write_text(GPX, encoding='utf-8')
    out = tmp_path / 'out'

    r = _build(src, out, '--private')
    assert r.returncode == 0, r.stdout + r.stderr
    ds = json.loads((out / 'dataset.json').read_text())
    assert ds['athlete']['name'] == 'Tu año'
    assert ds['records']['longest_session']['name'] == 'Actividad'


def test_dedupe_merges_duplicates_and_keeps_track():
    from wrappear_core.normalize.dedupe import dedupe
    from wrappear_core.normalize.model import Activity, GPS

    base = dict(
        source_file=None, start='2026-05-06T08:00:00', sport='run', sport_raw='Run',
        name='Run', moving_s=3600, elapsed_s=3600, distance_m=10000,
    )
    summary = Activity(id='1', source='strava_csv', source_id='1', **base)
    file_act = Activity(
        id='run', source='gpx', source_id='run',
        gps=GPS(has_track=True, points=2, bbox=[40, -3, 40.1, -3]),
        track=[[40, -3], [40.1, -3]], **base,
    )

    acts, stats = dedupe([summary, file_act])
    assert stats['deduped'] == 1
    assert len(acts) == 1
    assert acts[0].gps.has_track is True
    assert 'strava_csv' in acts[0].source and 'gpx' in acts[0].source


def test_dedupe_does_not_merge_different_distance():
    from wrappear_core.normalize.dedupe import dedupe
    from wrappear_core.normalize.model import Activity

    base = dict(
        source_file=None, start='2026-05-06T08:00:00', sport='run', sport_raw='Run',
        name='Run', moving_s=3600, elapsed_s=3600,
    )
    a = Activity(id='1', source='strava_csv', source_id='1', distance_m=10000, **base)
    b = Activity(id='run', source='gpx', source_id='run', distance_m=13000, **base)
    acts, stats = dedupe([a, b])
    assert stats['deduped'] == 0
    assert len(acts) == 2
