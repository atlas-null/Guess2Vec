# General 1C association precision

[Measurements](precision.csv) cover temporary uncompressed sparse files. The production score files and Word2Vec checkpoint remain unchanged. Run from training with the General 1C full benchmark available.

```bash
GENERAL_SELECTION=general-gen001c GENERAL_RUN=general-gen001c .venv/bin/python association_precision.py
```

Each matrix retains its original 32-bit column indices, row pointers and sparsity pattern. The unsigned integer trials divide scores by a per-matrix scale (maximum score divided by the maximum representable integer), round to nearest, and store the scale alongside the codes. Float16 uses an ordinary cast. All trials reload scores as float32 before blending. A production reader would need to perform this decoding. The test measures disk storage, with no claim of runtime memory savings.

The float32 control must reproduce every saved full-vocabulary blended score exactly. Compare 271 graded checks, 90 new-word probes, 301 target ranks, 477 sets of 30 neighbors excluding self and 125 placements. Changed ranks include shifts within the pass or fail range. Placement movement is Euclidean distance from the original position. The main benchmark here uses the full 26,232 terms. The earlier matched comparison used 18,129.

Scaled uint16 retained all tested target ranks and saved about 111 MiB per pair of matrices. Uint8 saved another 56 MiB and changed 36 target ranks. Neither changed any tested pass/fail outcome. Both are lossy. The zeros columns count previously positive directed entries rounded to zero and retained in storage.
