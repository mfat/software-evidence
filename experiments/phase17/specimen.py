"""Private, synthetic test subject. Only the provided scratch file is modified."""


def select(path, approved):
    if approved:
        return save(path)
    return cancel()


def save(path):
    path.write_text("changed")
    return "saved"


def cancel():
    return "cancelled"


def unused():
    return "never called"
