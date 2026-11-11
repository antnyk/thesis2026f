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
from baseball_data import load_games, add_game_features, game_weights
from features import FEATURES as features, TARGET as target, CATEGORICAL, createFeatures

evalMetrics = ['rmse']
N_TRIALS = 2 # usually 100, for testing set to low

# Starting from 2023-01-01 since Corona period predictions are unreliable
TRAIN_START = '2023-01-01'
TEST_START = '2026-01-01'
# 2023 and 2024 for training and 2025 for validation, so Optuna never sees the 2026 test set
VALID_START = '2025-01-01'
# Game hours of older seasons count less (baseball_data.game_weights). Optuna tunes the decay in this range,
# 1.0 = all years equal
DECAY_RANGE = (0.1, 1.0)

def makeObjective(train, fitMask):
    prX_train, pry_train = train.loc[fitMask, features], train.loc[fitMask, target]
    prX_valid, pry_valid = train.loc[~fitMask, features], train.loc[~fitMask, target]
    # Tuning trains on 2023-2024, so 2024 is the newest year. 2025 (validation) is not weighted,
    # every trial is judged on all of it equally
    fitPart = train.loc[fitMask]
    newestFitYear = int(VALID_START[:4]) - 1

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
        # Not an XGBoost parameter: how much less a year older game hour counts
        decay = trial.suggest_float('year_decay', *DECAY_RANGE)
        weights = game_weights(fitPart, decay, newestFitYear)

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

        model.fit(prX_train, pry_train, sample_weight=weights, eval_set=[(prX_valid, pry_valid)], verbose=False)
        # Saving the best round so the final model can use it
        trial.set_user_attr('bestRound', model.best_iteration + 1)
        return mean_squared_error(pry_valid, model.predict(prX_valid)) ** 0.5 # rmse

    return objective

def main():
    df = clean_metro(load_metro(ROOT / 'data' / 'raw' / 'stationsUsage'))
    hdf = load_holidays(ROOT / 'data' / 'raw' / 'holidays')
    df = add_holiday_features(df, hdf)
    df = add_game_features(df, *load_games(ROOT / 'data' / 'raw' / 'baseball'))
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

    # year_decay goes to the weights, the rest to XGBoost
    bestParams = dict(study.best_params)
    yearDecay = bestParams.pop('year_decay')

    # After hyperparameter tuning, refit on all of 2023-2025. Scoring on 2026 is done in src/evaluation
    finalModel = xgb.XGBRegressor(
            **bestParams,
            objective='count:poisson',
            n_estimators=study.best_trial.user_attrs['bestRound'],
            enable_categorical=True,
            tree_method='hist',
            random_state=0,
            device='cpu') # use 'cuda' if gpu (nvidia) is available

    # The refit includes 2025, so it is now the newest year: 2025 = 1, 2024 = decay, 2023 = decay²
    finalModel.fit(train[features], train[target],
                   sample_weight=game_weights(train, yearDecay, int(TEST_START[:4]) - 1))

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    finalModel.save_model(MODEL_DIR / f'xgb_metro_{timestamp}.ubj')

    # What evaluation and the backend need to rebuild the same inputs
    meta = {
        'features': features,
        'target': target,
        'categories': {c: train[c].cat.categories.tolist() for c in CATEGORICAL},
        'trainStart': TRAIN_START,
        'testStart': TEST_START,
        'bestParams': bestParams,
        'yearDecay': yearDecay,
        'bestRound': study.best_trial.user_attrs['bestRound'],
        'validRMSE': study.best_value
    }

    with open(MODEL_DIR / f'xgb_metro_{timestamp}_meta.json', 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print(f"Saved xgb_metro_{timestamp}.ubj, validation RMSE {study.best_value:.2f}, year_decay {yearDecay:.2f}")


if __name__ == "__main__":
    main()
