from dataclasses import asdict
from types import SimpleNamespace
from unittest.mock import patch

from qlib.contrib.model import gbdt

from config import get_configs
from data import build_feature_spec, build_train_dataset, feature_frame, initialize
from workflow.records import save_training


def run_train():
    configs = get_configs()
    initialize()
    dataset = build_train_dataset()
    features = feature_frame(dataset, "train")
    model_config = asdict(configs.model)
    model = gbdt.LGBModel(**model_config)
    evaluations = {}

    with patch.object(gbdt, "R", SimpleNamespace(log_metrics=lambda **_: None)):
        model.fit(dataset, evals_result=evaluations)
    metadata = {
        "feature_spec": build_feature_spec(),
        "feature_columns": features.columns.to_list(),
        "data_as_of": configs.data.as_of,
        "effective_segments": dataset.segments,
    }
    return save_training(
        model,
        {"model": model_config, "data": asdict(configs.data)},
        metadata,
        evaluations=evaluations,
    )
