Implement `nearest_palette` in `palette.py`.

Map each RGB pixel to the index of the nearest color in `palette`.
Distance is squared Euclidean distance in RGB. When two palette entries
are equally close, pick the lower index. Channels are integers.

Raise `ValueError` when the palette is empty. An empty pixel list returns
an empty list.

```python
def nearest_palette(
    pixels: list[tuple[int, int, int]],
    palette: list[tuple[int, int, int]],
) -> list[int]:
    ...
```
