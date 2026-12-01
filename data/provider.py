from pathlib import Path
from typing import cast

import pandas as pd
import qlib
from qlib.config import REG_US
from qlib.data import D

from config import get_configs

configs = get_configs()


def initialize() -> None:
    """
    Initialize qlib. If the data or data uri is invalid, raise FileNotFound Error
    """
    path = configs.qlib.provider_uri
    provider = Path(path).resolve()
    if not provider.is_dir():
        raise FileNotFoundError(f"qlib data does not exist in: {path}")
    qlib.init(provider_uri=str(provider), region=REG_US)


def calendar() -> pd.DatetimeIndex:
    return pd.DatetimeIndex(D.calendar(freq=configs.data.freq))


def trade_calendar() -> pd.Series:
    """
    read us trade calendar from the local trade_calendar.csv file
    """
    dates = pd.read_csv("trade_calendar.csv", dtype={"cal_date": "string"})["cal_date"]
    return (
        pd.to_datetime(dates, format="%Y%m%d")
        .drop_duplicates()
        .sort_values()
        .reset_index(drop=True)
    )


def last_n_days(n: int) -> pd.DatetimeIndex:
    if n <= 0:
        raise ValueError("invalid n days, n should be larger than 1")
    days = calendar()
    if len(days) < n:
        raise ValueError("n is larger than the data size")
    return days[-n:]


def trading_days(start: str, end: str) -> pd.DatetimeIndex:
    start_ts, end_ts = pd.Timestamp(start), pd.Timestamp(end)
    days = calendar()
    if start_ts > end_ts:
        raise ValueError(
            f"start data is later than end date. start: {start_ts}, end: {end_ts}"
        )
    if days.empty or end_ts > days[-1]:
        raise ValueError(
            f"requested end date is later than calendar end date. requested: {end_ts}, calendar: {days[-1]}"
        )
    selected = days[(days >= start_ts) & (days <= end_ts)]
    if selected.empty:
        raise ValueError("no available date within the request window")
    return cast(pd.DatetimeIndex, selected)
