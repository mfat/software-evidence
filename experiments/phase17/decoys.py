"""Static-only controls. Never run these functions."""

def target():
    open("unused")

def direct():
    target()

def reference():
    return target

def shadow(target):
    target()

def unreachable():
    if False:
        target()

class Left:
    def write(self):
        open("left")

    def run(self):
        self.write()

class Right:
    def write(self):
        open("right")

    def run(self):
        self.write()

def isolated():
    return 42
