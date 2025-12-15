#include <Servo.h>

// --- НАСТРОЙКИ ПИНОВ ---
#define PWM_PIN 9               // Пин для управления ESC
const int sensorPin = 2;        // Пин датчика оборотов (D2, прерывание)

// --- НАСТРОЙКИ ДВИГАТЕЛЯ ---
const int throttleMin = 1000;   // Минимальный сигнал (0%)
const int throttleMax = 2000;   // Максимальный сигнал (100%)
int currentThrottle = 0;        // Текущий "газ" в процентах (0-100)

// --- НАСТРОЙКИ ИЗМЕРЕНИЯ ОБОРОТОВ ---
volatile unsigned int rotationCount = 0;

unsigned long lastCalcTime = 0;
const unsigned long calcInterval = 25;   // Интервал измерения RPM (1000 мс = 1 сек)

Servo esc;                      // Объект для управления ESC

void setup() {
  // Инициализация Serial
  Serial.begin(9600);
  
  // Инициализация ESC
  esc.attach(PWM_PIN);
  delay(500);
  esc.writeMicroseconds(throttleMin); // Устанавливаем 0% газа
  delay(1000); // Даем время ESC на инициализацию
  
  // Настройка прерывания для датчика оборотов
  attachInterrupt(digitalPinToInterrupt(sensorPin), countPulse, FALLING);
  
  Serial.println("Система готова. Введите значение газа (0-100):");
}

void loop() {
  unsigned long currentMillis = millis();
  
  // Обработка входящих команд из Serial
  if (Serial.available() > 0) {
    processInput();
  }
  
  // Расчет и вывод RPM с заданным интервалом
  if (currentMillis - lastCalcTime >= calcInterval) {
    // Блокируем прерывания на время расчетов
    noInterrupts();
    int count = rotationCount;
    rotationCount = 0;
    interrupts();
    
    // Рассчитываем RPM (за интервал calcInterval)
    float rpm = (count / 2.0) * (60000.0 / calcInterval);
    
    // ВЫВОДИМ ДАННЫЕ ВСЕГДА (даже при газе 0%)
    Serial.print("RPM: ");
    Serial.print(rpm);
    Serial.print(" | Газ: ");
    Serial.print(currentThrottle);
    Serial.println("%");
    
    lastCalcTime = currentMillis;
  }
}

// Обработчик прерывания для датчика оборотов
void countPulse() {
  rotationCount++;
}

// Обработка входящих данных из Serial
void processInput() {
  String inputString = Serial.readStringUntil('\n');
  inputString.trim(); // Удаляем пробелы и переводы строк
  
  // Парсим число
  int newThrottle = inputString.toInt();
  
  // Проверяем корректность значения
  if (newThrottle >= 0 && newThrottle <= 100) {
    currentThrottle = newThrottle;
    
    // Преобразуем проценты в значение для Servo
    int throttleValue = map(currentThrottle, 0, 100, throttleMin, throttleMax);
    esc.writeMicroseconds(throttleValue);
    
    // Подтверждение установки газа
    Serial.print("Установлен газ: ");
    Serial.print(currentThrottle);
    Serial.println("%");
    
  } else {
    Serial.println("Ошибка! Введите число от 0 до 100");
  }
}
