from view import show


def run(title, callback):
    label = callback(title)
    show(label)
