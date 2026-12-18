"""Editorial workfile of the Flame host.

Flame keeps timelines in its project database, a sequence has no file of
its own. An editorial workfile is therefore a versioned snapshot of the
sequence open in the Timeline:

- The sequence is copied into the 'AYON Workfiles' library of the Flame
  project, named after the workfile ('sh010_edit_v003'). The copy is the
  commit point: later edits of the working sequence do not touch it.
- The copy is archived with Flame's 'flame_archive' (metadata only: no
  media, no renders), so the version also exists outside the project.
- The '.flameedit' file is a zip of 'workfile.json' (Flame project,
  sequence, snapshot, AYON context) and that archive.

Opening a workfile copies its snapshot back to the desktop and opens the
copy in the Timeline, the snapshot stays as it was saved. A running Flame
locks its project, 'flame_archive' cannot restore into it: when the
snapshot is not in the project (another project, library deleted), the
archive is unpacked next to the workfile and the artist restores it from
MediaHub > Archives.

Workfiles of the first version of this host (a plain JSON reference to a
sequence, no snapshot) still open: the sequence is found by name and uid.
"""
import json
import os
import shlex
import shutil
import tempfile
import zipfile
from typing import Any, Dict, List, Optional

import flame

from ayon_core.lib import Logger

from .utils import get_flame_version

log = Logger.get_logger(__name__)

# Auto-creator of the editorial workfile product, the only product
# published as an OTIO file.
EDITORIAL_WORKFILE_CREATOR = "io.ayon.creators.flame.workfile"

# Library of the Flame workspace holding the snapshot of every editorial
# workfile version.
WORKFILE_LIBRARY_NAME = "AYON Workfiles"

# Flame's command line archiving tool, same path on Linux and macOS.
FLAME_ARCHIVE = "/opt/Autodesk/io/bin/flame_archive"

# Files inside the '.flameedit' zip.
MANIFEST_NAME = "workfile.json"
ARCHIVE_FOLDER = "archive"
FORMAT_VERSION = 2

# Shortcut description of Flame's native project save.
_SAVE_PROJECT_SHORTCUT = "Save Project"

# Capacity of the archive in GB. Only metadata is archived, the capacity
# is an upper limit, not an allocation.
_ARCHIVE_CAPACITY_GB = 10

# The host object is re-created by every Flame menu hook, so the current
# workfile lives at module level for the whole Flame session, together
# with the Flame project and the AYON folder and task it was saved or
# opened in.
_CURRENT_WORKFILE = {
    "flame_project": None,
    "folder_path": None,
    "task_name": None,
    "path": None,
}


def _get_session_context() -> Dict[str, Optional[str]]:
    """Return the folder path and task name of the AYON session.

    Core sets the session before it saves or opens a workfile, so this is
    the context of the workfile at those moments.
    """
    return {
        "folder_path": os.environ.get("AYON_FOLDER_PATH"),
        "task_name": os.environ.get("AYON_TASK_NAME"),
    }


def _get_value(attribute: Any) -> Any:
    """Return the value of a Flame PyAttribute or of a plain value."""
    if hasattr(attribute, "get_value"):
        return attribute.get_value()
    return attribute


def get_current_editorial_workfile() -> Optional[str]:
    """Return the editorial workfile saved or opened for the current task.

    The workfile belongs to the Flame project and to the AYON folder and
    task it was saved or opened in. It is not the current workfile of
    another task, e.g. after the context was changed in the Publisher.
    """
    if (
        _CURRENT_WORKFILE["flame_project"]
        != flame.project.current_project.name
    ):
        return None

    session = _get_session_context()
    if (
        _CURRENT_WORKFILE["folder_path"] != session["folder_path"]
        or _CURRENT_WORKFILE["task_name"] != session["task_name"]
    ):
        return None
    return _CURRENT_WORKFILE["path"]


def set_current_editorial_workfile(filepath: Optional[str]):
    """Remember the workfile of the current Flame project and AYON task."""
    _CURRENT_WORKFILE["flame_project"] = flame.project.current_project.name
    _CURRENT_WORKFILE.update(_get_session_context())
    _CURRENT_WORKFILE["path"] = (
        os.path.normpath(filepath) if filepath else None
    )


def get_timeline_sequence() -> Optional["flame.PySequence"]:
    """Return the sequence opened in the Timeline, if any."""
    clip = flame.timeline.clip
    if isinstance(clip, flame.PySequence):
        return clip
    return None


def save_flame_project():
    """Save the Flame project natively, as the artist would.

    Raises:
        RuntimeError: When Flame did not run the save. An editorial
            workfile must not claim a project that was not saved.
    """
    try:
        flame.execute_shortcut(_SAVE_PROJECT_SHORTCUT)
    except Exception as error:
        raise RuntimeError(
            f"Flame project could not be saved with the "
            f"'{_SAVE_PROJECT_SHORTCUT}' shortcut: {error}"
        ) from error


# --- Snapshot -------------------------------------------------------------


def get_workfile_library(create: bool = True):
    """Return the 'AYON Workfiles' library of the current workspace, open.

    Args:
        create (bool): Create the library when it does not exist.
    """
    workspace = flame.projects.current_project.current_workspace
    library = None
    for item in workspace.libraries:
        if _get_value(item.name) == WORKFILE_LIBRARY_NAME:
            library = item
            break
    if library is None:
        if not create:
            return None
        library = workspace.create_library(WORKFILE_LIBRARY_NAME)
    if not _get_value(library.opened):
        library.open()
    return library


def _snapshot_name(filepath: str) -> str:
    return os.path.splitext(os.path.basename(filepath))[0]


def create_snapshot(sequence, name: str):
    """Copy a sequence into the workfile library as its snapshot.

    A snapshot of the same name (the same workfile saved again) is
    replaced.
    """
    library = get_workfile_library()
    for item in list(library.sequences):
        if _get_value(item.name) == name:
            flame.delete(item, confirm=False)

    copied = flame.media_panel.copy(sequence, library)
    if not copied:
        raise RuntimeError(
            f"Flame did not copy sequence '{_get_value(sequence.name)}' "
            f"into library '{WORKFILE_LIBRARY_NAME}'."
        )
    snapshot = copied[0]
    snapshot.name.set_value(name)
    # flame_archive reads the library from disk.
    library.commit()
    return snapshot


def find_snapshot(snapshot_data: Optional[Dict[str, Any]]):
    """Find the snapshot of a workfile in the current Flame project."""
    if not snapshot_data or not snapshot_data.get("uid"):
        return None
    try:
        found = flame.find_by_uid(snapshot_data["uid"])
    except Exception:
        found = None
    if isinstance(found, (list, tuple)):
        found = found[0] if found else None
    if isinstance(found, flame.PySequence):
        return found

    # The uid changes when the library is restored from an archive.
    library = get_workfile_library(create=False)
    if library is None:
        return None
    for item in library.sequences:
        if _get_value(item.name) == snapshot_data.get("name"):
            return item
    return None


def _get_desktop_reel():
    """Return the reel of the desktop opened workfiles are copied to."""
    desktop = flame.projects.current_project.current_workspace.desktop
    reels = [
        reel
        for reel_group in desktop.reel_groups
        for reel in reel_group.reels
    ]
    for reel in reels:
        if _get_value(reel.name) == "Sequences":
            return reel
    if not reels:
        raise RuntimeError("The Flame desktop has no reel.")
    return reels[0]


def restore_snapshot(snapshot, name: str):
    """Copy a snapshot to the desktop as a working sequence."""
    copied = flame.media_panel.copy(snapshot, _get_desktop_reel())
    if not copied:
        raise RuntimeError(
            f"Flame did not copy snapshot '{_get_value(snapshot.name)}' "
            "to the desktop."
        )
    sequence = copied[0]
    sequence.name.set_value(name)
    return sequence


# --- Archive --------------------------------------------------------------


def _run_flame_archive(args: List[str]) -> str:
    """Run flame_archive through Flame's process daemon.

    Raises:
        RuntimeError: The command failed.
    """
    command = " ".join(shlex.quote(arg) for arg in [FLAME_ARCHIVE] + args)
    result = flame.execute_command(
        command,
        blocking=True,
        shell=True,
        capture_stdout=True,
        capture_stderr=True,
    )
    returncode, stdout, stderr = (tuple(result) + (None, "", ""))[:3]
    if returncode != 0:
        output = (stderr or stdout or "").strip().splitlines()[-5:]
        raise RuntimeError(
            "flame_archive {} failed ({}): {}".format(
                args[0], returncode, " ".join(output)
            )
        )
    return stdout or ""


def archive_snapshot(snapshot, archive_path: str, session_name: str):
    """Archive a snapshot into a new file archive, metadata only.

    Media stays where it is: sources (linked or cached) and renders are
    not copied, TimelineFX are rendered again after a restore.
    """
    if not os.path.exists(FLAME_ARCHIVE):
        raise RuntimeError(f"Flame archiving tool not found: {FLAME_ARCHIVE}")
    _run_flame_archive([
        "-f", "-F", archive_path,
        "-n", session_name,
        "-i", str(_ARCHIVE_CAPACITY_GB),
    ])
    _run_flame_archive([
        "-a", session_name,
        "-E", snapshot.get_wiretap_node_id(),
        "-k", "-O", "sources,renders,maps",
        "-F", archive_path,
    ])


def list_archive(archive_path: str) -> str:
    """Return the table of contents of a file archive."""
    return _run_flame_archive(["-l", "-F", archive_path])


# --- Workfile file --------------------------------------------------------


def get_editorial_state(context: Dict[str, Any]) -> Dict[str, Any]:
    """Collect what the editorial workfile refers to.

    Args:
        context (dict[str, Any]): AYON context with 'project_name',
            'folder_path' and 'task_name'.
    """
    sequence_data = None
    sequence = get_timeline_sequence()
    if sequence is not None:
        sequence_data = {
            "name": _get_value(sequence.name),
            "uid": _get_value(sequence.uid),
        }

    return {
        "format_version": FORMAT_VERSION,
        "flame_project": flame.project.current_project.name,
        "flame_version": get_flame_version()["full"],
        "sequence": sequence_data,
        "snapshot": None,
        "archive": None,
        "context": {
            "project_name": context["project_name"],
            "folder_path": context["folder_path"],
            "task_name": context["task_name"],
        },
    }


def read_editorial_workfile(filepath: str) -> Dict[str, Any]:
    """Return the data of an editorial workfile, zip or plain JSON."""
    if zipfile.is_zipfile(filepath):
        with zipfile.ZipFile(filepath) as archive:
            return json.loads(archive.read(MANIFEST_NAME).decode("utf-8"))
    with open(filepath, "r", encoding="utf-8") as stream:
        return json.load(stream)


def _write_workfile(filepath: str, data: Dict[str, Any], archive_dir):
    """Write the '.flameedit' zip next to the destination, then move it."""
    dirpath = os.path.dirname(os.path.abspath(filepath))
    os.makedirs(dirpath, exist_ok=True)
    tmp_path = os.path.join(
        dirpath, ".{}.{}.tmp".format(os.path.basename(filepath), os.getpid())
    )
    try:
        manifest = json.dumps(data, indent=4)
        with zipfile.ZipFile(
            tmp_path, "w", compression=zipfile.ZIP_DEFLATED
        ) as stream:
            stream.writestr(MANIFEST_NAME, manifest)
            if archive_dir:
                for name in sorted(os.listdir(archive_dir)):
                    if name.endswith(".log"):
                        continue
                    stream.write(
                        os.path.join(archive_dir, name),
                        f"{ARCHIVE_FOLDER}/{name}",
                    )
        os.replace(tmp_path, filepath)
    except Exception as error:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise RuntimeError(
            f"Unable to save Flame editorial workfile '{filepath}': {error}"
        ) from error


def save_editorial_workfile(filepath: str, context: Dict[str, Any]):
    """Save the Flame project and write the editorial workfile.

    The sequence open in the Timeline is copied into the workfile library
    and archived. A failed archive does not fail the save: the snapshot
    in the project is the version, the archive only its copy outside the
    project. The file is written next to the destination and moved into
    place, so a failure never leaves a partial workfile behind.
    """
    save_flame_project()
    data = get_editorial_state(context)
    name = _snapshot_name(filepath)

    snapshot = None
    sequence = get_timeline_sequence()
    if sequence is not None:
        snapshot = create_snapshot(sequence, name)
        data["snapshot"] = {
            "name": name,
            "uid": _get_value(snapshot.uid),
            "library": WORKFILE_LIBRARY_NAME,
        }

    work_dir = tempfile.mkdtemp(prefix="ayon_flameedit_")
    try:
        archive_dir = None
        if snapshot is not None:
            archive_dir = os.path.join(work_dir, ARCHIVE_FOLDER)
            os.makedirs(archive_dir)
            try:
                archive_snapshot(
                    snapshot, os.path.join(archive_dir, name), name
                )
                data["archive"] = {"file": f"{ARCHIVE_FOLDER}/{name}"}
            except Exception as error:
                log.warning(
                    "Snapshot '%s' was not archived, the workfile holds "
                    "the snapshot in the Flame project only: %s",
                    name, error,
                )
                archive_dir = None
        _write_workfile(filepath, data, archive_dir)
    except Exception:
        if snapshot is not None:
            try:
                flame.delete(snapshot, confirm=False)
            except Exception:
                pass
        raise
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

    set_current_editorial_workfile(filepath)


def extract_archive(filepath: str) -> Optional[str]:
    """Unpack the archive of a workfile next to it, for a manual restore.

    Returns:
        Optional[str]: Path of the file archive, None when the workfile
            has no archive.
    """
    data = read_editorial_workfile(filepath)
    if not data.get("archive") or not zipfile.is_zipfile(filepath):
        return None

    target_dir = os.path.join(
        os.path.dirname(os.path.abspath(filepath)),
        ".{}_archive".format(_snapshot_name(filepath)),
    )
    os.makedirs(target_dir, exist_ok=True)
    prefix = f"{ARCHIVE_FOLDER}/"
    with zipfile.ZipFile(filepath) as archive:
        for member in archive.namelist():
            if not member.startswith(prefix) or member.endswith("/"):
                continue
            dst = os.path.join(target_dir, os.path.basename(member))
            with archive.open(member) as src, open(dst, "wb") as out:
                shutil.copyfileobj(src, out)
    return os.path.join(
        target_dir, os.path.basename(data["archive"]["file"])
    )


def _version_parts(text: Any) -> List[int]:
    parts = []
    for part in str(text).replace("-", ".").split("."):
        if not part.isdigit():
            break
        parts.append(int(part))
    return parts


def is_newer_flame(version: Optional[str]) -> bool:
    """Whether a workfile was saved by a newer Flame than the running one.

    An archive of a newer Flame does not restore in an older one.
    """
    if not version:
        return False
    return (
        _version_parts(version)[:2]
        > _version_parts(get_flame_version()["full"])[:2]
    )


def _find_sequence(name: str, uid: Optional[str]):
    """Find a sequence of the current project, preferring the same uid."""
    sequences = [
        item
        for item in flame.find_by_name(name)
        if isinstance(item, flame.PySequence)
    ]
    for sequence in sequences:
        if uid and _get_value(sequence.uid) == uid:
            return sequence
    return sequences[0] if sequences else None


def _show_restore_dialog(
    filepath: str, archive_path: Optional[str], reason: str
):
    name = os.path.basename(filepath)
    text = f"The snapshot of {name} is not in this Flame project.\n\n"
    if archive_path:
        text += (
            "Restore it from MediaHub > Archives:\n"
            f"{archive_path}\n\n"
            f"into library '{WORKFILE_LIBRARY_NAME}', then open the "
            "workfile again."
        )
        try:
            flame.mediahub.archives.set_path(archive_path)
        except Exception:
            pass
    else:
        text += reason
    flame.messages.show_in_dialog(
        "AYON: workfile snapshot missing", text, "warning", ["OK"]
    )


def open_editorial_workfile(filepath: str):
    """Open the snapshot of the editorial workfile in the Timeline."""
    data = read_editorial_workfile(filepath)
    set_current_editorial_workfile(filepath)

    project_name = flame.project.current_project.name
    if data.get("flame_project") != project_name:
        log.warning(
            "Workfile '%s' was saved in Flame project '%s', the current "
            "Flame project is '%s'.",
            filepath, data.get("flame_project"), project_name,
        )

    sequence_data = data.get("sequence")
    if not sequence_data:
        log.info("Workfile '%s' does not reference a sequence.", filepath)
        return

    if "snapshot" not in data:
        # First version of the editorial workfile: a reference only.
        sequence = _find_sequence(
            sequence_data["name"], sequence_data.get("uid")
        )
        if sequence is None:
            log.warning(
                "Sequence '%s' referenced by '%s' was not found in the "
                "Flame project.", sequence_data["name"], filepath,
            )
            return
    else:
        snapshot = find_snapshot(data["snapshot"])
        if snapshot is None:
            archive_path = None
            reason = "The workfile has no archive."
            if is_newer_flame(data.get("flame_version")):
                reason = (
                    f"It was saved by Flame {data.get('flame_version')}, "
                    "its archive does not restore in Flame "
                    f"{get_flame_version()['full']}."
                )
            else:
                archive_path = extract_archive(filepath)
            log.warning(
                "Snapshot of '%s' not found in Flame project '%s'.",
                filepath, project_name,
            )
            _show_restore_dialog(filepath, archive_path, reason)
            return
        sequence = restore_snapshot(snapshot, sequence_data["name"])

    sequence.open()
    flame.set_current_tab("Timeline")
