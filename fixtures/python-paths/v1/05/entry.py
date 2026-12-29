import paths as names
from archive import load


def run(path):
    selected = names.choose(path)
    return load(selected)
