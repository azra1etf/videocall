import numpy as np


def rgb_to_ycbcr(rgb):
    """Convert RGB image to YCbCr using BT.601."""

    rgb_float = rgb.astype(np.float32)

    r = rgb_float[:, :, 0]
    g = rgb_float[:, :, 1]
    b = rgb_float[:, :, 2]

    y = 0.299 * r + 0.587 * g + 0.114 * b
    cb = 128 + (b - y) / 1.772
    cr = 128 + (r - y) / 1.402

    return y, cb, cr


def ycbcr_to_rgb(y, cb, cr):
    """Convert YCbCr image back to RGB using BT.601."""

    r = y + 1.402 * (cr - 128)
    b = y + 1.772 * (cb - 128)
    g = (y - 0.299 * r - 0.114 * b) / 0.587

    rgb = np.stack((r, g, b), axis=-1)

    return np.clip(np.rint(rgb), 0, 255).astype(np.uint8)


def subsample_420(y, cb, cr):
    """Apply 4:2:0 chroma subsampling using 2x2 averaging."""

    h, w = y.shape

    cb_sub = cb.reshape(h // 2, 2, w // 2, 2).mean(axis=(1, 3))
    cr_sub = cr.reshape(h // 2, 2, w // 2, 2).mean(axis=(1, 3))

    return y, cb_sub, cr_sub


def upsample_420(y, cb, cr):
    """Restore chroma resolution using sample repetition."""

    cb_up = np.repeat(np.repeat(cb, 2, axis=0), 2, axis=1)
    cr_up = np.repeat(np.repeat(cr, 2, axis=0), 2, axis=1)

    return y, cb_up, cr_up