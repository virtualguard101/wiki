#!/usr/bin/env python3

import logging
import subprocess
import sys
from pathlib import Path

import colorlog
import yaml

from git_utils import (
    GitError,
    REPO_ROOT,
    ensure_branch,
    ensure_clean,
    fetch,
    git,
    is_ancestor,
    push_branch,
    ref_exists,
    rev_parse,
)

# Initialize color log
handler = colorlog.StreamHandler()
handler.setFormatter(
    colorlog.ColoredFormatter(
        "%(log_color)s%(asctime)s - %(levelname)s - %(message)s",
        log_colors={
            "DEBUG": "cyan",
            "INFO": "green",
            "WARNING": "yellow",
            "ERROR": "red",
            "CRITICAL": "bold_red",
        },
    )
)

logger = colorlog.getLogger("wiki.deploy")
logger.setLevel(logging.DEBUG)
logger.addHandler(handler)

# Configuration file path
CONFIG_PATH = REPO_ROOT / "deploy_config.yml"


def load_config():
    """Load configuration file"""
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        logger.error("Config file not found: %s", CONFIG_PATH)
        return None
    except yaml.YAMLError as e:
        logger.error("Invalid config format: %s", e)
        return None


def run_hooks(hooks, hook_type):
    """Execute hooks of specified type; fail the deploy if one fails."""
    for hook in (hooks or {}).get(hook_type, []):
        hook_path = Path(hook)
        if not hook_path.is_absolute():
            hook_path = REPO_ROOT / hook_path
        if not hook_path.exists():
            logger.warning("Hook not found: %s", hook_path)
            continue

        logger.info("Running hook: %s", hook_path)
        result = subprocess.run(
            [sys.executable, str(hook_path)],
            cwd=str(REPO_ROOT),
            check=False,
        )
        if result.returncode != 0:
            raise GitError(f"Hook failed with code {result.returncode}: {hook_path}")
        logger.info("Hook finished: %s", hook_path)


def align_main_with_remote():
    """Ensure the local main branch can be pushed fast-forward to origin/main."""
    if not ref_exists("refs/remotes/origin/main"):
        return

    local_sha = rev_parse("main")
    remote_sha = rev_parse("origin/main")
    if local_sha == remote_sha:
        return
    if is_ancestor(local_sha, remote_sha):
        logger.info("Fast-forwarding local main to origin/main...")
        git("merge", "--ff-only", "origin/main")
        return
    if is_ancestor(remote_sha, local_sha):
        logger.info("Local main is ahead of origin/main; will push.")
        return

    raise GitError(
        "main has diverged from origin/main. Run `just sync` to reconcile "
        "the branches before deploying."
    )


def main():
    try:
        config = load_config()
        if not config:
            return 1

        ensure_clean("Refusing to deploy: working tree is not clean")
        fetch()
        ensure_branch("main")
        align_main_with_remote()

        # Execute pre-commit hooks (e.g. keep requirements.txt in sync).
        run_hooks(config.get("hooks", {}), "pre_commit")

        status = git("status", "--porcelain").stdout.strip()
        if status:
            logger.warning(
                "Working tree has uncommitted changes after hooks; "
                "they will not be pushed:\n%s",
                status,
            )

        logger.info("Pushing to origin/main...")
        push_branch("main")

        logger.info("Process completed successfully!")
        return 0

    except KeyboardInterrupt:
        logger.warning("Operation interrupted by user.")
        return 1

    except GitError as e:
        logger.error("%s", e)
        return 2

    except Exception as e:  # noqa: BLE001 - top-level CLI error reporting
        logger.exception("Unexpected error: %s", e)
        return 4


if __name__ == "__main__":
    sys.exit(main())
