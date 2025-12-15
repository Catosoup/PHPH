from PyQt5.QtCore import QThread, pyqtSignal

class PSUThread(QThread):
    """Поток для чтения данных с БП и переключения ввода на канал 2

    Attributes
    ----------
    psu:
        менеджер, через который будет происходить опрос
    parent : QWidget
        родительский QWidget к которому относится поток

    """

    data_signal = pyqtSignal(dict)
    """
        Сигнал, вызывающийся при получении данных с БП, при срабатывании передает dict формата: {"voltage": 0, "current": 0}
    """

    def __init__(self, psu, parent):
        super().__init__(parent)
        super().__init__(parent)
        self.psu = psu
        self.running = False

    def run(self):

        while self.running:
            try:
                self.psu.write('INST:SEL CH2')
                voltage = float(self.psu.query('MEAS:VOLT?'))
                current = float(self.psu.query('MEAS:CURR?'))
                self.data_signal.emit({"voltage": voltage, "current": current})

            except Exception as e:
                print(f"Ошибка чтения данных питания: {e}")

    def start_work(self):
        self.running = True
        self.start()

    def stop_work(self):
        self.running = False
        self.quit()
        self.wait()