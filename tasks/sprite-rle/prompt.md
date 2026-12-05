Implement `rle_encode` and `rle_decode` in `rle.py`.

This is a byte-wise run-length encoding used for small sprite buffers.
Each packet is two bytes: a count from 1 to 255, then the repeated value.
A run longer than 255 bytes is split into consecutive packets.
An empty input encodes and decodes to empty bytes.

`rle_decode` raises `ValueError` when the stream has an odd length or a
count of zero.

```python
def rle_encode(data: bytes) -> bytes:
    ...

def rle_decode(data: bytes) -> bytes:
    ...
```
