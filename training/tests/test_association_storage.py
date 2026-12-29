from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np
from scipy import sparse

import association_storage as storage


class AssociationStorageTests(TestCase):
    def test_storage(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"scores.npz"
            for array in ([[0,.9,.13],[.9,0,.001],[.13,.001,0]], [[0,0],[0,0]]):
                matrix = sparse.csr_matrix(array,dtype=np.float32)
                sparse.save_npz(path,matrix)
                np.testing.assert_array_equal(storage.load(path).toarray(),matrix.toarray())
                control = storage.load(path, quantize_legacy=True)
                meta = storage.save(path,matrix)
                with np.load(path) as f:
                    self.assertEqual(f["data"].dtype,np.uint16)
                    self.assertEqual(f["indices"].dtype,matrix.indices.dtype)
                actual = storage.load(path)
                self.assertEqual(actual.dtype,np.float32)
                np.testing.assert_array_equal(actual.toarray(),control.toarray())
                np.testing.assert_allclose(actual.toarray(),matrix.toarray(),
                                           atol=meta["scale"]/2+1e-7)

    def test_invalid(self):
        for value in (np.nan,np.inf,-.01,1.1):
            with self.assertRaises(ValueError):
                storage.encode(np.array([value],np.float32))
