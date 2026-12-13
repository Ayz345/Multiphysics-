"""Where the service finds the core: $MPSERVICE_CORE, else mpservice.config.json's "core", else the
repository the desktop folder sits in. No machine's folder is written in the code."""

import os
import sys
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
        self.assertEqual(os.path.normcase(os.path.abspath(capture.CORE)), os.path.normcase(REPOSITORY))


if __name__ == "__main__":
    unittest.main()
