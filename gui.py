"""Image-based Windows vending machine interface."""

import sys
import wave
import winsound
from decimal import Decimal
from pathlib import Path

# Qt exports these classes from compiled extension modules.
# pylint: disable=no-name-in-module
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

# pylint: enable=no-name-in-module

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "rsc"
# Tile positions use a 768 by 512 coordinate grid over the full artwork.
ROWS = (
    (
        "Bohnenkaffee Schwarz",
        "Bohnenkaffee Schwarz mit Zucker",
        "Bohnenkaffee Weiß",
        "Bohnenkaffee Weiß mit Zucker",
    ),
    ("Bohnenkaffee Individuell", "Espresso", "Espresso Macchiato", "Schokopresso"),
    (
        "Jacobs Gold Kaffee Schwarz",
        "Jacobs Gold Kaffee Schwarz mit Zucker",
        "Jacobs Gold Kaffee Weiß",
        "Jacobs Gold Kaffee Weiß mit Zucker",
    ),
    (
        "Jacobs Gold Individuell",
        "Cappuccino",
        "Cappuccino Schoko",
        "Cappuccino Vanille",
    ),
    ("Café au Lait", "Latte Macchiato", "Cafe Vanille", "Irish Cappuccino"),
    ("Vanillamix", "Schoko Vanille", "Schoko", "Schokomilch"),
    ("Heiße Milch", "Zitronentee"),
)
ROW_EDGES = (157, 196, 235, 271, 306, 341, 376, 408)
RECIPES = {
    "Espresso": "(2) Espresso",
    "Latte Macchiato": "(1) Latte",
    "Cappuccino": "(3) Cappuccino",
}


def catalog(machine):
    """Match prices to artwork by name, independently of CSV order."""
    values = machine.read_csv_values(ROOT / "prices.csv", ("drink", "price_eur"))
    prices = {}
    for row in ROWS:
        for name in row:
            cents = Decimal(values[name]) * 100
            if (
                not cents.is_finite()
                or cents <= 0
                or cents != cents.to_integral_value()
            ):
                raise ValueError(f"Invalid price for {name}")
            prices[name] = int(cents)
    return prices


def euros(cents):
    """Format integer euro cents for the machine display."""
    return f"{cents // 100},{cents % 100:02d} €"


class MachineView(QWidget):  # pylint: disable=too-many-instance-attributes
    """Draw and hit-test all controls in the artwork's coordinate system."""

    def __init__(self, machine):
        super().__init__()
        self.setMouseTracking(True)
        self.machine = machine
        self.prices = catalog(machine)
        self.images = {
            key: QPixmap(str(ASSETS / f"{key}.png"))
            for key in ("vending-machine", "sucess", "ready")
        }
        if any(image.isNull() for image in self.images.values()):
            raise ValueError("Missing or unreadable vending machine image")
        self.duration = {}
        for sound in ("confirm", "brewing"):
            with wave.open(str(ASSETS / f"{sound}.wav"), "rb") as wav:
                self.duration[sound] = round(
                    1000 * wav.getnframes() / wav.getframerate()
                )
        self.tiles = {}
        for index, row in enumerate(ROWS):
            for col, name in enumerate(row, start=int(len(row) == 2)):
                self.tiles[name] = QRectF(
                    115 + col * 100,
                    ROW_EDGES[index],
                    97,
                    ROW_EDGES[index + 1] - ROW_EDGES[index],
                )
        self.selected = None
        self.credit = 0
        self.screen = "vending-machine"

    def frame(self):
        """Center the portrait artwork without stretching it."""
        image = self.images["vending-machine"]
        scale = min(self.width() / image.width(), self.height() / image.height())
        w, h = image.width() * scale, image.height() * scale
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def paintEvent(self, _event):  # pylint: disable=invalid-name
        """Render the artwork and the scaled display text."""
        frame = self.frame()
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), Qt.GlobalColor.black)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(
                frame, self.images[self.screen], QRectF(self.images[self.screen].rect())
            )
            if self.screen != "vending-machine":
                return
            painter.translate(frame.topLeft())
            painter.setPen(QColor("#00ff00"))
            font = QFont("Arial")
            font.setBold(True)
            font.setPixelSize(max(1, round(frame.width() * 0.014)))
            painter.setFont(font)
            w, h = frame.width() / 768, frame.height() / 512
            price = self.prices.get(self.selected, 0)
            painter.drawText(
                QRectF(365 * w, 130 * h, 166 * w, 19 * h),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"GUTHABEN: {euros(self.credit)} / {euros(price)}",
            )
            if self.selected:
                rect = self.tiles[self.selected]
                painter.drawRect(
                    QRectF(
                        rect.x() * w, rect.y() * h, rect.width() * w, rect.height() * h
                    )
                )

    def target_at(self, position):
        """Return the active drink or card reader under a widget position."""
        if self.screen != "vending-machine" or self.credit:
            return None
        frame = self.frame()
        point = position - frame.topLeft()
        x, y = point.x() * 768 / frame.width(), point.y() * 512 / frame.height()
        for name, rect in self.tiles.items():
            if rect.contains(x, y):
                return name
        if self.selected and QRectF(640, 230, 95, 60).contains(x, y):
            return "card-reader"
        return None

    def update_cursor(self, position):
        """Use the pointing hand wherever a click would be accepted."""
        if self.target_at(position):
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.unsetCursor()

    def mouseMoveEvent(self, event):  # pylint: disable=invalid-name
        """Refresh hover feedback as the pointer moves."""
        self.update_cursor(event.position())

    def mousePressEvent(self, event):  # pylint: disable=invalid-name
        """Accept a selection or an exact card payment while idle."""
        if event.button() != Qt.MouseButton.LeftButton:
            return
        target = self.target_at(event.position())
        if target == "card-reader":
            price = self.prices[self.selected]
            if not self.machine.card_sale(price, RECIPES.get(self.selected)):
                QMessageBox.information(
                    self, "Kaffeeautomat", "Zutaten reichen nicht aus."
                )
                return
            self.credit = price
            self.screen = "sucess"
            self.unsetCursor()
            self.repaint()
            self.play("confirm", self.brew)
        elif target:
            self.selected = target
            self.update()

    def play(self, sound, callback):
        """Play a WAV and schedule the next screen at its end."""
        winsound.PlaySound(
            str(ASSETS / f"{sound}.wav"), winsound.SND_FILENAME | winsound.SND_ASYNC
        )
        self.after(self.duration[sound], callback)

    def after(self, milliseconds, callback):
        """Schedule one transition without firing before the audio finishes."""
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setTimerType(Qt.TimerType.PreciseTimer)
        timer.timeout.connect(callback)
        timer.timeout.connect(timer.deleteLater)
        timer.start(milliseconds)

    def brew(self):
        """Start brewing after the confirmation sound finishes."""
        self.play("brewing", self.ready)

    def ready(self):
        """Display the collection screen for five seconds."""
        self.screen = "ready"
        self.update()
        self.after(5000, self.reset)

    def reset(self):
        """Clear the completed order."""
        self.credit = 0
        self.selected = None
        self.screen = "vending-machine"
        self.update_cursor(self.mapFromGlobal(self.cursor().pos()).toPointF())
        self.update()


def run(machine):
    """Run the vending machine window with shared snapshot persistence."""
    app = QApplication(sys.argv)
    machine.load_state()
    view = MachineView(machine)
    height = round(app.primaryScreen().availableGeometry().height() * 0.92)
    view.resize(round(height * 941 / 1672), height)
    view.setWindowTitle("Kaffeeautomat")
    view.show()
    try:
        app.exec()
    finally:
        machine.save_state()
