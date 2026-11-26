"""ESTACION DE ALERTA TEMPRANA ANTE INUNDACIONES | ESP32 + WOKWI.

Proyecto academico SIMULADO. Cinco entradas:
  1 HC-SR04 nivel del agua
  2 potenciometro LLUVIA (proxy; NO precipitacion en mm)
  3 potenciometro SUELO (proxy; NO humedad del suelo fisica)
  4 DHT22 temperatura y humedad ambiental
  5 potenciometro CAUDAL (proxy; NO caudal real en m3/s)
Actuadores: 3 LEDs, buzzer y servomotor (compuerta de maqueta).

ENTRENAMIENTO: 100 episodios x 100 registros = 10 000 registros SINTETICOS.
Cada fila se imprime y se procesa individualmente, sin bloques.
SENSORES: lee los modulos Wokwi y acciona la compuerta simulada.

NO usar los umbrales ni la compuerta simulada para operar un cauce real.
"""
import math
import time

try:
    from machine import Pin, ADC, PWM, time_pulse_us
    import dht
    EN_ESP32 = True
except ImportError:
    EN_ESP32 = False

# ========== CONFIGURACION ===========
MODO = "ENTRENAMIENTO"  # Imprime automaticamente las 10000 filas al iniciar
NUM_MUESTRAS = 10000
NUM_EPISODIOS = 100
SEMILLA = 20261123
INTERVALO_SENSORES_S = 2
RETARDO_ENTRENAMIENTO_MS = 0
GUARDAR_EN_FLASH = False  # No escribe CSV en memoria flash; salida por consola
RUTA_CSV = "/datos_inundaciones.csv" if EN_ESP32 else "datos_inundaciones_10000.csv"
ALTURA_CANAL_CM = 200.0  # Calibracion didactica: distancia sensor-fondo

# ========== PINES ==========
PIN_TRIG = 16
PIN_ECHO = 18
PIN_LLUVIA = 34
PIN_SUELO = 35
PIN_CAUDAL = 32
PIN_DHT = 15
PIN_SERVO = 21
PIN_LED_VERDE = 19
PIN_LED_AMARILLO = 23
PIN_LED_ROJO = 2
PIN_BUZZER = 25

ENCABEZADO = (
    "Muestra,Episodio,Escenario,Minuto_sim,Nivel_pct,Lluvia_pct,"
    "Suelo_pct,Caudal_indice,Humedad_pct,Temperatura_C,"
    "Tendencia_pct_min,Estado,Servo_grados,Alerta_binaria,Origen"
)
ESTADOS = ("Normal", "Vigilancia", "Alerta", "Critico")

# PRNG sencillo para resultados reproducibles en Python de PC y MicroPython.
_rng = SEMILLA & 0xffffffff

def aleatorio():
    global _rng
    _rng = (1664525 * _rng + 1013904223) & 0xffffffff
    return _rng / 4294967296.0

def uniforme(a, b):
    return a + (b - a) * aleatorio()

def acotar(v, minimo, maximo):
    return max(minimo, min(maximo, v))

def clasificar_riesgo(nivel, lluvia, suelo, caudal, tendencia):
    """Umbrales ILUSTRATIVOS, no calibrados hidrologicamente.

    Conserva la regla previa de los autores: nivel>=80 o
    nivel>=60 con lluvia significativa. Caudal y suelo adelantan vigilancia.
    """
    if nivel >= 90 or (nivel >= 80 and lluvia >= 70 and caudal >= 70):
        return "Critico"
    if nivel >= 80 or (nivel >= 60 and lluvia >= 50) or (nivel >= 70 and caudal >= 80):
        return "Alerta"
    if (nivel >= 55 or (nivel >= 40 and lluvia >= 65) or
        (suelo >= 85 and lluvia >= 40) or
        (caudal >= 80 and nivel >= 40) or
        (nivel >= 50 and tendencia >= 1.5)):
        return "Vigilancia"
    return "Normal"

def angulo_compuerta(estado):
    # Compuerta de maqueta; no es un protocolo de control real.
    return 90 if estado == "Alerta" else 180 if estado == "Critico" else 0

def construir_fila(n, episodio, escenario, minuto, nivel, lluvia, suelo,
                   caudal, humedad, temperatura, tendencia, origen):
    # Clasificar usando exactamente los valores visibles en el CSV,
    # evitando discrepancias en casos cercanos a los umbrales.
    nivel = float("{:.2f}".format(nivel))
    lluvia = float("{:.2f}".format(lluvia))
    suelo = float("{:.2f}".format(suelo))
    caudal = float("{:.2f}".format(caudal))
    humedad = float("{:.2f}".format(humedad))
    temperatura = float("{:.2f}".format(temperatura))
    tendencia = float("{:.3f}".format(tendencia))
    estado = clasificar_riesgo(nivel, lluvia, suelo, caudal, tendencia)
    angulo = angulo_compuerta(estado)
    binaria = 1 if estado in ("Alerta", "Critico") else 0
    fila = ("{},{},{},{},{:.2f},{:.2f},{:.2f},{:.2f},{:.2f},{:.2f},"
            "{:.3f},{},{},{},{}").format(
        n, episodio, escenario, minuto, nivel, lluvia, suelo,
        caudal, humedad, temperatura, tendencia, estado, angulo, binaria, origen)
    return fila, estado

# ========== GENERACION DE 10 000 REGISTROS ==========
def generar_10000(desde=1, hasta=None, guardar=None, cabecera=True):
    """Regenera los 10000 registros con la misma semilla.

    Imprime filas individuales, opcionalmente solo de `desde` a `hasta`.
    No almacena los 10000 registros en RAM.
    """
    if hasta is None:
        hasta = NUM_MUESTRAS
    if not (1 <= desde <= hasta <= NUM_MUESTRAS):
        raise ValueError("Rango invalido: usa 1 <= desde <= hasta <= 10000")
    guardar_ahora = GUARDAR_EN_FLASH if guardar is None else guardar
    global _rng
    _rng = SEMILLA & 0xffffffff
    if NUM_MUESTRAS % NUM_EPISODIOS:
        raise ValueError("NUM_MUESTRAS debe ser divisible por NUM_EPISODIOS")
    tipos = ("Seco", "Lluvia_leve", "Lluvia_intensa", "Tormenta", "Crecida")
    paso_por_episodio = NUM_MUESTRAS // NUM_EPISODIOS
    totales = dict((x, 0) for x in ESTADOS)
    f = None
    if guardar_ahora:
        f = open(RUTA_CSV, "w")
        f.write(ENCABEZADO + "\n")
    try:
        if cabecera:
            print(ENCABEZADO)
        n = 0
        for episodio in range(1, NUM_EPISODIOS + 1):
            tipo = tipos[(episodio - 1) % len(tipos)]
            if tipo == "Seco":
                objetivo_lluvia, nivel, suelo, deriva = 7, uniforme(7, 35), uniforme(15, 45), -0.08
            elif tipo == "Lluvia_leve":
                objetivo_lluvia, nivel, suelo, deriva = 32, uniforme(17, 45), uniforme(35, 60), 0.03
            elif tipo == "Lluvia_intensa":
                objetivo_lluvia, nivel, suelo, deriva = 65, uniforme(30, 59), uniforme(50, 79), 0.14
            elif tipo == "Tormenta":
                objetivo_lluvia, nivel, suelo, deriva = 88, uniforme(43, 77), uniforme(66, 92), 0.24
            else:
                objetivo_lluvia, nivel, suelo, deriva = 25, uniforme(65, 89), uniforme(55, 78), 0.15

            lluvia = acotar(objetivo_lluvia + uniforme(-10, 10), 0, 100)
            caudal = acotar(0.65 * nivel + 0.35 * lluvia + uniforme(-8, 8), 0, 100)
            for minuto in range(paso_por_episodio):
                lluvia_obj = acotar(objetivo_lluvia + 13 * math.sin(minuto / 10.0 + episodio), 0, 100)
                lluvia = acotar(0.77 * lluvia + 0.23 * lluvia_obj + uniforme(-7, 7), 0, 100)
                suelo = acotar(suelo + 0.034 * (lluvia - suelo) + uniforme(-1.4, 1.4), 0, 100)
                nivel_previo = nivel
                nivel = acotar(nivel + deriva + 0.014 * (lluvia - 35) +
                               0.004 * (suelo - 50) + uniforme(-0.7, 0.7), 0, 100)
                tendencia = nivel - nivel_previo
                objetivo_caudal = acotar(0.67 * nivel + 0.33 * lluvia + 8 * max(tendencia, 0), 0, 100)
                caudal = acotar(0.78 * caudal + 0.22 * objetivo_caudal + uniforme(-4.8, 4.8), 0, 100)
                humedad = acotar(44 + 0.48 * lluvia + 0.09 * suelo + uniforme(-7, 7), 25, 99)
                temp = acotar(29 - 0.065 * lluvia + uniforme(-2.2, 2.2), 16, 39)
                n += 1
                fila, estado = construir_fila(n, episodio, tipo, minuto, nivel,
                    lluvia, suelo, caudal, humedad, temp, tendencia, "Sintetico")
                totales[estado] += 1
                if desde <= n <= hasta:
                    print(fila)  # Una muestra por linea
                if f:
                    f.write(fila + "\n") # UNA FILA individual, sin bloques
                if EN_ESP32 and RETARDO_ENTRENAMIENTO_MS:
                    time.sleep_ms(RETARDO_ENTRENAMIENTO_MS)
    finally:
        if f:
            f.close()
    return totales

# ========== ENTRADAS Y ACTUADORES DEL WOKWI ==========
def porcentaje_analogico(sensor):
    return acotar(sensor.read() * 100.0 / 4095.0, 0, 100)

def leer_distancia(trig, echo):
    trig.off()
    time.sleep_us(2)
    trig.on()
    time.sleep_us(10)
    trig.off()
    duracion_us = time_pulse_us(echo, 1, 35000)
    if duracion_us <= 0:
        raise OSError("Sin eco valido del HC-SR04")
    return duracion_us / 58.0

def crear_actuadores():
    return (
        Pin(PIN_LED_VERDE, Pin.OUT),
        Pin(PIN_LED_AMARILLO, Pin.OUT),
        Pin(PIN_LED_ROJO, Pin.OUT),
        PWM(Pin(PIN_BUZZER), freq=1400, duty=0),
        PWM(Pin(PIN_SERVO), freq=50)
    )

def aplicar_actuadores(estado, hardware):
    verde, amarillo, rojo, buzzer, servo = hardware
    verde.value(1 if estado == "Normal" else 0)
    amarillo.value(1 if estado == "Vigilancia" else 0)
    rojo.value(1 if estado in ("Alerta", "Critico") else 0)
    buzzer.duty(450 if estado in ("Alerta", "Critico") else 0)
    angulo = angulo_compuerta(estado)
    servo.duty_ns(int(500000 + angulo * 2000000 / 180))

def iniciar_sensores():
    if not EN_ESP32:
        print("Modo SENSORES requiere ESP32 y MicroPython")
        return
    trig = Pin(PIN_TRIG, Pin.OUT)
    echo = Pin(PIN_ECHO, Pin.IN)
    adcs = [ADC(Pin(pin)) for pin in (PIN_LLUVIA, PIN_SUELO, PIN_CAUDAL)]
    for adc in adcs:
        adc.atten(ADC.ATTN_11DB)
    dht22 = dht.DHT22(Pin(PIN_DHT))
    hardware = crear_actuadores()
    aplicar_actuadores("Normal", hardware)
    anterior = None
    muestra = 0
    inicio_ms = time.ticks_ms()
    print(ENCABEZADO)
    try:
        while True:
            try:
                distancia = leer_distancia(trig, echo)
                nivel = acotar(100.0 * (ALTURA_CANAL_CM - distancia) / ALTURA_CANAL_CM, 0, 100)
                lluvia, suelo, caudal = [porcentaje_analogico(x) for x in adcs]
                dht22.measure()
                hum = dht22.humidity()
                temp = dht22.temperature()
                transcurrido_min = time.ticks_diff(time.ticks_ms(), inicio_ms) / 60000.0
                if anterior is None:
                    tendencia = 0.0
                else:
                    nivel_ant, t_ant = anterior
                    tendencia = (nivel - nivel_ant) / max(0.01, transcurrido_min - t_ant)
                    tendencia = acotar(tendencia, -10, 10)
                anterior = (nivel, transcurrido_min)
                muestra += 1
                fila, estado = construir_fila(muestra, 0, "Manual_Wokwi",
                    round(transcurrido_min, 3), nivel, lluvia, suelo,
                    caudal, hum, temp, tendencia, "Wokwi_proxy")
                aplicar_actuadores(estado, hardware)
                print(fila)
            except (OSError, ValueError) as e:
                # Modo demostracion: coloca compuerta en 0 en fallo de sensor.
                aplicar_actuadores("Normal", hardware)
                print("# ERROR DE LECTURA:", e)
            time.sleep(INTERVALO_SENSORES_S)
    except KeyboardInterrupt:
        aplicar_actuadores("Normal", hardware)
        print("# Monitoreo detenido")

def comprobar_archivo():
    """Solo si GUARDAR_EN_FLASH=True en modo ENTRENAMIENTO."""
    if not GUARDAR_EN_FLASH:
        print("CSV flash desactivado. Usa el CSV del paquete o activa GUARDAR_EN_FLASH.")
        return
    with open(RUTA_CSV, "r") as f:
        print(sum(1 for _ in f) - 1)

def exportar(desde=1, hasta=1000):
    """Reimprime registros desde flash si GUARDAR_EN_FLASH=True."""
    if not GUARDAR_EN_FLASH:
        print("Activa GUARDAR_EN_FLASH=True para exportar desde memoria.")
        return
    with open(RUTA_CSV, "r") as f:
        print(f.readline().strip())
        for n, fila in enumerate(f, 1):
            if n > hasta:
                break
            if n >= desde:
                print(fila.strip())

# ========= EXPORTACION A LA CONSOLA DE WOKWI =========
# No se guardan datos en flash, se regeneran desde la misma semilla.
# La primera llamada imprime el encabezado; las demas, solo filas de datos.
_proxima_fila = 1

def mostrar(desde=1, hasta=200):
    """Imprime fila por fila las muestras solicitadas, sin mensajes extra."""
    generar_10000(desde, hasta, guardar=False, cabecera=(desde == 1))

def siguiente(cantidad=200):
    """Imprime las proximas 'cantidad' filas, sin repetir ninguna.

    Ejemplo en Wokwi: siguiente() ; luego siguiente() ; ...
    Para avanzar de 500 en 500: siguiente(500).
    """
    global _proxima_fila
    if _proxima_fila > NUM_MUESTRAS:
        print("# Ya se mostraron las 10000 muestras")
        return
    if not isinstance(cantidad, int) or cantidad < 1:
        raise ValueError("Cantidad debe ser un entero positivo")
    desde = _proxima_fila
    hasta = min(NUM_MUESTRAS, desde + cantidad - 1)
    generar_10000(desde, hasta, guardar=False, cabecera=(desde == 1))
    _proxima_fila = hasta + 1

def reiniciar_copia():
    """Regresa a la muestra 1 sin reiniciar el simulador."""
    global _proxima_fila
    _proxima_fila = 1
    print("# La proxima llamada a siguiente() inicia desde la muestra 1")

if __name__ == "__main__":
    if MODO == "CONSOLA":
        print("Listo. En >>> escribe siguiente() o mostrar(1, 200)")
        print("Cada fila CSV es una muestra; se regeneran los mismos 10000 datos.")
    elif MODO == "ENTRENAMIENTO":
        generar_10000()
    elif MODO == "SENSORES":
        iniciar_sensores()
    else:
        print("Modo invalido:", MODO)