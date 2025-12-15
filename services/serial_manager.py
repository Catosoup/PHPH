from random import Random

import serial

class SerialManager:

    def __init__(self):
        self.is_connected = False
        self.serial: serial.Serial = None
        self.is_test = False

    def connect_serial(self, port: str, baudrate: int = 115200, timeout: float = 0.1) -> bool:
        """Соединиться с сериал портом.

        Args:
            port(str):
                наименование порта
            baudrate(int):
                скорость передачи данных по последовательному порту
            timeout(float):
                время ожидания ответа

        Returns:
            bool: Активно ли соединение

        """

        if self.is_test:
            self.is_connected = True
            return self.is_connected

        if self.connection_is_active():
            return self.is_connected

        self.serial = serial.Serial(port, baudrate, timeout=timeout)
        self.is_connected = True

        return self.is_connected

    def disconnect_serial(self) -> bool:
        """Отсоединяется от сериал порта.

        Returns:
            bool: Активно ли соединение

        """
        if self.is_test:
            self.is_connected = False
            return self.is_connected


        if not self.connection_is_active():
            return self.is_connected

        self.serial.close()
        self.is_connected = False
        return self.is_connected

    def connection_is_active(self) -> bool:
        """Проверяет, активно ли соединение

        Returns:
            bool: Активно ли соединение

        """

        if self.is_test:
            return self.is_connected

        return self.is_connected and self.serial and self.serial.is_open

    def read_serial(self, on_read_line) -> None:
        """Читает данные из сериал порта построчно

        Args:
            on_read_line(func(str)):
                вызывается при чтении строки данных из порта
        """

        if not self.connection_is_active():
            return

        if self.is_test:
            self.is_connected = True
            random = Random()
            return on_read_line(f"RPM:{random.randint(0, 100)}|Газ:{random.randint(0, 100)}%")

        while self.serial.in_waiting > 0:
            try:
                line = self.serial.readline().decode().strip()
                if line:
                    on_read_line(line)
            except Exception:
                print("Ошибка чтения данных с сириал порта")

    def write_serial(self, value: str) -> None:
        """Записывает данные в сериал порт

        Args:
            value (str):
                данные которые будут переданы по порту
        """

        if not self.connection_is_active():
            return

        _command_to_send = f"{value}\n"
        self.serial.write(_command_to_send.encode())

    def close(self) -> None:
        """Закрывает соединение с портом
        """
        if self.is_test:
            return

        if not self.connection_is_active():
            return

        try:
            self.write_serial("0")
            self.serial.close()
        except:
            pass