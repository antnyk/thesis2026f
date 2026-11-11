"""The model's input features, in one place for training, evaluation and the backend API.

All three must build the features exactly the same way, otherwise predictions go wrong without any error.
"""
import warnings

import pandas as pd

FEATURES = ["station_id", "hour", "dayofweek", "month", "is_holiday", "holiday_name", "game_offset", "game_type"]
TARGET = "total"
# Categories are treated differently from numbers in XGBoost
CATEGORICAL = ["station_id", "holiday_name", "game_type"]

def createFeatures(df, categories=None):
    """Add the feature columns to a table with datetime, station_id, the holiday columns and the game columns.

    categories: {column: [values]} from the model's meta file. Training leaves it out and the
    categories come from the data; evaluation and the API must pass the training ones, otherwise
    the category codes don't match the model. With categories, only the model's own categorical columns
    are converted, so a model trained before the game features still works. Changes df in place and returns it.
    """
    df["hour"] = df["datetime"].dt.hour
    df["dayofweek"] = df["datetime"].dt.dayofweek
    df["month"] = df["datetime"].dt.month
    for c in (CATEGORICAL if categories is None else categories):
        if categories is None:
            df[c] = df[c].astype("category")
            continue
        unknown = set(df[c].dropna().unique()) - set(categories[c])
        if unknown:
            # These would become NaN, which the model treats as a missing value
            warnings.warn(f"{c} values the model never saw in training: {sorted(map(str, unknown))}")
        # Explicit NaN, newer pandas refuses values that aren't in the categories
        df[c] = pd.Categorical(df[c].where(df[c].isin(categories[c])), categories=categories[c])
    return df
