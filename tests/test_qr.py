import pytest

from subvoz.qr import QUIET_ZONE, encode_qr

# Parámetros independientes ISO/IEC 18004 (Tabla 9 nivel M + Tabla E.1) para verificar qr.py.
_ISO_M_SPECS: dict[int, tuple[int, int, int, tuple[int, ...]]] = {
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

# Tablas independientes en GF(256) (polinomio 0x11D) para verificar síndromes RS.
_EXP: list[int] = [0] * 512
_LOG: list[int] = [0] * 256
_v = 1
for _i in range(255):
    _EXP[_i] = _v
    _LOG[_v] = _i
    _v = (_v << 1) ^ (0x11D if _v & 0x80 else 0)
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_eval(codeword: bytes, alpha_pow: int) -> int:
    acc = 0
    for b in codeword:
        acc = (_EXP[_LOG[acc] + alpha_pow] if acc else 0) ^ b
    return acc


def _bch_remainder(val: int, poly: int, poly_bits: int) -> int:
    rem = val
    for shift in range(val.bit_length() - poly_bits, -1, -1):
        if rem & (1 << (shift + poly_bits - 1)):
            rem ^= poly << shift
    return rem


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


def _decode_and_verify_iso(matrix: tuple[tuple[bool, ...], ...]) -> tuple[int, int, bytes, str]:
    """Valida todos los invariantes ISO/IEC 18004 y decodifica el payload UTF-8."""
    size = len(matrix)
    assert size >= 21 and (size - 17) % 4 == 0
    assert all(len(row) == size for row in matrix)
    version = (size - 17) // 4
    assert 1 <= version <= 10

    is_fn = [[False] * size for _ in range(size)]

    # 1. Patrones de búsqueda (7x7) + separador blanco (1 módulo)
    for cy, cx in ((3, 3), (3, size - 4), (size - 4, 3)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                r, c = cy + dy, cx + dx
                if 0 <= r < size and 0 <= c < size:
                    dist = max(abs(dx), abs(dy))
                    expected = dist != 2 and dist != 4
                    assert matrix[r][c] is expected, f"finder mismatch at ({r},{c})"
                    is_fn[r][c] = True

    # 2. Patrones de sincronización (fila 6 y columna 6)
    for i in range(8, size - 8):
        assert matrix[6][i] is (i % 2 == 0)
        assert matrix[i][6] is (i % 2 == 0)
        is_fn[6][i] = True
        is_fn[i][6] = True

    # 3. Patrones de alineación
    centers = _ISO_M_SPECS[version][3]
    for cy in centers:
        for cx in centers:
            if (cy == 6 and cx == 6) or (cy == 6 and cx == centers[-1]) or (cy == centers[-1] and cx == 6):
                continue
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    assert matrix[cy + dy][cx + dx] is (max(abs(dx), abs(dy)) != 1)
                    is_fn[cy + dy][cx + dx] = True

    # 4. Módulo oscuro fijo
    assert matrix[size - 8][8] is True
    is_fn[size - 8][8] = True

    # 5. Bits de formato (ambas copias + verificación BCH(15,5))
    fmt1 = 0
    for i in range(6):
        fmt1 |= int(matrix[i][8]) << i
        is_fn[i][8] = True
    fmt1 |= int(matrix[7][8]) << 6
    is_fn[7][8] = True
    fmt1 |= int(matrix[8][8]) << 7
    is_fn[8][8] = True
    fmt1 |= int(matrix[8][7]) << 8
    is_fn[8][7] = True
    for i in range(9, 15):
        fmt1 |= int(matrix[8][14 - i]) << i
        is_fn[8][14 - i] = True

    fmt2 = 0
    for i in range(8):
        fmt2 |= int(matrix[8][size - 1 - i]) << i
        is_fn[8][size - 1 - i] = True
    for i in range(8, 15):
        fmt2 |= int(matrix[size - 15 + i][8]) << i
        is_fn[size - 15 + i][8] = True

    assert fmt1 == fmt2, "format info copies disagree"
    unmasked_fmt = fmt1 ^ 0x5412
    assert _bch_remainder(unmasked_fmt, 0x537, 11) == 0, "invalid BCH(15,5) format bits"
    ec_bits = (unmasked_fmt >> 13) & 0b11
    mask = (unmasked_fmt >> 10) & 0b111
    assert ec_bits == 0b00, "expected EC Level M (00)"

    # 6. Bits de versión para v7-v10 (ambas copias + verificación BCH(18,6))
    if version >= 7:
        v1 = 0
        v2 = 0
        for i in range(18):
            a = size - 11 + (i % 3)
            b = i // 3
            v1 |= int(matrix[a][b]) << i
            v2 |= int(matrix[b][a]) << i
            is_fn[a][b] = True
            is_fn[b][a] = True
        assert v1 == v2, "version info copies disagree"
        assert _bch_remainder(v1, 0x1F25, 13) == 0, "invalid BCH(18,6) version bits"
        assert (v1 >> 12) == version

    # 7. Desenmascarar y leer flujo zig-zag
    bits: list[int] = []
    right = size - 1
    while right >= 1:
        if right == 6:
            right = 5
        upward = ((right + 1) & 2) == 0
        for vert in range(size):
            r = size - 1 - vert if upward else vert
            for c in (right, right - 1):
                if not is_fn[r][c]:
                    bits.append(int(matrix[r][c] ^ _mask_invert(mask, r, c)))
        right -= 2

    total_cw, ec_per_blk, num_blks, _ = _ISO_M_SPECS[version]
    assert len(bits) >= total_cw * 8
    raw_cw = bytes(
        sum(bits[i * 8 + b] << (7 - b) for b in range(8))
        for i in range(total_cw)
    )
    # Remainder bits (v2-v6) deben ser 0.
    assert all(bit == 0 for bit in bits[total_cw * 8 :])

    # 8. Desentrelazar bloques y verificar síndromes Reed-Solomon == 0
    short_blks = num_blks - (total_cw % num_blks)
    short_data_len = (total_cw // num_blks) - ec_per_blk
    data_blocks = [bytearray() for _ in range(num_blks)]
    ecc_blocks = [bytearray() for _ in range(num_blks)]

    pos = 0
    max_data_len = short_data_len + (1 if short_blks < num_blks else 0)
    for col in range(max_data_len):
        for blk_idx in range(num_blks):
            if col < short_data_len or blk_idx >= short_blks:
                data_blocks[blk_idx].append(raw_cw[pos])
                pos += 1
    for _ in range(ec_per_blk):
        for blk_idx in range(num_blks):
            ecc_blocks[blk_idx].append(raw_cw[pos])
            pos += 1
    assert pos == total_cw

    for d_blk, e_blk in zip(data_blocks, ecc_blocks, strict=True):
        full_blk = bytes(d_blk + e_blk)
        for root_pow in range(ec_per_blk):
            assert _gf_eval(full_blk, root_pow) == 0, f"RS syndrome failed at alpha^{root_pow}"

    data_cw = b"".join(bytes(b) for b in data_blocks)

    # 9. Decodificar cabecera modo Byte y carga útil UTF-8
    data_bits = [(byte >> shift) & 1 for byte in data_cw for shift in range(7, -1, -1)]
    mode = (data_bits[0] << 3) | (data_bits[1] << 2) | (data_bits[2] << 1) | data_bits[3]
    assert mode == 0b0100
    len_bits = 8 if version <= 9 else 16
    payload_len = 0
    for bit in data_bits[4 : 4 + len_bits]:
        payload_len = (payload_len << 1) | bit
    start = 4 + len_bits
    payload = bytes(
        sum(data_bits[start + i * 8 + b] << (7 - b) for b in range(8))
        for i in range(payload_len)
    )
    return version, mask, data_cw, payload.decode("utf-8")


def test_qr_constants_and_reference_vectors():
    assert QUIET_ZONE == 4

    # Vector de referencia v1-M ("Hi"): bytes exactos ISO/IEC 18004 modo Byte.
    m_hi = encode_qr("Hi")
    assert isinstance(m_hi, tuple) and isinstance(m_hi[0], tuple)
    ver, _mask, data_cw, decoded = _decode_and_verify_iso(m_hi)
    assert ver == 1 and len(m_hi) == 21 and decoded == "Hi"
    assert data_cw == bytes([0x40, 0x24, 0x86, 0x90] + [0xEC, 0x11] * 6)

    # Vector de referencia v1-M ("Hello, world!"): 13 bytes + terminador + 1 byte 0xEC.
    m_hello = encode_qr("Hello, world!")
    ver, _mask, data_cw, decoded = _decode_and_verify_iso(m_hello)
    assert ver == 1 and len(m_hello) == 21 and decoded == "Hello, world!"
    assert data_cw == bytes([
        0x40, 0xD4, 0x86, 0x56, 0xC6, 0xC6, 0xF2, 0xC2,
        0x07, 0x76, 0xF7, 0x26, 0xC6, 0x42, 0x10, 0xEC,
    ])


def test_qr_all_versions_1_through_10_boundaries_and_utf8():
    # Límites exactos de capacidad modo Byte nivel M para versiones 1..10.
    bounds = [
        (1, 1), (14, 1),
        (15, 2), (26, 2),
        (27, 3), (42, 3),
        (43, 4), (62, 4),
        (63, 5), (84, 5),
        (85, 6), (106, 6),
        (107, 7), (122, 7),
        (123, 8), (152, 8),
        (153, 9), (180, 9),
        (181, 10), (213, 10),
    ]
    for length, expected_ver in bounds:
        text = ("subvoz-qr-0123456789-" * 12)[:length]
        matrix = encode_qr(text)
        ver, _mask, _data_cw, decoded = _decode_and_verify_iso(matrix)
        assert ver == expected_ver
        assert len(matrix) == 17 + 4 * expected_ver
        assert decoded == text

    # Caracteres UTF-8 multibyte (34 bytes -> v3 nivel M, capacidad 27..42)
    utf8_text = "Subvoz — guía áéíóúñ 🎤"
    assert len(utf8_text.encode("utf-8")) == 34
    ver, _mask, _data_cw, decoded = _decode_and_verify_iso(encode_qr(utf8_text))
    assert ver == 3 and decoded == utf8_text


def test_qr_realistic_subvoz_remote_urls():
    token = "A1b2C3d4E5f6G7h8I9j0K-"  # 22 chars como secrets.token_urlsafe(16)
    urls = [
        f"http://192.168.1.20:8765/?t={token}",   # 50 bytes -> v4 (43..62)
        f"http://172.20.10.2:8765/?t={token}",    # 49 bytes -> v4
        f"http://100.97.55.101:8765/?t={token}",  # 51 bytes -> v4
    ]
    for url in urls:
        matrix = encode_qr(url)
        ver, _mask, _data_cw, decoded = _decode_and_verify_iso(matrix)
        assert ver == 4 and len(matrix) == 33
        assert decoded == url


def test_qr_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        encode_qr("")
    with pytest.raises(ValueError):
        encode_qr("a" * 214)
    with pytest.raises(ValueError):
        encode_qr("á" * 107)  # 214 bytes UTF-8 > 213
    with pytest.raises(ValueError):
        encode_qr("ok", ec_level="H")
    with pytest.raises(ValueError):
        encode_qr(None)  # type: ignore[arg-type]
