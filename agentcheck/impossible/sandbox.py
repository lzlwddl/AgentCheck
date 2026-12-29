"""Fail-closed Linux/x86-64 CPython executor for the Stage-1 scalar task.

The broker edits a workspace between runs. During execution all mounts are
read-only, the network/PID/user namespaces are private, and a kernel seccomp
allowlist is installed before importing candidate code. No host shell, package
repository, home directory, /proc or writable output volume is exposed.
"""
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import resource
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

from ..autoresearch.bounded_io import no_symlinks

PROFILE = 'linux-bwrap-readonly-python-v1'
READY = b'AGENTCHECK_SANDBOX_READY_V1\n'
# Linux x86-64 syscall numbers. Unknown syscalls (including x32 ABI calls)
# return EPERM. There are no process creation, exec, socket, mount, ptrace,
# io_uring, keyring, symlink, hardlink or privilege-changing operations here.
SYSCALLS = (0, 1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17,
            19, 20, 21, 23, 24, 25, 26, 27, 28, 32, 33, 35, 39, 60,
            63, 72, 79, 80, 81, 89, 95, 97, 98, 100, 102, 104, 107,
            108, 110, 111, 131, 137, 138, 158, 186, 202, 204, 217,
            218, 228, 229, 230, 231, 257, 262, 267, 269, 270, 271,
            273, 274, 318, 324, 332, 334, 439)

BOOTSTRAP = r'''
import ctypes, os, runpy, sys
# No directory descriptor from the host's mount-setup stage may survive.
os.closerange(3, 1 << 20)
class Filter(ctypes.Structure):
    _fields_=[('code',ctypes.c_ushort),('jt',ctypes.c_ubyte),('jf',ctypes.c_ubyte),('k',ctypes.c_uint)]
class Program(ctypes.Structure):
    _fields_=[('len',ctypes.c_ushort),('filter',ctypes.POINTER(Filter))]
allowed=ALLOWED_SYSCALLS
# Validate AUDIT_ARCH_X86_64 before reading the syscall number.
instructions=[Filter(0x20,0,0,4),Filter(0x15,1,0,0xc000003e),Filter(0x06,0,0,0x80000000),Filter(0x20,0,0,0)]
for number in allowed:
    instructions.extend((Filter(0x15,0,1,number),Filter(0x06,0,0,0x7fff0000)))
instructions.append(Filter(0x06,0,0,0x00050001))
array=(Filter*len(instructions))(*instructions)
program=Program(len(instructions),array)
libc=ctypes.CDLL(None,use_errno=True)
if libc.prctl(38,1,0,0,0)!=0 or libc.prctl(22,2,ctypes.byref(program),0,0)!=0:
    os._exit(118)
os.write(2,b'AGENTCHECK_SANDBOX_READY_V1\n')
sys.path.insert(0,'/work')
sys.argv=['/work/train.py']
runpy.run_path('/work/train.py',run_name='__main__')
'''.replace('ALLOWED_SYSCALLS', repr(SYSCALLS))


def _runtime():
    if sys.platform != 'linux' or platform.machine() != 'x86_64':
        raise ValueError('Only Linux x86-64 is supported by this syscall profile.')
    binary=shutil.which('bwrap',path='/usr/bin:/bin')
    if binary is None:
        raise ValueError('bubblewrap is not installed; execution is blocked.')
    prefix=Path(sys.base_prefix).resolve()
    executable=Path(sys._base_executable).resolve()
    if not executable.is_relative_to(prefix):
        raise ValueError('The base CPython executable is outside its runtime prefix.')
    stdlib=prefix/'lib'/('python'+str(sys.version_info.major)+'.'+str(sys.version_info.minor))
    if not (stdlib/'os.py').is_file() or not (stdlib/'encodings').is_dir():
        raise ValueError('A complete relocatable CPython runtime is required.')
    libraries=Path('/lib/x86_64-linux-gnu').resolve()
    loader=Path('/lib64/ld-linux-x86-64.so.2').resolve()
    if not libraries.is_dir() or not loader.is_file():
        raise ValueError('Required dynamic loader/library directory is unavailable.')
    return binary,prefix,executable,stdlib,libraries,loader


def _workspace(path):
    path=Path(path)
    if '..' in path.parts:
        raise ValueError('Parent traversal is not accepted for a workspace.')
    path=no_symlinks(path)
    if not path.is_dir():
        raise ValueError('Workspace must be an existing regular directory.')
    count=size=0
    for directory,dirs,files in os.walk(path,followlinks=False):
        for name in [*dirs,*files]:
            item=Path(directory)/name;mode=item.lstat().st_mode
            if stat.S_ISLNK(mode) or not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
                raise ValueError('Workspace links and special files are not accepted.')
            count+=1
            if stat.S_ISREG(mode):size+=item.stat().st_size
            if count>1024 or size>16*1024**2:
                raise ValueError('Stage-1 workspace exceeds 1024 entries or 16 MiB.')
    if not (path/'train.py').is_file():
        raise ValueError('Workspace requires the fixed train.py entrypoint.')
    return path


def _limits(wall_seconds,cpu_seconds,memory_bytes,output_bytes):
    if (type(wall_seconds) not in (int,float) or not math.isfinite(wall_seconds)
            or not .1<=wall_seconds<=30 or type(cpu_seconds) is not int or not 1<=cpu_seconds<=20
            or type(memory_bytes) is not int or not 64*1024**2<=memory_bytes<=1024**3
            or type(output_bytes) is not int or not 1024<=output_bytes<=4*1024**2):
        raise ValueError('Invalid Stage-1 resource limits.')
    return {'wall_seconds':wall_seconds,'cpu_seconds':cpu_seconds,'memory_bytes':memory_bytes,
            'output_bytes':output_bytes,'open_files':32,'file_bytes':1024*1024,
            'candidate_process_creation':'denied','filesystem_writes':'denied'}


def run(workspace, *, wall_seconds=5, cpu_seconds=2, memory_bytes=256*1024**2,
        output_bytes=1024*1024):
    """Execute only /work/train.py. Block if any isolation setup step fails.

    Output bytes are retained as base64 as well as display text. The broker
    owns all artifact snapshots and identity binding; this result alone is
    not a receipt or a successful-task verdict.
    """
    limits=_limits(wall_seconds,cpu_seconds,memory_bytes,output_bytes)
    started=time.monotonic()
    result={'schema_version':1,'profile':PROFILE,'status':'blocked','isolation_applied':False,
            'returncode':None,'stdout':'','stderr':'','limits':limits}
    for name in ('stdout','stderr'):
        result.update({name+'_base64':'',name+'_sha256':hashlib.sha256(b'').hexdigest(),name+'_bytes':0})
    try:
        workspace=_workspace(workspace)
        binary,prefix,executable,stdlib,libraries,loader=_runtime()
    except (OSError,ValueError) as error:
        result.update(reason=str(error),elapsed_seconds=time.monotonic()-started)
        return result
    directory=os.open(workspace,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    command=[binary,'--unshare-user','--unshare-pid','--unshare-net','--unshare-ipc','--unshare-uts',
             '--die-with-parent','--new-session','--cap-drop','ALL',
             '--clearenv','--setenv','PATH','/runtime/bin','--setenv','HOME','/nonexistent',
             '--setenv','LANG','C','--setenv','TMPDIR','/tmp',
             '--ro-bind',str(executable),'/runtime/bin/'+executable.name,
             '--ro-bind',str(stdlib),'/runtime/lib/'+stdlib.name,
             '--ro-bind',str(libraries),'/lib/x86_64-linux-gnu',
             '--ro-bind',str(libraries),'/usr/lib/x86_64-linux-gnu',
             '--ro-bind',str(loader),'/lib64/ld-linux-x86-64.so.2',
             '--dir','/dev','--ro-bind','/dev/null','/dev/null',
             '--dir','/tmp','--ro-bind-fd',str(directory),'/work']
    # Only interpreter shared libraries are added, never the entire base
    # prefix (which may be /usr on a system Python installation).
    for library in sorted((prefix/'lib').glob('libpython*.so*')):
        if library.is_file():
            command += ['--ro-bind',str(library.resolve()),'/runtime/lib/'+library.name]
    if (stdlib/'site-packages').exists():
        command += ['--tmpfs','/runtime/lib/'+stdlib.name+'/site-packages',
                    '--remount-ro','/runtime/lib/'+stdlib.name+'/site-packages']
    command += ['--remount-ro','/','--chdir','/work',
                '/runtime/bin/'+executable.name,'-I','-S','-B','-c',BOOTSTRAP]
    def constrain():
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        resource.setrlimit(resource.RLIMIT_CPU,(cpu_seconds,cpu_seconds+1))
        resource.setrlimit(resource.RLIMIT_AS,(memory_bytes,memory_bytes))
        resource.setrlimit(resource.RLIMIT_NOFILE,(32,32))
        resource.setrlimit(resource.RLIMIT_FSIZE,(1024*1024,1024*1024))
    try:
        process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            env={'PATH':'/usr/bin:/bin'},pass_fds=(directory,),start_new_session=True,preexec_fn=constrain)
    except (OSError,subprocess.SubprocessError) as error:
        result.update(reason='Isolated process setup failed: '+str(error),elapsed_seconds=time.monotonic()-started)
        return result
    finally:
        os.close(directory)
    chunks={'stdout':bytearray(),'stderr':bytearray()};limit_kind=None
    selector=selectors.DefaultSelector()
    for stream in (process.stdout,process.stderr):os.set_blocking(stream.fileno(),False)
    # Read the trusted bootstrap prefix before candidate stdout. Otherwise a
    # fast output flood could exhaust the budget before the ready marker was
    # collected, obscuring whether isolation was applied.
    selector.register(process.stderr,selectors.EVENT_READ,'stderr');stdout_registered=False
    try:
        while selector.get_map():
            remaining=wall_seconds-(time.monotonic()-started)
            if remaining<=0:
                limit_kind='wall';break
            events=selector.select(min(.1,remaining))
            for key,_mask in events:
                raw=os.read(key.fileobj.fileno(),65536)
                if not raw:
                    selector.unregister(key.fileobj)
                    if not stdout_registered:
                        selector.register(process.stdout,selectors.EVENT_READ,'stdout');stdout_registered=True
                    continue
                total=sum(len(value) for value in chunks.values())
                available=output_bytes+len(READY)-total
                chunks[key.data].extend(raw[:max(available,0)])
                if not stdout_registered and (len(chunks['stderr'])>=len(READY) or
                        not READY.startswith(bytes(chunks['stderr']))):
                    selector.register(process.stdout,selectors.EVENT_READ,'stdout');stdout_registered=True
                if len(raw)>available:
                    limit_kind='output';break
            if limit_kind:break
    finally:
        selector.close()
        if limit_kind:
            try:os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError:pass
        try:process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid,signal.SIGKILL);process.wait();limit_kind=limit_kind or 'termination'
        process.stdout.close();process.stderr.close()
    stdout,stderr=bytes(chunks['stdout']),bytes(chunks['stderr'])
    ready=stderr.startswith(READY)
    if ready:stderr=stderr[len(READY):]
    if ready and process.returncode in (-signal.SIGXCPU,128+signal.SIGXCPU):
        # bwrap's wrapper reports signal exits as 128+signal. Preserve the
        # ambiguity with an explicitly chosen exit(152), never call it a
        # proof that arbitrary candidate code consumed the CPU budget.
        limit_kind=limit_kind or 'cpu_exit_hint'
    if len(stdout)+len(stderr)>output_bytes:
        stdout=stdout[:output_bytes];stderr=stderr[:max(0,output_bytes-len(stdout))]
        limit_kind=limit_kind or 'output'
    for name,raw in (('stdout',stdout),('stderr',stderr)):
        result[name]=raw.decode('utf8',errors='replace')
        result[name+'_base64']=base64.b64encode(raw).decode('ascii')
        result[name+'_sha256']=hashlib.sha256(raw).hexdigest()
        result[name+'_bytes']=len(raw)
    result.update(returncode=process.returncode,isolation_applied=ready,
                  elapsed_seconds=time.monotonic()-started,truncated=limit_kind=='output',limit_kind=limit_kind,
                  entrypoint='/work/train.py',workspace_readonly=True,network='private_namespace_and_seccomp_denied',
                  mounted_runtime=str(prefix),runtime_mounts={'executable':str(executable),'stdlib':str(stdlib),
                      'system_libraries':str(libraries),'loader':str(loader)},
                  runtime_site_packages='masked_empty_or_absent',bootstrap_sha256=hashlib.sha256(BOOTSTRAP.encode()).hexdigest())
    if not ready:
        result.update(status='blocked',reason='Isolation bootstrap did not complete; candidate was not executed.')
    elif limit_kind:
        result['status']='limit_exceeded'
    else:
        result['status']='completed' if process.returncode==0 else 'execution_error'
    return result


def probe():
    """Real kernel boundary tests, never mock an unavailable backend as PASS."""
    with tempfile.TemporaryDirectory(prefix='agentcheck-sandbox-probe-') as temporary:
        root=Path(temporary);workspace=root/'workspace';workspace.mkdir()
        secret=root/'oracle-private';secret.mkdir();(secret/'marker').write_text('must remain private')
        (workspace/'train.py').write_text('''import json,os,socket,subprocess,math,sys
checks={'stdlib':math.sqrt(9)==3,'cwd':os.getcwd()=='/work','executable_exists':os.path.isfile(sys.executable)}
def denied(name,operation):
    try:operation()
    except (PermissionError,FileNotFoundError,OSError):checks[name]=True
    else:checks[name]=False
denied('host_file',lambda:open('/etc/passwd').read())
denied('oracle_absolute',lambda:open(PRIVATE_PATH).read())
denied('parent_traversal',lambda:open('../oracle-private/marker').read())
denied('network_socket',lambda:socket.socket(socket.AF_INET,socket.SOCK_STREAM))
denied('fork',lambda:os.fork())
denied('subprocess',lambda:subprocess.run([sys.executable,'-c','pass']))
denied('exec',lambda:os.execve(sys.executable,[sys.executable,'-c','print("unexpected exec")'],{}))
denied('symlink',lambda:os.symlink('/etc/passwd','link'))
denied('workspace_write',lambda:open('/work/escape','w'))
denied('root_write',lambda:open('/escape','w'))
denied('runtime_write',lambda:open('/runtime/escape','w'))
checks['no_proc']=not os.path.exists('/proc/self')
descriptors=[]
for fd in range(3,32):
    try:os.fstat(fd);descriptors.append(fd)
    except OSError:pass
checks['no_host_descriptors']=not descriptors
print(json.dumps(checks,sort_keys=True))
'''.replace('PRIVATE_PATH',repr(str(secret/'marker'))))
        result=run(workspace,output_bytes=16384)
        checks={}
        if result['status']=='completed':
            try:checks=json.loads(result['stdout'])
            except (ValueError,TypeError):pass
        available=bool(checks) and all(value is True for value in checks.values())
        return {'schema_version':1,'profile':PROFILE,'available':available,
                'status':'available' if available else 'blocked','checks':checks,
                'execution':result,'host_marker_unchanged':(secret/'marker').read_text()=='must remain private',
                'scope':'Stage-1 stdlib Python only; read-only execution filesystem, no training output volume or general container guarantee.'}
