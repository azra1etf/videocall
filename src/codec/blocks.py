"""Podjela kanala slike na blokove 8 × 8 i ponovno sastavljanje."""

import numpy as np

BLOCK_SIZE = 8


def padded_size(height: int, width: int) -> tuple[int, int]:
    """Dimenzije kanala dopunjene do prvog višekratnika veličine bloka."""
    return (-(-height // BLOCK_SIZE) * BLOCK_SIZE,
            -(-width // BLOCK_SIZE) * BLOCK_SIZE)


def split_into_blocks(channel: np.ndarray) -> np.ndarray:
    """Dijeli kanal visine H i širine W na blokove 8 × 8.

    Ako dimenzije nisu djeljive s 8, kanal se dopunjava ponavljanjem
    rubnih piksela. Rezultat ima oblik (H', W' / 8, 8, 8), tj.
    (redovi blokova, kolone blokova, 8, 8).
    """
    if channel.ndim != 2:
        raise ValueError("kanal mora biti dvodimenzionalan niz")

    height, width = channel.shape
    if height == 0 or width == 0:
        raise ValueError("kanal ne smije biti prazan")

    padded_height, padded_width = padded_size(height, width)
    channel = np.pad(
        channel,
        ((0, padded_height - height), (0, padded_width - width)),
        mode="edge",
    )

    rows = padded_height // BLOCK_SIZE
    cols = padded_width // BLOCK_SIZE
    return (channel.reshape(rows, BLOCK_SIZE, cols, BLOCK_SIZE)
            .swapaxes(1, 2))


def merge_blocks(blocks: np.ndarray, height: int, width: int) -> np.ndarray:
    """Sastavlja blokove u kanal originalnih dimenzija H × W.

    Dopunjeni rubni pikseli dodani pri podjeli se odbacuju.
    """
    padded_height, padded_width = padded_size(height, width)
    rows = padded_height // BLOCK_SIZE
    cols = padded_width // BLOCK_SIZE
    if blocks.shape != (rows, cols, BLOCK_SIZE, BLOCK_SIZE):
        raise ValueError(
            f"oblik blokova {blocks.shape} ne odgovara slici {height}x{width}"
        )

    channel = blocks.swapaxes(1, 2).reshape(padded_height, padded_width)
    return channel[:height, :width]
