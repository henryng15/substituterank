---
id: 1
type: story
title: "S0 note from an approved, hashed ESCI snapshot"
parent: epic-data-foundation-and-splits
covers: [E01-REQ-01, E01-REQ-02, E01-REQ-03, E01-REQ-04, E01-REQ-05, E01-REQ-06, E01-REQ-07, E01-REQ-08, E01-REQ-09, E01-REQ-10, E01-REQ-11, E01-REQ-12, E01-REQ-13, E01-REQ-14, E01-REQ-15, E01-REQ-16, E01-REQ-17, E01-REQ-18, E01-REQ-19, E01-REQ-20, E01-REQ-21, E01-REQ-22, E01-REQ-23, E01-REQ-24, E01-REQ-25, E01-REQ-26, E01-REQ-27, E01-REQ-28, E01-REQ-29, E01-REQ-30, E01-REQ-31, E01-REQ-32, E01-REQ-33, E01-REQ-34, E01-REQ-35]
okrs: [OKR-8, OKR-11]
invariants: [INV-22, INV-23, INV-24]
context: [docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/plans/BUILD_PLAN.md, docs/RESEARCH_FOUNDATION.md, docs/DECISIONS.md]
after: []
refined: false
hitl: true
risk: medium
---

# S0 note from an approved, hashed ESCI snapshot

## Description

The owner starts S0 and gets the written S0 note: measured hardware (including the WSL GPU passthrough check), license records, ESCI SHA-256 hashes, US counts, label distribution, `source` values, the two published discrepancies, the storage and pilot budgets and the latency budget L. The story also opens the shared setup every later story uses: the package scaffold, registered pytest markers, the offline CPU test selection, the tiny ESCI-shaped fixture, config hashing, seeding, the CT-11 run-record writer and the tracking adapter. A person does five steps: starts S0, approves the ESCI download, confirms the license rows, confirms or replaces L (OQ-3), and approves the S1 scope after answering the S1-blocking decisions.

## Requirements

### Scaffold and shared setup

- **E01-REQ-01 — Package and lockfile:** The repository shall define the `substituterank` package under `src/substituterank/` in `pyproject.toml`, locked by `uv.lock`.
- **E01-REQ-02 — Registered markers:** The pytest configuration shall register exactly the eleven spine markers and run with `--strict-markers`.
- **E01-REQ-03 — Strict markers:** IF a test carries an unregistered marker, THEN pytest shall fail the run with a non-zero exit code.
- **E01-REQ-04 — Offline default selection:** WHEN the default selection runs, the test suite shall raise on every socket connection attempt.
- **E01-REQ-05 — Fixture-only default:** WHEN the default selection runs, the shared `data_root` test fixture shall resolve to `tests/fixtures/esci_tiny/`.
- **E01-REQ-06 — Ignored artifacts:** The `.gitignore` shall ignore raw and processed data, `.env`, `mlruns/`, model weights, checkpoints and vector indexes.
- **E01-REQ-07 — Tracked hand-made data:** The `.gitignore` shall leave files under `data/challenge_sets/` and `tests/fixtures/` trackable.
- **E01-REQ-08 — TensorServe independence:** The `pyproject.toml` and `uv.lock` shall name no TensorServe package, path or git source.
- **E01-REQ-09 — Config hash:** WHEN a command resolves its config, the config loader shall record SHA-256 over sorted-key JSON with `,` and `:` separators.
- **E01-REQ-10 — Seeding:** WHEN a command starts, the seeding utility shall seed Python, NumPy and, when importable, PyTorch from the config `seed`.
- **E01-REQ-11 — Run record:** WHEN an E01 command finishes, the run-record writer shall write `experiments/<run_id>/run.json` holding every CT-11 spine-fixed field.
- **E01-REQ-12 — Incomplete run record:** IF a required CT-11 field is missing, THEN the run-record writer shall raise an error naming the field without writing `run.json`.
- **E01-REQ-13 — No commit yet:** IF the repository has no commit, THEN the run-record writer shall record `git_commit` as null and `git_dirty` as true.
- **E01-REQ-14 — Secret never recorded:** The run-record writer shall keep the value of `RUNPOD_API_KEY` out of `run.json`, `config.resolved.yaml` and `log.txt`.
- **E01-REQ-15 — Tracker mirror:** WHEN a tracker backend is configured, the tracking adapter shall send the run record's params and metrics to that backend.
- **E01-REQ-16 — Tracker failure:** IF the tracker backend raises or `tracker` is `none`, THEN the tracking adapter shall still leave `run.json` complete.

### S0 feasibility

- **E01-REQ-17 — Hardware record:** WHEN the S0 hardware probe runs, the probe shall record CPU model, logical CPUs, RAM, free disk, OS and WSL kernel, and Python version.
- **E01-REQ-18 — GPU passthrough check:** WHEN `nvidia-smi` reports a GPU, the hardware probe shall record its name and VRAM in MiB.
- **E01-REQ-19 — No GPU visible:** IF `nvidia-smi` is absent, THEN the hardware probe shall record "no GPU visible" and exit with status 0.
- **E01-REQ-20 — Python pin:** The S0 note shall record the pinned Python version and the PyTorch and FAISS wheel check for local CPU and the RunPod CUDA image.
- **E01-REQ-21 — License records:** The S0 note shall list license, source URL and status for each of the seven assets named in BUILD_PLAN.md §2 S0.
- **E01-REQ-22 — Unconfirmed license:** IF an asset's license status is unconfirmed, THEN the S0 note shall mark that asset's download as blocked.
- **E01-REQ-23 — Approval-gated download:** IF the download command runs without `--approved-by`, THEN the command shall exit non-zero before opening any network connection.
- **E01-REQ-24 — Raw manifest:** WHEN an approved download finishes, the download command shall write `data/raw/MANIFEST.json` with CT-01 fields for the three ESCI files.
- **E01-REQ-25 — Raw hash mismatch:** IF a raw file's SHA-256 differs from CT-01, THEN the raw-data loader shall raise an error naming that file.
- **E01-REQ-26 — US counts:** WHEN the S0 profile runs, the profile shall report US queries and judgments per version and official split, each beside its published value.
- **E01-REQ-27 — Published discrepancies:** WHEN the S0 profile runs, the profile shall report the all-locale large-version judgment total and every distinct `split` value.
- **E01-REQ-28 — Raw label distribution:** WHEN the S0 profile runs, the profile shall report US E, S, C and I counts per version and official split.
- **E01-REQ-29 — Source values:** WHEN the S0 profile runs, the profile shall report each distinct `source` value with its US query count.
- **E01-REQ-30 — Embedding storage budget:** WHEN the S0 profile runs, the profile shall report embedding storage as unique US products × 1,536 bytes (384 dims × 4 bytes).
- **E01-REQ-31 — Pilot budget:** The S0 note shall state pilot steps per epoch and the time formula, with seconds per step marked TARGET_ONLY until measured.
- **E01-REQ-32 (OKR-8) — Latency budget L:** The S0 note shall record L, the serving-hardware run ID and the owner's confirmation status for OQ-3.
- **E01-REQ-33 — Compute record:** The S0 note shall cite D-011 and D-013 and list O-13 and O-14 with owning epic E03.
- **E01-REQ-34 — S1 blockers:** IF O-03, O-09, OQ-1 or OQ-9 lacks an owner answer in the S0 note, THEN the S0 gate check shall fail.
- **E01-REQ-35 (OKR-11) — Traceable S0 numbers:** The S0 note shall cite, beside each measured number, the run ID of an existing run record.

## Invariants & Boundaries

- Binding invariants: `INV-22` (protocol-labelled numbers, via E01-REQ-11 and E01-REQ-35), `INV-23` (TensorServe independence, via E01-REQ-08), `INV-24` (owner-gated actions, via E01-REQ-23).
- Must not change: the existing `.gitignore` rules for secrets, weights, indexes and datasets; extend them only.
- Must not do: download any model checkpoint (licenses are read, not downloaded), rent a GPU, run training, or commit.

## Verification

**Fixture `tests/fixtures/esci_tiny/`** (hand-made, no real ESCI rows, stored as CSV and written to parquet in a temporary folder at test time). Stories 2 and 3 reuse it.

`examples.csv` (17 rows; row 7 repeats row 6 exactly, including `example_id`):

| # | example_id | query | query_id | product_id | product_locale | esci_label | small_version | large_version | split |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1 | usb-c cable 100w 2m braided | 1 | P001 | us | E | 1 | 1 | train |
| 2 | 2 | usb-c cable 100w 2m braided | 1 | P002 | us | S | 1 | 1 | train |
| 3 | 3 | usb-c cable 100w 2m braided | 1 | P003 | us | C | 1 | 1 | train |
| 4 | 4 | "USB-C Cable 100W 2m Braided " | 2 | P001 | us | E | 1 | 1 | train |
| 5 | 5 | "USB-C Cable 100W 2m Braided " | 2 | P002 | us | I | 1 | 1 | train |
| 6 | 6 | phone case without ring | 3 | P004 | us | E | 1 | 1 | train |
| 7 | 6 | phone case without ring | 3 | P004 | us | E | 1 | 1 | train |
| 8 | 7 | phone case without ring | 3 | P005 | us | I | 1 | 1 | train |
| 9 | 9 | 65w usb-c cable | 4 | P002 | us | E | 0 | 1 | train |
| 10 | 10 | 65w usb-c cable | 4 | P002 | us | I | 0 | 1 | train |
| 11 | 17 | 65w usb-c cable | 4 | P002 | us | E | 0 | 1 | train |
| 12 | 11 | 65w usb-c cable | 4 | P001 | us | S | 0 | 1 | train |
| 13 | 12 | ipad air cable 6.6 ft | 5 | P006 | us | E | 1 | 1 | test |
| 14 | 13 | ipad air cable 6.6 ft | 5 | P007 | us | I | 1 | 1 | test |
| 15 | 14 | 100w usb-c charger | 6 | P003 | us | E | 1 | 1 | test |
| 16 | 15 | 100w usb-c charger | 6 | P001 | us | C | 1 | 1 | test |
| 17 | 16 | cable usb-c 100w | 7 | P001 | es | E | 1 | 1 | train |

`products.csv` (8 rows; empty cells are empty strings, `null` is a missing value):

| product_id | product_locale | product_title | product_description | product_bullet_point | product_brand | product_color |
| --- | --- | --- | --- | --- | --- | --- |
| P001 | us | 100W Braided USB-C Cable | `<p>Supports charging up to 100W.</p>` | 2 meters, USB-C to USB-C | Example Brand | Black |
| P001 | es | Cable USB-C 100W trenzado | `<p>Carga hasta 100W.</p>` | 2 metros | Example Brand | Negro |
| P002 | us | 65W USB-C Cable 2m | `<p>Charges at 65W.</p><p>Not braided.</p>` | 2m cable | (empty) | White |
| P003 | us | 100W USB-C Wall Charger | `<ul><li>100W charging</li></ul>` | Charger only, no cable included | Example Brand | White |
| P004 | us | Slim Phone Case without Ring | `<div>No&nbsp;ring holder</div>` | Fits model A2337 | CaseCo | Clear |
| P005 | us | Phone Case with Ring Holder | (empty) | 360 ring stand | CaseCo | null |
| P006 | us | USB-C Cable for iPad Air A2337, 6.6 ft | `Cord length 6.6&nbsp;ft` | 6.6 ft braided | Example Brand | Gray |
| P007 | us | Lightning Cable 3 ft | (empty) | (empty) | OtherCo | White |

`sources.csv` (7 rows): (1, behavioral), (2, behavioral), (3, negations), (4, parse_pattern), (5, other), (6, price_pattern), (7, behavioral). The S0 note fixture `tests/fixtures/s0_note/s0-feasibility.md` is a hand-made note in the real note's format, used by the `gate` tests in CI; the real note at `docs/environment/s0-feasibility.md` runs the same tests under `needs_data`.

Hand-computed expectations on this fixture (US rows, before any cleaning): reduced version 5 queries and 12 judgments (train 3 queries / 8 judgments, test 2 / 4); large version 6 queries and 16 judgments (train 4 / 12, test 2 / 4); all-locale large total 17; 7 unique US products.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E01-REQ-01 | Repository after `uv sync` | `import substituterank` succeeds; `substituterank.__file__` lies under `src/substituterank/`; `uv.lock` exists and names the project | `tests/unit/test_scaffold.py::test_package_imports_from_src_layout [unit]` |
| E01-REQ-02 | `pyproject.toml` `[tool.pytest.ini_options]` | `markers` names equal {unit, data, fixture, smoke, integration, api, gate, needs_data, slow, gpu, bench}; `addopts` holds `--strict-markers` | `tests/unit/test_scaffold.py::test_markers_registered [unit]` |
| E01-REQ-03 | Temporary test file with `@pytest.mark.foo`, run through `pytester` | Non-zero exit code; output holds `'foo' not found in \`markers\` configuration option` | `tests/unit/test_scaffold.py::test_unregistered_marker_fails [unit]` |
| E01-REQ-04 | Default selection; test calls `socket.create_connection(("1.1.1.1", 53))` | Raises `pytest_socket.SocketBlockedError`; no packet leaves the machine | `tests/unit/test_scaffold.py::test_default_selection_blocks_network [unit]` |
| E01-REQ-05 | Unmarked test requests the `data_root` fixture | Path equals `<repo>/tests/fixtures/esci_tiny` | `tests/unit/test_scaffold.py::test_data_root_is_fixture_dir [unit]` |
| E01-REQ-06 | `git check-ignore -q` on `data/raw/x.parquet`, `data/processed/examples.parquet`, `.env`, `mlruns/0/meta.yaml`, `models/m.bin`, `checkpoints/c.pt`, `indexes/i.faiss` | Exit code 0 for each of the 7 paths | `tests/unit/test_scaffold.py::test_gitignore_blocks_artifacts [unit]` |
| E01-REQ-07 | `git check-ignore -q` on `data/challenge_sets/v1/items.jsonl`, `tests/fixtures/esci_tiny/examples.csv`, `tests/fixtures/esci_tiny/products.csv` | Exit code 1 for each of the 3 paths (not ignored) | `tests/unit/test_scaffold.py::test_gitignore_keeps_hand_made_data [unit]` |
| E01-REQ-08 | `pyproject.toml` dependencies, `[tool.uv.sources]` and `uv.lock` | No entry whose name, path or git URL contains `tensorserve` (case-insensitive) | `tests/unit/test_scaffold.py::test_no_tensorserve_dependency [unit]` |
| E01-REQ-09 | Configs `{"b": 1, "a": 2}` and `{"a": 2, "b": 1}`; config `{"seed": 13, "locale": "us", "conflict_rule": "majority"}` | Both first configs hash to `d3626ac30a87e6f7a6428233b3c68299976865fa5508e4267c5415c76af7a772`; the third hashes to `faffc998c9d66fc0b6051e47cfe198400c4d21bb68c317a4b34e8613f84e8c85`; changing `seed` to 14 changes the hash | `tests/unit/test_config.py::test_config_hash_is_key_order_independent [unit]` |
| E01-REQ-10 | Seed 13 set twice; PyTorch not installed | Two runs give identical `random.random()` values and identical `numpy.random.rand(3)` arrays; no `ImportError` | `tests/unit/test_seeding.py::test_same_seed_same_draws [unit]` |
| E01-REQ-11 | A fixture S0 profile run with seed 13 | `run.json` holds every CT-11 key (schema_version 1, run_id, capability, command, git_commit, git_dirty, config_file, config_sha256, seed, split_manifest_sha256, raw_manifest_sha256, base_checkpoint_revision, hardware, library_versions, started_at, ended_at, wall_seconds, seconds_per_step, curves_file, selected_checkpoint, selection_reason, validation_metrics, per_query_outputs, evidence_label, outcome); training-only keys are null; `config_sha256` equals the E01-REQ-09 hash of the resolved config; `run_id` matches `^\d{8}-\d{6}-data-[a-z0-9-]+-s13$` | `tests/unit/test_run_record.py::test_writer_emits_ct11_fields [unit]` |
| E01-REQ-12 | Record without `seed` | Raises `RunRecordError` naming `seed`; no `run.json` in the run folder | `tests/unit/test_run_record.py::test_writer_rejects_missing_seed [unit]` |
| E01-REQ-13 | Temporary repository after `git init`, no commit | `git_commit` is null; `git_dirty` is true; no exception | `tests/unit/test_run_record.py::test_writer_handles_repo_without_commits [unit]` |
| E01-REQ-14 | Environment `RUNPOD_API_KEY=rp_test_SECRET123`; one fixture run | `run.json`, `config.resolved.yaml` and `log.txt` contain no `rp_test_SECRET123` | `tests/unit/test_run_record.py::test_secret_never_written [unit]` |
| E01-REQ-15 | Fake backend; params `{"seed": 13, "conflict_rule": "majority"}`, metrics `{"n_products": 7}` | Backend receives exactly these params and metrics once | `tests/unit/test_tracking.py::test_adapter_mirrors_params_and_metrics [unit]` |
| E01-REQ-16 | (a) Fake backend raising `RuntimeError`; (b) `tracker: none` | (a) `run.json` complete per E01-REQ-11 and one warning in `log.txt`; (b) no backend call and `run.json` complete | `tests/unit/test_tracking.py::test_backend_failure_keeps_run_record [unit]` |
| E01-REQ-17 | Mocked host facts: CPU "AMD Ryzen 7 5800H" (fake), 16 logical CPUs, 19 GB RAM, 827 GB free, kernel `6.18.58.1-microsoft-standard-WSL2`, Python 3.13.13 | Probe record holds each value in its named field | `tests/unit/test_hardware_probe.py::test_probe_records_host_fields [unit]` |
| E01-REQ-18 | Fake `nvidia-smi --query-gpu=name,memory.total --format=csv,noheader` output `NVIDIA GeForce RTX 3060, 12288 MiB` | `gpu.name` = `NVIDIA GeForce RTX 3060`; `gpu.vram_mib` = 12288; `gpu_passthrough` = `visible` | `tests/unit/test_hardware_probe.py::test_probe_records_visible_gpu [unit]` |
| E01-REQ-19 | `shutil.which("nvidia-smi")` returns None | `gpu` is null; `gpu_passthrough` = `no GPU visible`; exit status 0 | `tests/unit/test_hardware_probe.py::test_probe_without_nvidia_smi [unit]` |
| E01-REQ-20 | Fixture note; real note | Environment table has a Python row equal to `requires-python` in `pyproject.toml`, plus PyTorch and FAISS wheel rows for "local CPU" and "RunPod CUDA image", each with a result | `tests/gates/test_s0_note.py::test_python_pin_recorded [gate]`; real note `[gate, needs_data]` |
| E01-REQ-21 | Fixture note license table | 7 rows: ESCI, `BAAI/bge-small-en-v1.5`, `microsoft/deberta-v3-base` / `-small`, `cross-encoder/ms-marco-MiniLM-L-12-v2`, MAVE / Amazon Review Data 2018, WDC-PAVE, TREC Product Search; each has a non-empty license, an `https://` URL and a status | `tests/gates/test_s0_note.py::test_license_table_complete [gate]` |
| E01-REQ-22 | Fixture note variant: MAVE row status `unconfirmed`, download column `allowed` | Test fails naming MAVE; with download `blocked` it passes | `tests/gates/test_s0_note.py::test_unconfirmed_license_blocks_download [gate]` |
| E01-REQ-23 | `python -m substituterank.data_processing.download --config configs/data.yaml` without `--approved-by` | Exit code non-zero; stderr holds "owner approval required"; `data/raw/` unchanged; no socket attempt | `tests/unit/test_download.py::test_download_refuses_without_approval [unit]` |
| E01-REQ-24 | Download with a fake transport serving the three fixture files and `--approved-by "owner 2026-12-21"` | CT-01: `schema_version` 1, `dataset` `esci`, 3 `files[]` with name, 64-hex `sha256` equal to `hashlib.sha256` of the served bytes, `bytes`, `rows` (examples 17, products 8, sources 7), `license`, ISO 8601 UTC `downloaded_at`, `approved_by` = `owner 2026-12-21` | `tests/unit/test_download.py::test_manifest_written_after_download [unit]` |
| E01-REQ-24 (real) | Real ESCI files in `data/raw/` after the owner-approved download | Recomputed SHA-256 of all three files equals CT-01 | `tests/data/test_raw_manifest.py::test_real_esci_hashes_match_manifest [data, needs_data]` |
| E01-REQ-25 | Copy of the fixture products parquet with one byte flipped | Raises `RawHashMismatch` naming `shopping_queries_dataset_products.parquet`; nothing written to `data/processed/` | `tests/unit/test_raw_loader.py::test_hash_mismatch_stops [unit]` |
| E01-REQ-26 | S0 profile on the fixture | Reduced US: 5 queries, 12 judgments; train 3 / 8; test 2 / 4. Large US: 6 queries, 16 judgments; train 4 / 12; test 2 / 4. Each cell sits beside its published value (reduced 29,844 queries, 20,888 / 8,956, 601,354 judgments; large 97,345, 74,888 / 22,458, 1,818,825) and their difference | `tests/data/test_s0_profile.py::test_us_counts_on_fixture [data]` |
| E01-REQ-26 (real) | S0 profile on real ESCI | Every count cell has measured, published and difference values; no measured value is asserted equal to a published one | `tests/data/test_s0_profile.py::test_real_counts_reported_beside_published [data, needs_data]` |
| E01-REQ-27 | S0 profile on the fixture | All-locale large total 17, shown beside 2,621,738 (README text) and 2,621,288 (README table sum); distinct `split` values `["test", "train"]`; `public_test_split_present` false | `tests/data/test_s0_profile.py::test_discrepancy_fields_on_fixture [data]` |
| E01-REQ-28 | S0 profile on the fixture | Large: train E 6, S 2, C 1, I 3; test E 2, S 0, C 1, I 1. Reduced: train E 4, S 1, C 1, I 2; test E 2, S 0, C 1, I 1 | `tests/data/test_s0_profile.py::test_raw_label_distribution_on_fixture [data]` |
| E01-REQ-29 | S0 profile on the fixture | `{behavioral: 2, negations: 1, other: 1, parse_pattern: 1, price_pattern: 1}`; query 7 (Spanish only) is not counted | `tests/data/test_s0_profile.py::test_source_values_on_fixture [data]` |
| E01-REQ-30 | S0 profile on the fixture (7 unique US products) | Embedding storage 10,752 bytes (7 × 384 × 4) | `tests/data/test_s0_profile.py::test_embedding_storage_budget [data]` |
| E01-REQ-31 | Pilot of 100,000 pairs at effective batch 32; seconds per step null | 3,125 steps per epoch; the note row shows the formula steps × s/step ÷ 3600 and `TARGET_ONLY` for seconds per step | `tests/unit/test_budget.py::test_pilot_steps_per_epoch [unit]`; `tests/gates/test_s0_note.py::test_pilot_budget_row [gate]` |
| E01-REQ-32 (OKR-8) | Fixture note L row: 200 ms p95, hardware run ID, status `TARGET_ONLY`; variant without hardware run ID | Passes with status in {`TARGET_ONLY`, `owner-confirmed <ISO date>`}; the variant fails naming the missing hardware reference | `tests/gates/test_s0_note.py::test_latency_budget_recorded [gate]` |
| E01-REQ-33 | Fixture note compute section | Cites D-011 and D-013; rows O-13 and O-14 with owner epic E03 and a status | `tests/gates/test_s0_note.py::test_compute_decision_recorded [gate]` |
| E01-REQ-34 | Fixture note decisions table; variant with O-09 status `open` | Passes when O-03, O-09, OQ-1 and OQ-9 each carry an owner answer; the variant fails naming O-09 | `tests/gates/test_s0_note.py::test_no_open_decision_blocks_s1 [gate]`; real note `[gate, needs_data]` |
| E01-REQ-35 (OKR-11) | Fixture note count, label, source, storage and hardware tables; variant with one count cell lacking a run ID | Each measured cell cites a run ID whose `experiments/<run_id>/run.json` exists; the variant fails naming the cell | `tests/gates/test_s0_note.py::test_every_number_cites_run_id [gate]`; real note `[gate, needs_data]` |

Verify: After the owner's approval, `uv sync` and `uv run pytest -m "not needs_data and not slow and not gpu and not bench"` pass; `data/raw/MANIFEST.json` lists three SHA-256 hashes that `tests/data/test_raw_manifest.py` re-checks; `uv run pytest -m "gate and needs_data" tests/gates/test_s0_note.py` passes on `docs/environment/s0-feasibility.md`; the owner reads the note and approves the S1 scope.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-data-foundation-and-splits/epic-data-foundation-and-splits.md, sections Requirements (Project scaffold and shared setup, S0 feasibility), Notes
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md#test-architecture (markers, default selection, fixture rules)
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md#invariants-and-decisions (AD-12, AD-13, AD-17, AD-18, AD-19, AD-21)
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md#consistency-conventions (hashes, run IDs, file formats)
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md#ct-01--raw-data-manifest
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md#ct-11--run-record
- plan — docs/plans/BUILD_PLAN.md#2-milestones (S0 row), #3-compute-plan, #31-runpod-guardrails-d-011
- plan — docs/plans/TRAINING_PLAN.md#81-scale-up-ladder-never-start-with-full-training (3,125 steps per epoch)
- plan — docs/plans/BENCHMARK_PLAN.md#3-qualitylatency-optimization-part-v (L working value)
- research — docs/RESEARCH_FOUNDATION.md#22-two-versions, #23-files-and-columns, #7-tools-and-checkpoints
- decisions — docs/DECISIONS.md, D-011, D-012, D-013, O-03, O-09, O-13, O-14

## Notes

- Decision: 2026-12-21 — Risk medium (Sofia's proposal): mistakes here are visible in the S0 note and cheap to redo; the download gate (INV-24) is covered by E01-REQ-23. `done_checkpoint` is set because S0 exits only when the owner approves the S1 scope.
- Decision: 2026-12-21 — `refined: false` until the owner approves these Requirements and the Verification table (headless inception; no owner review yet).
- Open question: OQ-3 — the owner confirms or replaces L = 200 ms p95 for the serving hardware during this story; until then the note shows `TARGET_ONLY`.
- Open question: O-09 — the tracker backend stays open; this story builds the adapter with `none` and a fake backend, and the chosen backend plugs in later without changing E01-REQ-15 or E01-REQ-16.
- Open question: Python version (3.12 vs 3.13.13) — answered in this story by the wheel check of E01-REQ-20.
- Assumption: The S0 note path is `docs/environment/s0-feasibility.md` (epic Notes).
- Assumption: The download CLI form is `python -m substituterank.data_processing.download --config ... --approved-by ...` (spine CLI convention `[ASSUMPTION]`); the run ID format follows the spine `[ASSUMPTION]` `YYYYMMDD-HHMMSS-<capability>-<name>-s<seed>` with capability `data`.
- Assumption: The canonical config JSON uses sorted keys, `,` and `:` separators and UTF-8 without ASCII escaping; the expected hashes above were computed with that form.
- Assumption: The CPU model and GPU values in E01-REQ-17 and E01-REQ-18 are fake test inputs, not measurements.
