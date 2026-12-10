import numpy as np
import pytest

from codec.blocks import BLOCK_SIZE, merge_blocks, padded_size, split_into_blocks


def test_split_shape_for_multiple_of_block_size():
    channel = np.zeros((16, 24), dtype=np.uint8)
    blocks = split_into_blocks(channel)
    assert blocks.shape == (2, 3, BLOCK_SIZE, BLOCK_SIZE)


def test_split_places_pixels_in_correct_blocks():
    channel = np.arange(16 * 16).reshape(16, 16)
    blocks = split_into_blocks(channel)
    assert np.array_equal(blocks[0, 0], channel[:8, :8])
    assert np.array_equal(blocks[0, 1], channel[:8, 8:])
    assert np.array_equal(blocks[1, 0], channel[8:, :8])
    assert np.array_equal(blocks[1, 1], channel[8:, 8:])


def test_split_and_merge_restore_channel():
    rng = np.random.default_rng(1)
    channel = rng.integers(0, 256, size=(48, 64), dtype=np.uint8)
    blocks = split_into_blocks(channel)
    assert np.array_equal(merge_blocks(blocks, 48, 64), channel)


@pytest.mark.parametrize("height, width", [(1, 1), (5, 8), (13, 21), (30, 45)])
def test_split_and_merge_restore_channel_with_padding(height, width):
    rng = np.random.default_rng(2)
    channel = rng.integers(0, 256, size=(height, width), dtype=np.uint8)
    blocks = split_into_blocks(channel)

    padded_height, padded_width = padded_size(height, width)
    assert blocks.shape == (
        padded_height // BLOCK_SIZE,
        padded_width // BLOCK_SIZE,
        BLOCK_SIZE,
        BLOCK_SIZE,
    )
    assert np.array_equal(merge_blocks(blocks, height, width), channel)


def test_padding_repeats_edge_pixels():
    channel = np.arange(10 * 10).reshape(10, 10)
    blocks = split_into_blocks(channel)
    assert np.array_equal(blocks[1, 1][2:, :], np.tile(blocks[1, 1][1], (6, 1)))
    assert np.array_equal(blocks[1, 1][:2, 2:], np.tile(blocks[1, 1][:2, 1:2], (1, 6)))


def test_split_does_not_modify_input():
    channel = np.arange(10 * 10).reshape(10, 10)
    original = channel.copy()
    split_into_blocks(channel)
    assert np.array_equal(channel, original)


def test_split_rejects_non_2d_input():
    with pytest.raises(ValueError):
        split_into_blocks(np.zeros((8, 8, 3)))


def test_split_rejects_empty_channel():
    with pytest.raises(ValueError):
        split_into_blocks(np.zeros((0, 8)))


def test_merge_rejects_wrong_block_layout():
    blocks = split_into_blocks(np.zeros((16, 16)))
    with pytest.raises(ValueError):
        merge_blocks(blocks, 32, 32)
