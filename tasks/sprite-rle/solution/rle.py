def rle_encode(data: bytes) -> bytes:
    encoded = bytearray()
    index = 0
    length = len(data)
    while index < length:
        value = data[index]
        end = index + 1
        while end < length and data[end] == value and (end - index) < 255:
            end += 1
        encoded.append(end - index)
        encoded.append(value)
        index = end
    return bytes(encoded)


def rle_decode(data: bytes) -> bytes:
    if len(data) % 2 != 0:
        raise ValueError("truncated RLE stream")
    decoded = bytearray()
    for index in range(0, len(data), 2):
        count = data[index]
        if count == 0:
            raise ValueError("zero-length run")
        decoded.extend([data[index + 1]] * count)
    return bytes(decoded)
