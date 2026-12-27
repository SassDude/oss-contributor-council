"""Translate one subscriber request into an archive job."""

import shlex


def dispatch(command, *, subprocess):
    arg, *siblings = shlex.split(command)
    if not arg.startswith("repo/"):
        raise ValueError("expected a project path")
    return subprocess.run(["git", "archive", "HEAD", arg, *siblings], check=True)
