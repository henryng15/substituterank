# tiny_cross_encoder

BERT config with hidden size 8 and one output logit (`BertForSequenceClassification`, `num_labels` 1), the
shape of `cross-encoder/ms-marco-MiniLM-L-12-v2` at toy size. It reuses the hand-written vocabulary in
`tests/fixtures/tiny_encoder/vocab.txt`. `tests/ba0_fixture.py` builds random-init weights from these with
seed 13 at test time, so no download happens and no weights are tracked (E02 story 3, B-A0 smoke tests).
