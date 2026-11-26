# Lluvia: simulacion educativa sin sensor fisico.
from random import randint, choice
from time import sleep

while True:
    lluvia = choice([True, False])
    print("Lluvia:", lluvia, "booleano")
    if lluvia:
        print("Estado: Esta lloviendo")
    else:
        print("Estado: condicion normal")
    print("--------------------")
    sleep(2)
