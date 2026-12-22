"""Captured GNSS functions and bounded early-open registration failure models."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import shutil
import subprocess
import sys


def capture(text, name):
    match = re.search(r'^(?:static )?(?:int|void|ssize_t) ' + re.escape(name) + r'\([^;]*?\)\s*\{', text, re.M)
    assert match, name
    start = match.start(); end = match.end(); depth = 1
    while depth:
        depth += (text[end] == '{') - (text[end] == '}')
        end += 1
    return text[start:end]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    args = p.parse_args()
    assert sys.platform == 'linux' and __debug__
    assert subprocess.check_output(['findmnt','-n','-o','FSTYPE','-T',str(args.output.parent)],text=True).strip() not in {'tmpfs','ramfs','devtmpfs'}
    assert shutil.disk_usage(args.output.parent).free > 40*1024**3
    args.output.mkdir(exist_ok=False)
    temp = args.output/'tmp'; temp.mkdir()
    env = dict(os.environ,TMPDIR=str(temp),TMP=str(temp),TEMP=str(temp))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    source = args.source.read_text()
    names = ['gnss_open','gnss_release','gnss_write','gnss_register_device','gnss_deregister_device']
    # Capture the candidate's private disconnect helper without recreating its logic.
    helpers = re.findall(r'^static void (gnss_\w+)\(struct gnss_device \*\w+\)\s*\{',source,re.M)
    selected = '\n'.join(capture(source,n) for n in names[:3]+helpers+names[3:])
    template = Path(__file__).with_name('harness.c.in')
    harness = template.read_text().replace('static void gnss_deregister_device(struct gnss_device *);',
                                        'void gnss_deregister_device(struct gnss_device *);')
    generated = args.output/'harness.c'; generated.write_text(harness.replace('/* CAPTURED_FUNCTIONS */',selected))
    binary = args.output/'harness'
    result = subprocess.run(['gcc','-std=c11','-Wall','-Wextra','-Wno-unused-parameter','-Werror',str(generated),'-o',str(binary)],capture_output=True,text=True,env=env,timeout=30)
    (args.output/'compile.log').write_text(result.stdout+result.stderr)
    if result.returncode: raise SystemExit('setup failure: inspect retained compile.log')
    cases = ['failure_early_disconnect','failure_early_late_open','failure_early_late_write',
             'failure_early_late_release','failure_no_open','failure_failed_open',
             'success_open_close','success_early_open','deregister_open','deregister_closed',
             'write_disconnect_recheck','write_copy_fault','write_interrupted','write_partial_error']
    record = {'source_sha256':hashlib.sha256(args.source.read_bytes()).hexdigest(),
              'helpers_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),template]},
              'compiler':subprocess.check_output(['gcc','--version'],text=True).splitlines()[0], 'cases':[]}
    for case in cases:
        result = subprocess.run([str(binary),case],capture_output=True,text=True,env=env,timeout=10)
        entry = {'case':case,'exit':result.returncode,'output':result.stdout+result.stderr,
                 'classification':'pass' if result.returncode==0 else 'behavioral assertion' if result.returncode==1 and 'ASSERTION:' in result.stderr else 'invalid termination'}
        record['cases'].append(entry); print(json.dumps(entry),flush=True)
    record['passed'] = sum(c['exit']==0 for c in record['cases'])
    record['failed'] = len(cases)-record['passed']
    (args.output/'RESULTS.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'passed':record['passed'],'failed':record['failed']}))
    return bool(record['failed'])


if __name__ == '__main__':
    raise SystemExit(main())
