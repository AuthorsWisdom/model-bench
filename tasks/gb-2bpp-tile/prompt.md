Implement `encode_2bpp` in `tile.py`.

A Game Boy tile is an 8×8 image with four colors, values 0, 1, 2, and 3.
The argument is eight strings. Each string is eight characters, one pixel,
left to right. Return the 16-byte 2bpp encoding used by the Game Boy:

* 16 bytes, two per row, top row first
* the first byte of a row holds bit 0 of each pixel
* the second byte holds bit 1 of each pixel
* the leftmost pixel is bit 7 of each byte

Raise `ValueError` when the grid is not 8×8 or a character is not `0`-`3`.

```python
def encode_2bpp(rows: list[str]) -> bytes:
    ...
```

For example, a row `"32100000"` encodes as the two bytes `0xA0, 0xC0`.
