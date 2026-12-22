import pytest
from ayon_flame.api import editorial_workfile


import glob
import os
import shutil

import flame
from helpers import get_desktop, workfile_path
from ayon_flame.api import pipeline

_TEST_LIBRARY_NAME = "ayon_test_workfiles"


def _is_test_name(name):
    prefixes = ("ayon_test_", "shots_sq01_sh010_", "editorial_edit")
    return name.startswith(prefixes)


@pytest.fixture(scope="session", autouse=True)
def _clean_libraries():
    _delete_test_libraries()


@pytest.fixture(autouse=True)
def _clean_archives(shot_context, other_task_context, edit_context):
    for folder, task in (shot_context, other_task_context, edit_context):
        path = workfile_path(pipeline.FlameHost(), folder, task, 1)
        pattern = os.path.join(os.path.dirname(path), ".*_archive")
        for directory in glob.glob(pattern):
            shutil.rmtree(directory, ignore_errors=True)


@pytest.fixture(autouse=True)
def _restore_editorial():
    state = editorial_workfile._CURRENT_WORKFILE
    previous = dict(state)
    state.update(
        flame_project=None, folder_path=None, task_name=None, path=None
    )
    yield
    state.update(previous)


def _desktop_sequences():
    return {
        sequence.uid.get_value(): sequence
        for reel_group in get_desktop().reel_groups
        for reel in reel_group.reels
        for sequence in reel.sequences
    }


@pytest.fixture(autouse=True)
def _test_workfile_library(monkeypatch):
    """Editorial snapshots go to a test library, deleted after the test.

    Sequences opening an editorial workfile copied to the desktop are
    deleted too.
    """
    monkeypatch.setattr(
        editorial_workfile, "WORKFILE_LIBRARY_NAME", _TEST_LIBRARY_NAME
    )
    before = set(_desktop_sequences())
    yield
    for uid, sequence in _desktop_sequences().items():
        if uid not in before and _is_test_name(sequence.name.get_value()):
            flame.delete(sequence, confirm=False)
    _delete_test_libraries()


def _delete_test_libraries():
    workspace = flame.projects.current_project.current_workspace
    for library in list(workspace.libraries):
        if _is_test_name(library.name.get_value()):
            flame.delete(library, confirm=False)
