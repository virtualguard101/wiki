#!/usr/bin/env python3
"""Synchronize the obsidian and main branches, push both, and deploy.

Invariant maintained after a successful run:
    origin/obsidian == obsidian == main == origin/main
Both branches point to the same commit, so the parent repository's submodule
pointer is independent of which branch is checked out in the worktree.
"""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

from git_utils import (
    GitError,
    REPO_ROOT,
    ensure_branch,
    ensure_clean,
    fetch,
    git,
    is_ancestor,
    push_branch,
    reconcile_branch_with_remote,
    rev_parse,
)

DEPLOY_SCRIPT = Path(__file__).resolve().parent / "deploy.py"


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def equalize_branches(logger: logging.Logger) -> None:
    """Make obsidian and main point to the same commit without rewriting."""
    ensure_branch("main")

    if is_ancestor("obsidian", "main"):
        logger.info("main already contains obsidian.")
    elif is_ancestor("main", "obsidian"):
        logger.info("Fast-forwarding main to obsidian...")
        git("merge", "--ff-only", "obsidian")
    else:
        logger.info("Merging obsidian into main...")
        try:
            git("merge", "obsidian", "-m", "Sync from obsidian")
        except GitError as exc:
            git("merge", "--abort", check=False)
            raise GitError(
                "Merging obsidian into main conflicted. Resolve manually, "
                f"then rerun. Original error: {exc}"
            ) from exc

    if not is_ancestor("obsidian", "main"):
        raise GitError("Internal error: obsidian is not an ancestor of main.")

    ensure_branch("obsidian")
    if rev_parse("obsidian") != rev_parse("main"):
        logger.info("Fast-forwarding obsidian to main so both branches match...")
        git("merge", "--ff-only", "main")
    else:
        logger.info("obsidian and main already match at %s", rev_parse("main")[:12])

    # Leave the worktree on main for the deployment step.
    ensure_branch("main")


def main() -> int:
    configure_logging()
    logger = logging.getLogger("wiki.sync")

    try:
        ensure_clean(
            "Refusing to sync: working tree is not clean. "
            "Commit or stash changes first"
        )
        fetch()

        logger.info("Reconciling obsidian with origin/obsidian...")
        ensure_branch("obsidian")
        reconcile_branch_with_remote("obsidian", rebase=True)

        logger.info("Reconciling main with origin/main...")
        ensure_branch("main")
        reconcile_branch_with_remote("main", rebase=False)

        equalize_branches(logger)

        push_branch("obsidian")

        logger.info("Running deployment (hooks + push main)...")
        result = subprocess.run([sys.executable, str(DEPLOY_SCRIPT)], cwd=str(REPO_ROOT))
        if result.returncode != 0:
            logger.error("Deployment failed with exit code %s", result.returncode)
            return result.returncode

        canonical = rev_parse("main")
        logger.info("Sync complete: obsidian and main are both at %s", canonical)
        return 0

    except KeyboardInterrupt:
        logger.warning("Operation interrupted by user.")
        return 1
    except GitError as exc:
        logger.error("%s", exc)
        return 2
    except Exception as exc:  # noqa: BLE001 - top-level CLI error reporting
        logger.exception("Unexpected error: %s", exc)
        return 4


if __name__ == "__main__":
    sys.exit(main())
