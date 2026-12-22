"""Run captured-function regressions on Linux; never access a device."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    assert sys.platform == 'linux' and __debug__
    output = args.output.resolve()
    assert output.parent.is_dir() and not output.exists()
    kind = subprocess.check_output(['findmnt', '-n', '-o', 'FSTYPE', '-T', str(output.parent)], text=True).strip()
    assert kind not in {'tmpfs', 'ramfs', 'devtmpfs'}
    assert shutil.disk_usage(output.parent).free > 40 * 1024**3
    output.mkdir()
    temp = output / 'tmp'
    temp.mkdir()
    env = dict(os.environ, TMPDIR=str(temp), TMP=str(temp), TEMP=str(temp), PYTHONDONTWRITEBYTECODE='1')
    root = Path(__file__).resolve().parent
    current = root.parent / 'source'
    baseline = root / 'baseline'
    wwan = 'drivers/net/wwan/wwan_core.c'
    ctrl = 'drivers/net/wwan/mhi_wwan_ctrl.c'
    cases = [
        ('parent-red', 'test_parent.py', [baseline / wwan], 1),
        ('early-open-red', 'test_early_open.py', [baseline / ctrl], 1),
        ('parent-green', 'test_parent.py', [current / wwan], 0),
        ('early-open-green', 'test_early_open.py', [current / ctrl], 0),
        ('gnss-io-green', 'test_io.py', [current / wwan], 0),
        ('gnss-disabled-green', 'test_disabled.py', [current / wwan], 0),
        ('actual-callbacks-green', 'test_callbacks.py', [current / ctrl, current / wwan], 0),
        ('regular-register-green', 'test_regular_register.py', [current / wwan], 0),
    ]
    records = []
    def run(name, command, expected):
        result = subprocess.run(command, capture_output=True, text=True, timeout=90, env=env)
        (output / (name + '.log')).write_text(result.stdout + result.stderr)
        assert result.returncode == expected, (name, result.stdout, result.stderr)
        records.append({'name': name, 'exit': result.returncode,
                        'log_sha256': hashlib.sha256((result.stdout + result.stderr).encode()).hexdigest()})
        return result
    for name, script, sources, expected in cases:
        result = run(name, [sys.executable, '-B', str(root / 'gnss' / script), *map(str, sources)], expected)
        assert not result.stderr, (name, 'compiler/setup failure is not behavioral Red')
        if expected:
            assert 'FAIL' in result.stdout
    for label, sources, expected, failures in [
        ('rx-pm-red', [root.parents[1] / 'later-work/source/mhi_wwan_mbim.c', baseline / 'drivers/bus/mhi/host/pci_generic.c'], 1, 5),
        ('rx-pm-green', [current / 'drivers/net/wwan/mhi_wwan_mbim.c', current / 'drivers/bus/mhi/host/pci_generic.c'], 0, 0),
    ]:
        run(label, [sys.executable, '-B', str(root / 'rx-pm/check_rx_pm.py'), '--mbim', str(sources[0]),
                    '--pci', str(sources[1]), '--output', str(output / label)], expected)
        receipt = json.loads((output / label / 'RESULTS.json').read_text())
        assert receipt['failed'] == failures
        assert all(r['classification'] in {'pass', 'behavioral assertion'} for r in receipt['runs'])
    for label, source, expected, failures in [
        ('register-red', baseline / 'drivers/gnss/core.c', 1, 4),
        ('register-green', current / 'drivers/gnss/core.c', 0, 0),
    ]:
        run(label, [sys.executable, '-B', str(root / 'gnss-register/check_register.py'), '--source', str(source),
                    '--output', str(output / label)], expected)
        receipt = json.loads((output / label / 'RESULTS.json').read_text())
        assert receipt['failed'] == failures
        assert all(r['classification'] in {'pass', 'behavioral assertion'} for r in receipt['cases'])
    receipt = {'scope': 'Captured-function models; not kernel/DMA/VFS concurrency',
               'compiler': subprocess.check_output(['gcc', '--version'], text=True).splitlines()[0],
               'runs': records, 'all_expected': True}
    (output / 'RESULTS.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps({'runs': len(records), 'all_expected': True}))


if __name__ == '__main__':
    main()
