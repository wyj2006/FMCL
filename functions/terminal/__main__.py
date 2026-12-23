import sys

from terminal import Terminal

import resources as _
from fmcllib.application import Application
from fmcllib.mirror import WindowSource
from fmcllib.window import Window

app = Application(sys.argv)
terminal = Terminal()
terminal.installEventFilter(
    WindowSource(
        terminal,
        on_detach=lambda w: Window(w).show(),
    )
)
window = Window(terminal)
window.show()
sys.exit(app.exec())
