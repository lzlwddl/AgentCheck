"""Bounded regular-file reads with anchored no-follow path traversal."""
import os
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
