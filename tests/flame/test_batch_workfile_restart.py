"""Batch workfile link kept across a Flame crash and restart.

After each Flame project save, autosaves too, the link of each batch group
to its Batch workfile is kept in the Flame project folder. After a crash,
control+S keeps writing the same workfile and the launch shows the linked
batch group instead of adding a copy. An AYON write drops the kept link
until the next Flame project save: a batch group never writes older work
over its workfile.

The crash is mimicked in this Flame process, see 'FlameCrash'. The notes
in the docstrings are the testing notes of the pull request.
"""

import importlib
import json
import os

import flame
import pytest

from ayon_flame.api import batch_utils, editorial_workfile, pipeline

from helpers import (
    SHOT_PATH,
    SHOT_TASK,
    add_note,
    batch_setup_text,
    get_batch_groups,
    get_node,
    load_plugin_module,
    publish_context,
    wait_for,
    workfile_path,
)


class FlameCrash:
    """A Flame crash ('kill -9') and an AYON launch, in this Flame process.

    After a crash Flame loads the project as of its last save: the batch
    groups of that save with their nodes, the same current batch group.
    Python starts again, AYON keeps nothing from before but files.

    'project_save' runs the hook of a Flame project save and notes what
    Flame stores. 'crash' brings the batch groups back to it, the batch
    groups and nodes made since are deleted, and loads the AYON modules
    that keep the workfiles in memory again. Nodes changed or deleted
    since the save are not brought back, no test needs it.
    """

    def __init__(self, startup_hook, monkeypatch):
        self._hook = startup_hook
        self._monkeypatch = monkeypatch
        self._saved_nodes = None
        self._saved_current = None

    def project_save(self, auto=False):
        """Flame saves the project: control+S, or an autosave."""
        self._saved_nodes = {
            uid: {node.name.get_value() for node in batch.nodes}
            for uid, batch in get_batch_groups().items()
        }
        self._saved_current = flame.batch.uid.get_value()
        self._hook.project_saved(
            flame.projects.current_project.name, 0.1, auto
        )

    def crash(self):
        assert self._saved_nodes is not None, "Flame never saved the project."
        for uid, batch in get_batch_groups().items():
            if uid not in self._saved_nodes:
                flame.delete(batch, confirm=False)
                continue
            for node in list(batch.nodes):
                if node.name.get_value() not in self._saved_nodes[uid]:
                    node.delete()
        assert flame.batch.uid.get_value() == self._saved_current, (
            "Not a crash Flame comes back from: the current batch group"
            " changed since the last project save."
        )
        # Python starts again: what the modules keep in memory is gone.
        importlib.reload(batch_utils)
        importlib.reload(editorial_workfile)

    def launch(self, filepath):
        """The AYON launch opens the last workfile of the task.

        Returns:
            list[str]: Names of the batch groups the launch added.
        """
        errors = []
        self._monkeypatch.setattr(
            self._hook, "_show_error",
            lambda action, error: errors.append(f"{action}: {error}"),
        )
        self._monkeypatch.setenv("AYON_LAST_WORKFILE", filepath)
        self._monkeypatch.setenv("AVALON_OPEN_LAST_WORKFILE", "1")
        self._monkeypatch.setenv("AYON_WORKFILE_TOOL_ON_START", "0")
        before = set(get_batch_groups())

        self._hook.open_launch_workfile()

        assert errors == []
        return [
            batch.name.get_value()
            for uid, batch in get_batch_groups().items()
            if uid not in before
        ]


@pytest.fixture
def flame_crash(startup_hook, monkeypatch):
    return FlameCrash(startup_hook, monkeypatch)


@pytest.fixture
def batch_host():
    return pipeline.FlameBatchHost()


@pytest.fixture
def saved_batch(batch_host, batch_group, shot_context):
    """A batch group saved as the v001 Batch workfile of the shot task."""
    folder_entity, task_entity = shot_context
    path = workfile_path(batch_host, folder_entity, task_entity, 1)
    batch_host.save_workfile_with_context(
        path, folder_entity, task_entity, version=1
    )
    return batch_group, path


def kept_link(batch):
    return batch_utils._get_kept_link_path(batch.uid.get_value())


def linked_workfile(batch, task_name=SHOT_TASK):
    return batch_utils.get_session_batch_workfile(batch, SHOT_PATH, task_name)


def is_current(batch):
    return flame.batch.uid.get_value() == batch.uid.get_value()


# --- Crash ------------------------------------------------------------------


def test_crash_after_project_saves(
    flame_settings, flame_crash, saved_batch, make_batch_group, batch_host,
    messages,
):
    """Notes 1 and 2: Save As v001, control+S, add a node, switch to another
    batch group, autosave, crash. The launch shows the v001 batch group with
    the node, no copy, and control+S writes v001."""
    batch, path = saved_batch
    flame_crash.project_save()
    add_note(batch, "after_save")
    make_batch_group()
    flame_crash.project_save(auto=True)
    add_note(batch, "lost_in_crash")

    flame_crash.crash()
    added = flame_crash.launch(path)

    assert added == []
    assert wait_for(lambda: is_current(batch)), (
        f"The current batch group is {flame.batch.name.get_value()!r}."
    )
    assert get_node(flame.batch, "after_save") is not None
    assert get_node(flame.batch, "lost_in_crash") is None
    assert batch_host.get_current_workfile() == path

    add_note(flame.batch, "after_launch")
    messages.console.clear()
    flame_crash.project_save()

    setup = batch_setup_text(path)
    assert "after_save" in setup and "after_launch" in setup
    assert f"AYON: saved {os.path.basename(path)}" in messages.console
    assert messages.dialogs == []


def test_crash_after_autosave(
    flame_settings, flame_crash, saved_batch, batch_host
):
    """Note 1: an autosave keeps the link of a Save As, it does not write
    the workfile."""
    batch, path = saved_batch
    add_note(batch, "autosaved")
    flame_crash.project_save(auto=True)
    assert "autosaved" not in batch_setup_text(path)

    flame_crash.crash()
    added = flame_crash.launch(path)

    assert added == []
    assert is_current(batch)
    assert get_node(flame.batch, "autosaved") is not None
    assert batch_host.get_current_workfile() == path


def test_crash_after_save_as(
    flame_settings, flame_crash, saved_batch, batch_host, shot_context
):
    """Note 3: Save As v002, crash before any Flame save. The batch group
    comes back older than v002, it is not linked, the launch adds a copy
    of v002."""
    batch, _path = saved_batch
    flame_crash.project_save()
    add_note(batch, "v002_work")
    folder_entity, task_entity = shot_context
    path_v002 = workfile_path(batch_host, folder_entity, task_entity, 2)
    batch_host.save_workfile_with_context(
        path_v002, folder_entity, task_entity, version=2
    )

    flame_crash.crash()

    assert get_node(batch, "v002_work") is None
    assert linked_workfile(batch) is None
    added = flame_crash.launch(path_v002)

    assert len(added) == 1
    assert not is_current(batch)
    assert get_node(flame.batch, "v002_work") is not None
    assert batch_host.get_current_workfile() == path_v002


def test_crash_after_publish(
    flame_settings, flame_crash, saved_batch, messages, monkeypatch
):
    """A publish saves the workfile, crash before any Flame save. The batch
    group comes back older than the workfile: control+S does not write over
    the published work, the launch adds a copy of it."""
    batch, path = saved_batch
    flame_crash.project_save()
    add_note(batch, "published_work")
    module = load_plugin_module("publish", "extract_batch_workfile_save.py")
    extract = module.ExtractBatchWorkfileSave
    monkeypatch.setattr(extract, "update_batch_workfile", True)
    extract().process(publish_context(batch, path))
    assert "published_work" in batch_setup_text(path)

    flame_crash.crash()
    flame_crash.project_save()

    assert "published_work" in batch_setup_text(path)
    assert any("is not linked" in text for text in messages.console)
    assert messages.dialogs == []
    added = flame_crash.launch(path)

    assert len(added) == 1
    assert get_node(flame.batch, "published_work") is not None


def test_crash_workfile_saved_while_flame_is_down(
    flame_settings, flame_crash, saved_batch, messages
):
    """Note 4: the workfile changed while Flame was down. control+S does not
    write over it, one dialog, the launch adds a copy of it."""
    batch, path = saved_batch
    flame_crash.project_save()
    flame_crash.crash()
    with open(path, "a", encoding="utf-8") as stream:
        stream.write("\n")
    add_note(batch, "older_work")

    flame_crash.project_save()

    assert "older_work" not in batch_setup_text(path)
    assert len(messages.dialogs) == 1
    assert "was saved elsewhere" in messages.dialogs[0]
    assert not os.path.exists(kept_link(batch))
    added = flame_crash.launch(path)

    assert len(added) == 1


def test_crash_keeps_every_batch_group(
    flame_settings, flame_crash, make_batch_group, batch_host, shot_context,
    other_task_context,
):
    """Note 1: the link of a batch group that is not the current one is
    kept too."""
    saved = []
    for folder_entity, task_entity in (shot_context, other_task_context):
        batch = make_batch_group()
        path = workfile_path(batch_host, folder_entity, task_entity, 1)
        batch_host.save_workfile_with_context(
            path, folder_entity, task_entity, version=1
        )
        saved.append((batch, path, task_entity["name"]))
    flame_crash.project_save(auto=True)

    flame_crash.crash()

    for batch, path, task_name in saved:
        assert linked_workfile(batch, task_name) == path


def test_save_as_drops_the_kept_link(
    flame_settings, flame_crash, saved_batch, batch_host, shot_context
):
    batch, _path = saved_batch
    flame_crash.project_save()
    assert os.path.exists(kept_link(batch))
    folder_entity, task_entity = shot_context

    batch_host.save_workfile_with_context(
        workfile_path(batch_host, folder_entity, task_entity, 2),
        folder_entity, task_entity, version=2,
    )

    assert not os.path.exists(kept_link(batch))


# --- Kept links -------------------------------------------------------------


def test_save_project_shortcut_keeps_the_link(flame_settings, saved_batch):
    """The real Flame project save runs the hook."""
    batch, path = saved_batch

    flame.execute_shortcut("Save Project")

    assert wait_for(lambda: os.path.exists(kept_link(batch)), 30)
    with open(kept_link(batch), encoding="utf-8") as stream:
        assert json.load(stream)["path"] == path


@pytest.mark.parametrize("content", [
    "not json",
    "[]",
    json.dumps({"path": 1, "folder_path": SHOT_PATH, "task_name": SHOT_TASK}),
    json.dumps({
        "path": "/tmp/x.flamebatch", "folder_path": SHOT_PATH,
        "task_name": SHOT_TASK, "stat": [True, 1],
    }),
])
def test_bad_kept_link_is_ignored(batch_group, content):
    os.makedirs(batch_utils._get_kept_links_folder(), exist_ok=True)
    with open(kept_link(batch_group), "w", encoding="utf-8") as stream:
        stream.write(content)
    batch_utils._SESSION_BATCH_WORKFILES.clear()

    assert linked_workfile(batch_group) is None


def test_work_files_open_adds_a_batch_group(
    flame_settings, flame_crash, saved_batch, batch_host, shot_context
):
    """Work Files Open does not change: it adds a batch group even when
    one is linked to the workfile."""
    _batch, path = saved_batch
    flame_crash.project_save()
    folder_entity, task_entity = shot_context
    before = set(get_batch_groups())

    batch_host.open_workfile_with_context(path, folder_entity, task_entity)

    assert len(set(get_batch_groups()) - before) == 1
