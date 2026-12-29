# General 2 blind benchmark

Use [the original review guide](../general/README.md) and answer [questions](blind.csv), [placements](blind_placements.csv) and [new-word prompts](blind_new.csv) before looking at keys or results. Read each underscore as a space within a phrase.

The extension adds 24 subject families with eight questions each, 24 additional phrase directions and 12 five-word boards. The two similarity questions per family use the top 20, four associations use the top 30, one direction is graded and one is reserved for review. All 192 graded cases use General 1A vocabulary. Questions were checked for repeated sets of terms against previous questions and probes. Development and evaluation families are split evenly. Themes may overlap prior research and the answers are provisional.

The combined comparison has 528 questions, including 60 for review, and 38 boards. The primary benchmark uses the General 1A candidate vocabulary across all six runs. The same models are also evaluated on their native vocabularies to measure coverage. The 90 earlier probes and 90 additional General 2 probes appear only in native diagnostics. They are excluded from the primary score.

The new probes are handpicked from eligible words absent in 1C, grouped by first eligibility in 2A, B or C. Partners must be present in 1A. The prompts were locked before viewing General 2 model predictions. Their source grouping reflects threshold crossings. A term can be supported by more than one source. Coverage and success on this sample do not estimate quality across every new term.

The primary blend uses 35% semantic, 32.5% sentence and 32.5% paragraph. The two controls use 20/40/40 and 35/65/0. Each General 1 association matrix is rounded in memory using the same scale as General 2 storage. The Word2Vec models remain at their native precision. The score files retain their CSR indices and encode each value as an unsigned 16-bit integer with scale equal to the matrix maximum divided by 65,535. The reader restores float32 values before blending.

See [reproduction](../../GENERAL.md#reproduce-general-2) and [findings](results.md).
