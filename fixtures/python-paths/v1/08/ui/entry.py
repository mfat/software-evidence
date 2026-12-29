from .panel import show as render
from .preview import show as sample


def run(title):
    sample(title)
    render("demo")
