"""Start SmartSched, isolating the solver on a supported Python when necessary."""
import argparse
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path


def supported():
    return (sys.implementation.name == 'cpython' and sys.maxsize > 2**32
            and (3, 10) <= sys.version_info[:2] <= (3, 14)
            and not sysconfig.get_config_var('Py_GIL_DISABLED'))


def compatible_launch():
    script = Path(__file__).resolve()
    if '--managed-runtime' in sys.argv:
        sys.exit('A standard 64-bit CPython 3.10 through 3.14 is required.')
    uv = shutil.which('uv')
    command = [uv] if uv else [sys.executable, '-m', 'uv']
    if not uv and subprocess.call(command + ['--version'], stderr=subprocess.DEVNULL):
        sys.exit('Install uv with "python -m pip install uv" and retry, or use SmartSched.exe.')
    print('Using isolated Python 3.14 for OR-Tools. First setup requires internet.', flush=True)
    return subprocess.call(command + ['run', '--no-project', '--python', '3.14',
                                      '--with-requirements', str(script.with_name('requirements.lock')),
                                      'python', str(script), '--managed-runtime', *sys.argv[1:]])


if __name__ == '__main__':
    if not supported():
        sys.exit(compatible_launch())
    parser = argparse.ArgumentParser(description='SmartSched university timetable planner')
    parser.add_argument('--managed-runtime', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', default=8000, type=int)
    parser.add_argument('--reload', action='store_true', help='Reload after Python source changes')
    args = parser.parse_args()
    import uvicorn
    print('SmartSched running on Python', sys.version.split()[0], flush=True)
    uvicorn.run('app.main:app', host=args.host, port=args.port, reload=args.reload)
