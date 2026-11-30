"""Bounded font scaling helpers for the desktop UI."""
MIN_SCALE = 0.8
MAX_SCALE = 1.6
SCALE_STEP = 0.1


def adjust_scale(current: float, delta: float) -> float:
    """Apply a scale delta and clamp to the supported range."""
    value = round(float(current) + float(delta), 2)
    return min(MAX_SCALE, max(MIN_SCALE, value))


def scaled_size(base_size: int, scale: float) -> int:
    """Return a readable integer font size with a minimum of 8 points."""
    return max(8, round(int(base_size) * float(scale)))
