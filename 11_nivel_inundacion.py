# Nivel de agua: simulacion educativa sin sensor fisico.
from random import randint, choice
from time import sleep

while True:
    nivel = randint(0, 100)
    print("Nivel de agua:", nivel, "%")
    if nivel >= 80:
        print("Estado: Nivel peligroso")
    else:
        print("Estado: condicion normal")
    print("--------------------")
    sleep(2)
