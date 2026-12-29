# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
import os
from pathlib import PurePosixPath
import stat
import unittest
from unittest import mock

from support import IsolatedTestCase

from agiw_mcp import activity, config


class _Home(PurePosixPath):
    @classmethod
    def home(cls):
        return cls("/srv/someone")


class PrivateDirectoryTests(IsolatedTestCase):
    @unittest.skipIf(os.name == "nt", "creating symlinks needs a privilege on Windows")
    def test_activity_directory_allows_a_linked_parent_and_refuses_a_linked_leaf(self):
        real = self.tmp / "real"
        real.mkdir()
        linked = self.tmp / "link"
        os.symlink(real, linked)

        info = activity._prepare_nisi_directory(linked / "new-config")

        self.assertTrue(stat.S_ISDIR(info.st_mode))
        with self.assertRaises(OSError):
            activity._prepare_nisi_directory(linked)

    def test_a_missing_filesystem_root_is_an_error_not_endless_recursion(self):
        root = mock.Mock(spec=["parent", "exists", "mkdir"])
        root.parent = root
        root.exists.return_value = False
        root.mkdir.side_effect = FileNotFoundError("no such drive")

        with self.assertRaises(FileNotFoundError):
            config.ensure_private_dir(root)

    def test_a_relative_appdata_is_ignored(self):
        with (
            mock.patch.object(config, "Path", _Home),
            mock.patch.object(config.sys, "platform", "win32"),
            mock.patch.object(config.os, "name", "nt"),
            mock.patch.dict(os.environ, {"APPDATA": "relative"}),
        ):
            os.environ.pop("AGIW_MCP_CONFIG_DIR", None)
            directory = config.config_dir()

        self.assertEqual(directory, _Home("/srv/someone/AppData/Roaming") / config.APP_DIR_NAME)
