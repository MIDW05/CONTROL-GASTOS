import csv
import os
import sqlite3
import tkinter as tk
from datetime import date, datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

JMCM_TITULO = "ControlGastos · JMCM"
JMCM_CARPETA = Path.home() / "Documents" / "ControlGastos"
JMCM_BD = JMCM_CARPETA / "jmcm_gastos.db"
JMCM_MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
              "Septiembre", "Octubre", "Noviembre", "Diciembre"]
JMCM_INICIALES = {
    "Gasto": ["Alimentación", "Transporte", "Vivienda", "Servicios", "Educación", "Salud", "Entretenimiento", "Otros gastos"],
    "Ingreso": ["Sueldo", "Ventas", "Propinas", "Otros ingresos"],
}
JMCM_COLOR = {
    "lateral": "#0f172a", "lateral_activo": "#1e293b", "acento": "#2563eb", "fondo": "#f1f5f9",
    "tarjeta": "#ffffff", "borde": "#e2e8f0", "texto": "#0f172a", "suave": "#64748b",
    "verde": "#16a34a", "rojo": "#dc2626", "ambar": "#d97706",
}
JMCM_LETRA = "Segoe UI"


def jmcm_soles(valor):
    texto = f"{abs(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("-S/ " if valor < 0 else "S/ ") + texto


def jmcm_fecha_texto(iso):
    return datetime.strptime(iso, "%Y-%m-%d").strftime("%d/%m/%Y")


def jmcm_leer_fecha(texto):
    try:
        return datetime.strptime(texto.strip(), "%d/%m/%Y").date()
    except ValueError:
        raise ValueError("La fecha debe tener la forma día/mes/año, por ejemplo 26/11/2026.")


def jmcm_leer_monto(texto):
    limpio = texto.strip().replace("S/", "").replace(" ", "")
    if "," in limpio and "." in limpio:
        miles, decimal = (".", ",") if limpio.rfind(",") > limpio.rfind(".") else (",", ".")
        limpio = limpio.replace(miles, "").replace(decimal, ".")
    else:
        limpio = limpio.replace(",", ".")
    try:
        monto = round(float(limpio), 2)
    except ValueError:
        raise ValueError("El monto debe ser un número, por ejemplo 25.50.")
    if monto <= 0:
        raise ValueError("El monto debe ser mayor que cero.")
    if monto > 100_000_000:
        raise ValueError("El monto es demasiado grande.")
    return monto


def jmcm_clave_mes(anio, mes):
    return f"{anio:04d}-{mes:02d}"


class JMCM_Datos:
    def __init__(self, ruta=JMCM_BD):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(self.ruta)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.crear()

    def crear(self):
        self.con.executescript("""
            CREATE TABLE IF NOT EXISTS categorias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                tipo TEXT NOT NULL CHECK (tipo IN ('Gasto', 'Ingreso')),
                UNIQUE (nombre, tipo));
            CREATE TABLE IF NOT EXISTS movimientos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha TEXT NOT NULL,
                tipo TEXT NOT NULL CHECK (tipo IN ('Gasto', 'Ingreso')),
                categoria_id INTEGER NOT NULL REFERENCES categorias (id),
                monto REAL NOT NULL CHECK (monto > 0),
                descripcion TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS presupuestos (
                mes TEXT PRIMARY KEY,
                monto REAL NOT NULL CHECK (monto >= 0));
            CREATE INDEX IF NOT EXISTS jmcm_idx_fecha ON movimientos (fecha);
        """)
        if not self.con.execute("SELECT 1 FROM categorias LIMIT 1").fetchone():
            for tipo, nombres in JMCM_INICIALES.items():
                self.con.executemany("INSERT INTO categorias (nombre, tipo) VALUES (?, ?)", [(n, tipo) for n in nombres])
        self.con.commit()

    def categorias(self, tipo=None):
        if tipo:
            return self.con.execute("SELECT * FROM categorias WHERE tipo = ? ORDER BY nombre COLLATE NOCASE", (tipo,)).fetchall()
        return self.con.execute("SELECT * FROM categorias ORDER BY tipo, nombre COLLATE NOCASE").fetchall()

    def validar_nombre(self, nombre, tipo, excepto=None):
        nombre = nombre.strip()
        if not nombre:
            raise ValueError("Escribe el nombre de la categoría.")
        if len(nombre) > 40:
            raise ValueError("El nombre no debe pasar de 40 letras.")
        fila = self.con.execute("SELECT id FROM categorias WHERE nombre = ? COLLATE NOCASE AND tipo = ?", (nombre, tipo)).fetchone()
        if fila and fila["id"] != excepto:
            raise ValueError(f"Ya existe la categoría «{nombre}».")
        return nombre

    def agregar_categoria(self, nombre, tipo):
        nombre = self.validar_nombre(nombre, tipo)
        self.con.execute("INSERT INTO categorias (nombre, tipo) VALUES (?, ?)", (nombre, tipo))
        self.con.commit()

    def renombrar_categoria(self, categoria_id, nombre):
        fila = self.con.execute("SELECT tipo FROM categorias WHERE id = ?", (categoria_id,)).fetchone()
        if not fila:
            raise ValueError("La categoría ya no existe.")
        nombre = self.validar_nombre(nombre, fila["tipo"], categoria_id)
        self.con.execute("UPDATE categorias SET nombre = ? WHERE id = ?", (nombre, categoria_id))
        self.con.commit()

    def eliminar_categoria(self, categoria_id):
        usos = self.con.execute("SELECT COUNT(*) FROM movimientos WHERE categoria_id = ?", (categoria_id,)).fetchone()[0]
        if usos:
            raise ValueError(f"No se puede eliminar: tiene {usos} movimiento(s). Cámbialos de categoría o elimínalos primero.")
        self.con.execute("DELETE FROM categorias WHERE id = ?", (categoria_id,))
        self.con.commit()

    def guardar_movimiento(self, fecha, tipo, categoria_id, monto, descripcion, movimiento_id=None):
        valores = (fecha.isoformat(), tipo, categoria_id, monto, descripcion.strip()[:120])
        if movimiento_id:
            self.con.execute("UPDATE movimientos SET fecha = ?, tipo = ?, categoria_id = ?, monto = ?, descripcion = ? WHERE id = ?",
                             valores + (movimiento_id,))
        else:
            self.con.execute("INSERT INTO movimientos (fecha, tipo, categoria_id, monto, descripcion) VALUES (?, ?, ?, ?, ?)", valores)
        self.con.commit()

    def eliminar_movimiento(self, movimiento_id):
        self.con.execute("DELETE FROM movimientos WHERE id = ?", (movimiento_id,))
        self.con.commit()

    def movimiento(self, movimiento_id):
        return self.con.execute("SELECT * FROM movimientos WHERE id = ?", (movimiento_id,)).fetchone()

    def movimientos(self, mes=None, tipo=None, texto="", limite=None):
        consulta = ("SELECT m.id, m.fecha, m.tipo, c.nombre AS categoria, m.descripcion, m.monto "
                    "FROM movimientos m JOIN categorias c ON c.id = m.categoria_id WHERE 1 = 1")
        valores = []
        if mes:
            consulta += " AND substr(m.fecha, 1, 7) = ?"
            valores.append(mes)
        if tipo in ("Gasto", "Ingreso"):
            consulta += " AND m.tipo = ?"
            valores.append(tipo)
        if texto.strip():
            consulta += " AND (m.descripcion LIKE ? OR c.nombre LIKE ?)"
            valores += [f"%{texto.strip()}%"] * 2
        consulta += " ORDER BY m.fecha DESC, m.id DESC"
        if limite:
            consulta += f" LIMIT {int(limite)}"
        return self.con.execute(consulta, valores).fetchall()

    def totales(self, mes):
        filas = self.con.execute("SELECT tipo, SUM(monto) FROM movimientos WHERE substr(fecha, 1, 7) = ? GROUP BY tipo", (mes,)).fetchall()
        datos = {"Ingreso": 0.0, "Gasto": 0.0}
        for tipo, total in filas:
            datos[tipo] = round(total, 2)
        return datos["Ingreso"], datos["Gasto"]

    def gastos_por_categoria(self, mes):
        return self.con.execute(
            "SELECT c.nombre, SUM(m.monto) AS total FROM movimientos m JOIN categorias c ON c.id = m.categoria_id "
            "WHERE m.tipo = 'Gasto' AND substr(m.fecha, 1, 7) = ? GROUP BY c.nombre ORDER BY total DESC", (mes,)).fetchall()

    def presupuesto(self, mes):
        fila = self.con.execute("SELECT monto FROM presupuestos WHERE mes = ?", (mes,)).fetchone()
        return fila["monto"] if fila else 0.0

    def fijar_presupuesto(self, mes, monto):
        self.con.execute("INSERT INTO presupuestos (mes, monto) VALUES (?, ?) ON CONFLICT (mes) DO UPDATE SET monto = excluded.monto", (mes, monto))
        self.con.commit()

    def exportar(self, destino, mes=None):
        filas = self.movimientos(mes)
        with open(destino, "w", newline="", encoding="utf-8-sig") as archivo:
            escritor = csv.writer(archivo, delimiter=";")
            escritor.writerow(["Fecha", "Tipo", "Categoría", "Descripción", "Monto (S/)"])
            for f in reversed(filas):
                escritor.writerow([jmcm_fecha_texto(f["fecha"]), f["tipo"], f["categoria"], f["descripcion"], f"{f['monto']:.2f}".replace(".", ",")])
        return len(filas)

    def copiar(self, destino):
        destino = Path(destino)
        if destino.resolve() == self.ruta.resolve():
            raise ValueError("Elige otro nombre o carpeta para la copia.")
        copia = sqlite3.connect(destino)
        try:
            self.con.backup(copia)
        finally:
            copia.close()

    def restaurar(self, origen):
        if Path(origen).resolve() == self.ruta.resolve():
            raise ValueError("Ese archivo es la base de datos que estás usando. Elige una copia.")
        fuente = sqlite3.connect(origen)
        try:
            tablas = {f[0] for f in fuente.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        except sqlite3.DatabaseError:
            tablas = set()
        if not {"categorias", "movimientos", "presupuestos"} <= tablas:
            fuente.close()
            raise ValueError("El archivo elegido no es una copia de ControlGastos.")
        try:
            fuente.backup(self.con)
        finally:
            fuente.close()


class JMCM_App:
    def __init__(self, raiz, datos):
        self.r, self.datos = raiz, datos
        hoy = date.today()
        self.anio, self.mes = hoy.year, hoy.month
        self.editando = None
        self.r.title(JMCM_TITULO)
        self.r.geometry("1120x700")
        self.r.minsize(1000, 640)
        self.r.configure(bg=JMCM_COLOR["fondo"])
        self.estilos()
        self.lateral = tk.Frame(self.r, bg=JMCM_COLOR["lateral"], width=220)
        self.lateral.pack(side="left", fill="y")
        self.lateral.pack_propagate(False)
        self.cuerpo = tk.Frame(self.r, bg=JMCM_COLOR["fondo"])
        self.cuerpo.pack(side="left", fill="both", expand=True)
        self.menu_lateral()
        self.cabecera()
        self.zona = tk.Frame(self.cuerpo, bg=JMCM_COLOR["fondo"])
        self.zona.pack(fill="both", expand=True, padx=24, pady=(0, 8))
        self.pie = tk.Label(self.cuerpo, bg=JMCM_COLOR["fondo"], fg=JMCM_COLOR["suave"], anchor="w",
                            font=(JMCM_LETRA, 9), text=f"Datos guardados en: {self.datos.ruta}")
        self.pie.pack(fill="x", padx=24, pady=(0, 8))
        self.paginas = {
            "resumen": self.pagina_resumen(), "nuevo": self.pagina_nuevo(), "movimientos": self.pagina_movimientos(),
            "categorias": self.pagina_categorias(), "presupuesto": self.pagina_presupuesto(), "respaldo": self.pagina_respaldo(),
        }
        self.mostrar("resumen")

    def estilos(self):
        estilo = ttk.Style(self.r)
        estilo.theme_use("clam")
        estilo.configure("Treeview", font=(JMCM_LETRA, 10), rowheight=28, background="white", fieldbackground="white", bordercolor=JMCM_COLOR["borde"])
        estilo.configure("Treeview.Heading", font=(JMCM_LETRA, 10, "bold"), background="#e2e8f0", foreground=JMCM_COLOR["texto"], relief="flat")
        estilo.map("Treeview", background=[("selected", "#dbeafe")], foreground=[("selected", JMCM_COLOR["texto"])])
        estilo.configure("TCombobox", padding=5)

    def menu_lateral(self):
        tk.Label(self.lateral, text="ControlGastos", bg=JMCM_COLOR["lateral"], fg="white", font=(JMCM_LETRA, 17, "bold")).pack(anchor="w", padx=20, pady=(24, 0))
        tk.Label(self.lateral, text="Tus finanzas, sin internet", bg=JMCM_COLOR["lateral"], fg="#94a3b8", font=(JMCM_LETRA, 9)).pack(anchor="w", padx=20, pady=(0, 22))
        self.botones = {}
        for clave, texto in (("resumen", "Resumen"), ("nuevo", "Nuevo movimiento"), ("movimientos", "Movimientos"),
                             ("categorias", "Categorías"), ("presupuesto", "Presupuesto"), ("respaldo", "Exportar y copias")):
            boton = tk.Button(self.lateral, text=texto, anchor="w", relief="flat", bd=0, padx=20, pady=11, cursor="hand2",
                              font=(JMCM_LETRA, 11), bg=JMCM_COLOR["lateral"], fg="#cbd5e1",
                              activebackground=JMCM_COLOR["lateral_activo"], activeforeground="white",
                              command=lambda c=clave: self.ir(c))
            boton.pack(fill="x")
            self.botones[clave] = boton
        tk.Label(self.lateral, text="Desarrollado por\nJhoel Midwar Coila Mamani\n(JMCM)", justify="left",
                 bg=JMCM_COLOR["lateral"], fg="#64748b", font=(JMCM_LETRA, 8)).pack(side="bottom", anchor="w", padx=20, pady=18)

    def cabecera(self):
        barra = tk.Frame(self.cuerpo, bg=JMCM_COLOR["fondo"])
        barra.pack(fill="x", padx=24, pady=(20, 14))
        self.titulo = tk.Label(barra, bg=JMCM_COLOR["fondo"], fg=JMCM_COLOR["texto"], font=(JMCM_LETRA, 19, "bold"))
        self.titulo.pack(side="left")
        self.selector = tk.Frame(barra, bg=JMCM_COLOR["fondo"])
        self.selector.pack(side="right")
        self.boton(self.selector, "◀", self.mes_anterior, claro=True, ancho=3).pack(side="left")
        self.etiqueta_mes = tk.Label(self.selector, bg=JMCM_COLOR["fondo"], fg=JMCM_COLOR["texto"], width=16, font=(JMCM_LETRA, 12, "bold"))
        self.etiqueta_mes.pack(side="left")
        self.boton(self.selector, "▶", self.mes_siguiente, claro=True, ancho=3).pack(side="left")
        self.boton(self.selector, "Hoy", self.mes_actual, claro=True).pack(side="left", padx=(8, 0))

    def boton(self, padre, texto, accion, claro=False, color=None, ancho=None):
        fondo = "white" if claro else (color or JMCM_COLOR["acento"])
        return tk.Button(padre, text=texto, command=accion, relief="flat", bd=0, cursor="hand2", padx=14, pady=7,
                         width=ancho or 0, font=(JMCM_LETRA, 10, "bold"), bg=fondo, fg=JMCM_COLOR["texto"] if claro else "white",
                         activebackground="#e2e8f0" if claro else "#1d4ed8", activeforeground=JMCM_COLOR["texto"] if claro else "white",
                         highlightthickness=1 if claro else 0, highlightbackground=JMCM_COLOR["borde"])

    def tarjeta(self, padre, **opciones):
        return tk.Frame(padre, bg=JMCM_COLOR["tarjeta"], highlightthickness=1, highlightbackground=JMCM_COLOR["borde"], **opciones)

    def texto(self, padre, texto, tam=10, negrita=False, color=None, fondo=None):
        return tk.Label(padre, text=texto, bg=fondo or JMCM_COLOR["tarjeta"], fg=color or JMCM_COLOR["texto"],
                        font=(JMCM_LETRA, tam, "bold" if negrita else "normal"), anchor="w", justify="left")

    def ir(self, clave):
        self.editando = None
        self.mostrar(clave)

    @property
    def clave_mes(self):
        return jmcm_clave_mes(self.anio, self.mes)

    def mostrar(self, clave):
        titulos = {"resumen": "Resumen del mes", "nuevo": "Nuevo movimiento", "movimientos": "Movimientos",
                   "categorias": "Categorías", "presupuesto": "Presupuesto del mes", "respaldo": "Exportar y copias de seguridad"}
        if clave == "nuevo" and self.editando is None:
            self.limpiar_formulario()
        for nombre, boton in self.botones.items():
            activo = nombre == clave
            boton.configure(bg=JMCM_COLOR["lateral_activo"] if activo else JMCM_COLOR["lateral"], fg="white" if activo else "#cbd5e1",
                            font=(JMCM_LETRA, 11, "bold" if activo else "normal"))
        self.actual = clave
        self.titulo.configure(text="Editar movimiento" if clave == "nuevo" and self.editando else titulos[clave])
        if clave in ("resumen", "movimientos", "presupuesto"):
            self.selector.pack(side="right")
        else:
            self.selector.pack_forget()
        for pagina in self.paginas.values():
            pagina.pack_forget()
        self.paginas[clave].pack(fill="both", expand=True)
        self.refrescar()

    def refrescar(self):
        self.etiqueta_mes.configure(text=f"{JMCM_MESES[self.mes - 1]} {self.anio}")
        {"resumen": self.cargar_resumen, "movimientos": self.cargar_movimientos, "presupuesto": self.cargar_presupuesto,
         "categorias": self.cargar_categorias, "nuevo": self.cargar_categorias_formulario, "respaldo": lambda: None}[self.actual]()

    def mes_anterior(self):
        self.anio, self.mes = (self.anio - 1, 12) if self.mes == 1 else (self.anio, self.mes - 1)
        self.refrescar()

    def mes_siguiente(self):
        self.anio, self.mes = (self.anio + 1, 1) if self.mes == 12 else (self.anio, self.mes + 1)
        self.refrescar()

    def mes_actual(self):
        hoy = date.today()
        self.anio, self.mes = hoy.year, hoy.month
        self.refrescar()

    def pagina_resumen(self):
        pagina = tk.Frame(self.zona, bg=JMCM_COLOR["fondo"])
        fila = tk.Frame(pagina, bg=JMCM_COLOR["fondo"])
        fila.pack(fill="x")
        self.cifras = {}
        for i, (clave, texto, color) in enumerate((("ingresos", "Ingresos", JMCM_COLOR["verde"]), ("gastos", "Gastos", JMCM_COLOR["rojo"]),
                                                   ("saldo", "Saldo", JMCM_COLOR["texto"]), ("restante", "Presupuesto restante", JMCM_COLOR["acento"]))):
            caja = self.tarjeta(fila, padx=18, pady=14)
            caja.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 12, 0))
            fila.columnconfigure(i, weight=1, uniform="tarjetas")
            self.texto(caja, texto, 10, color=JMCM_COLOR["suave"]).pack(anchor="w")
            self.cifras[clave] = self.texto(caja, "S/ 0,00", 18, True, color)
            self.cifras[clave].pack(anchor="w", pady=(4, 0))
        abajo = tk.Frame(pagina, bg=JMCM_COLOR["fondo"])
        abajo.pack(fill="both", expand=True, pady=(14, 0))
        abajo.columnconfigure(0, weight=3, uniform="abajo")
        abajo.columnconfigure(1, weight=2, uniform="abajo")
        abajo.rowconfigure(0, weight=1)
        grafico = self.tarjeta(abajo, padx=18, pady=14)
        grafico.grid(row=0, column=0, sticky="nsew")
        self.texto(grafico, "Gastos por categoría", 12, True).pack(anchor="w")
        self.lienzo = tk.Canvas(grafico, bg="white", highlightthickness=0)
        self.lienzo.pack(fill="both", expand=True, pady=(8, 0))
        self.lienzo.bind("<Configure>", lambda e: self.dibujar_grafico())
        ultimos = self.tarjeta(abajo, padx=18, pady=14)
        ultimos.grid(row=0, column=1, sticky="nsew", padx=(12, 0))
        self.texto(ultimos, "Últimos movimientos", 12, True).pack(anchor="w")
        self.lista_ultimos = tk.Frame(ultimos, bg="white")
        self.lista_ultimos.pack(fill="both", expand=True, pady=(8, 0))
        self.boton(ultimos, "+ Nuevo movimiento", lambda: self.mostrar("nuevo")).pack(anchor="w", pady=(8, 0))
        return pagina

    def cargar_resumen(self):
        ingresos, gastos = self.datos.totales(self.clave_mes)
        presupuesto = self.datos.presupuesto(self.clave_mes)
        self.cifras["ingresos"].configure(text=jmcm_soles(ingresos))
        self.cifras["gastos"].configure(text=jmcm_soles(gastos))
        saldo = round(ingresos - gastos, 2)
        self.cifras["saldo"].configure(text=jmcm_soles(saldo), fg=JMCM_COLOR["rojo"] if saldo < 0 else JMCM_COLOR["texto"])
        if presupuesto:
            restante = round(presupuesto - gastos, 2)
            self.cifras["restante"].configure(text=jmcm_soles(restante), fg=JMCM_COLOR["rojo"] if restante < 0 else JMCM_COLOR["acento"])
        else:
            self.cifras["restante"].configure(text="Sin definir", fg=JMCM_COLOR["suave"])
        for hijo in self.lista_ultimos.winfo_children():
            hijo.destroy()
        filas = self.datos.movimientos(self.clave_mes, limite=6)
        if not filas:
            self.texto(self.lista_ultimos, "Aún no hay movimientos en este mes.", 10, color=JMCM_COLOR["suave"]).pack(anchor="w")
        for f in filas:
            linea = tk.Frame(self.lista_ultimos, bg="white")
            linea.pack(fill="x", pady=3)
            signo, color = ("+", JMCM_COLOR["verde"]) if f["tipo"] == "Ingreso" else ("−", JMCM_COLOR["rojo"])
            self.texto(linea, f"{jmcm_fecha_texto(f['fecha'])[:5]}  {f['categoria']}", 10).pack(side="left")
            self.texto(linea, f"{signo} {jmcm_soles(f['monto'])}", 10, True, color).pack(side="right")
        self.dibujar_grafico()

    def dibujar_grafico(self):
        c = self.lienzo
        c.delete("all")
        ancho, alto = max(c.winfo_width(), 300), max(c.winfo_height(), 200)
        filas = self.datos.gastos_por_categoria(self.clave_mes)
        if not filas:
            c.create_text(ancho / 2, alto / 2, text="Sin gastos registrados en este mes.", fill=JMCM_COLOR["suave"], font=(JMCM_LETRA, 11))
            return
        total = sum(f["total"] for f in filas)
        mayor = filas[0]["total"]
        alto_fila = min(40, (alto - 10) / len(filas))
        izquierda, derecha = 130, 150
        paleta = ["#2563eb", "#7c3aed", "#db2777", "#ea580c", "#16a34a", "#0891b2", "#ca8a04", "#64748b"]
        for i, f in enumerate(filas):
            y = 6 + i * alto_fila
            largo = max(4, (ancho - izquierda - derecha) * f["total"] / mayor)
            c.create_text(izquierda - 10, y + alto_fila / 2, text=f["nombre"], anchor="e", fill=JMCM_COLOR["texto"], font=(JMCM_LETRA, 10))
            c.create_rectangle(izquierda, y + alto_fila * 0.2, izquierda + largo, y + alto_fila * 0.8, fill=paleta[i % len(paleta)], width=0)
            c.create_text(izquierda + largo + 8, y + alto_fila / 2, anchor="w", fill=JMCM_COLOR["texto"], font=(JMCM_LETRA, 10, "bold"),
                          text=f"{jmcm_soles(f['total'])}  ({f['total'] / total:.0%})")

    def pagina_nuevo(self):
        pagina = tk.Frame(self.zona, bg=JMCM_COLOR["fondo"])
        caja = self.tarjeta(pagina, padx=28, pady=22)
        caja.pack(anchor="nw", fill="x")
        self.tipo = tk.StringVar(value="Gasto")
        self.fecha = tk.StringVar()
        self.monto = tk.StringVar()
        self.descripcion = tk.StringVar()
        self.categoria = tk.StringVar()
        self.texto(caja, "1. ¿Es un gasto o un ingreso?", 11, True).grid(row=0, column=0, sticky="w", pady=(0, 6))
        tipos = tk.Frame(caja, bg="white")
        tipos.grid(row=1, column=0, columnspan=3, sticky="w", pady=(0, 14))
        for valor, color in (("Gasto", JMCM_COLOR["rojo"]), ("Ingreso", JMCM_COLOR["verde"])):
            tk.Radiobutton(tipos, text=valor, value=valor, variable=self.tipo, command=self.cargar_categorias_formulario, bg="white",
                           fg=color, selectcolor="white", activebackground="white", font=(JMCM_LETRA, 11, "bold")).pack(side="left", padx=(0, 24))
        etiquetas = ("2. Fecha (día/mes/año)", "3. Categoría", "4. Monto en soles (S/)", "5. Descripción (opcional)")
        for i, texto in enumerate(etiquetas):
            self.texto(caja, texto, 11, True).grid(row=2 + i * 2, column=0, sticky="w", pady=(0, 4))
        fila_fecha = tk.Frame(caja, bg="white")
        fila_fecha.grid(row=3, column=0, sticky="w", pady=(0, 14))
        self.entrada(fila_fecha, self.fecha, 14).pack(side="left")
        self.boton(fila_fecha, "Hoy", lambda: self.fecha.set(date.today().strftime("%d/%m/%Y")), claro=True).pack(side="left", padx=8)
        self.combo = ttk.Combobox(caja, textvariable=self.categoria, state="readonly", width=32, font=(JMCM_LETRA, 11))
        self.combo.grid(row=5, column=0, sticky="w", pady=(0, 14))
        self.entrada_monto = self.entrada(caja, self.monto, 16)
        self.entrada_monto.grid(row=7, column=0, sticky="w", pady=(0, 14))
        self.entrada(caja, self.descripcion, 50).grid(row=9, column=0, sticky="w", pady=(0, 18))
        botones = tk.Frame(caja, bg="white")
        botones.grid(row=10, column=0, sticky="w")
        self.boton_guardar = self.boton(botones, "Guardar movimiento", self.guardar)
        self.boton_guardar.pack(side="left")
        self.boton_limpiar = self.boton(botones, "Limpiar", self.cancelar_edicion, claro=True)
        self.boton_limpiar.pack(side="left", padx=10)
        self.aviso = self.texto(caja, "", 10, True)
        self.aviso.grid(row=11, column=0, sticky="w", pady=(14, 0))
        return pagina

    def entrada(self, padre, variable, ancho):
        return tk.Entry(padre, textvariable=variable, width=ancho, font=(JMCM_LETRA, 11), relief="solid", bd=1,
                        highlightthickness=1, highlightcolor=JMCM_COLOR["acento"], highlightbackground=JMCM_COLOR["borde"])

    def cargar_categorias_formulario(self):
        nombres = [f["nombre"] for f in self.datos.categorias(self.tipo.get())]
        self.combo.configure(values=nombres)
        if self.categoria.get() not in nombres:
            self.categoria.set(nombres[0] if nombres else "")

    def limpiar_formulario(self):
        self.editando = None
        self.tipo.set("Gasto")
        self.fecha.set(date.today().strftime("%d/%m/%Y"))
        self.monto.set("")
        self.descripcion.set("")
        self.categoria.set("")
        self.aviso.configure(text="")
        self.boton_guardar.configure(text="Guardar movimiento")
        self.boton_limpiar.configure(text="Limpiar")

    def cancelar_edicion(self):
        estaba = self.editando is not None
        self.limpiar_formulario()
        self.cargar_categorias_formulario()
        if estaba:
            self.mostrar("movimientos")

    def guardar(self):
        try:
            fecha = jmcm_leer_fecha(self.fecha.get())
            monto = jmcm_leer_monto(self.monto.get())
            categoria = next((f["id"] for f in self.datos.categorias(self.tipo.get()) if f["nombre"] == self.categoria.get()), None)
            if categoria is None:
                raise ValueError("Elige una categoría.")
        except ValueError as error:
            self.aviso.configure(text=str(error), fg=JMCM_COLOR["rojo"])
            return
        editado = self.editando is not None
        self.datos.guardar_movimiento(fecha, self.tipo.get(), categoria, monto, self.descripcion.get(), self.editando)
        tipo = self.tipo.get().lower()
        self.anio, self.mes = fecha.year, fecha.month
        if editado:
            self.limpiar_formulario()
            self.mostrar("movimientos")
            return
        self.monto.set("")
        self.descripcion.set("")
        self.aviso.configure(text=f"✔ Se guardó el {tipo} de {jmcm_soles(monto)} del {fecha:%d/%m/%Y}.", fg=JMCM_COLOR["verde"])
        self.entrada_monto.focus_set()

    def pagina_movimientos(self):
        pagina = tk.Frame(self.zona, bg=JMCM_COLOR["fondo"])
        filtros = tk.Frame(pagina, bg=JMCM_COLOR["fondo"])
        filtros.pack(fill="x", pady=(0, 10))
        self.texto(filtros, "Mostrar:", 10, True, fondo=JMCM_COLOR["fondo"]).pack(side="left")
        self.filtro_tipo = tk.StringVar(value="Todos")
        combo = ttk.Combobox(filtros, textvariable=self.filtro_tipo, values=["Todos", "Gasto", "Ingreso"], state="readonly", width=10, font=(JMCM_LETRA, 10))
        combo.pack(side="left", padx=(6, 18))
        combo.bind("<<ComboboxSelected>>", lambda e: self.cargar_movimientos())
        self.texto(filtros, "Buscar:", 10, True, fondo=JMCM_COLOR["fondo"]).pack(side="left")
        self.filtro_texto = tk.StringVar()
        buscador = self.entrada(filtros, self.filtro_texto, 28)
        buscador.pack(side="left", padx=6, ipady=3)
        buscador.bind("<KeyRelease>", lambda e: self.cargar_movimientos())
        caja = self.tarjeta(pagina)
        caja.pack(fill="both", expand=True)
        columnas = ("fecha", "tipo", "categoria", "descripcion", "monto")
        self.tabla = ttk.Treeview(caja, columns=columnas, show="headings", selectmode="browse")
        for col, texto, ancho, lugar in (("fecha", "Fecha", 100, "center"), ("tipo", "Tipo", 90, "center"), ("categoria", "Categoría", 160, "w"),
                                         ("descripcion", "Descripción", 320, "w"), ("monto", "Monto", 130, "e")):
            self.tabla.heading(col, text=texto)
            self.tabla.column(col, width=ancho, anchor=lugar, stretch=col == "descripcion")
        self.tabla.tag_configure("Gasto", foreground=JMCM_COLOR["rojo"])
        self.tabla.tag_configure("Ingreso", foreground=JMCM_COLOR["verde"])
        barra = ttk.Scrollbar(caja, orient="vertical", command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=barra.set)
        self.tabla.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")
        self.tabla.bind("<Double-1>", lambda e: self.editar())
        abajo = tk.Frame(pagina, bg=JMCM_COLOR["fondo"])
        abajo.pack(fill="x", pady=(10, 0))
        self.boton(abajo, "Editar", self.editar, claro=True).pack(side="left")
        self.boton(abajo, "Eliminar", self.eliminar, color=JMCM_COLOR["rojo"]).pack(side="left", padx=8)
        self.totales = self.texto(abajo, "", 10, True, fondo=JMCM_COLOR["fondo"])
        self.totales.pack(side="right")
        return pagina

    def cargar_movimientos(self):
        self.tabla.delete(*self.tabla.get_children())
        filas = self.datos.movimientos(self.clave_mes, self.filtro_tipo.get(), self.filtro_texto.get())
        ingresos = gastos = 0.0
        for f in filas:
            signo = "+" if f["tipo"] == "Ingreso" else "−"
            self.tabla.insert("", "end", iid=str(f["id"]), tags=(f["tipo"],),
                              values=(jmcm_fecha_texto(f["fecha"]), f["tipo"], f["categoria"], f["descripcion"], f"{signo} {jmcm_soles(f['monto'])}"))
            if f["tipo"] == "Ingreso":
                ingresos += f["monto"]
            else:
                gastos += f["monto"]
        self.totales.configure(text=f"{len(filas)} movimiento(s)    Ingresos {jmcm_soles(ingresos)}    Gastos {jmcm_soles(gastos)}    Saldo {jmcm_soles(ingresos - gastos)}")

    def seleccionado(self):
        elegido = self.tabla.selection()
        if not elegido:
            messagebox.showinfo(JMCM_TITULO, "Primero haz clic en un movimiento de la lista.", parent=self.r)
            return None
        return int(elegido[0])

    def editar(self):
        movimiento_id = self.seleccionado()
        if movimiento_id is None:
            return
        fila = self.datos.movimiento(movimiento_id)
        if not fila:
            return
        categoria = next(c["nombre"] for c in self.datos.categorias() if c["id"] == fila["categoria_id"])
        self.editando = movimiento_id
        self.mostrar("nuevo")
        self.tipo.set(fila["tipo"])
        self.cargar_categorias_formulario()
        self.categoria.set(categoria)
        self.fecha.set(jmcm_fecha_texto(fila["fecha"]))
        self.monto.set(f"{fila['monto']:.2f}")
        self.descripcion.set(fila["descripcion"])
        self.aviso.configure(text="")
        self.boton_guardar.configure(text="Guardar cambios")
        self.boton_limpiar.configure(text="Cancelar")

    def eliminar(self):
        movimiento_id = self.seleccionado()
        if movimiento_id is None:
            return
        valores = self.tabla.item(str(movimiento_id), "values")
        if messagebox.askyesno(JMCM_TITULO, f"¿Eliminar este movimiento?\n\n{valores[0]}  ·  {valores[2]}  ·  {valores[4]}\n\nEsta acción no se puede deshacer.",
                               icon="warning", parent=self.r):
            self.datos.eliminar_movimiento(movimiento_id)
            self.cargar_movimientos()

    def pagina_categorias(self):
        pagina = tk.Frame(self.zona, bg=JMCM_COLOR["fondo"])
        listas = tk.Frame(pagina, bg=JMCM_COLOR["fondo"])
        listas.pack(fill="both", expand=True)
        self.listas = {}
        for i, (tipo, titulo, color) in enumerate((("Gasto", "Categorías de gastos", JMCM_COLOR["rojo"]), ("Ingreso", "Categorías de ingresos", JMCM_COLOR["verde"]))):
            caja = self.tarjeta(listas, padx=16, pady=14)
            caja.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 12, 0))
            listas.columnconfigure(i, weight=1, uniform="listas")
            listas.rowconfigure(0, weight=1)
            self.texto(caja, titulo, 12, True, color).pack(anchor="w", pady=(0, 8))
            lista = tk.Listbox(caja, font=(JMCM_LETRA, 11), relief="flat", highlightthickness=0, activestyle="none",
                               selectbackground="#dbeafe", selectforeground=JMCM_COLOR["texto"], exportselection=False)
            lista.pack(fill="both", expand=True)
            lista.bind("<<ListboxSelect>>", lambda e, t=tipo: self.elegir_categoria(t))
            self.listas[tipo] = lista
        caja = self.tarjeta(pagina, padx=16, pady=14)
        caja.pack(fill="x", pady=(12, 0))
        self.texto(caja, "Nombre de la categoría:", 10, True).pack(side="left")
        self.nombre_categoria = tk.StringVar()
        self.entrada(caja, self.nombre_categoria, 24).pack(side="left", padx=8, ipady=3)
        self.tipo_categoria = tk.StringVar(value="Gasto")
        for valor in ("Gasto", "Ingreso"):
            tk.Radiobutton(caja, text=valor, value=valor, variable=self.tipo_categoria, bg="white", activebackground="white",
                           font=(JMCM_LETRA, 10)).pack(side="left")
        self.boton(caja, "Agregar", self.agregar_categoria).pack(side="left", padx=(12, 0))
        self.boton(caja, "Renombrar", self.renombrar_categoria, claro=True).pack(side="left", padx=8)
        self.boton(caja, "Eliminar", self.eliminar_categoria, color=JMCM_COLOR["rojo"]).pack(side="left")
        return pagina

    def cargar_categorias(self):
        self.ids_categoria = {}
        for tipo, lista in self.listas.items():
            lista.delete(0, "end")
            self.ids_categoria[tipo] = []
            for f in self.datos.categorias(tipo):
                lista.insert("end", f"  {f['nombre']}")
                self.ids_categoria[tipo].append(f["id"])

    def elegir_categoria(self, tipo):
        lista = self.listas[tipo]
        if not lista.curselection():
            return
        otro = self.listas["Ingreso" if tipo == "Gasto" else "Gasto"]
        otro.selection_clear(0, "end")
        self.tipo_categoria.set(tipo)
        self.nombre_categoria.set(lista.get(lista.curselection()[0]).strip())

    def categoria_elegida(self):
        for tipo, lista in self.listas.items():
            if lista.curselection():
                return self.ids_categoria[tipo][lista.curselection()[0]]
        messagebox.showinfo(JMCM_TITULO, "Primero haz clic en una categoría de la lista.", parent=self.r)
        return None

    def con_aviso(self, accion):
        try:
            accion()
        except ValueError as error:
            messagebox.showwarning(JMCM_TITULO, str(error), parent=self.r)
            return False
        self.nombre_categoria.set("")
        self.cargar_categorias()
        return True

    def agregar_categoria(self):
        self.con_aviso(lambda: self.datos.agregar_categoria(self.nombre_categoria.get(), self.tipo_categoria.get()))

    def renombrar_categoria(self):
        categoria_id = self.categoria_elegida()
        if categoria_id is not None:
            self.con_aviso(lambda: self.datos.renombrar_categoria(categoria_id, self.nombre_categoria.get()))

    def eliminar_categoria(self):
        categoria_id = self.categoria_elegida()
        if categoria_id is not None and messagebox.askyesno(JMCM_TITULO, "¿Eliminar la categoría elegida?", icon="warning", parent=self.r):
            self.con_aviso(lambda: self.datos.eliminar_categoria(categoria_id))

    def pagina_presupuesto(self):
        pagina = tk.Frame(self.zona, bg=JMCM_COLOR["fondo"])
        caja = self.tarjeta(pagina, padx=28, pady=22)
        caja.pack(fill="x")
        self.texto(caja, "¿Cuánto planeas gastar como máximo este mes?", 12, True).pack(anchor="w")
        fila = tk.Frame(caja, bg="white")
        fila.pack(anchor="w", pady=(10, 4))
        self.texto(fila, "S/", 12, True).pack(side="left")
        self.monto_presupuesto = tk.StringVar()
        self.entrada(fila, self.monto_presupuesto, 14).pack(side="left", padx=8, ipady=3)
        self.boton(fila, "Guardar presupuesto", self.guardar_presupuesto).pack(side="left")
        self.aviso_presupuesto = self.texto(caja, "", 10, True)
        self.aviso_presupuesto.pack(anchor="w", pady=(4, 16))
        self.barra = tk.Canvas(caja, height=34, bg="white", highlightthickness=0)
        self.barra.pack(fill="x")
        self.barra.bind("<Configure>", lambda e: self.dibujar_barra())
        self.detalle_presupuesto = self.texto(caja, "", 11)
        self.detalle_presupuesto.pack(anchor="w", pady=(10, 0))
        return pagina

    def cargar_presupuesto(self):
        presupuesto = self.datos.presupuesto(self.clave_mes)
        self.monto_presupuesto.set(f"{presupuesto:.2f}" if presupuesto else "")
        self.aviso_presupuesto.configure(text="")
        self.dibujar_barra()

    def dibujar_barra(self):
        presupuesto = self.datos.presupuesto(self.clave_mes)
        _, gastos = self.datos.totales(self.clave_mes)
        c = self.barra
        c.delete("all")
        ancho = max(c.winfo_width(), 400)
        c.create_rectangle(0, 6, ancho, 30, fill="#e2e8f0", width=0)
        if not presupuesto:
            self.detalle_presupuesto.configure(text=f"Aún no definiste un presupuesto para {JMCM_MESES[self.mes - 1].lower()}. Gastado hasta ahora: {jmcm_soles(gastos)}.",
                                               fg=JMCM_COLOR["suave"])
            return
        parte = gastos / presupuesto
        color = JMCM_COLOR["verde"] if parte < 0.8 else JMCM_COLOR["ambar"] if parte <= 1 else JMCM_COLOR["rojo"]
        c.create_rectangle(0, 6, ancho * min(parte, 1), 30, fill=color, width=0)
        c.create_text(ancho / 2, 18, text=f"{parte:.0%}", font=(JMCM_LETRA, 10, "bold"), fill=JMCM_COLOR["texto"])
        if parte > 1:
            mensaje = f"Te pasaste del presupuesto por {jmcm_soles(gastos - presupuesto)}."
        elif parte >= 0.8:
            mensaje = f"Cuidado: ya usaste el {parte:.0%}. Te quedan {jmcm_soles(presupuesto - gastos)}."
        else:
            mensaje = f"Vas bien: te quedan {jmcm_soles(presupuesto - gastos)} para el resto del mes."
        self.detalle_presupuesto.configure(text=f"Gastado {jmcm_soles(gastos)} de {jmcm_soles(presupuesto)}.  {mensaje}", fg=color)

    def guardar_presupuesto(self):
        texto = self.monto_presupuesto.get().strip()
        try:
            monto = 0.0 if texto in ("", "0", "0.00", "0,00") else jmcm_leer_monto(texto)
        except ValueError as error:
            self.aviso_presupuesto.configure(text=str(error), fg=JMCM_COLOR["rojo"])
            return
        self.datos.fijar_presupuesto(self.clave_mes, monto)
        self.cargar_presupuesto()
        self.aviso_presupuesto.configure(text="✔ Presupuesto guardado." if monto else "Presupuesto quitado.", fg=JMCM_COLOR["verde"])

    def pagina_respaldo(self):
        pagina = tk.Frame(self.zona, bg=JMCM_COLOR["fondo"])
        for titulo, texto, botones in (
                ("Exportar a Excel", "Crea un archivo .csv que se abre con Excel. Puedes exportar solo el mes elegido o todo.",
                 (("Exportar el mes", lambda: self.exportar(True), False), ("Exportar todo", lambda: self.exportar(False), True))),
                ("Copia de seguridad", "Guarda todos tus datos en un archivo. Úsala para no perder nada o para pasarlos a otra computadora.",
                 (("Crear copia", self.crear_copia, False), ("Restaurar copia", self.restaurar_copia, True))),
                ("Carpeta de datos", f"Tus datos se guardan en esta computadora, en:\n{self.datos.ruta.parent}",
                 (("Abrir carpeta", self.abrir_carpeta, True),))):
            caja = self.tarjeta(pagina, padx=22, pady=16)
            caja.pack(fill="x", pady=(0, 12))
            self.texto(caja, titulo, 12, True).pack(anchor="w")
            self.texto(caja, texto, 10, color=JMCM_COLOR["suave"]).pack(anchor="w", pady=(2, 10))
            fila = tk.Frame(caja, bg="white")
            fila.pack(anchor="w")
            for texto_boton, accion, claro in botones:
                self.boton(fila, texto_boton, accion, claro=claro).pack(side="left", padx=(0, 8))
        return pagina

    def exportar(self, solo_mes):
        nombre = f"ControlGastos_{self.clave_mes}.csv" if solo_mes else f"ControlGastos_todo_{date.today():%Y-%m-%d}.csv"
        destino = filedialog.asksaveasfilename(parent=self.r, title="Guardar archivo para Excel", initialfile=nombre, defaultextension=".csv",
                                               initialdir=Path.home() / "Documents", filetypes=[("Archivo CSV para Excel", "*.csv")])
        if not destino:
            return
        try:
            cantidad = self.datos.exportar(destino, self.clave_mes if solo_mes else None)
        except OSError as error:
            messagebox.showerror(JMCM_TITULO, f"No se pudo guardar el archivo.\n{error}", parent=self.r)
            return
        messagebox.showinfo(JMCM_TITULO, f"Listo: se exportaron {cantidad} movimiento(s) a\n{destino}", parent=self.r)

    def crear_copia(self):
        destino = filedialog.asksaveasfilename(parent=self.r, title="Guardar copia de seguridad", defaultextension=".db",
                                               initialfile=f"Copia_ControlGastos_{date.today():%Y-%m-%d}.db",
                                               initialdir=Path.home() / "Documents", filetypes=[("Copia de ControlGastos", "*.db")])
        if not destino:
            return
        try:
            self.datos.copiar(destino)
        except (OSError, ValueError, sqlite3.Error) as error:
            messagebox.showerror(JMCM_TITULO, f"No se pudo crear la copia.\n{error}", parent=self.r)
            return
        messagebox.showinfo(JMCM_TITULO, f"Copia de seguridad creada en:\n{destino}", parent=self.r)

    def restaurar_copia(self):
        origen = filedialog.askopenfilename(parent=self.r, title="Elegir copia de seguridad", initialdir=Path.home() / "Documents",
                                            filetypes=[("Copia de ControlGastos", "*.db")])
        if not origen:
            return
        if not messagebox.askyesno(JMCM_TITULO, "Se reemplazarán TODOS los datos actuales por los de la copia.\n¿Deseas continuar?", icon="warning", parent=self.r):
            return
        try:
            self.datos.restaurar(origen)
        except (ValueError, sqlite3.Error) as error:
            messagebox.showerror(JMCM_TITULO, str(error), parent=self.r)
            return
        messagebox.showinfo(JMCM_TITULO, "Datos restaurados correctamente.", parent=self.r)
        self.mostrar("resumen")

    def abrir_carpeta(self):
        try:
            os.startfile(self.datos.ruta.parent)
        except (AttributeError, OSError):
            messagebox.showinfo(JMCM_TITULO, str(self.datos.ruta.parent), parent=self.r)


def jmcm_iniciar():
    raiz = tk.Tk()
    try:
        datos = JMCM_Datos()
    except (OSError, sqlite3.Error) as error:
        raiz.withdraw()
        messagebox.showerror(JMCM_TITULO, f"No se pudo abrir la base de datos.\n{error}")
        raiz.destroy()
        return
    JMCM_App(raiz, datos)
    raiz.protocol("WM_DELETE_WINDOW", lambda: (datos.con.close(), raiz.destroy()))
    raiz.mainloop()


if __name__ == "__main__":
    jmcm_iniciar()
