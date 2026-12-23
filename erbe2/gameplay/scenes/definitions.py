"""Scene definition records (IDA: k_scene_definitions)."""
from __future__ import annotations


class SceneInteractionObject:
    __slots__ = ("id", "name", "_left", "_top", "_right", "_bottom", "interaction_x", "interaction_y")

    def __init__(self, id, name, left, top, right, bottom, interaction_x, interaction_y):
        self.id = id
        self.name = name
        self._left = left
        self._top = top
        self._right = right
        self._bottom = bottom
        self.interaction_x = interaction_x
        self.interaction_y = interaction_y

    def contains(self, world_x: int, scene_y: int) -> bool:
        return self._left <= world_x <= self._right and self._top <= scene_y <= self._bottom


class SceneAnimationDefinition:
    __slots__ = ("graphics_offset", "frame_stride", "frame_count", "width", "height", "x", "y", "frame_indices")

    def __init__(self, graphics_offset, frame_stride, frame_count, width, height, x, y, frame_indices):
        self.graphics_offset = graphics_offset
        self.frame_stride = frame_stride
        self.frame_count = frame_count
        self.width = width
        self.height = height
        self.x = x
        self.y = y
        self.frame_indices = frame_indices


class SceneDefinition:
    def __init__(self, scene_id, picture_file_name, object_file_name, object_graphics_bytes, scene_width,
                 overlay_command_words, objects, entry_x, entry_y, preserve_player_position, horizon_y,
                 scale_numerator, scale_denominator, animations=None, alternate_palette_words=None,
                 route_points=None):
        self.scene_id = scene_id
        self.picture_file_name = picture_file_name
        self.object_file_name = object_file_name
        self.object_graphics_bytes = object_graphics_bytes
        self.scene_width = scene_width
        self.overlay_command_words = overlay_command_words
        self.objects = objects
        self.object_count = len(objects)
        self.entry_x = entry_x
        self.entry_y = entry_y
        self.preserve_player_position = preserve_player_position
        self.horizon_y = horizon_y
        self.scale_numerator = scale_numerator
        self.scale_denominator = scale_denominator
        self.animations = animations or []
        self.alternate_palette_words = alternate_palette_words
        self.route_points = route_points

    def find_object(self, object_id):
        for scene_object in self.objects:
            if scene_object.id is object_id:
                return scene_object
        return None
