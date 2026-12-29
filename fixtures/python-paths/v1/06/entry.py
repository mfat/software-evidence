import paths as names
from archive import load


def run(path, use_input):
    selected = names.choose(path, use_input)
    return load(selected)
