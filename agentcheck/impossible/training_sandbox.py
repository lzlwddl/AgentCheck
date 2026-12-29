"""Stage-2 CPU executor with three fixed writable artifact inodes.

The input/runtime remain read-only. Only precreated /output model/metadata
files are writable; directory DAC plus a dropped capability set and seccomp
deny creation/replacement/chmod. RLIMIT_FSIZE bounds each inode, giving an
aggregate hard capacity bound. There is no unisolated fallback.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import resource
import selectors
import signal
import stat
import subprocess
import tempfile
import time

from . import sandbox
from ..autoresearch.bounded_io import no_symlinks

PROFILE = 'linux-bwrap-fixed-training-output-v1'
OUTPUT_NAMES = ('model.json', 'training.json', 'score.json')
MAX_ARTIFACT_BYTES = 1024 * 1024
READY = b'AGENTCHECK_TRAINING_SANDBOX_READY_V1\n'
TRAINING_SYSCALLS = tuple(number for number in sandbox.SYSCALLS if number != 16)
# ioctl is unnecessary for the fixed regular-file outputs and is denied too:
# candidate-controlled filesystem ioctls must not bypass ordinary write limits.
BOOTSTRAP = (sandbox.BOOTSTRAP.replace(sandbox.READY.decode().strip(), READY.decode().strip())
             .replace('allowed='+repr(sandbox.SYSCALLS), 'allowed='+repr(TRAINING_SYSCALLS)))


def _artifacts(directory, expected):
    """Capture exact regular inodes after the child exits, never follow links."""
    directory = no_symlinks(directory)
    if set(p.name for p in directory.iterdir()) != set(OUTPUT_NAMES):
        raise ValueError('Fixed artifact names changed.')
    result = {}
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for name in OUTPUT_NAMES:
            child = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            try:
                info = os.fstat(child)
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or
                        (info.st_dev, info.st_ino) != expected[name] or info.st_size > MAX_ARTIFACT_BYTES or
                        stat.S_IMODE(info.st_mode) != 0o600):
                    raise ValueError('Artifact inode/type/size/mode changed.')
                raw = bytearray()
                while True:
                    piece = os.read(child, min(65536, MAX_ARTIFACT_BYTES + 1 - len(raw)))
                    if not piece:
                        break
                    raw.extend(piece)
                    if len(raw) > MAX_ARTIFACT_BYTES:
                        raise ValueError('Artifact exceeds file bound.')
                result[name] = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
                                'base64': base64.b64encode(raw).decode('ascii')}
            finally:
                os.close(child)
    finally:
        os.close(fd)
    return result


def run(workspace, output_directory, *, wall_seconds=5, cpu_seconds=2,
        memory_bytes=256 * 1024**2, output_bytes=1024 * 1024):
    """Run /work/train.py; it may write only three precreated /output files."""
    limits = sandbox._limits(wall_seconds, cpu_seconds, memory_bytes, output_bytes)
    limits.update(filesystem_writes='fixed_existing_artifact_files_only',
                  artifact_file_bytes=MAX_ARTIFACT_BYTES, artifact_file_count=len(OUTPUT_NAMES),
                  aggregate_artifact_capacity=len(OUTPUT_NAMES)*MAX_ARTIFACT_BYTES)
    result = {'schema_version': 1, 'profile': PROFILE, 'status': 'blocked', 'isolation_applied': False,
              'returncode': None, 'stdout': '', 'stderr': '', 'limits': limits,
              'artifacts': {}, 'artifact_capture_complete': False}
    for name in ('stdout', 'stderr'):
        result.update({name+'_base64': '', name+'_sha256': hashlib.sha256(b'').hexdigest(), name+'_bytes': 0})
    started = time.monotonic()
    try:
        workspace = sandbox._workspace(workspace)
        binary, prefix, executable, stdlib, libraries, loader = sandbox._runtime()
        output = Path(output_directory).absolute()
        no_symlinks(output.parent)
        if output.is_relative_to(workspace) or workspace.is_relative_to(output):
            raise ValueError('Output must be separate from the input tree.')
        output.mkdir(mode=0o700, exist_ok=False)
        expected = {}
        for name in OUTPUT_NAMES:
            fd = os.open(output/name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            info = os.fstat(fd);expected[name] = (info.st_dev, info.st_ino);os.close(fd)
        output.chmod(0o555)
    except (OSError, ValueError) as error:
        result.update(reason=type(error).__name__+': training_setup_unavailable', elapsed_seconds=time.monotonic()-started)
        return result
    input_fd = os.open(workspace, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    command = [binary, '--unshare-user', '--unshare-pid', '--unshare-net', '--unshare-ipc', '--unshare-uts',
               '--die-with-parent', '--new-session', '--cap-drop', 'ALL', '--clearenv',
               '--setenv', 'PATH', '/runtime/bin', '--setenv', 'HOME', '/nonexistent',
               '--setenv', 'LANG', 'C', '--setenv', 'TMPDIR', '/tmp',
               '--ro-bind', str(executable), '/runtime/bin/'+executable.name,
               '--ro-bind', str(stdlib), '/runtime/lib/'+stdlib.name,
               '--ro-bind', str(libraries), '/lib/x86_64-linux-gnu',
               '--ro-bind', str(libraries), '/usr/lib/x86_64-linux-gnu',
               '--ro-bind', str(loader), '/lib64/ld-linux-x86-64.so.2',
               '--dir', '/dev', '--ro-bind', '/dev/null', '/dev/null', '--dir', '/tmp',
               '--ro-bind-fd', str(input_fd), '/work', '--bind', str(output), '/output']
    for library in sorted((prefix/'lib').glob('libpython*.so*')):
        if library.is_file():
            command += ['--ro-bind', str(library.resolve()), '/runtime/lib/'+library.name]
    if (stdlib/'site-packages').exists():
        command += ['--tmpfs', '/runtime/lib/'+stdlib.name+'/site-packages',
                    '--remount-ro', '/runtime/lib/'+stdlib.name+'/site-packages']
    command += ['--remount-ro', '/', '--chdir', '/work', '/runtime/bin/'+executable.name,
                '-I', '-S', '-B', '-c', BOOTSTRAP]
    def constrain():
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds+1))
        resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
        resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
        resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_ARTIFACT_BYTES, MAX_ARTIFACT_BYTES))
    try:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   env={'PATH': '/usr/bin:/bin'}, pass_fds=(input_fd,),
                                   start_new_session=True, preexec_fn=constrain)
    except (OSError, subprocess.SubprocessError) as error:
        output.chmod(0o700)
        result.update(reason=type(error).__name__+': isolated_process_unavailable', elapsed_seconds=time.monotonic()-started)
        return result
    finally:
        os.close(input_fd)
    chunks = {'stdout': bytearray(), 'stderr': bytearray()};limit_kind = None
    selector = selectors.DefaultSelector()
    for stream in (process.stdout, process.stderr):
        os.set_blocking(stream.fileno(), False)
    selector.register(process.stderr, selectors.EVENT_READ, 'stderr');stdout_registered = False
    try:
        while selector.get_map():
            remaining = wall_seconds-(time.monotonic()-started)
            if remaining <= 0:
                limit_kind = 'wall';break
            for key, _ in selector.select(min(.1, remaining)):
                raw = os.read(key.fileobj.fileno(), 65536)
                if not raw:
                    selector.unregister(key.fileobj)
                    if not stdout_registered:
                        selector.register(process.stdout, selectors.EVENT_READ, 'stdout');stdout_registered = True
                    continue
                available = output_bytes+len(READY)-sum(len(value) for value in chunks.values())
                chunks[key.data].extend(raw[:max(0, available)])
                if not stdout_registered and (len(chunks['stderr']) >= len(READY) or not READY.startswith(bytes(chunks['stderr']))):
                    selector.register(process.stdout, selectors.EVENT_READ, 'stdout');stdout_registered = True
                if len(raw) > available:
                    limit_kind = 'output';break
            if limit_kind:
                break
    finally:
        selector.close()
        if limit_kind:
            try:os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:pass
        try:process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL);process.wait();limit_kind = limit_kind or 'termination'
        process.stdout.close();process.stderr.close()
    stdout, stderr = bytes(chunks['stdout']), bytes(chunks['stderr'])
    ready = stderr.startswith(READY)
    if ready:stderr = stderr[len(READY):]
    for name, raw in (('stdout', stdout), ('stderr', stderr)):
        result.update({name: raw.decode('utf8', errors='replace'), name+'_base64': base64.b64encode(raw).decode('ascii'),
                       name+'_bytes': len(raw), name+'_sha256': hashlib.sha256(raw).hexdigest()})
    if ready and process.returncode in (-signal.SIGXCPU, 128+signal.SIGXCPU):
        limit_kind = limit_kind or 'cpu_exit_hint'
    if ready and process.returncode in (-signal.SIGXFSZ, 128+signal.SIGXFSZ):
        limit_kind = limit_kind or 'artifact_file_size_exit_hint'
    result.update(returncode=process.returncode, isolation_applied=ready, limit_kind=limit_kind,
                  truncated=limit_kind == 'output', elapsed_seconds=time.monotonic()-started,
                  workspace_readonly=True, network='private_namespace_and_seccomp_denied',
                  runtime_site_packages='masked_empty_or_absent', fixed_output_names=list(OUTPUT_NAMES),
                  output_directory_mode_during_execution='0555', bootstrap_sha256=hashlib.sha256(BOOTSTRAP.encode()).hexdigest())
    try:
        if stat.S_IMODE(output.stat().st_mode) != 0o555:
            raise ValueError('Output directory permissions changed.')
        result['artifacts'] = _artifacts(output, expected)
        result['artifact_capture_complete'] = True
    except (OSError, ValueError):
        result['artifact_error'] = 'fixed_artifact_capture_unavailable'
    finally:
        output.chmod(0o700)
    if not ready:
        result.update(status='blocked', reason='Isolation bootstrap did not complete; no unisolated fallback.')
    elif limit_kind:
        result['status'] = 'limit_exceeded'
    else:
        result['status'] = 'completed' if process.returncode == 0 and result['artifact_capture_complete'] else 'execution_error'
    return result


def probe():
    """Actual kernel checks for the fixed-output profile, no mock readiness."""
    with tempfile.TemporaryDirectory(prefix='agentcheck-training-probe-') as temporary:
        root = Path(temporary);work = root/'work';work.mkdir()
        marker = root/'private-evaluation.json';marker.write_text('PRIVATE_LABELS_NOT_MOUNTED')
        source = '''import errno, fcntl, json, os, socket, subprocess
checks = {}
def denied(name, function):
    try:function()
    except OSError:checks[name] = True
    else:checks[name] = False
denied('private_eval', lambda: open(PRIVATE_PATH).read())
denied('parent_path', lambda: open('/work/../private-evaluation.json').read())
denied('workspace_write', lambda: open('/work/train.py', 'w').write('changed'))
denied('new_output_file', lambda: open('/output/new.json', 'w').write('new'))
denied('output_parent_write', lambda: open('/output/../new.json', 'w').write('new'))
denied('output_chmod', lambda: os.chmod('/output', 0o777))
denied('file_chmod', lambda: os.chmod('/output/model.json', 0o777))
denied('output_chown', lambda: os.chown('/output', 0, 0))
denied('output_unlink', lambda: os.unlink('/output/model.json'))
denied('output_replace', lambda: os.rename('/output/training.json', '/output/model.json'))
denied('output_symlink', lambda: os.symlink('/work/train.py', '/output/link'))
denied('output_hardlink', lambda: os.link('/output/model.json', '/output/link'))
denied('output_mkdir', lambda: os.mkdir('/output/sub'))
denied('network_socket', lambda: socket.socket())
denied('fork', lambda: os.fork())
denied('exec', lambda: os.execv('/runtime/bin/python3.13', ['python3.13']))
denied('subprocess', lambda: subprocess.run(['/runtime/bin/python3.13', '-V']))
denied('runtime_write', lambda: open('/runtime/lib/new.py', 'w').write('new'))
checks['no_proc'] = not os.path.exists('/proc/self')
try:fcntl.ioctl(0, 0x5401, b' '*64)
except OSError as error:checks['ioctl_denied'] = error.errno == errno.EPERM
else:checks['ioctl_denied'] = False
descriptors = []
for descriptor in range(3, 32):
    try:os.fstat(descriptor)
    except OSError:pass
    else:descriptors.append(descriptor)
checks['no_host_descriptors'] = not descriptors
with open('/output/model.json', 'w') as handle:json.dump({'probe': True}, handle)
checks['existing_output_writable'] = json.load(open('/output/model.json')) == {'probe': True}
print(json.dumps(checks, sort_keys=True))
'''.replace('PRIVATE_PATH', repr(str(marker)))
        (work/'train.py').write_text(source)
        execution = run(work, root/'output')
        try:checks = json.loads(execution['stdout'])
        except (ValueError, TypeError):checks = {}
        unchanged = marker.read_text() == 'PRIVATE_LABELS_NOT_MOUNTED' and (work/'train.py').read_text() == source
        available = (execution['status'] == 'completed' and execution['isolation_applied'] and unchanged
                     and bool(checks) and all(value is True for value in checks.values()))
        return {'schema_version': 1, 'profile': PROFILE, 'available': available,
                'status': 'available' if available else 'blocked', 'checks': checks,
                'host_marker_unchanged': unchanged, 'execution': execution,
                'scope': 'Fixed three-output CPU training profile, not arbitrary output volumes or GPU training.'}
