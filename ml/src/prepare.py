"""Prepare the dated SJC history used for the first offline GoldWise experiment."""

import hashlib
from pathlib import Path

import pandas as pd

from backend.jobs.import_igold_history import LAST_CONFIRMED_DAY, WORKSPACE_SNAPSHOT, read_history

ROOT = Path(__file__).resolve().parents[2]
DATASET_ID = "sjc-hcm-igold-20261125-v1"
RAW_SHA256 = "24de978df1ed80303f70520fe6af471c9ff2d5179c216144af8a9cfd7fde6f92"
FEATURE_COLUMNS = (
    "buy", "sell", "spread", "buy_lag_1", "buy_lag_3", "buy_lag_7",
    "buy_ma_7", "buy_ma_14", "buy_ma_30", "buy_return_1", "buy_return_7", "buy_volatility_7",
)
LINEAR_FEATURE_COLUMNS = tuple(name for name in FEATURE_COLUMNS if name != "sell")
RELATIVE_FEATURE_COLUMNS = (
    "spread_fraction", "buy_return_1", "buy_return_7", "buy_return_3", "buy_volatility_7",
    "gap_to_ma_7", "gap_to_ma_14", "gap_to_ma_30",
)


def source_history() -> pd.DataFrame:
    if hashlib.sha256(WORKSPACE_SNAPSHOT.read_bytes()).hexdigest() != RAW_SHA256:
        raise ValueError("iGold source SHA-256 differs from the audited snapshot")
    rows = read_history(WORKSPACE_SNAPSHOT, LAST_CONFIRMED_DAY)
    history = pd.DataFrame(
        [(day, buy, sell) for day, (buy, sell) in sorted(rows.items())],
        columns=["observation_date", "buy", "sell"],
    )
    history["observation_date"] = pd.to_datetime(history["observation_date"])
    for field in ("buy", "sell"):
        if any(price != price.to_integral_value() for price in history[field]):
            raise ValueError("Expected whole VND prices")
        history[field] = history[field].astype("int64")
    dates = history["observation_date"]
    if dates.iloc[-1].date() != LAST_CONFIRMED_DAY or not dates.diff().iloc[1:].eq(pd.Timedelta(days=1)).all():
        raise ValueError("The audited iGold snapshot must have uninterrupted daily coverage through its cutoff")
    return history


def make_samples(history: pd.DataFrame) -> pd.DataFrame:
    result = history.copy()
    buy = result["buy"]
    result["spread"] = result["sell"] - buy
    for periods in (1, 3, 7):
        result[f"buy_lag_{periods}"] = buy.shift(periods)
    for periods in (7, 14, 30):
        result[f"buy_ma_{periods}"] = buy.rolling(periods).mean()
    for periods in (1, 7):
        result[f"buy_return_{periods}"] = buy.pct_change(periods)
    result["buy_volatility_7"] = result["buy_return_1"].rolling(7).std(ddof=1)

    result["target_date"] = result["observation_date"].shift(-1)
    result["target_buy"] = buy.shift(-1)
    return result


def make_relative_samples(history: pd.DataFrame) -> pd.DataFrame:
    result = make_samples(history)
    result["spread_fraction"] = result.spread / result.buy
    result["buy_return_3"] = result.buy.pct_change(3)
    for lag in (7, 14, 30):
        result[f"gap_to_ma_{lag}"] = result.buy / result[f"buy_ma_{lag}"] - 1
    return result


def assign_splits(samples: pd.DataFrame) -> pd.DataFrame:
    result = samples.copy()
    has_features = result.loc[:, FEATURE_COLUMNS].notna().all(axis=1)
    eligible = result[has_features & result["target_date"].notna()]
    train_end = len(eligible) * 70 // 100
    validation_end = len(eligible) * 85 // 100
    if min(train_end, validation_end - train_end, len(eligible) - validation_end) < 5:
        raise ValueError("Not enough labeled observations for chronological validation")
    result["split"] = "warmup"
    result.loc[has_features & result["target_date"].isna(), "split"] = "unlabeled"
    result.loc[eligible.index[:train_end], "split"] = "train"
    result.loc[eligible.index[train_end:validation_end], "split"] = "validation"
    result.loc[eligible.index[validation_end:], "split"] = "test"
    for previous, following in (("train", "validation"), ("validation", "test")):
        boundary = result.loc[result["split"] == following, "observation_date"].min()
        crossing = result["split"].eq(previous) & result["target_date"].ge(boundary)
        result.loc[crossing, "split"] = "boundary_purged"
    return result


def before_origin(labeled: pd.DataFrame, origin: pd.Timestamp) -> pd.DataFrame:
    return labeled.loc[labeled["target_date"].lt(origin)]
