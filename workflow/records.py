from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import joblib

from config import get_configs


def save_training(model, config, metadata, *, evaluations) -> str:
    tracking = get_configs().tracking
    experiment_dir = Path(tracking.uri) / tracking.experiment
    experiment_dir.mkdir(parents=True, exist_ok=True)

    run_id = uuid4().hex
    with TemporaryDirectory(dir=experiment_dir) as temp_dir:
        pending = Path(temp_dir) / run_id
        pending.mkdir()
        joblib.dump(
            {
                "model": model,
                "config": config,
                "metadata": metadata,
                "evaluations": evaluations,
            },
            pending / "training.joblib",
        )
        pending.rename(experiment_dir / run_id)
    return run_id


def load_training(experiment: str, run_id: str):
    tracking = get_configs().tracking
    root = Path(tracking.uri)
    record = joblib.load(root / experiment / run_id / "training.joblib")
    return record["model"], record["metadata"]
