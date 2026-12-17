"""Where the service finds the core: $MPSERVICE_CORE, else mpservice.config.json's "core", else the
repository the desktop folder sits in. No machine's folder is written in the code."""

import os
import shutil
import sys
import tempfile
import unittest

import support
from mpservice import core

TOOLS = os.path.join(support.SERVICE, "tools")
REPOSITORY = os.path.dirname(os.path.dirname(support.SERVICE))


class CorePath(unittest.TestCase):
    def setUp(self):
        self.saved = os.environ.pop(core.ENV_CORE, None)

    def tearDown(self):
        if self.saved is not None:
            os.environ[core.ENV_CORE] = self.saved
        else:
            os.environ.pop(core.ENV_CORE, None)

    def test_the_default_is_the_repository_the_desktop_folder_is_in(self):
        self.assertEqual(os.path.normcase(core.DEFAULT_CORE), os.path.normcase(REPOSITORY))
        self.assertTrue(os.path.isfile(os.path.join(core.DEFAULT_CORE, "g4study.py")), core.DEFAULT_CORE)
        if not os.path.isfile(core.CONFIG_FILE):
            self.assertEqual(os.path.normcase(core.core_path()), os.path.normcase(REPOSITORY))

    def test_the_environment_comes_first(self):
        elsewhere = os.path.join(REPOSITORY, "no_such_core")
        os.environ[core.ENV_CORE] = elsewhere
        self.assertEqual(core.core_path(), os.path.abspath(elsewhere))

    def test_the_capture_tool_finds_the_same_core(self):
        sys.path.insert(0, TOOLS)
        import capture
        self.assertEqual(os.path.normcase(os.path.abspath(capture.CORE)), os.path.normcase(core.core_path()))
        if not os.path.isfile(core.CONFIG_FILE):
            self.assertEqual(os.path.normcase(os.path.abspath(capture.CORE)), os.path.normcase(REPOSITORY))


class AppCommit(unittest.TestCase):
    """The worker reads the core's commit from its .git files: a plain checkout's .git folder, or a git
    worktree's .git file, which names the worktree's folder and, through its commondir, the shared refs."""

    COMMIT = "0123456789abcdef0123456789abcdef01234567"

    def setUp(self):
        from mpservice import worker
        self.worker = worker
        self.saved = core.CORE
        os.makedirs(support.TMP, exist_ok=True)
        self.root = tempfile.mkdtemp(prefix="app_commit_", dir=support.TMP)

    def tearDown(self):
        core.CORE = self.saved
        shutil.rmtree(self.root, ignore_errors=True)

    def write(self, *parts, text):
        path = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def read(self, core_folder):
        core.CORE = os.path.join(self.root, core_folder)
        return self.worker.read_only_commit()["commit"]

    def test_a_checkout_reads_its_branch_loose_or_packed(self):
        self.write("loose", ".git", "HEAD", text="ref: refs/heads/main\n")
        self.write("loose", ".git", "refs", "heads", "main", text=self.COMMIT + "\n")
        self.assertEqual(self.read("loose"), self.COMMIT)
        self.write("packed", ".git", "HEAD", text="ref: refs/heads/main\n")
        self.write("packed", ".git", "packed-refs", text=f"# pack-refs with: peeled\n{self.COMMIT} refs/heads/main\n")
        self.assertEqual(self.read("packed"), self.COMMIT)

    def test_a_worktree_reads_its_head_and_the_shared_refs(self):
        self.write("main", ".git", "refs", "heads", "side", text=self.COMMIT + "\n")
        self.write("main", ".git", "worktrees", "wt", "HEAD", text="ref: refs/heads/side\n")
        self.write("main", ".git", "worktrees", "wt", "commondir", text="../..\n")
        self.write("wt", ".git", text="gitdir: " + os.path.join(self.root, "main", ".git", "worktrees", "wt") + "\n")
        self.assertEqual(self.read("wt"), self.COMMIT)
        self.write("relative", ".git", text="gitdir: ../main/.git/worktrees/wt\n")
        self.assertEqual(self.read("relative"), self.COMMIT)

    def test_a_detached_worktree_and_an_unreadable_one(self):
        self.write("main", ".git", "worktrees", "d", "HEAD", text=self.COMMIT + "\n")
        self.write("d", ".git", text="gitdir: ../main/.git/worktrees/d\n")
        self.assertEqual(self.read("d"), self.COMMIT)
        self.write("bad", ".git", text="not a gitdir line\n")
        self.assertEqual(self.read("bad"), "unknown")

    def test_this_core_gives_a_full_commit(self):
        core.CORE = self.saved
        self.assertEqual(len(self.worker.read_only_commit()["commit"]), 40)


if __name__ == "__main__":
    unittest.main()
