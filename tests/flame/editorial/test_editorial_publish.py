import os
import pyblish.api
import pytest

from ayon_core.pipeline.publish import PublishValidationError

import ayon_flame.api as flapi
from ayon_flame.api import editorial_workfile, pipeline
from ayon_flame.api.lib import CTX

from helpers import (
    load_plugin_module,
)

def make_context(current_file="Flame/flame_tests"):
    context = pyblish.api.Context()
    context.data["currentFile"] = current_file
    return context


@pytest.fixture
def collect_current_workfile():
    module = load_plugin_module("publish", "collect_current_workfile.py")
    return module.CollectCurrentWorkfile()


def test_current_file_is_editorial_workfile(
    collect_current_workfile, tmp_path, monkeypatch
):
    monkeypatch.setattr(editorial_workfile, "save_flame_project", lambda: None)
    path = str(tmp_path / "edit_v003.flameedit")
    pipeline.FlameHost().save_workfile(path)
    context = make_context()

    collect_current_workfile.process(context)

    assert context.data["currentFile"] == path


def test_extract_otio_for_editorial_workfile(tmp_path):
    import opentimelineio as otio

    module = load_plugin_module("publish", "extract_otio_file.py")
    context = make_context()
    context.data["otioTimeline"] = otio.schema.Timeline(name="edit")
    instance = context.create_instance("workfileMain")
    instance.data.update({
        "name": "workfileMain",
        "creator_identifier": flapi.EDITORIAL_WORKFILE_CREATOR,
        "stagingDir": str(tmp_path),
    })

    module.ExtractOTIOFile().process(instance)

    representation = instance.data["representations"][-1]
    assert representation["ext"] == "otio"
    path = os.path.join(representation["stagingDir"], representation["files"])
    assert otio.adapters.read_from_file(path).name == "edit"


# --- ValidateEditorialWorkfileSaved -----------------------------------------


@pytest.fixture
def validate_editorial(monkeypatch):
    module = load_plugin_module(
        "publish", "validate_editorial_workfile_saved.py"
    )
    plugin_class = module.ValidateEditorialWorkfileSaved
    # 'enabled' exists only once 'apply_settings' ran, it is removed again.
    for attribute in ("enabled", "optional", "active"):
        monkeypatch.setattr(
            plugin_class, attribute, getattr(plugin_class, attribute, True),
            raising=False,
        )
    return plugin_class


def test_validate_editorial_workfile_missing(validate_editorial):
    with pytest.raises(PublishValidationError):
        validate_editorial().process(make_context())


def test_validate_editorial_workfile_saved(
    validate_editorial, tmp_path, monkeypatch
):
    monkeypatch.setattr(editorial_workfile, "save_flame_project", lambda: None)
    pipeline.FlameHost().save_workfile(str(tmp_path / "edit_v001.flameedit"))

    validate_editorial().process(make_context())


def test_validate_editorial_disabled_for_batch_menu(
    validate_editorial, project_settings
):
    CTX.context = "FlameMenuBatch"
    validate_editorial.apply_settings(project_settings)
    assert validate_editorial.enabled is False

    CTX.context = "FlameMenuTimeline"
    validate_editorial.apply_settings(project_settings)
    assert validate_editorial.enabled is True
