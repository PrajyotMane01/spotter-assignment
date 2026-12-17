"""Decoder for HERE flexible polylines.

Format: https://github.com/heremaps/flexible-polyline
Returns (lng, lat) pairs, the order used everywhere else in this project.
"""

_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
_VALUES = {char: i for i, char in enumerate(_ALPHABET)}


def decode(encoded):
    pos = 0

    def read(signed):
        nonlocal pos
        result = shift = 0
        while True:
            try:
                value = _VALUES[encoded[pos]]
            except (IndexError, KeyError):
                raise ValueError("invalid flexible polyline") from None
            pos += 1
            result |= (value & 0x1F) << shift
            if not value & 0x20:
                break
            shift += 5
        if signed:
            return ~(result >> 1) if result & 1 else result >> 1
        return result

    if read(signed=False) != 1:
        raise ValueError("unsupported flexible polyline version")
    header = read(signed=False)
    precision = header & 0x0F
    has_third_dim = (header >> 4) & 0x07 != 0
    scale = 10**precision

    coords = []
    lat = lng = 0
    while pos < len(encoded):
        lat += read(signed=True)
        lng += read(signed=True)
        if has_third_dim:
            read(signed=True)
        coords.append((lng / scale, lat / scale))
    return coords
