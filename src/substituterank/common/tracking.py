"""Experiment tracker adapter (E01-REQ-15, E01-REQ-16; D-017: local MLflow).

The adapter mirrors params and metrics. A tracker failure never breaks the run record.
"""

from __future__ import annotations

import re

from pathlib import Path
from typing import Any, Protocol


class Backend(Protocol):
    def log_run(self, run_id: str, params: dict[str, Any], metrics: dict[str, Any]) -> None: ...


def _flatten(data: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for key, value in data.items():
        name = f"{prefix}{key}"
        if isinstance(value, dict):
            flat.update(_flatten(value, f"{name}."))
        else:
            flat[name] = value
    return flat


def mlflow_name(name: str) -> str:
    """MLflow allows only alphanumerics, `_ - . space : /` in names; `ndcg@10` becomes `ndcg_at_10`."""
    return re.sub(r"[^A-Za-z0-9_\-. :/]", "_", name.replace("@", "_at_"))


class MlflowBackend:
    """Local MLflow with a SQLite store under `mlruns/` (git-ignored). Needs the `tracking` extra.

    MLflow 3 refuses the plain file store, so the backend uses `sqlite:///mlruns/mlflow.db`.
    """

    def __init__(self, tracking_uri: str = "sqlite:///mlruns/mlflow.db", experiment: str = "substituterank"):
        self.tracking_uri = tracking_uri
        self.experiment = experiment

    def log_run(self, run_id: str, params: dict[str, Any], metrics: dict[str, Any]) -> None:
        import mlflow

        if self.tracking_uri.startswith("sqlite:///"):
            Path(self.tracking_uri.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
        mlflow.set_tracking_uri(self.tracking_uri)
        mlflow.set_experiment(self.experiment)
        with mlflow.start_run(run_name=run_id):
            mlflow.log_params({mlflow_name(k): str(v) for k, v in params.items()})
            numeric = {mlflow_name(k): float(v) for k, v in _flatten(metrics).items()
                       if isinstance(v, (int, float)) and not isinstance(v, bool)}
            if numeric:
                mlflow.log_metrics(numeric)


class TrackingAdapter:
    def __init__(self, backend: Backend | None):
        self.backend = backend

    @classmethod
    def from_spec(cls, spec: Any) -> "TrackingAdapter":
        if isinstance(spec, TrackingAdapter):
            return spec
        if spec in (None, "none"):
            return cls(None)
        if spec == "mlflow":
            return cls(MlflowBackend())
        return cls(spec)

    def mirror(self, run_id: str, params: dict[str, Any], metrics: dict[str, Any]) -> str | None:
        """Send params and metrics; return a warning line if the backend fails."""
        if self.backend is None:
            return None
        try:
            self.backend.log_run(run_id, params, metrics)
        except Exception as exc:  # noqa: BLE001 - any tracker error must not lose run.json
            return f"WARNING tracker mirror failed: {type(exc).__name__}: {exc}"
        return None
