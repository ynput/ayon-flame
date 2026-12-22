"""Launch workfile of `startup/AYON_in_flame.py` and the Workfiles tools."""


from ayon_flame.api import editorial_workfile, menu, pipeline

from helpers import (
    open_in_timeline,
    wait_for,
    workfile_path,
)

def test_launch_opens_last_editorial_workfile(
    startup_hook, launch_env, make_sequence, shot_context, monkeypatch
):
    monkeypatch.setattr(editorial_workfile, "save_flame_project", lambda: None)
    folder_entity, task_entity = shot_context
    host = pipeline.FlameHost()
    saved = make_sequence()
    open_in_timeline(saved)
    path = workfile_path(host, folder_entity, task_entity, 1)
    host.save_workfile_with_context(
        path, folder_entity, task_entity, version=1
    )
    other = make_sequence()
    open_in_timeline(other)
    editorial_workfile.set_current_editorial_workfile(None)
    launch_env(path)

    startup_hook.open_launch_workfile()

    # A copy of the snapshot: the saved name, a new sequence.
    name = saved.name.get_value()
    uids = {saved.uid.get_value(), other.uid.get_value()}

    def _saved_is_open():
        opened = editorial_workfile.get_timeline_sequence()
        return (
            opened is not None
            and opened.name.get_value() == name
            and opened.uid.get_value() not in uids
        )

    assert wait_for(_saved_is_open), "The saved version is not open."
    assert host.get_current_workfile() == path


def test_launch_shows_workfiles_tool(
    startup_hook, launch_env, workfiles_tools, tmp_path
):
    launch_env(
        str(tmp_path / "missing_v001.flameedit"),
        open_last=False, show_tool=True,
    )

    startup_hook.open_launch_workfile()

    assert wait_for(lambda: workfiles_tools["editorial"].isVisible())
    assert "batch" not in workfiles_tools


def test_workfiles_tools_have_their_own_window(workfiles_tools, batch_group):
    menu.show_batch_workfiles()
    menu.show_editorial_workfiles()
    batch_tool = workfiles_tools["batch"]

    assert wait_for(lambda: batch_tool.isVisible())
    assert workfiles_tools["editorial"] is not batch_tool

    menu.show_batch_workfiles()

    assert workfiles_tools["batch"] is not batch_tool, (
        "The window is created again, its selection starts from the context."
    )
