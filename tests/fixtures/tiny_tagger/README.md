# tiny_tagger

DeBERTa-v2/v3 encoder config at toy size (2 layers, hidden size 8, relative attention as in DeBERTa-v3) and a
hand-written lowercase WordPiece vocabulary (`vocab.txt`: the `tiny_encoder` words plus the story 4 test words).
The real backbone is DeBERTa-v3 with its SentencePiece tokenizer; the tagger only needs a fast tokenizer with
`word_ids()`, so a WordPiece vocabulary stands in. `tests/extractor_fixture.py` builds random-init weights with
seed 13 at test time: no download, no tracked weights (E05 story 4, E05-REQ-81).
