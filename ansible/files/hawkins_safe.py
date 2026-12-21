"""Read and write files that a kid can change, from a script that runs as root. Stdlib only.

Why: a kid owns their home folder. They can put a link, a pipe or a huge file where a root script expects
a plain file. A plain open() then reads or writes the link's target, or waits for the pipe for ever.

  read_file(path, limit, owner)   bytes of a regular file; never follows a link, never waits
  as_user(uid, gid)               with-block: file access has the user's rights, not root's

Installed by ansible/tasks/safe-files.yml in /usr/local/libexec/hawkins; used by hawkins-credits,
hawkins-guard and hawkins-dummy-display. Test: ansible/tests/test_safe_files.py
"""
import contextlib
import os
import stat


def read_file(path, limit=8 << 20, owner=None):
    """At most `limit` bytes of path. OSError when it is not a regular file, or not owned by uid `owner`."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(fd)           # the open file, not the path: the path can change after a check
        if not stat.S_ISREG(st.st_mode):
            raise OSError("not a regular file: %s" % path)
        if owner is not None and st.st_uid != owner:
            raise OSError("owned by uid %d, not %d: %s" % (st.st_uid, owner, path))
        return f.read(limit)


@contextlib.contextmanager
def as_user(uid, gid):
    """Drop to the user's rights for file access, then take root's back. Does nothing when not root (tests)."""
    if os.geteuid() != 0:
        yield
        return
    groups = os.getgroups()
    os.setgroups([])
    os.setegid(gid)
    os.seteuid(uid)
    try:
        yield
    finally:
        os.seteuid(0)
        os.setegid(0)
        os.setgroups(groups)
