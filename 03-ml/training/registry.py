# Algorithm registry — maps config 'algorithm' keys to their module paths.
# To add a new algorithm: add its module under training/ and an entry here.
# The module must expose preprocess(X, categorical_str_cols),
# fit(X, y, plays, hyperparameters) and feature_importances(model, feature_cols).

ALGORITHM_REGISTRY = {
    "random_forest": "training.random_forest",
    "lean_blend": "training.lean_blend",
    "mix": "training.mix",
}
