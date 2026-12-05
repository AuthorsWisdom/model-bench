def nearest_palette(
    pixels: list[tuple[int, int, int]],
    palette: list[tuple[int, int, int]],
) -> list[int]:
    if not palette:
        raise ValueError("palette is empty")
    indexes: list[int] = []
    for pixel in pixels:
        best_index = 0
        best_distance: int | None = None
        for index, color in enumerate(palette):
            distance = sum((channel - target) ** 2 for channel, target in zip(pixel, color))
            if best_distance is None or distance < best_distance:
                best_distance = distance
                best_index = index
        indexes.append(best_index)
    return indexes
