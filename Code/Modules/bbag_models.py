import numpy as np
import pandas as pd
from scipy.stats import linregress

from sklearn.model_selection import KFold, GridSearchCV
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import MinMaxScaler
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import r2_score, mean_squared_error, mean_absolute_error

__all__ = ["run_nested_cv_hgbr"]


def run_nested_cv_hgbr(data_, best_features,
                       y_col="Age", diag_col="anydem"):

    # Variables
    y = data_[y_col]
    X_selected = data_[best_features]  # selected variables

    # Outer CV
    kf = KFold(n_splits=10, shuffle=True, random_state=42)

    # Hyperparameters for Gradient Boosting
    param_grid = {
        "model__max_iter": [300, 400, 500, 600],
        "model__max_depth": [3, 5, 7],
        "model__learning_rate": [0.01, 0.05, 0.1]
    }

    # Results
    r2_scores = []
    r2_adj_scores = []  # new
    y_true_all = []
    y_pred_all = []
    results_labels_df = pd.DataFrame(columns=['y_labels', 'y_pred', 'GAP', 'GAP_corrected', 'ID'])


    perm_values_sum = pd.Series(0, index=X_selected.columns)

    p = X_selected.shape[1]  # number of predictors (constant)

    # Nested CV
    for fold, (train_idx, test_idx) in enumerate(kf.split(X_selected)):
        print(f" Fold {fold + 1} (Nested CV)")

        X_train, X_test = X_selected.iloc[train_idx], X_selected.iloc[test_idx]
        y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]

        # Pipeline
        pipeline = Pipeline([
            ("scaler", MinMaxScaler((0.05, 0.95))),
            ("model", HistGradientBoostingRegressor(random_state=42))
        ])

        # Inner GridSearch
        grid_search = GridSearchCV(
            estimator=pipeline,
            param_grid=param_grid,
            scoring="r2",
            cv=5,
            n_jobs=-1,
            verbose=0
        )

        grid_search.fit(X_train, y_train)
        best_model = grid_search.best_estimator_

        # Evaluate
        y_pred = best_model.predict(X_test)
        r2 = r2_score(y_test, y_pred)
        r2_scores.append(r2)

        # Adjusted R2 per fold
        n_test = len(y_test)
        if (n_test - p - 1) > 0:
            r2_adj = 1 - (1 - r2) * (n_test - 1) / (n_test - p - 1)
        else:
            r2_adj = np.nan
        r2_adj_scores.append(r2_adj)

        print(f" R2 fold {fold + 1}: {r2:.4f} | R2 adj (in-sample): {r2_adj:.4f} (best hyperparameters: {grid_search.best_params_})")

        y_true_all.extend(y_test)
        y_pred_all.extend(y_pred)

        # GAP
        gap_test = y_pred - y_test
        gap_train_all = best_model.predict(X_train) - y_train

        train_ids = X_train.index
        diag_train = data_.loc[train_ids, diag_col]
        cn_mask = diag_train == 0

        slope, intercept, _, _, _ = linregress(y_train[cn_mask], gap_train_all[cn_mask])
        corrected_gap = gap_test - (slope * y_test + intercept)

        perm_importance = permutation_importance(
            best_model, X_test, y_test, n_repeats=30, random_state=42, n_jobs=-1
        )

        perm_values_mean = perm_importance.importances_mean
        perm_values_sum += pd.Series(perm_values_mean, index=X_selected.columns)

        # Save results for this fold
        result = np.column_stack((y_test, y_pred, gap_test, corrected_gap))
        temp_df = pd.DataFrame(result, columns=['y_labels', 'y_pred', 'GAP', 'GAP_corrected'])
        temp_df['ID'] = X_test.index
        results_labels_df = pd.concat([results_labels_df, temp_df], ignore_index=True)

    # r (Pearson correlation)
    r = np.corrcoef(y_true_all, y_pred_all)[0, 1]

    # RMSE
    rmse = np.sqrt(mean_squared_error(y_true_all, y_pred_all))

    # MAE
    mae = mean_absolute_error(y_true_all, y_pred_all)

    # Global R2 and global adjusted R2 and  Cohen's f2:
    r2_global = r2_score(y_true_all, y_pred_all)
    f2_global = r2_global / (1 - r2_global) if r2_global < 1 else np.inf
    
    n_global = len(y_true_all)
    if (n_global - p - 1) > 0:
        r2_adj_global = 1 - (1 - r2_global) * (n_global - 1) / (n_global - p - 1)
    else:
        r2_adj_global = np.nan

    f2_mean = np.mean(r2_scores) / (1 - np.mean(r2_scores))

    # Final results
    print("\n R2 per fold (Nested CV):", r2_scores)
    print("\n R2 (global):", r2_global)
    print("\n F2 (global):", f2_global)
    print(" R2 adjusted per fold (in-sample):", r2_adj_scores)
    print(" Average R2:", np.mean(r2_scores), np.std(r2_scores, ddof=1))
    print(" F2 of Average R2:", f2_mean)
    print(" Average adjusted R2:", np.nanmean(r2_adj_scores), np.nanstd(r2_adj_scores, ddof=1))
    print(" Global adjusted R2:", r2_adj_global)

    print(" r (correlation):", r)
    print(" RMSE:", rmse)
    print(" MAE:", mae)

    # Metrics table
    metrics_df = pd.DataFrame([
        ("R2 global",    r2_global,                 np.nan),
        ("F2 (from global R2)",       f2_global,                 np.nan),
        ("R2 adjusted (global, OOS)",     r2_adj_global,             np.nan),
        ("R2 mean across folds",      np.mean(r2_scores),        np.std(r2_scores, ddof=1)),
        ("F2 (from mean R2)",         f2_mean,                   np.nan),
        ("R2 adjusted (mean, in-sample)", np.nanmean(r2_adj_scores), np.nanstd(r2_adj_scores, ddof=1)),
        ("r (correlation)",           r,                         np.nan),
        ("RMSE",                      rmse,                      np.nan),
        ("MAE",                       mae,                       np.nan)
    ], columns=["metric", "value", "sd"])


    # Average permutation importance
    perm_importance_avg = perm_values_sum / kf.get_n_splits()
    perm_importance_avg = perm_importance_avg.sort_values(ascending=False)
    print("\n Average importance (Permutation Importance):")
    print(perm_importance_avg)

    return (r2_scores, r2_adj_scores, results_labels_df, metrics_df, perm_importance_avg, r2_global, r2_adj_global)