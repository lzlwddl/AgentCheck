"""Read before writing; keep all reports outside the analyzed input tree."""
from datetime import datetime,timezone
import os
from pathlib import Path
import stat
import uuid

from ..io import seal


def _absolute(path):
    path=Path(path).expanduser()
    if '..' in path.parts:
        raise ValueError('拒绝包含 .. 的路径；请使用直接目录路径')
    return Path(os.path.abspath(path))


def _check_components(path):
    current=Path(path.anchor)
    for part in path.parts[1:]:
        current=current/part
        try:mode=current.lstat().st_mode
        except FileNotFoundError:continue
        if stat.S_ISLNK(mode):
            raise ValueError('拒绝符号链接路径：'+str(current))


def input_directory(path):
    root=_absolute(path);_check_components(root)
    if not root.is_dir():raise ValueError('输入目录不存在或不可读：'+str(root))
    return root


def _output_path(out,source,action):
    if out is None:
        configured=os.environ.get('XDG_DATA_HOME')
        if configured and not Path(configured).is_absolute():
            raise ValueError('XDG_DATA_HOME 必须是绝对路径')
        data=Path(configured) if configured else Path.home()/'.local/share'
        name=action+'-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:12]
        out=data/'agentcheck/autoresearch'/name
    path=_absolute(out);_check_components(path)
    if source is not None and path.is_relative_to(source):
        raise ValueError('输出必须位于被分析目录外；不能将报告写进输入工作区')
    if path.exists():raise ValueError('输出目录已存在；请换一个新目录：'+str(path))
    return path


def _new_directory(path):
    """Create exclusive directories without following symlink parents on POSIX."""
    if os.name=='posix' and hasattr(os,'O_NOFOLLOW'):
        flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
        fd=os.open(path.anchor,flags)
        try:
            for part in path.parts[1:-1]:
                try:child=os.open(part,flags,dir_fd=fd)
                except FileNotFoundError:
                    try:os.mkdir(part,0o700,dir_fd=fd)
                    except FileExistsError:pass
                    child=os.open(part,flags,dir_fd=fd)
                os.close(fd);fd=child
            os.mkdir(path.name,0o700,dir_fd=fd)
        finally:os.close(fd)
    else:
        _check_components(path)
        path.parent.mkdir(parents=True,exist_ok=True)
        _check_components(path)
        path.mkdir(mode=0o700,exist_ok=False)
    _check_components(path)


def review(directory='.',out=None,*,comparison='previous-best',pair=None,simulation=False,
           full=False,git_seconds=None,max_git_records=None,max_git_commands=None,progress=None,
           reevaluation=None,reevaluation_max_bytes=None):
    from .history import load_history
    from .analysis import analyze_history
    from .report import write_report
    source=input_directory(directory)
    destination=_output_path(out,source,'review')
    # Missing inputs never leave an empty report or mutate the source directory.
    analysis=analyze_history(load_history(source,comparison=comparison,pair=pair,full=full,
        git_seconds=git_seconds,max_git_records=max_git_records,max_git_commands=max_git_commands,progress=progress))
    from .reevaluation import make_plan, import_results, DEFAULT_BYTES
    analysis['reevaluation_plan']=make_plan(analysis)
    if reevaluation is not None:
        import_results(analysis,reevaluation,maximum_bytes=DEFAULT_BYTES if reevaluation_max_bytes is None else reevaluation_max_bytes)
    elif reevaluation_max_bytes is not None:
        raise ValueError('--reevaluation-max-bytes 需要同时提供 --reevaluation。')
    _new_directory(destination)
    write_report(destination,analysis,simulation=simulation)
    _check_components(destination);seal(destination)
    return {'out':destination,'analysis':analysis}


def demo(out=None):
    from .demo import build_demo
    from .report import write_report
    destination=_output_path(out,None,'demo')
    _new_directory(destination)
    analysis=build_demo(destination)
    write_report(destination,analysis)
    _check_components(destination);seal(destination)
    return {'out':destination,'analysis':analysis}
