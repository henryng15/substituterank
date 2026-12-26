# GitHub remote: proposal (2026-12-26, waiting for the owner)

No remote is configured and nothing was pushed. The connected account is `henryng15`; none of its repositories is
named for this project (`devseek` or `substituterank`), so none was chosen.

**Proposal:** create a **private** repository `henryng15/substituterank`, add it as `origin`, push `main` after the
owner approves the push.

```bash
gh repo create henryng15/substituterank --private
git remote add origin git@github.com:henryng15/substituterank.git
git push -u origin main    # needs its own approval
```

Choice for the owner: keep the folder name `devseek/` (O-01) or rename it; the repository name does not depend on it.

## Checked on 2026-12-26

- No API key or private key pattern (`rpa_`, `KGAT_`, `hf_`, `ghp_`, `sk-ant-`, PEM) in any commit.
- No `.env`, model weight, index, parquet or `data/raw`, `data/processed`, `data/audit` file was ever tracked.
- History is about 35 MiB; the largest file is 1.7 MB.

## Before any public release (not proposed now)

- [DECISIONS.md](../DECISIONS.md) O-13 names a local folder of another project.
- Tracked files hold ESCI-derived content (challenge items, query text in some reports). Attribution and the dataset
  license need a check.
- There is no `LICENSE` file, and the report and cards are unreviewed drafts.
- Commit metadata carries the author's email address.
