def encode_2bpp(rows: list[str]) -> bytes:
    if len(rows) != 8:
        raise ValueError("expected 8 rows of 8 pixels using digits 0-3")
    for row in rows:
        if len(row) != 8 or any(char not in "0123" for char in row):
            raise ValueError("expected 8 rows of 8 pixels using digits 0-3")
    encoded = bytearray()
    for row in rows:
        low = 0
        high = 0
        for char in row:
            value = ord(char) - ord("0")
            low = ((low << 1) | (value & 1)) & 0xFF
            high = ((high << 1) | ((value >> 1) & 1)) & 0xFF
        encoded.append(low)
        encoded.append(high)
    return bytes(encoded)
