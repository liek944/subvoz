"""Codificador QR ISO/IEC 18004 en modo Byte (versiones 1-10, nivel M) en Python puro."""
from __future__ import annotations

QUIET_ZONE = 4

# Versión -> (total_codewords, ec_codewords_por_bloque, num_bloques, centros_alineación)
_VERSION_SPECS: dict[int, tuple[int, int, int, tuple[int, ...]]] = {
    1: (26, 10, 1, ()),
    2: (44, 16, 1, (6, 18)),
    3: (70, 26, 1, (6, 22)),
    4: (100, 18, 2, (6, 26)),
    5: (134, 24, 2, (6, 30)),
    6: (172, 16, 4, (6, 34)),
    7: (196, 18, 4, (6, 22, 38)),
    8: (242, 22, 4, (6, 24, 42)),
    9: (292, 22, 5, (6, 26, 46)),
    10: (346, 26, 5, (6, 28, 50)),
}

_EC_FORMAT_M = 0b00
_FINDER_PAT_A = (True, False, True, True, True, False, True, False, False, False, False)
_FINDER_PAT_B = (False, False, False, False, True, False, True, True, True, False, True)


def _byte_capacity(version: int) -> int:
    total_cw, ec_per_blk, num_blks, _ = _VERSION_SPECS[version]
    data_cw = total_cw - ec_per_blk * num_blks
    # 4 bits de modo + 8 bits de longitud (v1-v9) o 16 bits (v10) => 2 o 3 bytes de cabecera.
    return data_cw - (2 if version <= 9 else 3)


def _choose_version(payload_len: int) -> int:
    for version in range(1, 11):
        if payload_len <= _byte_capacity(version):
            return version
    raise ValueError(f"Payload too large for QR versions 1-10 level M ({payload_len} > 213 bytes)")


def _gf_mul(x: int, y: int) -> int:
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _rs_divisor(degree: int) -> list[int]:
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            result[j] = _gf_mul(result[j], root)
            if j + 1 < degree:
                result[j] ^= result[j + 1]
        root = _gf_mul(root, 0x02)
    return result


def _rs_remainder(data: bytes, divisor: list[int]) -> bytes:
    result = [0] * len(divisor)
    for b in data:
        factor = b ^ result.pop(0)
        result.append(0)
        for i, coef in enumerate(divisor):
            result[i] ^= _gf_mul(coef, factor)
    return bytes(result)


def _encode_data_codewords(payload: bytes, version: int) -> bytes:
    total_cw, ec_per_blk, num_blks, _ = _VERSION_SPECS[version]
    data_cw = total_cw - ec_per_blk * num_blks
    cap_bits = data_cw * 8

    bits: list[int] = []

    def append_bits(val: int, count: int) -> None:
        for shift in range(count - 1, -1, -1):
            bits.append((val >> shift) & 1)

    append_bits(0b0100, 4)  # Modo Byte
    append_bits(len(payload), 8 if version <= 9 else 16)
    for b in payload:
        append_bits(b, 8)

    append_bits(0, min(4, cap_bits - len(bits)))
    append_bits(0, (8 - len(bits) % 8) % 8)

    out = bytearray()
    for i in range(0, len(bits), 8):
        byte = 0
        for bit in bits[i : i + 8]:
            byte = (byte << 1) | bit
        out.append(byte)

    pad = (0xEC, 0x11)
    pad_idx = 0
    while len(out) < data_cw:
        out.append(pad[pad_idx])
        pad_idx ^= 1
    return bytes(out)


def _interleave_with_ec(data: bytes, version: int) -> bytes:
    total_cw, ec_per_blk, num_blks, _ = _VERSION_SPECS[version]
    short_blks = num_blks - (total_cw % num_blks)
    short_data_len = (total_cw // num_blks) - ec_per_blk
    divisor = _rs_divisor(ec_per_blk)

    data_blocks: list[bytes] = []
    ecc_blocks: list[bytes] = []
    pos = 0
    for i in range(num_blks):
        blk_len = short_data_len + (0 if i < short_blks else 1)
        blk = data[pos : pos + blk_len]
        pos += blk_len
        data_blocks.append(blk)
        ecc_blocks.append(_rs_remainder(blk, divisor))

    out = bytearray()
    max_data_len = short_data_len + (1 if short_blks < num_blks else 0)
    for i in range(max_data_len):
        for blk in data_blocks:
            if i < len(blk):
                out.append(blk[i])
    for i in range(ec_per_blk):
        for ecc in ecc_blocks:
            out.append(ecc[i])
    return bytes(out)


def _draw_format_bits(modules: list[list[bool]], is_function: list[list[bool]], mask: int) -> None:
    size = len(modules)
    data = (_EC_FORMAT_M << 3) | mask
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    bits = ((data << 10) | rem) ^ 0x5412

    def set_fn(r: int, c: int, val: bool) -> None:
        modules[r][c] = val
        is_function[r][c] = True

    for i in range(6):
        set_fn(i, 8, bool((bits >> i) & 1))
    set_fn(7, 8, bool((bits >> 6) & 1))
    set_fn(8, 8, bool((bits >> 7) & 1))
    set_fn(8, 7, bool((bits >> 8) & 1))
    for i in range(9, 15):
        set_fn(8, 14 - i, bool((bits >> i) & 1))

    for i in range(8):
        set_fn(8, size - 1 - i, bool((bits >> i) & 1))
    for i in range(8, 15):
        set_fn(size - 15 + i, 8, bool((bits >> i) & 1))
    set_fn(size - 8, 8, True)


def _draw_version_bits(modules: list[list[bool]], is_function: list[list[bool]], version: int) -> None:
    if version < 7:
        return
    size = len(modules)
    rem = version
    for _ in range(12):
        rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
    bits = (version << 12) | rem

    for i in range(18):
        val = bool((bits >> i) & 1)
        a = size - 11 + (i % 3)
        b = i // 3
        modules[a][b] = val
        is_function[a][b] = True
        modules[b][a] = val
        is_function[b][a] = True


def _build_base_matrix(version: int, codewords: bytes) -> tuple[list[list[bool]], list[list[bool]]]:
    size = 17 + 4 * version
    modules = [[False] * size for _ in range(size)]
    is_function = [[False] * size for _ in range(size)]

    def set_fn(r: int, c: int, val: bool) -> None:
        modules[r][c] = val
        is_function[r][c] = True

    # Patrones de sincronización (timing)
    for i in range(size):
        set_fn(6, i, i % 2 == 0)
        set_fn(i, 6, i % 2 == 0)

    # Patrones de búsqueda (finder) + separador blanco de 1 módulo
    for cy, cx in ((3, 3), (3, size - 4), (size - 4, 3)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                r, c = cy + dy, cx + dx
                if 0 <= r < size and 0 <= c < size:
                    dist = max(abs(dx), abs(dy))
                    set_fn(r, c, dist != 2 and dist != 4)

    # Patrones de alineación (v2-v10)
    centers = _VERSION_SPECS[version][3]
    for cy in centers:
        for cx in centers:
            if (cy == 6 and cx == 6) or (cy == 6 and cx == centers[-1]) or (cy == centers[-1] and cx == 6):
                continue
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    set_fn(cy + dy, cx + dx, max(abs(dx), abs(dy)) != 1)

    # Reservar bits de formato y versión antes de colocar los datos
    _draw_format_bits(modules, is_function, 0)
    _draw_version_bits(modules, is_function, version)

    # Colocación en zig-zag de derecha a izquierda (saltando la columna 6)
    total_bits = len(codewords) * 8
    bit_idx = 0
    right = size - 1
    while right >= 1:
        if right == 6:
            right = 5
        upward = ((right + 1) & 2) == 0
        for vert in range(size):
            r = size - 1 - vert if upward else vert
            for c in (right, right - 1):
                if not is_function[r][c]:
                    if bit_idx < total_bits:
                        modules[r][c] = bool((codewords[bit_idx >> 3] >> (7 - (bit_idx & 7))) & 1)
                    bit_idx += 1
        right -= 2

    return modules, is_function


def _mask_invert(mask: int, r: int, c: int) -> bool:
    if mask == 0:
        return (r + c) % 2 == 0
    if mask == 1:
        return r % 2 == 0
    if mask == 2:
        return c % 3 == 0
    if mask == 3:
        return (r + c) % 3 == 0
    if mask == 4:
        return (r // 2 + c // 3) % 2 == 0
    if mask == 5:
        return (r * c) % 2 + (r * c) % 3 == 0
    if mask == 6:
        return ((r * c) % 2 + (r * c) % 3) % 2 == 0
    return ((r + c) % 2 + (r * c) % 3) % 2 == 0


def _apply_mask(modules: list[list[bool]], is_function: list[list[bool]], mask: int) -> list[list[bool]]:
    size = len(modules)
    out = [
        [modules[r][c] ^ (not is_function[r][c] and _mask_invert(mask, r, c)) for c in range(size)]
        for r in range(size)
    ]
    _draw_format_bits(out, is_function, mask)
    return out


def _line_penalty(line: list[bool]) -> int:
    penalty = 0
    run_color = line[0]
    run_len = 1
    for cell in line[1:]:
        if cell == run_color:
            run_len += 1
        else:
            if run_len >= 5:
                penalty += 3 + (run_len - 5)
            run_color = cell
            run_len = 1
    if run_len >= 5:
        penalty += 3 + (run_len - 5)

    n = len(line)
    for i in range(n - 10):
        window = tuple(line[i : i + 11])
        if window == _FINDER_PAT_A or window == _FINDER_PAT_B:
            penalty += 40
    return penalty


def _penalty_score(modules: list[list[bool]]) -> int:
    size = len(modules)
    penalty = 0

    for r in range(size):
        penalty += _line_penalty(modules[r])
    for c in range(size):
        penalty += _line_penalty([modules[r][c] for r in range(size)])

    for r in range(size - 1):
        row0 = modules[r]
        row1 = modules[r + 1]
        for c in range(size - 1):
            color = row0[c]
            if color == row0[c + 1] == row1[c] == row1[c + 1]:
                penalty += 3

    dark = sum(row.count(True) for row in modules)
    total = size * size
    k = abs(dark * 20 - total * 10) // total
    penalty += k * 10
    return penalty


def encode_qr(text: str, ec_level: str = "M") -> tuple[tuple[bool, ...], ...]:
    """Codifica `text` en UTF-8 (modo Byte, nivel M, v1-v10) como matriz inmutable de módulos."""
    if not isinstance(text, str) or not text:
        raise ValueError("QR text must be a non-empty string")
    if ec_level != "M":
        raise ValueError(f"Unsupported QR error correction level: {ec_level!r}")

    payload = text.encode("utf-8")
    version = _choose_version(len(payload))
    data_cw = _encode_data_codewords(payload, version)
    all_cw = _interleave_with_ec(data_cw, version)
    base, is_function = _build_base_matrix(version, all_cw)

    best_matrix: list[list[bool]] | None = None
    best_penalty = 10**9
    for mask in range(8):
        candidate = _apply_mask(base, is_function, mask)
        score = _penalty_score(candidate)
        if score < best_penalty:
            best_penalty = score
            best_matrix = candidate

    assert best_matrix is not None
    return tuple(tuple(row) for row in best_matrix)
