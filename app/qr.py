"""
qr.py - a small QR Code generator (Python standard library only).

Why our own: the app must not depend on pip packages or an online QR service,
and the payment link must never leave the server unchecked.

Scope (enough for a UPI payment link):
  * byte mode (UTF-8), error-correction level M (~15% damage tolerated)
  * versions 1-10 (21x21 to 57x57 modules, up to 213 bytes)

Follows ISO/IEC 18004: data bits -> Reed-Solomon error correction over GF(256)
-> block interleaving -> fixed patterns (finders, timing, alignment) -> zig-zag
placement -> best of 8 masks -> format/version bits.

    encode("upi://pay?pa=...") -> ["1110001...", ...]   one string per row, 1 = dark
"""

# Per version 1..10 for level M (index 0 unused).
ECC_PER_BLOCK = [None, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26]
NUM_BLOCKS = [None, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5]
FORMAT_BITS_M = 0          # level M is encoded as 00
MAX_VERSION = 10


# ---------------------------------------------------------------- Reed-Solomon
def _gf_mul(x, y):
    """Multiply in GF(2^8) with the QR polynomial x^8+x^4+x^3+x^2+1 (0x11D)."""
    z = 0
    for i in reversed(range(8)):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _rs_divisor(degree):
    """Generator polynomial (x - a^0)(x - a^1)...(x - a^(degree-1)), high term dropped."""
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            result[j] = _gf_mul(result[j], root)
            if j + 1 < degree:
                result[j] ^= result[j + 1]
        root = _gf_mul(root, 0x02)
    return result


def _rs_remainder(data, divisor):
    result = [0] * len(divisor)
    for b in data:
        factor = b ^ result.pop(0)
        result.append(0)
        for i, coef in enumerate(divisor):
            result[i] ^= _gf_mul(coef, factor)
    return result


# ---------------------------------------------------------------- sizes
def _raw_data_modules(ver):
    """Modules left for data + ECC after all fixed patterns."""
    result = (16 * ver + 128) * ver + 64
    if ver >= 2:
        numalign = ver // 7 + 2
        result -= (25 * numalign - 10) * numalign - 55
        if ver >= 7:
            result -= 36
    return result


def _data_codewords(ver):
    return _raw_data_modules(ver) // 8 - ECC_PER_BLOCK[ver] * NUM_BLOCKS[ver]


def _alignment_positions(ver, size):
    if ver == 1:
        return []
    numalign = ver // 7 + 2
    step = (ver * 8 + numalign * 3 + 5) // (numalign * 4 - 4) * 2
    return [6] + sorted(size - 7 - i * step for i in range(numalign - 1))


# ---------------------------------------------------------------- encoding
def _data_bytes(payload):
    """Choose the smallest version and build the padded data codewords."""
    for ver in range(1, MAX_VERSION + 1):
        count_bits = 8 if ver <= 9 else 16
        capacity = _data_codewords(ver) * 8
        if 4 + count_bits + 8 * len(payload) <= capacity:
            break
    else:
        raise ValueError("text too long for a version-%d QR code" % MAX_VERSION)

    bits = []

    def put(value, length):
        bits.extend((value >> i) & 1 for i in reversed(range(length)))

    put(0b0100, 4)                       # byte mode
    put(len(payload), count_bits)
    for b in payload:
        put(b, 8)
    put(0, min(4, capacity - len(bits)))  # terminator
    put(0, (-len(bits)) % 8)              # pad to a whole byte
    pad = 0xEC
    while len(bits) < capacity:           # alternating pad bytes
        put(pad, 8)
        pad ^= 0xEC ^ 0x11
    data = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    return ver, data


def _interleave(ver, data):
    """Split into blocks, add Reed-Solomon ECC to each, interleave."""
    numblocks, ecclen = NUM_BLOCKS[ver], ECC_PER_BLOCK[ver]
    raw = _raw_data_modules(ver) // 8
    numshort = numblocks - raw % numblocks
    shortlen = raw // numblocks
    divisor = _rs_divisor(ecclen)
    blocks, k = [], 0
    for i in range(numblocks):
        dat = data[k:k + shortlen - ecclen + (0 if i < numshort else 1)]
        k += len(dat)
        ecc = _rs_remainder(dat, divisor)
        if i < numshort:
            dat = dat + [0]              # placeholder so all blocks line up
        blocks.append(dat + ecc)
    result = []
    for i in range(len(blocks[0])):
        for j, blk in enumerate(blocks):
            if i != shortlen - ecclen or j >= numshort:
                result.append(blk[i])
    return result


# ---------------------------------------------------------------- the grid
class _Grid:
    def __init__(self, ver):
        self.ver = ver
        self.size = ver * 4 + 17
        self.dark = [[False] * self.size for _ in range(self.size)]
        self.fixed = [[False] * self.size for _ in range(self.size)]

    def set_fixed(self, x, y, dark):
        self.dark[y][x] = dark
        self.fixed[y][x] = True

    def draw_function_patterns(self):
        n = self.size
        for i in range(n):                              # timing patterns
            self.set_fixed(6, i, i % 2 == 0)
            self.set_fixed(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):  # finders + separators
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < n and 0 <= y < n:
                        self.set_fixed(x, y, max(abs(dx), abs(dy)) not in (2, 4))
        pos = _alignment_positions(self.ver, n)
        last = len(pos) - 1
        for i, ax in enumerate(pos):                     # alignment patterns
            for j, ay in enumerate(pos):
                if (i, j) in ((0, 0), (0, last), (last, 0)):
                    continue                             # would overlap a finder
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self.set_fixed(ax + dx, ay + dy, max(abs(dx), abs(dy)) != 1)
        self.draw_format_bits(0)                         # reserve; redrawn later
        if self.ver >= 7:                                # version information
            rem = self.ver
            for _ in range(12):
                rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
            bits = self.ver << 12 | rem
            for i in range(18):
                bit = (bits >> i) & 1 == 1
                a, b = n - 11 + i % 3, i // 3
                self.set_fixed(a, b, bit)
                self.set_fixed(b, a, bit)

    def draw_format_bits(self, mask):
        data = FORMAT_BITS_M << 3 | mask
        rem = data
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        bits = (data << 10 | rem) ^ 0x5412
        bit = lambda i: (bits >> i) & 1 == 1
        n = self.size
        for i in range(6):
            self.set_fixed(8, i, bit(i))
        self.set_fixed(8, 7, bit(6))
        self.set_fixed(8, 8, bit(7))
        self.set_fixed(7, 8, bit(8))
        for i in range(9, 15):
            self.set_fixed(14 - i, 8, bit(i))
        for i in range(8):
            self.set_fixed(n - 1 - i, 8, bit(i))
        for i in range(8, 15):
            self.set_fixed(8, n - 15 + i, bit(i))
        self.set_fixed(8, n - 8, True)                   # the "dark module"

    def draw_codewords(self, codewords):
        n, i, total = self.size, 0, len(codewords) * 8
        right = n - 1
        while right >= 1:                                # two-column zig-zag
            if right == 6:
                right = 5                                # skip the timing column
            for vert in range(n):
                for j in range(2):
                    x = right - j
                    upward = ((right + 1) & 2) == 0
                    y = n - 1 - vert if upward else vert
                    if not self.fixed[y][x] and i < total:
                        self.dark[y][x] = (codewords[i >> 3] >> (7 - (i & 7))) & 1 == 1
                        i += 1
            right -= 2

    def apply_mask(self, mask):
        test = MASKS[mask]
        for y in range(self.size):
            for x in range(self.size):
                if not self.fixed[y][x] and test(x, y):
                    self.dark[y][x] = not self.dark[y][x]

    def penalty(self):
        """Lower is easier to scan (ISO/IEC 18004 rules N1-N4)."""
        n, d, score = self.size, self.dark, 0
        lines = [row for row in d] + [[d[y][x] for y in range(n)] for x in range(n)]
        finder_a = [True, False, True, True, True, False, True, False, False, False, False]
        finder_b = finder_a[::-1]
        for line in lines:
            run = 1
            for i in range(1, n + 1):                    # N1: runs of 5+
                if i < n and line[i] == line[i - 1]:
                    run += 1
                else:
                    if run >= 5:
                        score += 3 + run - 5
                    run = 1
            for i in range(n - 10):                      # N3: finder look-alikes
                seg = line[i:i + 11]
                if seg == finder_a or seg == finder_b:
                    score += 40
        for y in range(n - 1):                           # N2: 2x2 blocks
            for x in range(n - 1):
                c = d[y][x]
                if c == d[y][x + 1] == d[y + 1][x] == d[y + 1][x + 1]:
                    score += 3
        dark = sum(map(sum, d))                          # N4: dark/light balance
        total = n * n
        score += ((abs(dark * 20 - total * 10) + total - 1) // total - 1) * 10
        return score


MASKS = [
    lambda x, y: (x + y) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0,
    lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: x * y % 2 + x * y % 3 == 0,
    lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
]


def encode(text):
    """Text -> QR matrix as a list of '0'/'1' strings (one per row, no quiet zone)."""
    ver, data = _data_bytes(text.encode("utf-8"))
    codewords = _interleave(ver, data)
    grid = _Grid(ver)
    grid.draw_function_patterns()
    grid.draw_codewords(codewords)
    best, best_score = 0, None
    for mask in range(8):                                # try all 8 masks
        grid.apply_mask(mask)
        grid.draw_format_bits(mask)
        score = grid.penalty()
        if best_score is None or score < best_score:
            best, best_score = mask, score
        grid.apply_mask(mask)                            # undo (XOR again)
    grid.apply_mask(best)
    grid.draw_format_bits(best)
    return ["".join("1" if c else "0" for c in row) for row in grid.dark]
