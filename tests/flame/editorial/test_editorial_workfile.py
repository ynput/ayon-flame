"""Editorial workfile host, `FlameHost` and `api.editorial_workfile`."""

import json
import os
import zipfile

import flame
import pytest

from ayon_flame.api import batch_utils, editorial_workfile, pipeline
from ayon_flame.api.lib import CTX

from helpers import (
    EDIT_TASK,
    SHOT_OTHER_TASK,
    SHOT_PATH,
    SHOT_TASK,
    add_note,
    batch_product_data,
    open_in_timeline,
    wait_for,
    workfile_path,
)


def _current_project_name():
    return flame.projects.current_project.name


def _read(path):
    return editorial_workfile.read_editorial_workfile(path)


def _library_sequences():
    library = editorial_workfile.get_workfile_library(create=False)
    if library is None:
        return {}
    return {
        sequence.name.get_value(): sequence for sequence in library.sequences
    }


def _opened_uid():
    opened = editorial_workfile.get_timeline_sequence()
    return opened.uid.get_value() if opened is not None else None


@pytest.fixture
def no_project_save(monkeypatch):
    """Skip the native Flame project save, for tests about the file only."""
    monkeypatch.setattr(editorial_workfile, "save_flame_project", lambda: None)


def test_failed_project_save_fails_the_save(tmp_path, monkeypatch):
    """No editorial workfile claims a Flame project that was not saved."""

    def _fail(description):
        raise RuntimeError(f"no shortcut {description}")

    monkeypatch.setattr(flame, "execute_shortcut", _fail)
    path = tmp_path / "edit_v001.flameedit"

    with pytest.raises(RuntimeError, match="could not be saved"):
        pipeline.FlameHost().save_workfile(str(path))

    assert not path.exists()
    assert pipeline.FlameHost().get_current_workfile() is None


def test_save_writes_reference_to_timeline_sequence(make_sequence, tmp_path):
    sequence = make_sequence()
    open_in_timeline(sequence)
    path = str(tmp_path / "edit_v001.flameedit")

    pipeline.FlameHost().save_workfile(path)

    assert zipfile.is_zipfile(path)
    data = _read(path)
    assert data["format_version"] == editorial_workfile.FORMAT_VERSION
    assert data["flame_project"] == _current_project_name()
    assert data["flame_version"] == flame.get_version()
    assert data["sequence"] == {
        "name": sequence.name.get_value(),
        "uid": sequence.uid.get_value(),
    }
    assert data["context"] == {
        "project_name": os.environ["AYON_PROJECT_NAME"],
        "folder_path": SHOT_PATH,
        "task_name": SHOT_TASK,
    }
    assert pipeline.FlameHost().get_current_workfile() == path

    # The snapshot: a copy of the sequence in the workfile library.
    snapshot = _library_sequences()["edit_v001"]
    assert data["snapshot"] == {
        "name": "edit_v001",
        "uid": snapshot.uid.get_value(),
        "library": editorial_workfile.WORKFILE_LIBRARY_NAME,
    }
    assert snapshot.uid.get_value() != sequence.uid.get_value()

    # Its archive, inside the workfile, lists the snapshot.
    assert data["archive"] == {"file": "archive/edit_v001"}
    with zipfile.ZipFile(path) as stream:
        assert "archive/edit_v001" in stream.namelist()
    archive_path = editorial_workfile.extract_archive(path)
    assert "edit_v001" in editorial_workfile.list_archive(archive_path)


def test_save_without_timeline_sequence(
    no_project_save, tmp_path, monkeypatch
):
    monkeypatch.setattr(
        editorial_workfile, "get_timeline_sequence", lambda: None
    )
    path = str(tmp_path / "edit_v001.flameedit")

    pipeline.FlameHost().save_workfile(path)

    data = _read(path)
    assert data["sequence"] is None
    assert data["snapshot"] is None
    assert data["archive"] is None


def test_save_without_workfile_asks_for_save_as():
    with pytest.raises(RuntimeError, match="use Save As"):
        pipeline.FlameHost().save_workfile()


def test_failed_save_keeps_previous_workfile(
    no_project_save, tmp_path, monkeypatch
):
    path = tmp_path / "edit_v001.flameedit"
    pipeline.FlameHost().save_workfile(str(path))
    previous = path.read_bytes()
    monkeypatch.setattr(
        editorial_workfile, "get_timeline_sequence", lambda: None
    )
    monkeypatch.setattr(
        editorial_workfile, "get_editorial_state", lambda context: {object()}
    )

    with pytest.raises(RuntimeError, match="Unable to save"):
        pipeline.FlameHost().save_workfile(str(path))

    assert path.read_bytes() == previous
    assert sorted(p.name for p in tmp_path.iterdir()) == [path.name]


def test_current_workfile_belongs_to_task(
    no_project_save, tmp_path, monkeypatch
):
    path = str(tmp_path / "edit_v001.flameedit")
    host = pipeline.FlameHost()
    host.save_workfile(path)
    assert host.get_current_workfile() == path

    monkeypatch.setenv("AYON_TASK_NAME", SHOT_OTHER_TASK)

    assert host.get_current_workfile() is None


def test_save_with_context_uses_session_context(
    no_project_save, batch_group, edit_context
):
    """A Batch menu action left 'CTX.context' set, the editorial workfile
    still follows the session, not the batch group products."""
    add_note(
        batch_group, batch_utils._METADATA_NODE_NAME,
        batch_product_data(
            SHOT_PATH, SHOT_OTHER_TASK, batch_group.name.get_value()
        ),
    )
    CTX.context = "FlameMenuBatch"
    host = pipeline.FlameHost()
    folder_entity, task_entity = edit_context
    path = workfile_path(host, folder_entity, task_entity, 1)

    host.save_workfile_with_context(
        path, folder_entity, task_entity, version=1
    )

    context = _read(path)["context"]
    assert context["folder_path"] == folder_entity["path"]
    assert context["task_name"] == EDIT_TASK
    assert host.get_current_workfile() == path


def test_context_follows_batch_menu(batch_group):
    add_note(
        batch_group, batch_utils._METADATA_NODE_NAME,
        batch_product_data(
            SHOT_PATH, SHOT_OTHER_TASK, batch_group.name.get_value()
        ),
    )

    CTX.context = "FlameMenuTimeline"
    assert pipeline.FlameHost().get_current_context()["task_name"] == SHOT_TASK

    CTX.context = "FlameMenuBatch"
    assert pipeline.FlameHost().get_current_context()["task_name"] == (
        SHOT_OTHER_TASK
    )
    # The Workfiles tool of the main menu always uses the session.
    assert pipeline.FlameEditorialHost().get_current_context()[
        "task_name"
    ] == SHOT_TASK


def test_open_restores_snapshot_not_later_edits(
    no_project_save, make_sequence, tmp_path
):
    """Opening a version brings back the sequence as it was saved: a copy
    of the snapshot, the snapshot itself stays untouched."""
    saved = make_sequence()
    other = make_sequence()
    open_in_timeline(saved)
    path = str(tmp_path / "edit_v001.flameedit")
    pipeline.FlameHost().save_workfile(path)
    snapshot = _library_sequences()["edit_v001"]
    snapshot_uid = snapshot.uid.get_value()

    # Edits after the save change the working sequence only.
    saved.name.set_value(saved.name.get_value() + "_edited")
    open_in_timeline(other)

    pipeline.FlameHost().open_workfile(path)

    assert wait_for(lambda: _opened_uid() not in (
        None, other.uid.get_value()
    )), "No sequence was opened."
    opened = editorial_workfile.get_timeline_sequence()
    assert opened.name.get_value() == _read(path)["sequence"]["name"]
    assert opened.uid.get_value() not in (
        snapshot_uid, saved.uid.get_value()
    )
    assert _library_sequences()["edit_v001"].uid.get_value() == snapshot_uid
    assert pipeline.FlameHost().get_current_workfile() == path


def test_save_again_replaces_snapshot(
    no_project_save, make_sequence, tmp_path
):
    open_in_timeline(make_sequence())
    path = str(tmp_path / "edit_v001.flameedit")
    pipeline.FlameHost().save_workfile(path)
    first_uid = _read(path)["snapshot"]["uid"]

    pipeline.FlameHost().save_workfile(path)

    library = editorial_workfile.get_workfile_library(create=False)
    names = [s.name.get_value() for s in library.sequences]
    assert names.count("edit_v001") == 1
    assert _read(path)["snapshot"]["uid"] != first_uid


def test_failed_archive_keeps_snapshot(
    no_project_save, make_sequence, tmp_path, monkeypatch
):
    """Without flame_archive the version is the snapshot in the project."""
    monkeypatch.setattr(
        editorial_workfile, "FLAME_ARCHIVE", str(tmp_path / "missing")
    )
    open_in_timeline(make_sequence())
    path = str(tmp_path / "edit_v001.flameedit")

    pipeline.FlameHost().save_workfile(path)

    data = _read(path)
    assert data["archive"] is None
    assert data["snapshot"]["name"] in _library_sequences()
    with zipfile.ZipFile(path) as stream:
        assert stream.namelist() == [editorial_workfile.MANIFEST_NAME]


def test_open_missing_snapshot_points_to_archive(
    no_project_save, make_sequence, tmp_path, messages
):
    """A snapshot that is not in the project (deleted library, another
    project) is restored by the artist from the unpacked archive."""
    sequence = make_sequence()
    open_in_timeline(sequence)
    path = str(tmp_path / "edit_v001.flameedit")
    pipeline.FlameHost().save_workfile(path)
    flame.delete(_library_sequences()["edit_v001"], confirm=False)

    pipeline.FlameHost().open_workfile(path)

    archive_path = str(tmp_path / ".edit_v001_archive" / "edit_v001")
    assert os.path.isfile(archive_path)
    assert "edit_v001" in editorial_workfile.list_archive(archive_path)
    assert len(messages.dialogs) == 1
    assert archive_path in messages.dialogs[0]
    assert _opened_uid() == sequence.uid.get_value()
    assert pipeline.FlameHost().get_current_workfile() == path


def test_open_workfile_of_newer_flame(tmp_path, messages):
    path = tmp_path / "edit_v001.flameedit"
    with zipfile.ZipFile(path, "w") as stream:
        stream.writestr(editorial_workfile.MANIFEST_NAME, json.dumps({
            "format_version": editorial_workfile.FORMAT_VERSION,
            "flame_project": _current_project_name(),
            "flame_version": "2999.1",
            "sequence": {"name": "ayon_test_seq_future", "uid": "none"},
            "snapshot": {"name": "edit_v001", "uid": "none"},
            "archive": {"file": "archive/edit_v001"},
        }))
        stream.writestr("archive/edit_v001", b"")

    pipeline.FlameHost().open_workfile(str(path))

    assert len(messages.dialogs) == 1
    assert "2999.1" in messages.dialogs[0]
    assert not (tmp_path / ".edit_v001_archive").exists()


def test_open_reference_workfile_of_first_version(
    make_sequence, tmp_path
):
    """A plain JSON workfile (no snapshot) opens the referenced sequence."""
    saved = make_sequence()
    open_in_timeline(make_sequence())
    path = tmp_path / "edit_v001.flameedit"
    path.write_text(json.dumps({
        "flame_project": _current_project_name(),
        "sequence": {
            "name": saved.name.get_value(), "uid": saved.uid.get_value(),
        },
    }))

    pipeline.FlameHost().open_workfile(str(path))

    assert wait_for(lambda: _opened_uid() == saved.uid.get_value())


def test_open_prefers_sequence_with_same_uid(make_sequence):
    first = make_sequence()
    name = first.name.get_value()
    second = make_sequence(name)

    found = editorial_workfile._find_sequence(name, second.uid.get_value())

    assert found.uid.get_value() == second.uid.get_value()
    assert editorial_workfile._find_sequence(name, "missing uid") is not None
    assert editorial_workfile._find_sequence(f"{name}_missing", None) is None


def test_open_missing_sequence_keeps_workfile(tmp_path):
    path = tmp_path / "edit_v001.flameedit"
    path.write_text(json.dumps({
        "flame_project": "another_project",
        "sequence": {"name": "ayon_test_missing_sequence", "uid": "none"},
    }))

    pipeline.FlameHost().open_workfile(str(path))

    assert pipeline.FlameHost().get_current_workfile() == str(path)


def test_open_workfile_without_sequence(tmp_path):
    path = tmp_path / "edit_v001.flameedit"
    path.write_text(json.dumps({
        "flame_project": _current_project_name(), "sequence": None,
    }))

    pipeline.FlameHost().open_workfile(str(path))

    assert pipeline.FlameHost().get_current_workfile() == str(path)

def test_editorial_extension():
    assert pipeline.FlameHost().get_workfile_extensions() == [".flameedit"]
