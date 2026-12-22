# tiny_encoder

Hand-written WordPiece vocabulary (`vocab.txt`, words of the esci_tiny fixture) and a BERT config with
hidden size 8. `tests/s1_fixture.py` builds random-init weights from these with seed 13 at test time, so
no download happens and no weights are tracked.
