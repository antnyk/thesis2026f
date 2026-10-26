import json
import sys
from datetime import datetime
from pathlib import Path

import optuna
import xgboost as xgb
from sklearn.metrics import mean_squared_error

ROOT = Path(__file__).resolve().parents[2]  # src/training/ -> project root
MODEL_DIR = ROOT / 'models'

sys.path.append(str(ROOT / 'src' / 'processing'))
from metro_data import load_metro, clean_metro
from holiday_data import load_holidays, add_holiday_features

# training and test set features
features = ['station_id', 'hour', 'dayofweek', 'month', 'is_holiday', 'holiday_name']
target = 'total'
evalMetrics = ['rmse']
N_TRIALS = 2 # usually 100, for testing set to low

# Starting from 2023-01-01 since Corona period predictions are unreliable
TRAIN_START = '2023-01-01'
TEST_START = '2026-01-01'
# 2023 and 2024 for training and 2025 for validation, so Optuna never sees the 2026 test set
VALID_START = '2025-01-01'

def createFeatures(ourDataFrame):
    # making hour, dayofweek, month categories
    ourDataFrame['hour'] = ourDataFrame['datetime'].dt.hour
    ourDataFrame['dayofweek'] = ourDataFrame['datetime'].dt.dayofweek
    ourDataFrame['month'] = ourDataFrame['datetime'].dt.month
    # Catecorizing station_name and holiday_name -> Categories are treated differently from numbers in XGBoost
    ourDataFrame['station_id'] = ourDataFrame['station_id'].astype('category')
    ourDataFrame['holiday_name'] = ourDataFrame['holiday_name'].astype('category')
    # Picking dates only after 2023-01-01
    ourDataFrame = ourDataFrame[ourDataFrame['datetime'] >= TRAIN_START]

    return ourDataFrame

def makeObjective(train, fitMask):
    prX_train, pry_train = train.loc[fitMask, features], train.loc[fitMask, target]
    prX_valid, pry_valid = train.loc[~fitMask, features], train.loc[~fitMask, target]

    def objective(trial):
        # call back needed for pruning
        pruning_callback = optuna.integration.XGBoostPruningCallback(trial, "validation_0-rmse")

        param = {
            'max_depth': trial.suggest_int('max_depth', 8, 18),
            'learning_rate': trial.suggest_float('learning_rate', 0.02, 0.25, log=True),
            'subsample': trial.suggest_float('subsample', 0.5, 1.0),
            'colsample_bytree': trial.suggest_float('colsample_bytree', 0.5, 1.0),
            'min_child_weight': trial.suggest_int('min_child_weight', 1, 1000),
            'reg_lambda': trial.suggest_float('reg_lambda', 0.1, 100, log=True)
        }

        model = xgb.XGBRegressor(
                **param,
                objective='count:poisson',
                eval_metric=evalMetrics,
                enable_categorical=True,
                tree_method='hist',
                n_estimators=1000,
                early_stopping_rounds=50,
                random_state=0,
                device='cpu', # use 'cuda' if gpu (nvidia) is available
                callbacks=[pruning_callback])

        model.fit(prX_train, pry_train, eval_set=[(prX_valid, pry_valid)], verbose=False)
        # Saving the best round so the final model can use it
        trial.set_user_attr('bestRound', model.best_iteration + 1)
        return mean_squared_error(pry_valid, model.predict(prX_valid)) ** 0.5 # rmse

    return objective

def main():
    df = clean_metro(load_metro(ROOT / 'data' / 'raw' / 'stationsUsage'))
    hdf = load_holidays(ROOT / 'data' / 'raw' / 'holidays')
    df = add_holiday_features(df, hdf)
    df = createFeatures(df)

    # Sorted by datetime so the validation split is the latest part of the training data
    train = df[(df['datetime'] >= TRAIN_START) & (df['datetime'] < TEST_START)].sort_values('datetime')
    fitMask = train['datetime'] < VALID_START

    study = optuna.create_study(
        pruner=optuna.pruners.MedianPruner(n_warmup_steps=100),
        sampler=optuna.samplers.TPESampler(seed=0),
        study_name="xgbRegStudy",
        direction='minimize')
    study.optimize(makeObjective(train, fitMask), n_trials=N_TRIALS, show_progress_bar=True, n_jobs=1)

    # After hyperparameter tuning, refit on all of 2023-2025. Scoring on 2026 is done in src/evaluation
    finalModel = xgb.XGBRegressor(
            **study.best_params,
            objective='count:poisson',
            n_estimators=study.best_trial.user_attrs['bestRound'],
            enable_categorical=True,
            tree_method='hist',
            random_state=0,
            device='cpu') # use 'cuda' if gpu (nvidia) is available

    finalModel.fit(train[features], train[target])

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    finalModel.save_model(MODEL_DIR / f'xgb_metro_{timestamp}.ubj')

    # What evaluation and the backend need to rebuild the same inputs
    meta = {
        'features': features,
        'target': target,
        'categories': {c: train[c].cat.categories.tolist() for c in ['station_id', 'holiday_name']},
        'trainStart': TRAIN_START,
        'testStart': TEST_START,
        'bestParams': study.best_params,
        'bestRound': study.best_trial.user_attrs['bestRound'],
        'validRMSE': study.best_value
    }

    with open(MODEL_DIR / f'xgb_metro_{timestamp}_meta.json', 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print(f"Saved xgb_metro_{timestamp}.ubj, validation RMSE {study.best_value:.2f}")


if __name__ == "__main__":
    main()
