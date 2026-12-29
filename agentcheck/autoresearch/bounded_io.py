"""Bounded regular-file reads with anchored no-follow path traversal."""
import os
import hashlib
from pathlib import Path
import stat


def _no_symlinks(path):
    path = Path(os.path.abspath(path))
    for current in (path, *path.parents):
        try:
            if current.is_symlink():
                raise ValueError('Refusing symlink input component; use an explicit regular directory copy.')
        except OSError as exc:
            raise ValueError('Cannot inspect input path; use a readable regular directory.') from exc
    return path



def _read_regular(path, maximum):
    _no_symlinks(path)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    # Anchor every component with openat+O_NOFOLLOW, including ancestors, so a
    # concurrent parent-directory swap cannot redirect reads through a symlink.
    absolute = Path(os.path.abspath(path))
    parent = os.open(absolute.anchor, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
    try:
        for part in absolute.parts[1:-1]:
            next_parent = os.open(part, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0) | getattr(os, 'O_NOFOLLOW', 0), dir_fd=parent)
            os.close(parent)
            parent = next_parent
        fd = os.open(absolute.name, flags, dir_fd=parent)
    finally:
        os.close(parent)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError('Input must be a regular file; export a plain results.tsv copy.')
        if before.st_size > maximum:
            raise ValueError('Input exceeds the resource bound; export a smaller sanitized copy to a new directory.')
        chunks, total = [], 0
        while True:
            chunk = os.read(fd, min(65536, maximum + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            if total > maximum:
                raise ValueError('Input grew beyond the resource bound; retry against an immutable copy.')
        after = os.fstat(fd)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
            raise ValueError('Input changed during reading; retry against an immutable copy.')
        return b''.join(chunks)
    finally:
        os.close(fd)



no_symlinks = _no_symlinks
read_regular = _read_regular


def hash_regular(path, maximum, check_deadline):
    """Stream a regular file through anchored no-follow descriptors."""
    path = _no_symlinks(path)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    parent = os.open(path.anchor, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
    try:
        for part in path.parts[1:-1]:
            next_parent = os.open(part, flags | getattr(os, 'O_DIRECTORY', 0), dir_fd=parent)
            os.close(parent)
            parent = next_parent
        fd = os.open(path.name, flags, dir_fd=parent)
    finally:
        os.close(parent)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size > maximum:
            raise ValueError('复评文件不是普通文件或超过剩余读取预算。')
        digest, total = hashlib.sha256(), 0
        while True:
            check_deadline()
            chunk = os.read(fd, min(1024 * 1024, maximum + 1 - total))
            if not chunk:
                break
            total += len(chunk)
            if total > maximum:
                raise ValueError('复评文件读取期间超出预算。')
            digest.update(chunk)
        after = os.fstat(fd)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError('复评文件在读取期间发生变化；请使用不可变副本。')
        return digest.hexdigest(), total
    finally:
        os.close(fd)
