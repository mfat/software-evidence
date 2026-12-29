from . import panel


def run(title, action):
    getattr(panel, action)(title)
