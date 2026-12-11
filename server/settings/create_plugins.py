from ayon_server.settings import BaseSettingsModel, SettingsField


def create_shot_clip_overrides_enum() -> list[dict[str, str]]:
    return [
        {"value": "hierarchy", "label": "Shot parent hierarchy"},
        {"value": "useShotName", "label": "Use Shot Name"},
        {"value": "clipRename", "label": "Rename Clips"},
        {"value": "clipName", "label": "Clip name template"},
        {"value": "segmentIndex", "label": "Accept segment order"},
        {"value": "countFrom", "label": "Count sequence from"},
        {"value": "countSteps", "label": "Stepping number"},
        {"value": "folder", "label": "{folder}"},
        {"value": "episode", "label": "{episode}"},
        {"value": "sequence", "label": "{sequence}"},
        {"value": "track", "label": "{track}"},
        {"value": "shot", "label": "{shot}"},
        {"value": "vSyncOn", "label": "Enable Vertical Sync"},
        {"value": "export_audio", "label": "Include audio"},
        {"value": "sourceResolution", "label": "Source resolution"},
        {"value": "workfileFrameStart", "label": "Workfiles Start Frame"},
        {"value": "handleStart", "label": "Handle start (head)"},
        {"value": "handleEnd", "label": "Handle end (tail)"},
        {"value": "includeHandles", "label": "Enable handles including"},
        {"value": "retimedHandles", "label": "Enable retimed handles"},
        {
            "value": "retimedFramerange",
            "label": "Enable retimed shot frameranges"
        },
    ]


class CreateShotClipModel(BaseSettingsModel):
    hierarchy: str = SettingsField(
        "shot",
        title="Shot parent hierarchy",
        section="Shot Hierarchy And Rename Settings"
    )
    useShotName: bool = SettingsField(
        True,
        title="Use Shot Name",
    )
    clipRename: bool = SettingsField(
        False,
        title="Rename clips",
    )
    clipName: str = SettingsField(
        "{sequence}{shot}",
        title="Clip name template"
    )
    segmentIndex: bool = SettingsField(
        True,
        title="Accept segment order"
    )
    countFrom: int = SettingsField(
        10,
        title="Count sequence from"
    )
    countSteps: int = SettingsField(
        10,
        title="Stepping number"
    )

    folder: str = SettingsField(
        "shots",
        title="{folder}",
        section="Shot Template Keywords"
    )
    episode: str = SettingsField(
        "ep01",
        title="{episode}"
    )
    sequence: str = SettingsField(
        "a",
        title="{sequence}"
    )
    track: str = SettingsField(
        "{_track_}",
        title="{track}"
    )
    shot: str = SettingsField(
        "####",
        title="{shot}"
    )

    vSyncOn: bool = SettingsField(
        False,
        title="Enable Vertical Sync",
        section="Vertical Synchronization Of Attributes"
    )

    export_audio: bool = SettingsField(
        False,
        title="Include audio",
    )

    sourceResolution: bool = SettingsField(
        False,
        title="Source resolution",
    )

    workfileFrameStart: int = SettingsField(
        1001,
        title="Workfiles Start Frame",
        section="Shot Attributes"
    )
    handleStart: int = SettingsField(
        10,
        title="Handle start (head)"
    )
    handleEnd: int = SettingsField(
        10,
        title="Handle end (tail)"
    )
    includeHandles: bool = SettingsField(
        False,
        title="Enable handles including"
    )
    retimedHandles: bool = SettingsField(
        True,
        title="Enable retimed handles"
    )
    retimedFramerange: bool = SettingsField(
        True,
        title="Enable retimed shot frameranges"
    )
    overrides: list[str] = SettingsField(
        section="Exposed overrides",
        title="Exposed Overrides",
        description=(
            "Expose the attribute in this list to the user when publishing."
        ),
        enum_resolver=create_shot_clip_overrides_enum,
        default_factory=list,
    )
    plate_product_types: list[str] = SettingsField(
        default_factory=list,
        title="Plate product types",
        description="Optional list of product types for plate products.",
    )


class CollectShotClipInstancesModels(BaseSettingsModel):
    collectSelectedInstance: bool = SettingsField(
        False,
        title="Collect only instances from selected clips.",
        description=(
            "This feature allows to restrict instance "
            "collection to selected timeline clips "
            "in the active sequence."
        )
    )


class BatchWriteFileModel(BaseSettingsModel):
    node_name: str = SettingsField(
        "RenderFlame",
        title="Node name",
    )
    media_path: str = SettingsField(
        "",
        title="Media path",
    )
    frame_padding: int = SettingsField(
        4,
        title="Frame padding",
    )
    compress_mode: str = SettingsField(
        "DWAA",
        title="Compress mode",
    )
    include_setup: bool = SettingsField(
        True,
        title="Include setup",
    )
    include_setup_path: str = SettingsField(
        "<batch name>_flame_v<iteration###>",
        title="Include setup path",
    )
    create_clip: bool = SettingsField(
        False,
        title="Create clip",
    )
    shot_name: str = SettingsField(
        "<batch name>",
        title="Shot name",
    )
    media_path_pattern: str = SettingsField(
        (
            "renders/flame/<name>/v<iteration###>/"
            "<batch name><name>_v<iteration###>"
        ),
        title="Media path pattern",
    )


class CreatePluginsModel(BaseSettingsModel):
    CreateShotClip: CreateShotClipModel = SettingsField(
        default_factory=CreateShotClipModel,
        title="Create Shot Clip"
    )
    CollectShotClip: CollectShotClipInstancesModels = SettingsField(
        default_factory=CollectShotClipInstancesModels,
        title="Collect Shot Clip instances"
    )
    CreateBatchRender: BatchWriteFileModel = SettingsField(
        default_factory=BatchWriteFileModel,
        title="Create Batch Render"
    )


DEFAULT_CREATE_SETTINGS = {
    "CreateShotClip": {
        "hierarchy": "{folder}/{sequence}",
        "useShotName": True,
        "clipRename": False,
        "clipName": "{sequence}{shot}",
        "segmentIndex": True,
        "countFrom": 10,
        "countSteps": 10,
        "folder": "shots",
        "episode": "ep01",
        "sequence": "a",
        "track": "{_track_}",
        "shot": "####",
        "vSyncOn": False,
        "export_audio": False,
        "sourceResolution": False,
        "workfileFrameStart": 1001,
        "handleStart": 5,
        "handleEnd": 5,
        "includeHandles": False,
        "retimedHandles": True,
        "retimedFramerange": True,
        "overrides": [
            # Expose all by default
            "hierarchy",
            "useShotName",
            "clipRename",
            "clipName",
            "segmentIndex",
            "countFrom",
            "countSteps",
            "folder",
            "episode",
            "sequence",
            "track",
            "shot",
            "vSyncOn",
            "export_audio",
            "sourceResolution",
            "workfileFrameStart",
            "handleStart",
            "handleEnd",
            "includeHandles",
            "retimedHandles",
            "retimedFramerange",
        ],
        "plate_product_types": [],
    },
    "CollectShotClip": {
        "collectSelectedInstance": False,
    },
    "CreateBatchRender": {
        "node_name": "RenderFlame",
        "media_path": "",
        "frame_padding": 4,
        "compress_mode": "DWAA",
        "include_setup": True,
        "include_setup_path": "<batch name>_flame_v<iteration###>",
        "create_clip": False,
        "shot_name": "<batch name>",
        "media_path_pattern": (
            "renders/flame/<name>/v<iteration###>/"
            "<batch name><name>_v<iteration###>"
        ),
    },
}
