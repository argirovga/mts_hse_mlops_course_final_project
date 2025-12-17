import numpy as np


def to_native(val):
    if isinstance(val, np.generic):
        return val.item()
    return val
