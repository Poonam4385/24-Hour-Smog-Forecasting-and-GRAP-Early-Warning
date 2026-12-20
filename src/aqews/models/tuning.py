import lightgbm as lgb
import numpy as np
import optuna
 
from aqews.models.split import INNER_CUTOFFS, TemporalPanelSplitter
 
 
def tune_regressor(X, y, times, n_trials: int = 40, timeout_s: int = 3600, seed: int = 42):
    folds = list(TemporalPanelSplitter(INNER_CUTOFFS).split(times.to_frame("Datetime")))
    y_log = np.log1p(y)
 
    def objective(trial: optuna.Trial) -> float:
        params = {
            "objective": "regression", "metric": "rmse", "verbosity": -1, "seed": seed,
            "learning_rate": trial.suggest_float("learning_rate", 0.02, 0.15, log=True),
            "num_leaves": trial.suggest_int("num_leaves", 31, 255, log=True),
            "min_child_samples": trial.suggest_int("min_child_samples", 50, 800, log=True),
            "feature_fraction": trial.suggest_float("feature_fraction", 0.4, 1.0),
            "bagging_fraction": trial.suggest_float("bagging_fraction", 0.5, 1.0), "bagging_freq": 1,
            "lambda_l2": trial.suggest_float("lambda_l2", 1e-3, 30.0, log=True),
        }
        rmses = []
        for step, (tr, va) in enumerate(folds):
            booster = lgb.train(params, lgb.Dataset(X.iloc[tr], y_log.iloc[tr]), num_boost_round=3000,
                                valid_sets=[lgb.Dataset(X.iloc[va], y_log.iloc[va])],
                                callbacks=[lgb.early_stopping(100, verbose=False)])
            pred = np.expm1(booster.predict(X.iloc[va]))
            rmses.append(float(np.sqrt(np.mean((pred - y.iloc[va].to_numpy()) ** 2))))  # original units
            trial.report(float(np.mean(rmses)), step)
            if trial.should_prune():
                raise optuna.TrialPruned()
        return float(np.mean(rmses))
 
    study = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=seed),
                                pruner=optuna.pruners.MedianPruner(n_warmup_steps=1))
    study.optimize(objective, n_trials=n_trials, timeout=timeout_s)
    return study
