#!/usr/bin/env python3
"""Shared, portable git helpers for the wiki publish workflow."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

logger = logging.getLogger("wiki.git")
REPO_ROOT = Path(__file__).resolve().parent.parent


class GitError(RuntimeError):
    """Raised when a git command fails or a repository precondition is unmet."""


def _detail(result: subprocess.CompletedProcess[str]) -> str:
    return (result.stderr or result.stdout or "").strip()


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    cmd = ["git", "-C", str(REPO_ROOT), *args]
    logger.debug("+ %s", " ".join(cmd))
    result = subprocess.run(
        cmd,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    if check and result.returncode != 0:
        detail = _detail(result)
        suffix = f": {detail}" if detail else ""
        raise GitError(f"git {' '.join(args)} failed (exit {result.returncode}){suffix}")
    logger.debug("stdout: %s", result.stdout.strip())
    return result


def git_output(*args: str, check: bool = True) -> str:
    return git(*args, check=check).stdout.strip()


def ref_exists(ref: str) -> bool:
    return git("rev-parse", "--verify", "--quiet", ref, check=False).returncode == 0


def rev_parse(ref: str) -> str:
    return git_output("rev-parse", ref)


def current_branch() -> str:
    return git_output("rev-parse", "--abbrev-ref", "HEAD")


def is_ancestor(ancestor: str, descendant: str) -> bool:
    result = git("merge-base", "--is-ancestor", ancestor, descendant, check=False)
    if result.returncode not in (0, 1):
        raise GitError(
            f"cannot compare {ancestor} and {descendant}: {_detail(result)}"
        )
    return result.returncode == 0


def status_porcelain() -> str:
    return git_output("status", "--porcelain")


def ensure_clean(message: str = "Working tree is not clean") -> None:
    status = status_porcelain()
    if status:
        raise GitError(f"{message}:\n{status}")


def ensure_branch(branch: str) -> None:
    """Check out ``branch``, creating a local tracking branch when needed."""
    if current_branch() == branch:
        return
    if ref_exists(f"refs/heads/{branch}"):
        git("checkout", branch)
    elif ref_exists(f"refs/remotes/origin/{branch}"):
        git("checkout", "-b", branch, "--track", f"origin/{branch}")
    else:
        raise GitError(f"branch {branch!r} does not exist locally or on origin")


def fetch() -> None:
    git("fetch", "origin", "--prune")


def reconcile_branch_with_remote(branch: str, *, rebase: bool = True) -> None:
    """Bring local ``branch`` up to date with ``origin/<branch>`` without force.

    Fast-forwards when possible. If both sides have new commits, rebases (for
    content branches like ``obsidian``) or merges (for mirror branches like
    ``main``); conflicts are aborted and reported instead of leaving a
    half-finished operation behind.
    """
    remote_ref = f"origin/{branch}"
    if not ref_exists(f"refs/remotes/{remote_ref}"):
        logger.info("No remote branch %s yet; nothing to reconcile.", remote_ref)
        return

    local_sha = rev_parse(branch)
    remote_sha = rev_parse(remote_ref)
    if local_sha == remote_sha or is_ancestor(remote_sha, local_sha):
        logger.info("%s is up to date with %s.", branch, remote_ref)
        return
    if is_ancestor(local_sha, remote_sha):
        logger.info("Fast-forwarding %s to %s...", branch, remote_ref)
        git("merge", "--ff-only", remote_ref)
        return

    if rebase:
        logger.info("Rebasing %s onto %s...", branch, remote_ref)
        try:
            git("rebase", remote_ref)
        except GitError as exc:
            git("rebase", "--abort", check=False)
            raise GitError(
                f"Rebasing {branch} onto {remote_ref} conflicted. "
                "Resolve the conflict manually, then rerun the command. "
                f"Original error: {exc}"
            ) from exc
    else:
        logger.info("Merging %s into %s...", remote_ref, branch)
        try:
            git("merge", "--no-edit", remote_ref)
        except GitError as exc:
            git("merge", "--abort", check=False)
            raise GitError(
                f"Merging {remote_ref} into {branch} conflicted. "
                "Resolve the conflict manually, then rerun the command. "
                f"Original error: {exc}"
            ) from exc


def push_branch(branch: str) -> None:
    """Push ``branch`` to origin with fast-forward semantics only."""
    result = git("push", "origin", branch, check=False)
    if result.returncode != 0:
        detail = _detail(result)
        raise GitError(
            f"Failed to push {branch} to origin (remote may have new commits; "
            f"rerun after syncing): {detail}"
        )
    logger.info("Pushed %s to origin.", branch)
