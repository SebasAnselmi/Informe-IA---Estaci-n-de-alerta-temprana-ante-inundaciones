import io
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

# ------------------------------------------------------------------
# 1. CARGA DE DATOS
# ------------------------------------------------------------------
ARCHIVO = "Data_IA_grupo_3.xlsx"

raw = pd.read_excel(ARCHIVO, header=None)

# El archivo guarda cada fila como un texto separado por comas dentro de
# una sola columna; si es así, lo separamos en columnas reales.
if raw.shape[1] == 1:
    df = pd.read_csv(io.StringIO("\n".join(raw[0].astype(str))))
else:
    df = pd.read_excel(ARCHIVO)

# ------------------------------------------------------------------
# 2. CONFIGURACIÓN COMÚN
# ------------------------------------------------------------------
COLORES = {
    "Normal": "#2ca02c",      # verde
    "Vigilancia": "#f1c40f",  # amarillo
    "Alerta": "#ff7f0e",      # naranja
    "Critico": "#d62728",     # rojo
}
ORDEN = ["Normal", "Vigilancia", "Alerta", "Critico"]

# Franjas de estado según el nivel de agua (%)
FRANJAS = [
    (0, 40, "Normal"),
    (40, 60, "Vigilancia"),
    (60, 80, "Alerta"),
    (80, 100, "Critico"),
]

# ------------------------------------------------------------------
# 3. GRÁFICO 1: Lluvia vs Nivel de agua (10 000 registros) por estado
# ------------------------------------------------------------------
fig1, ax1 = plt.subplots(figsize=(10, 7))

for estado in ORDEN:
    sub = df[df["Estado"] == estado]
    ax1.scatter(
        sub["Lluvia_pct"], sub["Nivel_pct"],
        s=10, alpha=0.5, color=COLORES[estado],
        label=f"{estado} ({len(sub):,})", edgecolors="none",
    )

# Líneas guía de los umbrales de nivel
for umbral in (40, 60, 80):
    ax1.axhline(umbral, color="gray", linestyle="--", linewidth=0.8, alpha=0.7)

ax1.set_xlabel("Lluvia (%)")
ax1.set_ylabel("Nivel de agua (%)")
ax1.set_title(f"Lluvia vs. Nivel de agua por estado ({len(df):,} registros)")
ax1.set_xlim(0, 100)
ax1.set_ylim(0, 100)
ax1.grid(alpha=0.25)
ax1.legend(title="Estado", markerscale=2.5, loc="upper left")
fig1.tight_layout()
fig1.savefig("grafico1_lluvia_vs_nivel.png", dpi=150)

# ------------------------------------------------------------------
# 4. GRÁFICO 2: Evolución de la tormenta con franjas de estado
# ------------------------------------------------------------------
# Episodio de tormenta a graficar (4, 9, 14, 19, ... son de "Tormenta").
# El 84 es el que parte del nivel más bajo y recorre
# Vigilancia -> Alerta -> Crítico.
EPISODIO = 84

ep = (
    df[df["Episodio"] == EPISODIO]
    .sort_values("Minuto_sim")
    .reset_index(drop=True)
)

fig2, ax2 = plt.subplots(figsize=(12, 6))

# Franjas verticales: tramos consecutivos con el mismo estado
inicio = 0

for i in range(1, len(ep) + 1):

    if i == len(ep) or ep.loc[i, "Estado"] != ep.loc[inicio, "Estado"]:

        x0 = ep.loc[inicio, "Minuto_sim"]

        if i < len(ep):
            x1 = ep.loc[i, "Minuto_sim"]
        else:
            x1 = ep.loc[i - 1, "Minuto_sim"]

        ax2.axvspan(
            x0,
            x1,
            color=COLORES[ep.loc[inicio, "Estado"]],
            alpha=0.25,
            zorder=0,
            lw=0,
        )

        inicio = i

# Curvas de nivel de agua y lluvia
ax2.plot(
    ep["Minuto_sim"],
    ep["Nivel_pct"],
    color="#1f3b73",
    linewidth=2.4,
    zorder=3,
)

ax2.plot(
    ep["Minuto_sim"],
    ep["Lluvia_pct"],
    color="#1f77b4",
    linewidth=1.2,
    linestyle="--",
    alpha=0.85,
    zorder=2,
)

ax2.set_xlabel("Minuto de simulación")
ax2.set_ylabel("Porcentaje (%)")
ax2.set_title(f"Evolución de la tormenta - Episodio {EPISODIO}")

ax2.set_xlim(
    ep["Minuto_sim"].min(),
    ep["Minuto_sim"].max()
)

# ========= MODIFICACIÓN =========
# Mostrar marcas cada 5 minutos
ax2.set_xticks(
    np.arange(
        ep["Minuto_sim"].min(),
        ep["Minuto_sim"].max() + 5,
        5
    )
)

# Opcional: rotar etiquetas si se superponen
plt.setp(ax2.get_xticklabels(), rotation=45)
# ================================

ax2.set_ylim(0, 105)
ax2.grid(alpha=0.25)

estados_presentes = [
    e for e in ORDEN
    if e in set(ep["Estado"])
]

leyenda = [
    Line2D(
        [0], [0],
        color="#1f3b73",
        lw=2.4,
        label="Nivel de agua (%)"
    ),
    Line2D(
        [0], [0],
        color="#1f77b4",
        lw=1.2,
        ls="--",
        label="Lluvia (%)"
    ),
] + [
    Patch(
        facecolor=COLORES[e],
        alpha=0.4,
        label=e
    )
    for e in estados_presentes
]

ax2.legend(
    handles=leyenda,
    loc="lower right",
    ncol=2,
    framealpha=0.95
)

fig2.tight_layout()
fig2.savefig("grafico2_evolucion_tormenta.png", dpi=150)

plt.show()
