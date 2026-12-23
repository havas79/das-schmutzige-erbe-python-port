"""Peter, the player character: walking, routing and perspective scaling (IDA: RenderPlayerFrameAtPosition)."""
from __future__ import annotations

from ..assets import PlanarTextureBank

FRAME_WIDTH = 32
FRAME_HEIGHT = 64
FRAME_STRIDE = 1280
FRAME_COUNT = 24
WALK_DOWN = [0, 0, 1, 1, 2, 2, 3, 3, 4, 4]
WALK_UP = [5, 5, 6, 6, 7, 7, 8, 8, 9, 9]
WALK_LEFT = [10, 10, 10, 11, 11, 11, 12, 12, 12, 13, 13, 13, 14, 14, 14, 15, 15, 15, 16, 16, 16]
WALK_RIGHT = [17, 17, 17, 18, 18, 18, 19, 19, 19, 20, 20, 20, 21, 21, 21, 22, 22, 22, 23, 23, 23]


def _cdiv(a: int, b: int) -> int:
    """C# integer division (truncates toward zero)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


class PlayerRenderer:
    def __init__(self, frames, x, y, horizon_y, scale_numerator, scale_denominator):
        self._frames = frames
        self.x = x
        self.y = y
        self._horizon_y = horizon_y
        self._scale_numerator = scale_numerator
        self._scale_denominator = scale_denominator
        self._current_frame = 0
        self._walk_frame_cursor = 0
        self._walk_frames = WALK_DOWN
        self._walk_start_x = 0
        self._walk_start_y = 0
        self._walk_step = 0
        self._walk_step_count = 0
        self._walk_target_index = 0
        self._walk_targets = []
        self._walk_target_x = 0
        self._walk_target_y = 0

    @property
    def viewport_scroll_x(self) -> int:
        return min(max(self.x - 144, 0), 319)

    @property
    def is_walking(self) -> bool:
        return self._walk_step_count != 0

    @staticmethod
    def load(path, palette, x, y, horizon_y, scale_numerator, scale_denominator) -> "PlayerRenderer":
        frames = PlanarTextureBank.load(path, 0, FRAME_STRIDE, FRAME_COUNT, FRAME_WIDTH, FRAME_HEIGHT, palette, 0)
        frames.replace_pixel_with_transparency(0, 31, 63, 30, palette)
        return PlayerRenderer(frames, x, y, horizon_y, scale_numerator, scale_denominator)

    def start_walk(self, target_x: int, target_y: int, route_points=None) -> bool:
        self._walk_targets = self._build_walk_targets(target_x, target_y, route_points)
        self._walk_target_index = 0
        if not self._walk_targets:
            self._current_frame = 0
            return False
        self._start_current_segment()
        return True

    def _start_current_segment(self) -> None:
        target_x, target_y = self._walk_targets[self._walk_target_index]
        self._walk_start_x = self.x
        self._walk_start_y = self.y
        self._walk_target_x = target_x
        self._walk_target_y = target_y
        self._walk_step = 0
        horizontal = abs(target_x - self.x)
        distance = horizontal if horizontal != 0 else abs(target_y - self.y)
        self._walk_step_count = max(1, (distance + 1) // 2)
        self._walk_frames = self._select_walk_frames(target_x, target_y)
        self._current_frame = self._walk_frames[0]
        self._walk_frame_cursor = 1

    def update(self, pal_ticks: int) -> bool:
        if not self.is_walking:
            return False
        for _ in range(pal_ticks):
            self._walk_step += 1
            if self._walk_step >= self._walk_step_count:
                self.x = self._walk_target_x
                self.y = self._walk_target_y
                self._walk_target_index += 1
                if self._walk_target_index == len(self._walk_targets):
                    self._walk_step_count = 0
                    self._walk_targets = []
                    self._current_frame = 0
                    return True
                self._start_current_segment()
                continue
            self.x = self._walk_start_x + _cdiv((self._walk_target_x - self._walk_start_x) * self._walk_step,
                                                self._walk_step_count)
            self.y = self._walk_start_y + _cdiv((self._walk_target_y - self._walk_start_y) * self._walk_step,
                                                self._walk_step_count)
            self._current_frame = self._walk_frames[self._walk_frame_cursor]
            self._walk_frame_cursor = (self._walk_frame_cursor + 1) % len(self._walk_frames)
        return False

    def finish_walk(self) -> bool:
        """Jumps straight to the end of the current walk (double click). Returns False if not walking."""
        if not self.is_walking:
            return False
        self.x, self.y = self._walk_targets[-1]
        self._walk_step_count = 0
        self._walk_targets = []
        self._current_frame = 0
        return True

    def _build_walk_targets(self, target_x, target_y, route_points):
        targets = []

        def add(x, y):
            px, py = targets[-1] if targets else (self.x, self.y)
            if px != x or py != y:
                targets.append((x, y))

        if route_points is not None and len(route_points) == 4 and route_points[0] >= 0:
            left_x, left_y, right_x, right_y = route_points
            x = self.x
            if x <= target_x and left_x <= target_x and right_x >= x:
                if left_x > x or right_x <= x:
                    add(left_x, left_y)
                if left_x > target_x or right_x <= target_x:
                    add(right_x, right_y)
            elif x > target_x and right_x >= target_x and left_x <= x:
                if left_x > x or right_x <= x:
                    add(right_x, right_y)
                if left_x > target_x or right_x <= target_x:
                    add(left_x, left_y)
        add(target_x, target_y)
        return targets

    def draw(self, viewport) -> None:
        shrink = max(0, self._horizon_y - self.y) * self._scale_numerator // self._scale_denominator
        scaled_width = max(17, FRAME_WIDTH - shrink)
        scaled_y = self.y + max(0, FRAME_WIDTH - scaled_width) * 2
        scaled_height = FRAME_HEIGHT * scaled_width // FRAME_WIDTH
        viewport.draw_sprite(self._frames[self._current_frame], self.x, scaled_y, scaled_width, scaled_height)

    def apply_palette(self, palette) -> None:
        self._frames.apply_palette(palette)

    def _select_walk_frames(self, target_x, target_y):
        horizontal = abs(self.x - target_x)
        vertical = abs(self.y - target_y)
        if vertical * 16 >= horizontal:
            return WALK_DOWN if self.y < target_y else WALK_UP
        return WALK_RIGHT if self.x < target_x else WALK_LEFT
