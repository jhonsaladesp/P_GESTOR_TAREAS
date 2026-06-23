import sqlite3
import os

DB_NAME = "tareas_app.db"


def conectar():
    return sqlite3.connect(DB_NAME, check_same_thread=False)


def crear_tablas():
    conn = conectar()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS proyectos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tareas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            proyecto_id INTEGER,
            titulo TEXT NOT NULL,
            descripcion TEXT,
            fecha_limite TEXT,
            prioridad TEXT,
            completada INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (CURRENT_TIMESTAMP),
            FOREIGN KEY(proyecto_id) REFERENCES proyectos(id)
        )
    """)

    # Migración simple: si la tabla ya existía, agrega created_at si falta
    cursor.execute("PRAGMA table_info(tareas)")
    cols = [r[1] for r in cursor.fetchall()]
    if "created_at" not in cols:
        cursor.execute("ALTER TABLE tareas ADD COLUMN created_at TEXT DEFAULT (CURRENT_TIMESTAMP)")

    conn.commit()
    conn.close()


# ---------- PROYECTOS ----------

def insertar_proyecto(nombre):
    conn = conectar()
    cursor = conn.cursor()

    cursor.execute(
        "INSERT INTO proyectos(nombre) VALUES(?)",
        (nombre,)
    )

    conn.commit()
    conn.close()

def obtener_o_crear_proyecto_id(nombre: str) -> int:
    nombre = (nombre or "").strip()
    if not nombre:
        raise ValueError("El nombre del proyecto no puede estar vacío.")

    conn = conectar()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM proyectos WHERE lower(nombre) = lower(?) LIMIT 1", (nombre,))
    row = cursor.fetchone()
    if row:
        conn.close()
        return int(row[0])

    cursor.execute("INSERT INTO proyectos(nombre) VALUES(?)", (nombre,))
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()
    return int(new_id)

def obtener_proyectos():
    conn = conectar()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM proyectos")

    datos = cursor.fetchall()

    conn.close()
    return datos


def eliminar_proyecto(proyecto_id: int):
    """
    Elimina un proyecto (categoría) y desvincula sus tareas.
    """
    conn = conectar()
    cursor = conn.cursor()
    cursor.execute("UPDATE tareas SET proyecto_id = NULL WHERE proyecto_id = ?", (proyecto_id,))
    cursor.execute("DELETE FROM proyectos WHERE id = ?", (proyecto_id,))
    conn.commit()
    conn.close()

def eliminar_proyecto_por_nombre(nombre: str):
    nombre = (nombre or "").strip()
    if not nombre:
        return
    conn = conectar()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM proyectos WHERE lower(nombre) = lower(?) LIMIT 1", (nombre,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return
    pid = int(row[0])
    cursor.execute("UPDATE tareas SET proyecto_id = NULL WHERE proyecto_id = ?", (pid,))
    cursor.execute("DELETE FROM proyectos WHERE id = ?", (pid,))
    conn.commit()
    conn.close()


# ---------- TAREAS ----------

def insertar_tarea(proyecto_id, titulo, descripcion, fecha, prioridad):
    conn = conectar()
    cursor = conn.cursor()

    cursor.execute(
        """
        INSERT INTO tareas(
            proyecto_id,
            titulo,
            descripcion,
            fecha_limite,
            prioridad
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        (proyecto_id, titulo, descripcion, fecha, prioridad)
    )

    conn.commit()
    conn.close()

def obtener_tareas(fecha_limite: str | None = None, sin_fecha: bool = False):
    conn = conectar()
    cursor = conn.cursor()

    where_clause = ""
    params: tuple = ()
    if sin_fecha:
        where_clause = "WHERE (tareas.fecha_limite IS NULL OR tareas.fecha_limite = '')"
    elif fecha_limite is not None:
        where_clause = "WHERE tareas.fecha_limite = ?"
        params = (fecha_limite,)

    cursor.execute(f"""
        SELECT
            tareas.id,
            proyectos.nombre,
            tareas.titulo,
            tareas.descripcion,
            tareas.fecha_limite,
            tareas.prioridad,
            tareas.completada,
            tareas.created_at
        FROM tareas
        LEFT JOIN proyectos
        ON tareas.proyecto_id = proyectos.id
        {where_clause}
        ORDER BY tareas.fecha_limite ASC, tareas.id ASC
    """, params)

    datos = cursor.fetchall()

    conn.close()
    return datos

def actualizar_tarea(tarea_id, proyecto_id, titulo, descripcion, fecha, prioridad):
    conn = conectar()
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE tareas
        SET proyecto_id = ?, titulo = ?, descripcion = ?, fecha_limite = ?, prioridad = ?
        WHERE id = ?
        """,
        (proyecto_id, titulo, descripcion, fecha, prioridad, tarea_id),
    )
    conn.commit()
    conn.close()

def set_completada(tarea_id, completada: bool):
    conn = conectar()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE tareas SET completada = ? WHERE id = ?",
        (1 if completada else 0, tarea_id),
    )
    conn.commit()
    conn.close()

def eliminar_tarea(tarea_id):
    conn = conectar()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM tareas WHERE id = ?", (tarea_id,))
    conn.commit()
    conn.close()