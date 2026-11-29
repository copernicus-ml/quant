from typing import cast

import pandas as pd
from qlib.contrib.eva.alpha import calc_ic
from qlib.data.dataset import DataHandlerLP, DatasetH

from config import get_configs
from data import (
    T5_LABEL,
    FeatureSpec,
    calendar,
    feature_frame,
    initialize,
    make_handler,
)

from .records import load_training

TOP_K = 10
ENTRY_OFFSET = 1
EXIT_OFFSET = 6
HOLDING_DAYS = EXIT_OFFSET - ENTRY_OFFSET
TRADING_DAYS_PER_YEAR = 252  # approx


def run_evaluate(
    run_id: str, *, initial_cash: float = 1_000.0, buy_cost: float, sell_cost: float
):
    if not initial_cash > 0 or not (0 <= buy_cost < 1 and 0 <= sell_cost < 1):
        raise ValueError("invalid initial cash or transaction cost")
    configs = get_configs()
    test_start, test_end = configs.data.segments["test"]
    initialize()

    # load trained record
    experiment = configs.tracking.experiment
    model, metadata = load_training(experiment, run_id)
    spec = cast(FeatureSpec, metadata["feature_spec"])
    if spec.label != T5_LABEL or spec.label_end_offset != EXIT_OFFSET:
        raise ValueError("this backtest requires the T+1 open to T+6 open label")
    if configs.data.freq != "day":
        raise ValueError("this backtest requires daily data")

    # validate test dates
    start = pd.Timestamp(test_start)
    end = pd.Timestamp(test_end)
    if start > end:
        raise ValueError(f"test start if after test end. start: {start}, end: {end}")
    all_days = calendar()
    last_valid_signal = pd.Timestamp(metadata["effective_segments"]["valid"][1])
    valid_index = all_days.get_indexer(pd.DatetimeIndex([last_valid_signal]))[0]
    if valid_index < 0:
        raise ValueError("last validation signal is missing from the calendar")
    last_valid_label_index = valid_index + spec.label_end_offset
    if last_valid_label_index >= len(all_days):
        raise ValueError("calendar does not cover the last validation label")
    curoff = min(end, pd.Timestamp(configs.data.as_of), all_days[-1])
    days = all_days[(all_days >= start) & (all_days <= curoff)]
    if len(days) <= EXIT_OFFSET:
        raise ValueError("test window has no signal with a complete holding period")
    if days[0] <= all_days[last_valid_label_index]:  # validate start date
        raise ValueError("first test signal must be after the last validation date")

    # build dataset
    signal_start = days[0].date().isoformat()
    signal_end = days[-EXIT_OFFSET - 1].date().isoformat()
    date_end = days[-1].date().isoformat()
    dataset = DatasetH(
        handler=make_handler(spec, signal_start, date_end, training=False),
        segments={"test": (signal_start, signal_end)},
    )
    features = feature_frame(dataset, "test")
    if features.columns.to_list() != metadata["feature_columns"]:
        raise ValueError("evaluation feature columns differ from training")

    # get prediction
    scores = model.predict(dataset, segment="test").rename("score").dropna()
    scores = cast(pd.DataFrame, scores)
    if scores.empty:
        raise ValueError("no usable evaluation scores")
    labels = dataset.prepare("test", col_set="label", data_key=DataHandlerLP.DK_I)
    labels = cast(pd.DataFrame, labels)["LABEL0"].rename("label")
    pairs = pd.concat([scores, labels], axis=1, join="inner").dropna()

    # calculate ic and rank_ic
    ic, rank_ic = calc_ic(pairs["score"], pairs["label"])
    signal_metrics = pd.concat([ic.rename("ic"), rank_ic.rename("rack_ic")], axis=1)


def _back_test():
    pass
