# tiny_teacher

BERT encoder config with 2 layers and hidden size 8, the backbone shape of the E04 teacher at toy size
(the real teacher is DeBERTa-v3-base). It reuses the hand-written vocabulary in
`tests/fixtures/tiny_encoder/vocab.txt`. `tests/teacher_fixture.py` builds random-init weights from it
with seed 13 at test time, so no download happens and no weights are tracked (E04 story 1). The same module
holds the synthetic products `B001` … `B005`, queries `q1`, `q2`, `q7`, the fused pool for `q1` and the
one-item challenge list (`q7`, `B010`); all values are hand-made test inputs, not measurements (D-002).
