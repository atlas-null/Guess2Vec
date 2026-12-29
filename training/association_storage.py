"""Scaled uint16 CSR storage with a float32 query interface."""
import numpy as np
from scipy import sparse


def encode(values):
    maximum = values.max(initial=0)
    if not np.isfinite(values).all() or maximum > 1 or (values < 0).any():
        raise ValueError("Expected finite association scores in [0,1]")
    scale = np.float32(float(maximum) / 65535 if maximum else 1)
    return np.rint(values / scale).clip(0, 65535).astype(np.uint16), scale


def save(path, matrix):
    matrix = matrix.tocsr()
    codes, scale = encode(matrix.data)
    temporary = path.with_suffix(".tmp.npz")
    np.savez(temporary, data=codes, indices=matrix.indices, indptr=matrix.indptr,
             shape=matrix.shape, scale=scale, storage="uint16-csr-v1")
    temporary.replace(path)
    return dict(storage="uint16-csr-v1",scale=float(scale),bytes=path.stat().st_size)


def load(path, quantize_legacy=False):
    with np.load(path) as raw:
        if "storage" in raw:
            scale = raw["scale"]
            values = raw["data"]
            if (raw["storage"].item() != "uint16-csr-v1" or values.dtype != np.uint16
                    or scale.shape != () or not 0 < scale <= 1):
                raise ValueError("Invalid association encoding")
            return sparse.csr_matrix((values.astype(np.float32)*np.float32(scale),
                                      raw["indices"],raw["indptr"]),shape=tuple(raw["shape"]))
    matrix = sparse.load_npz(path)
    if matrix.dtype.kind != "f":
        raise ValueError("Expected floating-point legacy associations")
    if quantize_legacy:
        codes, scale = encode(matrix.data)
        matrix.data = codes.astype(np.float32)*scale
    return matrix
