import pandas as pd
import numpy as np
import os
import math
import warnings
import pickle
import hashlib
from collections import Counter
from itertools import islice

import scipy
from scipy import stats
from scipy.stats import linregress, pearsonr, percentileofscore

import statsmodels.api as sm
import seaborn as sns
import matplotlib.pyplot as plt
import shap

from tqdm.notebook import tqdm
from mlxtend.feature_selection import SequentialFeatureSelector as SFS

from sklearn import metrics
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.ensemble import GradientBoostingRegressor, HistGradientBoostingRegressor
from sklearn.model_selection import KFold, GridSearchCV, train_test_split
from sklearn.metrics import r2_score, mean_squared_error, mean_absolute_error
from sklearn.preprocessing import MinMaxScaler
from sklearn.utils import check_random_state, resample

from skopt import BayesSearchCV
from skopt.space import Real, Integer

warnings.filterwarnings("ignore")

__all__ = ["get_best_features_sfs"]

def get_best_features_sfs(data, vars_list, target_col="Age",
                          pkl_path="best_features_w-Barthel-Cognition_v01.pkl",
                          force=True):
    if (not force) and os.path.exists(pkl_path):
        with open(pkl_path, "rb") as f:
            best_features = pickle.load(f)
        print("Loaded best_features from pickle:", best_features)
    else:

        gbr = HistGradientBoostingRegressor()

        # Apply forward SFS using R2 as metric
        sfs = SFS(gbr,
                  k_features='best',  # or a fixed number like 5 or 10 if preferred
                  forward=True,
                  floating=False,
                  scoring='r2',
                  cv=5,
                  n_jobs=-1,
                  verbose=2)

        # Execute SFS
        sfs = sfs.fit(data[vars_list], data[target_col])

        # Get the best selected features
        best_features = list(sfs.k_feature_names_)
        with open(pkl_path, "wb") as f:
            pickle.dump(best_features, f)
        print("Computed and saved best_features:", best_features)

    return best_features