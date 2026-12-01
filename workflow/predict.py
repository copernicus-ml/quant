from pathlib import Path
from typing import cast

import pandas as pd
from qlib.data.dataset import DatasetH

from config import get_configs
from data import (
    FeatureSpec,
    feature_frame,
    initialize,
    last_n_days,
    make_handler,
    trade_calendar,
)

from .records import load_training


def run_predict(run_id: str):
    configs = get_configs()
    backtest_config = configs.backtest
    experiment = configs.tracking.experiment
    uri = configs.tracking.uri
    run_dir = Path(uri) / experiment / run_id
    output = run_dir / "prediction.csv"
    top_k = backtest_config.top_k
    entry_offset = backtest_config.entry_offset
    exit_offset = backtest_config.exit_offset

    # initialize qlib engine
    initialize()
    days = last_n_days(7)
    start = days[0].date().isoformat()
    end = days[-1].date().isoformat()
    model, metadata = load_training(experiment, run_id)
    spec = cast(FeatureSpec, metadata["feature_spec"])
    dataset = DatasetH(
        handler=make_handler(spec, start, end, training=False),
        segments={"predict": (start, end)},
    )
    features = feature_frame(dataset, "predict")
    if features.columns.to_list() != metadata["feature_columns"]:
        raise ValueError("prediction feature columns differ from training")
    # get predictions
    scores = cast(pd.Series, model.predict(dataset, segment="predict"))
    scores = scores.rename("score")
    selections = scores.groupby("datetime").nlargest(top_k).droplevel(0)

    # add buy and sell date
    selections = selections.rename_axis(index={"datetime": "signal_date"}).reset_index()
    signal_days = selections["signal_date"]
    trade_days = trade_calendar()
    trade_days = trade_days.set_axis(pd.DatetimeIndex(trade_days))
    selections["entry_date"] = signal_days.map(trade_days.shift(-entry_offset))
    selections["exit_date"] = signal_days.map(trade_days.shift(-exit_offset))
    selections.to_csv(output, index=False)
