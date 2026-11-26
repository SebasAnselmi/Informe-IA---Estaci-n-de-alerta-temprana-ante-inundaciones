# Alerta de inundaciones: dos entradas simuladas y salida de prueba en el LED.
# No se necesitan sensores fisicos. LED habitual del ESP32: GPIO 2.
# No conectar motores, sirenas, valvulas ni reles directamente al GPIO.
from machine import Pin
from random import randint, choice
from time import sleep

led = Pin(2, Pin.OUT)
led.off()

try:
    while True:
        nivel = randint(0, 100)
        lluvia = choice([True, False])
        activar = nivel >= 80 or (nivel >= 60 and lluvia)
        print("Nivel:", nivel, "% | Lluvia:", lluvia)

        if activar:
            led.on()
            print("ACCION: ACTIVAR SIRENA SIMULADA | LED encendido")
        else:
            led.off()
            print("ACCION: ESPERAR | LED apagado")
        print("--------------------")
        sleep(2)
finally:
    led.off()
