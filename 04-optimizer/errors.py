# Errors raised by the optimizer for the API to translate


class OptimizerInputError(ValueError):
    """The request cannot be solved as given. The API will answer 422."""


class PredictionsUnavailableError(RuntimeError):
    """The server has no usable predictions."""
