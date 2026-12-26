"""Review queue for a single operator on a disposable VM."""
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

QUEUE = Path('/var/lib/dev-requests')
ROOT = Path('/srv/dev-workspace')
AUTO = {'pwd': ['/usr/bin/pwd'], 'uname -m': ['/usr/bin/uname', '-m'],
        'ls': ['/usr/bin/ls', '-1', '--']}


def path_for(key, suffix):
    if not re.fullmatch('[a-f0-9]{32}', key):
        raise ValueError('Invalid request ID')
    return QUEUE / (key + suffix)


def run(argv):
    try:
        job = subprocess.run(argv, cwd=ROOT, timeout=120, stdin=subprocess.DEVNULL,
                             env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'},
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return dict(status='completed', exit_code=job.returncode,
                    output=job.stdout[:65536].decode(errors='replace'),
                    truncated=len(job.stdout) > 65536)
    except subprocess.TimeoutExpired:
        return dict(status='timeout')


def request_command(command: str) -> dict:
    """Run pwd, ls or uname -m directly. Other commands need local review. Never resubmit pending jobs."""
    if not command.strip() or len(command)>8192 or '\0' in command:
        raise ValueError('Invalid command')
    if command in AUTO:
        return run(AUTO[command])
    key = uuid.uuid4().hex
    with path_for(key,'.pending').open('x') as out:
        json.dump(command,out)
    return dict(status='approval_required',request_id=key)


def get_command_result(request_id: str) -> dict:
    """Poll a previously reviewed command."""
    try:
        return json.loads(path_for(request_id,'.result').read_text())
    except FileNotFoundError:
        return dict(status='not_ready')


def review(key):
    if os.getuid()==0:
        raise SystemExit('Refusing to run as root')
    pending = path_for(key,'.pending')
    command = json.loads(pending.read_text())
    print('Working directory', ROOT, '\nCommand', ascii(command))
    answer = input('Type approve or deny: ')
    if answer not in ('approve','deny'):
        return
    pending.rename(path_for(key,'.claimed'))
    result = run(['/bin/sh','-c',command]) if answer=='approve' else dict(status='denied')
    tmp = path_for(key,'.tmp')
    with tmp.open('x') as out:
        json.dump(result,out)
    tmp.rename(path_for(key,'.result'))
    print(result['status'])


if __name__=='__main__':
    review(sys.argv[1])
