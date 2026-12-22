import pytest
from ayon_flame.api import editorial_workfile


@pytest.fixture(autouse=True)
def _restore_editorial():
    state = editorial_workfile._CURRENT_WORKFILE
    previous = dict(state)
    state.update(
        flame_project=None, folder_path=None, task_name=None, path=None
    )
    yield
    state.update(previous)
