import sys
from random import Random
from typing import Any

import serial
import serial.tools.list_ports
from PyQt5.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout,
                             QWidget, QPushButton, QLabel, QLineEdit, QComboBox,
                             QGroupBox, QTextEdit, QSpinBox, QProgressBar, QFileDialog,
                             QDoubleSpinBox, QAbstractSpinBox, QStackedLayout, QStackedWidget)

from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtGui import QFont, QIntValidator, QKeySequence, QIcon
import pyvisa
from datetime import datetime
from pyqtgraph import PlotWidget, ScatterPlotItem
import pyqtgraph as pg
from pyqtgraph.graphicsItems import PlotDataItem

from services.file_service import FileService, FileType
from services.serial_manager import SerialManager
from threads.arduino_read_data_thread import ArduinoReadDataThread
from threads.psu_thread import PSUThread


class MotorControlGUI(QMainWindow):
    def __init__(self):
        super().__init__()

        self.serial_manager = SerialManager()

        self.psu = None
        self.is_psu_connected = False

        self.x_graph_data = []
        self.y_graph_data = []

        self.test_data: list[dict[str, Any]] = []  # Данные испытания: время, газ, rpm, напряжение, ток
        self.test_in_progress = False

        self.current_throttle = 0
        self.step_direction = 1  # 1 - увеличение, -1 - уменьшение
        self.step_count = 0
        self.total_steps = 0

        self.test_time_elapsed = 0.0
        self.process_timer = QTimer()
        self.process_timer.timeout.connect(self.app_loop)

        self.initUI()

        self.refresh_ports()
        self.initPowerSupply()

        self.psu_thread: PSUThread = None
        self.arduino_thread: ArduinoReadDataThread = None

        
    def initUI(self):
        self.setWindowTitle("PHPH V1.3")
        self.setGeometry(100, 100, 1400, 800)

        icon = QIcon("resources/icon.png")
        self.setWindowIcon(icon)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        
        # Левая панель - управление
        left_panel = QVBoxLayout()
        left_panel.setContentsMargins(5, 5, 5, 5)
        
        # Группа подключения
        connection_group = QGroupBox("Подключение")
        connection_layout = QVBoxLayout()
        
        # Подключение Arduino
        self.port_combo = QComboBox()
        self.refresh_ports_btn = QPushButton("Обновить порты")
        self.refresh_ports_btn.clicked.connect(self.refresh_ports)
        
        self.connect_btn = QPushButton("Подключить Arduino")
        self.connect_btn.clicked.connect(self.toggle_connection)
        
        # Подключение источника питания
        self.psu_connect_btn = QPushButton("Подключить источник питания")
        self.psu_connect_btn.clicked.connect(self.toggle_psu_connection)
        self.psu_connect_btn.setStyleSheet("QPushButton { background-color: #e0ffe0; }")
        
        self.psu_status_label = QLabel("Источник питания: Отключен")
        
        connection_layout.addWidget(QLabel("COM порт Arduino:"))
        connection_layout.addWidget(self.port_combo)
        connection_layout.addWidget(self.refresh_ports_btn)
        connection_layout.addWidget(self.connect_btn)
        connection_layout.addWidget(QLabel(""))  # Разделитель
        connection_layout.addWidget(self.psu_connect_btn)
        connection_layout.addWidget(self.psu_status_label)
        connection_group.setLayout(connection_layout)
        
        # Группа управления двигателем
        motor_group = QGroupBox("Управление двигателем")
        motor_layout = QVBoxLayout()
        
        self.throttle_label = QLabel("Газ: 0%")
        
        self.throttle_input = QLineEdit("0")
        self.throttle_input.setValidator(QIntValidator(0, 100))
        self.throttle_input.returnPressed.connect(self.set_throttle)
        
        self.set_throttle_btn = QPushButton("Установить газ")
        self.set_throttle_btn.clicked.connect(self.set_throttle)
        
        self.zero_throttle_btn = QPushButton("Сбросить газ (Esc)")
        self.zero_throttle_btn.setShortcut(QKeySequence("Esc"))
        self.zero_throttle_btn.clicked.connect(self.set_zero_throttle)
        self.zero_throttle_btn.setStyleSheet("QPushButton { background-color: #ffcccc; }")
        
        motor_layout.addWidget(self.throttle_label)
        motor_layout.addWidget(QLabel("Значение газа (0-100):"))
        motor_layout.addWidget(self.throttle_input)
        motor_layout.addWidget(self.set_throttle_btn)
        motor_layout.addWidget(self.zero_throttle_btn)
        motor_group.setLayout(motor_layout)
        
        # Группа управления источником питания
        psu_group = QGroupBox("Управление источником питания (Канал 2)")
        psu_layout = QVBoxLayout()
        
        # Установка напряжения
        voltage_layout = QHBoxLayout()
        voltage_layout.addWidget(QLabel("Напряжение (В):"))
        self.voltage_setpoint = QDoubleSpinBox()
        self.voltage_setpoint.setRange(0, 16.0)
        self.voltage_setpoint.setValue(14.8)
        self.voltage_setpoint.setDecimals(3)
        self.voltage_setpoint.setSingleStep(0)
        self.voltage_setpoint.setButtonSymbols(QAbstractSpinBox.NoButtons)
        voltage_layout.addWidget(self.voltage_setpoint)
        
        self.set_voltage_btn = QPushButton("Установить")
        self.set_voltage_btn.clicked.connect(self.set_psu_voltage)
        voltage_layout.addWidget(self.set_voltage_btn)
        
        # Установка тока
        current_layout = QHBoxLayout()
        current_layout.addWidget(QLabel("Ток (А):"))
        self.current_setpoint = QDoubleSpinBox()
        self.current_setpoint.setRange(0, 2.0)
        self.current_setpoint.setValue(2.0)
        self.current_setpoint.setDecimals(3)
        self.current_setpoint.setSingleStep(0)
        self.current_setpoint.setButtonSymbols(QAbstractSpinBox.NoButtons)
        current_layout.addWidget(self.current_setpoint)
        
        self.set_current_btn = QPushButton("Установить")
        self.set_current_btn.clicked.connect(self.set_psu_current)
        current_layout.addWidget(self.set_current_btn)
        
        psu_layout.addLayout(voltage_layout)
        psu_layout.addLayout(current_layout)
        psu_group.setLayout(psu_layout)
        
        # Группа автоматического испытания
        test_group = QGroupBox("Автоматическое испытание")
        test_layout = QVBoxLayout()
        
        settings_layout = QHBoxLayout()
        
        step_layout = QVBoxLayout()
        step_layout.addWidget(QLabel("Шаг газа (%):"))

        self.step_spin = QSpinBox()
        self.step_spin.setRange(1, 50)
        self.step_spin.setValue(5)
        self.step_spin.setSingleStep(0)
        self.step_spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        step_layout.addWidget(self.step_spin)
        
        duration_layout = QVBoxLayout()
        duration_layout.addWidget(QLabel("Длительность шага (сек):"))
        self.duration_spin = QDoubleSpinBox()
        self.duration_spin.setRange(0.1, 60.0)
        self.duration_spin.setValue(2.0)
        self.duration_spin.setDecimals(2)
        self.duration_spin.setSingleStep(0)
        self.duration_spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        duration_layout.addWidget(self.duration_spin)
        
        bounds_layout = QVBoxLayout()
        bounds_layout.addWidget(QLabel("Границы испытания:"))
        
        bounds_inner_layout = QHBoxLayout()
        bounds_inner_layout.addWidget(QLabel("От:"))
        self.min_throttle_spin = QSpinBox()
        self.min_throttle_spin.setRange(0, 100)
        self.min_throttle_spin.setValue(0)
        self.min_throttle_spin.setSingleStep(0)
        self.min_throttle_spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        bounds_inner_layout.addWidget(self.min_throttle_spin)
        
        bounds_inner_layout.addWidget(QLabel("До:"))
        self.max_throttle_spin = QSpinBox()
        self.max_throttle_spin.setRange(0, 100)
        self.max_throttle_spin.setValue(100)
        self.max_throttle_spin.setSingleStep(0)
        self.max_throttle_spin.setButtonSymbols(QAbstractSpinBox.NoButtons)

        bounds_inner_layout.addWidget(self.max_throttle_spin)
        
        bounds_layout.addLayout(bounds_inner_layout)

        save_period_timeout = QVBoxLayout()
        save_period_timeout.addWidget(QLabel("Периодичность\nсохранения (сек):"))

        self.period_time = QDoubleSpinBox()
        self.period_time.setMinimum(0.025)
        self.period_time.setValue(1.0)
        self.period_time.setDecimals(3)
        self.period_time.setSingleStep(0.0)
        self.period_time.setSingleStep(0)
        self.period_time.setButtonSymbols(QAbstractSpinBox.NoButtons)
        save_period_timeout.addWidget(self.period_time)

        settings_layout.addLayout(step_layout)
        settings_layout.addLayout(duration_layout)
        settings_layout.addLayout(bounds_layout)
        settings_layout.addLayout(save_period_timeout)

        test_layout.addLayout(settings_layout)
        
        self.start_test_btn = QPushButton("Начать испытание")
        self.start_test_btn.clicked.connect(self.start_test)
        self.stop_test_btn = QPushButton("Остановить испытание")
        self.stop_test_btn.clicked.connect(self.stop_test)
        self.stop_test_btn.setEnabled(False)
        
        self.test_progress = QProgressBar()
        self.test_progress.setRange(0, 100)
        
        test_layout.addWidget(self.start_test_btn)
        test_layout.addWidget(self.stop_test_btn)

        test_layout.addWidget(QLabel("Прогресс испытания:"))
        test_layout.addWidget(self.test_progress)
        test_group.setLayout(test_layout)
        
        # Группа экспорта данных
        export_group = QGroupBox("Экспорт данных")
        export_layout = QVBoxLayout()
        
        self.export_csv_btn = QPushButton("Экспорт в CSV")
        self.export_csv_btn.clicked.connect(lambda: self.export_to(FileType.CSV))
        self.export_json_btn = QPushButton("Экспорт в JSON")
        self.export_json_btn.clicked.connect(lambda: self.export_to(FileType.JSON))
        
        export_layout.addWidget(self.export_csv_btn)
        export_layout.addWidget(self.export_json_btn)
        export_group.setLayout(export_layout)
        
        left_panel.addWidget(connection_group)
        left_panel.addWidget(motor_group)
        left_panel.addWidget(psu_group)
        left_panel.addWidget(test_group)
        left_panel.addWidget(export_group)
        left_panel.addStretch()
        
        # Правая панель - показания
        right_panel = QVBoxLayout()
        
        # Дисплей показаний
        display_group = QGroupBox("Текущие показания")
        display_layout = QVBoxLayout()
        
        # Время испытания
        time_layout = QHBoxLayout()
        time_layout.addWidget(QLabel("Время испытания:"))
        self.time_value = QLabel("0.000")
        self.time_value.setFont(QFont("Arial", 16, QFont.Bold))
        time_layout.addWidget(self.time_value)
        time_layout.addWidget(QLabel("сек"))
        time_layout.addStretch()
        
        # Обороты
        rpm_layout = QHBoxLayout()
        rpm_layout.addWidget(QLabel("Обороты:"))
        self.rpm_value = QLabel("0")
        self.rpm_value.setFont(QFont("Arial", 16, QFont.Bold))
        rpm_layout.addWidget(self.rpm_value)
        rpm_layout.addWidget(QLabel("RPM"))
        rpm_layout.addStretch()
        
        # Газ
        throttle_layout = QHBoxLayout()
        throttle_layout.addWidget(QLabel("Газ:"))
        self.throttle_value = QLabel("0")
        self.throttle_value.setFont(QFont("Arial", 16, QFont.Bold))
        throttle_layout.addWidget(self.throttle_value)
        throttle_layout.addWidget(QLabel("%"))
        throttle_layout.addStretch()
        
        # Напряжение
        voltage_layout = QHBoxLayout()
        voltage_layout.addWidget(QLabel("Напряжение:"))
        self.voltage_value = QLabel("0.000")
        self.voltage_value.setFont(QFont("Arial", 16, QFont.Bold))
        voltage_layout.addWidget(self.voltage_value)
        voltage_layout.addWidget(QLabel("В"))
        voltage_layout.addStretch()
        
        # Ток
        current_layout = QHBoxLayout()
        current_layout.addWidget(QLabel("Ток:"))
        self.current_value = QLabel("0.000")
        self.current_value.setFont(QFont("Arial", 16, QFont.Bold))
        current_layout.addWidget(self.current_value)
        current_layout.addWidget(QLabel("А"))
        current_layout.addStretch()
        
        # Мощность
        power_layout = QHBoxLayout()
        power_layout.addWidget(QLabel("Мощность:"))
        self.power_value = QLabel("0.000")
        self.power_value.setFont(QFont("Arial", 16, QFont.Bold))
        power_layout.addWidget(self.power_value)
        power_layout.addWidget(QLabel("Вт"))
        power_layout.addStretch()
        
        display_layout.addLayout(time_layout)
        display_layout.addLayout(rpm_layout)
        display_layout.addLayout(throttle_layout)
        display_layout.addLayout(voltage_layout)
        display_layout.addLayout(current_layout)
        display_layout.addLayout(power_layout)
        display_group.setLayout(display_layout)
        
        # Лог сообщений
        log_group = QGroupBox("Лог")
        log_layout = QVBoxLayout()
        self.log_text = QTextEdit()
        self.log_text.setMaximumHeight(200)
        self.log_text.setReadOnly(True)
        log_layout.addWidget(self.log_text)
        log_group.setLayout(log_layout)

        # График
        graph_group = QGroupBox("График")
        graph_layout = QVBoxLayout()

        self.graph = PlotWidget()
        self.graph.setBackground("#FFFAFA")
        self.graph_plot: PlotDataItem = self.graph.plot(pen=pg.mkPen({"color": "#00F", "width": 1}))

        self.graph.scene().sigMouseMoved.connect(self.mouse_moved)

        plot_item = self.graph.getPlotItem()
        bottom = plot_item.getAxis("bottom")
        left = plot_item.getAxis("left")

        self.vLine = pg.InfiniteLine(angle=90, movable=False)
        self.hLine = pg.InfiniteLine(angle=0, movable=False)
        self.graph.addItem(self.vLine, ignoreBounds=True)
        self.graph.addItem(self.hLine, ignoreBounds=True)

        self.graph.showGrid(x=True, y=True)

        bottom.setPen("#000")
        left.setPen("#000")

        bottom.setTextPen(pg.mkPen("#000"))
        left.setTextPen(pg.mkPen("#000"))

        self.graph_params = {
            "Время (сек)": "time",
            "Обороты (об/мин)": "rpm",
            "Шаг": "throttle",
            "Напряжение (V)": "voltage",
            "Ток (А)": "current",
            "Мощность (Вт)": "power"
        }

        axis_layout = QHBoxLayout()


        keys = list(self.graph_params.keys())

        x_axis_layout = QVBoxLayout()
        self.x_axis = QComboBox()
        self.x_axis.addItems(keys)
        self.x_label = QLabel("Ось абсцисс: 0")
        x_axis_layout.addWidget(self.x_label)
        x_axis_layout.addWidget(self.x_axis)
        self.x_axis.currentTextChanged.connect(self.update_graph)

        y_axis_layout = QVBoxLayout()
        self.y_axis = QComboBox()
        self.y_axis.addItems(keys)
        self.y_axis.setCurrentText(keys[1])
        self.y_label = QLabel("Ось ординат: 0")
        y_axis_layout.addWidget(self.y_label)
        y_axis_layout.addWidget(self.y_axis)
        self.y_axis.currentTextChanged.connect(self.update_graph)

        self.update_graph()

        axis_layout.addLayout(x_axis_layout)
        axis_layout.addLayout(y_axis_layout)

        graph_layout.addLayout(axis_layout)
        graph_layout.addWidget(self.graph)

        graph_group.setLayout(graph_layout)

        right_panel.addWidget(display_group)
        right_panel.addWidget(graph_group)
        right_panel.addWidget(log_group)
        right_panel.addStretch()
        
        main_layout.addLayout(left_panel, 1)
        main_layout.addLayout(right_panel, 1)

    def mouse_moved(self, evt):
        pos = evt
        vb = self.graph.plotItem.vb

        if self.graph.sceneBoundingRect().contains(pos):
            mousePoint = vb.mapSceneToView(pos)

            self.x_label.setText(f"Ось абсцисс: {round(mousePoint.x(), 3)}")
            self.y_label.setText(f"Ось ординат: {round(mousePoint.y(), 3)}")

            self.vLine.setPos(mousePoint.x())
            self.hLine.setPos(mousePoint.y())

    def clear_graph(self):
        self.x_graph_data, self.y_graph_data = [], []

    def initPowerSupply(self):
        try:
            self.rm = pyvisa.ResourceManager()
            self.psu = None
            self.log("Менеджер ресурсов VISA инициализирован")
        except Exception as e:
            self.log(f"Ошибка инициализации VISA: {e}")
            
    def refresh_ports(self):
        self.port_combo.clear()
        ports = serial.tools.list_ports.comports()
        for port in ports:
            self.port_combo.addItem(port.device)
            
    def log(self, message):
        """Добавление сообщения в лог"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.append(f"[{timestamp}] {message}")
        
    def toggle_connection(self):
        if not self.serial_manager.connection_is_active():
            self.connect_arduino()
        else:
            self.disconnect_arduino()
            
    def toggle_psu_connection(self):
        if not self.is_psu_connected:
            self.connect_power_supply()
        else:
            self.disconnect_power_supply()
            
    def connect_arduino(self):
        if self.port_combo.count() == 0:
            return

        port = self.port_combo.currentText()
        try:
            connected = self.serial_manager.connect_serial(port)
            if connected:
                self.arduino_thread = ArduinoReadDataThread(self.serial_manager, self)
                self.arduino_thread.line_signal.connect(lambda data: self.process_serial_data(data))

                self.connect_btn.setText("Отключить Arduino")
                self.log(f"Подключено к Arduino: {port}")
        except Exception as e:
            self.log(f"Ошибка подключения к Arduino: {e}")
            
    def connect_power_supply(self):
        try:
            resources = self.rm.list_resources()
            self.log(f"Найдены устройства: {resources}")
            
            psu_resource = None
            for resource in resources:
                if 'USB' in resource or 'GPIB' in resource:
                    psu_resource = resource
                    break
            
            if psu_resource:
                self.psu = self.rm.open_resource(psu_resource)
                self.psu.timeout = 5000
                
                idn = self.psu.query('*IDN?')
                self.log(f"Подключено к: {idn}")
                
                if 'E3631' in idn:
                    self.psu.write('INST:SEL CH2')
                    self.psu.write('VOLT:PROT 17')
                    
                    self.is_psu_connected = True
                    self.psu_connect_btn.setText("Отключить источник")
                    self.psu_status_label.setText("Источник питания: Подключен")
                    self.psu_status_label.setStyleSheet("color: green;")

                    self.psu_thread = PSUThread(self.psu, self)
                    self.psu_thread.data_signal.connect(lambda data: self.read_power_supply(data))

                    self.psu_thread.start_work()

                    self.set_psu_voltage()
                    self.set_psu_current()
                    
                else:
                    self.psu.close()
                    self.psu = None
                    self.log("Ошибка: Подключено не к Keysight E36313A")
            else:
                self.log("Ошибка: Источник питания не найден")
                
        except Exception as e:
            self.log(f"Ошибка подключения к источнику питания: {e}")
            
    def disconnect_arduino(self):
        try:
            connected = self.serial_manager.disconnect_serial()

            if not connected:
                self.arduino_thread.stop_work()
                self.arduino_thread.terminate()
                self.arduino_thread = None

            self.connect_btn.setText("Подключить Arduino")
            self.log("Arduino отключен")
        except Exception as e:
            self.log(f"Ошибка отключения Arduino: {e}")
            
    def disconnect_power_supply(self):
        try:
            if self.psu:
                self.psu.write('OUTP OFF')
                self.psu.close()

            if not (self.psu_thread is None):
                self.psu_thread.stop_work()

            self.is_psu_connected = False
            self.psu_connect_btn.setText("Подключить источник питания")
            self.psu_status_label.setText("Источник питания: Отключен")
            self.psu_status_label.setStyleSheet("color: red;")
            self.log("Источник питания отключен")
        except Exception as e:
            self.log(f"Ошибка отключения источника питания: {e}")
            
    def set_psu_voltage(self):
        if not self.is_psu_connected:
            return
            
        try:
            voltage = self.voltage_setpoint.value()
            self.psu.write(f'VOLT {voltage}')
            self.log(f"Установлено напряжение: {voltage:.3f} В")
        except Exception as e:
            self.log(f"Ошибка установки напряжения: {e}")
            
    def set_psu_current(self):
        if not self.is_psu_connected:
            return
            
        try:
            current = self.current_setpoint.value()
            self.psu.write(f'CURR {current}')
            self.log(f"Установлен ток: {current:.3f} А")
        except Exception as e:
            self.log(f"Ошибка установки тока: {e}")
            
    def read_power_supply(self, data):
        self.voltage = data["voltage"]
        self.current = data["current"]

        power = self.voltage * self.current

        self.voltage_value.setText(f"{self.voltage:.3f}")
        self.current_value.setText(f"{self.current:.3f}")
        self.power_value.setText(f"{power:.3f}")

    def app_loop(self):
        """Обновление времени испытания и сохранение данных по таймеру"""

        if not self.test_in_progress:
            return

        self.test_time_elapsed += 1
        self.time_value.setText(f"{(self.test_time_elapsed / 1000.0):.3f}")

        if (self.test_time_elapsed % (self.step_duration * 1000)) == 0:
            self.next_test_step()

        if (self.test_time_elapsed % (self.period_time.value() * 1000)) == 0:
            self.save_test_data()
            self.graph_plot.setData(self.x_graph_data, self.y_graph_data)


    def update_graph(self):
        self.clear_graph()

        key_x = self.x_axis.currentText()
        key_y = self.y_axis.currentText()

        self.graph.setLabel("left", key_y)
        self.graph.setLabel("bottom", key_x)

        for item in self.test_data:
            self.x_graph_data.append(item[self.graph_params[key_x]])
            self.y_graph_data.append(item[self.graph_params[key_y]])

        self.graph_plot.setData(self.x_graph_data, self.y_graph_data)

    def set_throttle(self, throttle=None):
        """Установка значения газа (0-100)"""
        if not self.serial_manager.connection_is_active():
            self.log("Ошибка: Arduino не подключен!!!")
            return False

        try:
            if isinstance(throttle, bool):
                throttle = int(self.throttle_input.text())
            elif not isinstance(throttle, int):
                throttle = int(str(throttle))

            if 0 <= throttle <= 100:
                self.serial_manager.write_serial(str(throttle))
                self.update_throttle(throttle)

                return True
            else:
                self.log("Ошибка: газ должен быть от 0 до 100!!!")
                return False
        except ValueError as e:
            self.log("Ошибка: введите число от 0 до 100" + str(e))
            return False
        except Exception as e:
            self.log(f"Ошибка отправки команды: {e}")
            return False

    def update_throttle(self, throttle):
        self.current_throttle = throttle
        self.throttle_value.setText(str(throttle))
        self.throttle_label.setText(f"Газ: {throttle}%")
        self.throttle_input.setText(str(throttle))
        self.log(f"Установлен газ: {throttle}%")
            
    def set_zero_throttle(self):
        self.set_throttle(0)
            
    def start_test(self):
        if not self.serial_manager.connection_is_active():
            self.log("Ошибка: Arduino не подключен!")
            return

        min_throttle = self.min_throttle_spin.value()
        max_throttle = self.max_throttle_spin.value()
        step_size = self.step_spin.value()

        self.step_duration = self.duration_spin.value()
        
        # Определяем направление движения
        if max_throttle > min_throttle:
            self.step_direction = 1
        else:
            self.step_direction = -1
            step_size = -step_size
        
        # Рассчитываем количество шагов
        throttle_range = abs(max_throttle - min_throttle)
        self.total_steps = throttle_range // abs(step_size)
        
        # Проверяем, нужно ли добавить дополнительный шаг для точного достижения границы
        if throttle_range % abs(step_size) != 0:
            self.total_steps += 1
        
        self.step_count = 0
        self.test_data = []
        self.clear_graph()
        self.test_time_elapsed = 0.0
        self.test_in_progress = True
        self.start_test_btn.setEnabled(False)
        self.stop_test_btn.setEnabled(True)
        
        self.log(f"Испытание начато: от {min_throttle}% до {max_throttle}%")
        self.log(f"Шаг: {abs(step_size)}%, длительность шага: {self.step_duration} сек")
        self.log(f"Всего шагов: {self.total_steps}")

        self.arduino_thread.start_work()

        # Запускаем испытания
        self.process_timer.start(1)

    def next_test_step(self):
        if not self.test_in_progress:
            return
            
        self.step_count += 1
        min_throttle = self.min_throttle_spin.value()
        max_throttle = self.max_throttle_spin.value()
        step_size = self.step_spin.value()
        
        # Рассчитываем следующее значение газа
        if self.step_direction == 1:
            if self.step_count < self.total_steps:
                next_throttle = min_throttle + self.step_count * step_size
            else:
                next_throttle = max_throttle
        else:
            if self.step_count < self.total_steps:
                next_throttle = max_throttle - self.step_count * step_size
            else:
                next_throttle = min_throttle
                
        # Устанавливаем газ
        self.set_throttle(next_throttle)
        
        # Обновляем прогресс
        progress = (self.step_count / self.total_steps) * 100
        self.test_progress.setValue(int(progress))

        # Проверяем завершение
        if self.step_count >= self.total_steps:
            self.log("Испытание завершено")
            self.stop_test()

    def save_test_data(self):
        """Сохранение всех отслеживаемых данных по таймеру"""
        # Получаем данные питания
        try:
            voltage = 0
            current = 0
            if self.is_psu_connected and self.psu:
                voltage = self.voltage
                current = self.current

            # Получаем текущие обороты (если есть)
            rpm = self.last_rpm if hasattr(self, 'last_rpm') else 0

            data = {
                'time': round((self.test_time_elapsed / 1000.0), 3),  # время с точностью до мс
                'throttle': self.current_throttle,  # текущий газ
                'rpm': rpm,  # обороты
                'voltage': round(voltage, 3),  # напряжение
                'current': round(current, 3),  # ток
                'power': round(voltage * current, 3)  # мощность (вычисляем)
            }

            # Сохраняем ВСЕ данные
            self.test_data.append(data)

            key_x = self.x_axis.currentText()
            key_y = self.y_axis.currentText()

            self.x_graph_data.append(data[self.graph_params[key_x]])
            self.y_graph_data.append(data[self.graph_params[key_y]])

        except Exception as e:
            self.log(f"Ошибка чтения данных питания: {e}")

    def stop_test(self):
        self.test_in_progress = False
        self.start_test_btn.setEnabled(True)
        self.stop_test_btn.setEnabled(False)

        # Сбрасываем газ в 0%
        self.set_zero_throttle()
        self.process_timer.stop()
        self.arduino_thread.stop_work()
    
        self.log("Испытание остановлено, газ сброшен в 0%")

    def process_serial_data(self, data):
        if "RPM:" in data and "Газ:" in data:
            try:
                rpm_part = data.split("RPM:")[1].split("|")[0].strip()
                throttle_part = data.split("Газ:")[1].replace('%', '').strip()
                
                rpm = float(rpm_part)
                throttle = int(throttle_part)
                
                self.last_rpm = rpm
                self.rpm_value.setText(f"{rpm:.0f}")
                
            except (ValueError, IndexError) as e:
                self.log(f"Ошибка парсинга данных: {e}, {data}")
                
    def export_to(self, type: FileType):

        file_ext: str = type.value
        file_ext_upper: str = file_ext.upper()

        file_path, _ = QFileDialog.getSaveFileName(
            self, f"Экспорт в {file_ext_upper}", "", f"{file_ext_upper} Files (*.{file_ext})"
        )

        try:
            if type == FileType.CSV:
                FileService.export_test_data_csv(self.test_data, file_path)
            else:
                FileService.export_test_data_json(self.test_data, file_path)

        except Exception as e:
            self.log(f"Ошибка экспорта в {file_ext_upper}: {e}")
                
    def closeEvent(self, event):
        self.stop_test()

        if not self.psu_thread is None:
            self.psu_thread.stop_work()
            self.psu_thread.terminate()
            self.psu_thread = None

        if not self.arduino_thread is None:
            self.arduino_thread.stop_work()
            self.arduino_thread.terminate()
            self.arduino_thread = None

        self.serial_manager.close()

        if self.psu_connected():
            try:
                self.psu.write('OUTP OFF')
                self.psu.close()
            except:
                pass
        
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.set_zero_throttle()
        else:
            super().keyPressEvent(event)

    def psu_connected(self) -> bool:
        return self.is_psu_connected and self.psu

def main():
    app = QApplication(sys.argv)
    window = MotorControlGUI()
    window.show()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()