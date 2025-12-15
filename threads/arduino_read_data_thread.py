import time
from PyQt5.QtCore import QThread, pyqtSignal

from services.serial_manager import SerialManager

class ArduinoReadDataThread(QThread):
    """Опрашивает Arduino каждые 25 мс.

    Attributes
    ----------
    serial_manager : SerialManager
        сериал менеджер, через который будет происходить опрос
    parent : QWidget
        родительский QWidget к которому относится поток

    """

    line_signal = pyqtSignal(str)
    """
        Сигнал, вызывающийся при чтении строки с сериал порта, при срабатывании передает строку с данными
    """

    def __init__(self, serial_manager: SerialManager, parent):
        super().__init__(parent)
        self.serial_manager = serial_manager
        self.running = False

    def run(self):
        while self.running:
            self.serial_manager.read_serial(self.process_serial_data)
            time.sleep(0.025)

    def process_serial_data(self, data):
        self.line_signal.emit(data)

    def start_work(self):
        self.running = True
        self.start()

    def stop_work(self):
        self.running = False
        self.quit()
        self.wait()