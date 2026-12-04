import json
from pathlib import Path
from typing import cast

import pandas as pd
from qlib.contrib.eva.alpha import calc_ic
from qlib.data import D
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

TRADING_DAYS_PER_YEAR = 252  # approx


def run_evaluate(
    run_id: str, *, initial_cash: float = 10_000.0, buy_cost: float, sell_cost: float
) -> dict:
    if not initial_cash > 0 or not (0 <= buy_cost < 1 and 0 <= sell_cost < 1):
        raise ValueError("invalid initial cash or transaction cost")
    configs = get_configs()
    test_start, test_end = configs.data.segments["test"]
    backtest_cfg = configs.backtest
    entry_offset, exit_offset, top_k = (
        backtest_cfg.entry_offset,
        backtest_cfg.exit_offset,
        backtest_cfg.top_k,
    )
    initialize()

    # load trained record
    experiment = configs.tracking.experiment
    model, metadata = load_training(experiment, run_id)
    spec = cast(FeatureSpec, metadata["feature_spec"])
    if spec.label != T5_LABEL or spec.label_end_offset != exit_offset:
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
    cutoff = min(end, pd.Timestamp(configs.data.as_of), all_days[-1])
    days = all_days[(all_days >= start) & (all_days <= cutoff)]
    if len(days) <= exit_offset:
        raise ValueError("test window has no signal with a complete holding period")
    if days[0] <= all_days[last_valid_label_index]:  # validate start date
        raise ValueError("first test signal must be after the last validation date")

    # build dataset
    signal_start = days[0].date().isoformat()
    signal_end = days[-exit_offset - 1].date().isoformat()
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
    scores = cast(pd.Series, scores)
    if scores.empty:
        raise ValueError("no usable evaluation scores")
    labels = dataset.prepare("test", col_set="label", data_key=DataHandlerLP.DK_I)
    labels = cast(pd.DataFrame, labels)["LABEL0"].rename("label")
    pairs = pd.concat([scores, labels], axis=1, join="inner").dropna()

    # calculate ic and rank_ic
    ic, rank_ic = calc_ic(pairs["score"], pairs["label"])
    signal_metrics = pd.concat(
        [ic.rename("ic"), rank_ic.rename("rank_ic")], axis=1
    ).rename_axis("date")
    report, trades = _backtest(
        scores, days, initial_cash=initial_cash, buy_cost=buy_cost, sell_cost=sell_cost
    )
    ending_nav = float(report["nav"].iloc[-1])

    summary = {
        "mean_ic": float(ic.mean()),
        "mean_rank_ic": float(rank_ic.mean()),
        "total_return": ending_nav - 1,
        "anualized_return": ending_nav ** (TRADING_DAYS_PER_YEAR / len(report)) - 1,
        "anualized_volatility": float(
            report["net_return"].std() * TRADING_DAYS_PER_YEAR**0.5
        ),
        "max_drawdown": float(report["drawdown"].min()),
        "total_transaction_cost": float(report["transaction_cost"].sum()),
    }

    effective_segments = metadata["effective_segments"]
    train_start, train_end = effective_segments["train"]
    valid_start, valid_end = effective_segments["valid"]

    result = {
        "experiment": experiment,
        "training_run_id": run_id,
        "train_segment": (train_start.date().isoformat(), train_end.date().isoformat()),
        "validate_segment": (
            valid_start.date().isoformat(),
            valid_end.date().isoformat(),
        ),
        "backtest_segment": (days[entry_offset].date().isoformat(), date_end),
        "strategy": {
            "top_k": top_k,
            "entry_offset": entry_offset,
            "exit_offset": exit_offset,
            "initial_cash": initial_cash,
            "buy_cost": buy_cost,
            "sell_cost": sell_cost,
        },
        "summary": summary,
    }

    output_dir = Path(configs.tracking.uri) / experiment / run_id
    output_dir.mkdir(parents=True, exist_ok=True)

    # save csv files
    signal_metrics.to_csv(output_dir / "signal_metrics.csv")
    report.to_csv(output_dir / "report.csv")
    trades.to_csv(output_dir / "trades.csv", index=False)

    with open(output_dir / "result.json", "w+") as f:
        json.dump(result, f, indent=2)

    return result


def _backtest(
    scores: pd.Series,
    days: pd.DatetimeIndex,
    *,
    initial_cash: float,
    buy_cost: float,
    sell_cost: float,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    configs = get_configs()
    backtest_cfg = configs.backtest
    entry_offset, exit_offset, top_k = (
        backtest_cfg.entry_offset,
        backtest_cfg.exit_offset,
        backtest_cfg.top_k,
    )
    holding_days = exit_offset - entry_offset
    selected = {
        date: group.droplevel("datetime").nlargest(top_k)
        for date, group in scores.sort_index().groupby(level="datetime")
    }

    entries = {}
    symbols = set()  # get selected symbols
    for i, signal_date in enumerate(days[:-exit_offset]):
        picks = selected.get(signal_date)
        if picks is None or len(picks) < top_k:
            raise ValueError(f"fewer than {top_k} scores on {signal_date.date()}")
        entry_date = days[i + entry_offset]
        exit_date = days[i + exit_offset]
        entries[entry_date] = (signal_date, exit_date, picks)
        symbols.update(picks.index)

    # get open prices with selected symbols only
    instruments = sorted(symbols)
    opens = (
        D.features(
            instruments,
            ["$open"],
            start_time=days[entry_offset].date().isoformat(),
            end_time=days[-1].date().isoformat(),
            freq="day",
        )["$open"]
        .unstack("instrument")
        .reindex(index=days, columns=instruments)
    )

    # run backtest
    cash = initial_cash
    positions: dict[pd.Timestamp, tuple[pd.Timestamp, pd.Series]] = {}
    daily_rows = []
    trades = []
    for date in days[entry_offset:]:
        day_cost = 0.0
        expiring = positions.pop(date, None)

        if expiring is not None:
            signal_date, shares = expiring
            prices = _open_prices(opens, date, shares.index)
            notional = float(cast(float, shares.dot(prices)))
            fee = notional * sell_cost
            cash += notional - fee
            day_cost += fee
            trades.extend(
                _trade_rows(date, signal_date, "sell", shares, prices, sell_cost)
            )

        market_value = sum(
            float(cast(float, shares.dot(_open_prices(opens, date, shares.index))))
            for _, shares in positions.values()
        )

        entry = entries.get(date)
        if entry is not None:
            signal_date, exit_date, picks = entry
            equity = cash + market_value
            budget = min(cash, equity / holding_days)
            if budget > 0:
                prices = _open_prices(opens, date, picks.index)
                notional = budget / (1 + buy_cost)
                shares = (notional / top_k) / prices
                fee = notional * buy_cost

                cash -= budget
                market_value += notional
                day_cost += fee
                positions[exit_date] = (signal_date, shares)
                trades.extend(
                    _trade_rows(date, signal_date, "buy", shares, prices, buy_cost)
                )

        daily_rows.append(
            {
                "date": date,
                "cash": round(cash, 2),
                "market_value": round(market_value, 2),
                "equity": round(cash + market_value, 2),
                "transaction_cost": round(day_cost, 2),
            }
        )
    report = pd.DataFrame(daily_rows).set_index("date")
    previous_equity = report["equity"].shift(1, fill_value=initial_cash)
    report["net_return"] = report["equity"] / previous_equity - 1
    report["nav"] = report["equity"] / initial_cash

    peak_nav = report["nav"].cummax().clip(lower=1)
    report["drawdown"] = report["nav"] / peak_nav - 1
    trades_df = pd.DataFrame(trades)
    return report, trades_df


def _open_prices(
    opens: pd.DataFrame, date: pd.Timestamp, instruments: pd.Index
) -> pd.Series:
    prices = cast(pd.Series, opens.loc[date, instruments.to_list()])
    invalid = prices.isna() | prices.le(0)
    if invalid.any():
        symbols = ", ".join(prices.index[invalid])
        raise ValueError(f"Missing or invalid $open on {date.date()}: {symbols}")
    return prices


def _trade_rows(
    date: pd.Timestamp,
    singal_date: pd.Timestamp,
    side: str,
    shares: pd.Series,
    prices: pd.Series,
    fee_rate: float,
):
    rows = []
    for symbol, quantity in shares.items():
        price = prices.at[symbol]
        notional = quantity * price
        rows.append(
            {
                "date": date,
                "signal_date": singal_date,
                "instrument": symbol,
                "side": side,
                "quantity": quantity,
                "price": price,
                "notional": round(notional, 2),
                "cost": notional * fee_rate,
            }
        )
    return rows
