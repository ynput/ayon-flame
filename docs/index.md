# AYON Flame Addon API Reference

--8<-- "README.md:2"

## Workfiles

Flame has more than one kind of workfile, and AYON matches files and
workfile hosts by file extension. Every kind therefore owns a unique,
explicit extension and never a generic one such as `.json`:

| Workfile | Extension | Opened from |
| --- | --- | --- |
| Batch group, a consolidated JSON document | `.flamebatch` | Batch menu > AYON > 4 - Work Files... |
| Editorial, a snapshot of the Timeline sequence (zip: JSON and a Flame archive) | `.flameedit` | Flame main menu > AYON > 2 - Work Files..., Timeline menu > AYON > 4 - Work Files... |

The workfile hosts (`FlameBatchHost`, `FlameEditorialHost`) have the same
host name as the registered `FlameHost` (`flame`): workfile templates and
settings are found by host name. Each Workfiles tool is built with
its own host instance. Each Workfiles tool lists only the files of its own
extension, so the version stacks of different kinds do not mix. A new kind
of workfile needs a new extension and a new entry in
`ayon_flame/constants.py`.

### Editorial workfile

A Flame sequence has no file of its own, it lives in the project
database. Saving an editorial workfile therefore makes a versioned
snapshot of the sequence open in the Timeline:

1. Flame saves the project (`Save Project`).
2. The sequence is copied into the **AYON Workfiles** library of the
   workspace, named after the workfile (`sh010_edit_v003`). Saving the
   same version again replaces its copy. Later edits of the working
   sequence never touch the copy.
3. The copy is archived with `flame_archive`, metadata only: no
   sources, no cached media, no TimelineFX renders, no maps. The archive
   is a few hundred KB.
4. The `.flameedit` file is a zip of `workfile.json` (Flame project and
   version, sequence, snapshot, AYON context) and that archive.

Opening a version copies its snapshot to the desktop (the `Sequences`
reel, else the first reel) under the sequence name and opens it in the
Timeline. The snapshot stays as saved, so a version can be opened any
number of times.

When the snapshot is not in the Flame project (another project, library
deleted), the archive is unpacked next to the workfile
(`.sh010_edit_v003_archive/`) and a dialog shows its path: restore it
from MediaHub > Archives into the **AYON Workfiles** library and open the
workfile again. A running Flame locks its project, so `flame_archive`
cannot restore into it from a script. An archive of a newer Flame does
not restore in an older one, the dialog says so instead.

Media is not in the archive. After a restore, clips of linked media
reconnect to their files, clips of missing files are offline and are
relinked in MediaHub, TimelineFX are rendered again. Media that only
exists in the Flame cache (no source file) cannot come back from the
archive.

When `flame_archive` fails or is missing, the workfile is saved without
the archive (a warning in the log): the version is then the snapshot in
the project only. Workfiles of the first version of this host (a plain
JSON reference, no snapshot) still open the sequence they name.

The published Batch workfile has the same `.flamebatch` extension, so it is
listed among the published workfiles of the task. Batch workfiles published
before this change are `.json` and stay loadable with the Batch loader.

### Launch

Flame follows the core settings to open the last workfile and the
Workfiles tool on start. It does it once per launch from AYON, not again
after a Flame project switch. Opening the last workfile is on by default
for every host (core `last_workfile_on_startup`). Add a profile for
`flame` to turn it off.

- A `.flamebatch` opens as a new batch group on the Batch page. A
  `.flameedit` opens a copy of its snapshot on the Timeline page
  (section "Editorial workfile").
- The launcher picks the highest version across both extensions, or the
  workfile selected in the launcher. Each kind has its own version
  numbers, so a task with both kinds opens the higher number, not the
  most recent file.
- A launch reopens the batch group linked to the workfile when a Flame
  project save kept its link and the workfile is unchanged since.
  Otherwise it adds a batch group, like opening from the Workfiles
  tool. Batch groups of earlier sessions stay on the desktop.
- A task without a workfile opens nothing. Save its first workfile from
  the Workfiles tool.
- The Workfiles tool on start matches the workfile kind. For a task
  without a workfile it is the editorial one. The Batch tool opens on
  the task of the current batch group, like from the Batch menu.

### Flame save

After a Save As or an Open from Work Files, or the workfile opened at
launch, each Flame project save rewrites the Batch workfile of the
current batch group. It keeps the same version. Save As in Work Files
makes a new version.

Project saves are control+S, the Save Project menu and every iteration
(Iterate button, command+S on the Batch schematic). A Batch publish
saves too while "Iterate Batch After Publish" is on. Auto-saves are
skipped. The Batch Save button and Save Desktop do not save the project.

Save before switching to another batch group: only the current one is
written. Nothing is written for a batch group not linked to a Batch
workfile: a group from the Batch loader, after a Batch Load And Replace,
or after a Flame restart or a project switch with no project save since
the last Save As, Open or publish.

The link of each batch group is kept in the Flame project folder
(`ayon/batch_workfiles`) after each Flame project save, auto-saves too.
Flame has just saved every batch group then, so the link survives a
Flame restart or crash. Known limit: when Flame quits after a Work
Files Save As or a publish, with no Flame project save in between, the
link is not kept. The next launch adds a copy, and that batch group is
not linked.

A Flame save or a publish does not write over a Batch workfile saved
elsewhere (another batch group, another Flame, another machine) since
AYON opened or saved it. A Flame save then shows a dialog once, and the
batch group is no longer linked. The artist uses Save As.

A project save warns in the Flame console when the current batch group
has AYON products but is not linked to a Batch workfile ("not linked to
a workfile"), or when its workfile is older than the last one
of the task. Open the right workfile from Work Files, or Save As.

Work Files > Save As asks before saving a new version from such a batch
group into its own task: the new version would become the last one, with
older work in it. A save into another task is not checked.

A Batch menu publish checks the same with the optional validator
*Validate Batch Workfile Is Latest*
(`flame/publish/ValidateBatchWorkfileLatest`, on by default).

Work Files selects the Batch workfile of the current batch group, and
Save As proposes its comment.

Setting: `flame/update_batch_workfile`, on by default.

### Publish source

The version source of a publish is the saved AYON workfile, not the Flame
placeholder:

- Batch publish: the Batch workfile linked to the published batch group,
  when it belongs to the task of the batch group's products. Without one
  (it was never saved, Flame was restarted before a project save, its
  products moved to another task) it is the last saved Batch workfile of
  that task.
  When the source is the linked Batch workfile, a Batch publish
  saves the published batch group to it before extracting, so it holds
  what is published. The last saved Batch workfile of the task is never
  written: the publish logs a warning instead. Follows
  `flame/update_batch_workfile`.
- Editorial publish: the editorial workfile saved or opened for the current
  task. It is not used for another task, e.g. after the context was changed
  in the Publisher.

### Batch publish version

A Batch publish follows the core setting "Follow workfile version"
(`core/publish/CollectAnatomyInstanceData`), like other hosts:

- On: the version of the Batch workfile above, e.g. v003 for
  `sh010_comp_v003.flamebatch`. A Flame save keeps that version, so a second
  publish from the same workfile has the same version. Add `flame` to the
  core "Validate Version" profiles to refuse it, else it overwrites the
  published version. Save As in Work Files before publishing again.
- Off (core default): the next version of the product.

The Flame iteration number is not used: Flame numbers jump and get reused.
