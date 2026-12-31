import os
from flask import Flask, render_template, request, redirect, url_for, flash
import libsql

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-in-render")

DEFAULT_TURSO_URL = "libsql://sistema-academica-ismael831.aws-us-east-1.turso.io"
DEFAULT_TURSO_TOKEN = (
    "eyJhbGciOiJFZERTQSIsInR5cCI6IkpXVCJ9."
    "eyJhIjoicnciLCJpYXQiOjE3OTg2ODQzOTQsImlkIjoiMDFhMmM5ZWYtZTQwMS03ODU2LTg5NjEtODRmZWU3OWRjZmJmIiwia2lkIjoiYUgzeTNmeUE5TlQ1dHVRTUlIU0FMYThneGdWLWd2NUc0T2FzVVlkM3NzSSIsInJpZCI6IjdhZDg3M2MyLWFlODUtNGY1NS1hNjlhLWI2MzllYjllY2Y3MSJ9."
    "IYJ9KrXvbZpT4jGtRlFGcFS16MA2bwMcE1T5MuN5SjZWSqpADtJWYFFGVvuP5KPbVv-VFB_eZW-bbD_NK_oiBw"
)


def get_db_connection():
    url = os.environ.get("TURSO_DATABASE_URL", DEFAULT_TURSO_URL)
    token = os.environ.get("TURSO_AUTH_TOKEN", DEFAULT_TURSO_TOKEN)
    return libsql.connect(url, auth_token=token)


def init_db():
    conn = get_db_connection()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS estudiantes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                medio_ciclo REAL NOT NULL,
                fin_ciclo REAL NOT NULL,
                asistencia REAL NOT NULL,
                promedio REAL NOT NULL,
                recuperacion REAL,
                nota_final REAL NOT NULL,
                resultado TEXT NOT NULL,
                aprobado INTEGER NOT NULL,
                creado_en DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def evaluar_algoritmo(medio_ciclo: float, fin_ciclo: float, asistencia: float, recuperacion: float | None):
    promedio = round((medio_ciclo + fin_ciclo) / 2, 2)

    if asistencia < 70:
        return {
            "promedio": promedio,
            "recuperacion": None,
            "nota_final": promedio,
            "resultado": "Reprueba por faltas",
            "aprobado": 0,
            "requiere_recuperacion": False,
        }

    if promedio >= 7:
        return {
            "promedio": promedio,
            "recuperacion": None,
            "nota_final": promedio,
            "resultado": "Aprueba",
            "aprobado": 1,
            "requiere_recuperacion": False,
        }

    if promedio < 5:
        return {
            "promedio": promedio,
            "recuperacion": None,
            "nota_final": promedio,
            "resultado": "Reprueba por notas",
            "aprobado": 0,
            "requiere_recuperacion": False,
        }

    # Promedio entre 5 y 6.99 con asistencia >= 70%
    if recuperacion is None:
        return {
            "promedio": promedio,
            "recuperacion": None,
            "nota_final": promedio,
            "resultado": "Debe dar la prueba de recuperación",
            "aprobado": 0,
            "requiere_recuperacion": True,
        }

    nota_final = round((promedio + recuperacion) / 2, 2)
    if nota_final >= 7:
        resultado = "Aprueba con recuperación"
        aprobado = 1
    else:
        resultado = "Reprueba con recuperación"
        aprobado = 0

    return {
        "promedio": promedio,
        "recuperacion": round(recuperacion, 2),
        "nota_final": nota_final,
        "resultado": resultado,
        "aprobado": aprobado,
        "requiere_recuperacion": False,
    }


def obtener_estudiantes_y_resumen():
    conn = get_db_connection()
    try:
        cursor = conn.execute(
            """
            SELECT id, nombre, medio_ciclo, fin_ciclo, asistencia,
                   promedio, recuperacion, nota_final, resultado, aprobado, creado_en
            FROM estudiantes
            ORDER BY id DESC
            """
        )
        rows = cursor.fetchall()

        estudiantes = []
        total = 0
        aprobados = 0
        reprobados = 0

        for r in rows:
            aprobado_val = int(r[9])
            total += 1
            if aprobado_val == 1:
                aprobados += 1
            else:
                reprobados += 1

            estudiantes.append(
                {
                    "id": r[0],
                    "nombre": r[1],
                    "medio_ciclo": r[2],
                    "fin_ciclo": r[3],
                    "asistencia": r[4],
                    "promedio": r[5],
                    "recuperacion": r[6],
                    "nota_final": r[7],
                    "resultado": r[8],
                    "aprobado": aprobado_val,
                    "creado_en": r[10],
                }
            )

        resumen = {
            "total": total,
            "aprobados": aprobados,
            "reprobados": reprobados,
        }
        return estudiantes, resumen
    finally:
        conn.close()


# Asegura que la tabla exista al arrancar con Gunicorn o Flask
init_db()


@app.route("/", methods=["GET", "POST"])
def index():
    form_data = {
        "nombre": "",
        "medio_ciclo": "",
        "fin_ciclo": "",
        "asistencia": "",
        "recuperacion": "",
    }
    pedir_recuperacion = False

    if request.method == "POST":
        nombre = (request.form.get("nombre") or "").strip()
        medio_raw = (request.form.get("medio_ciclo") or "").strip()
        fin_raw = (request.form.get("fin_ciclo") or "").strip()
        asist_raw = (request.form.get("asistencia") or "").strip()
        recup_raw = (request.form.get("recuperacion") or "").strip()

        form_data = {
            "nombre": nombre,
            "medio_ciclo": medio_raw,
            "fin_ciclo": fin_raw,
            "asistencia": asist_raw,
            "recuperacion": recup_raw,
        }

        try:
            if not nombre:
                raise ValueError("Debes ingresar el nombre del estudiante.")
            medio_ciclo = float(medio_raw)
            fin_ciclo = float(fin_raw)
            asistencia = float(asist_raw)

            if not (0 <= medio_ciclo <= 10 and 0 <= fin_ciclo <= 10):
                raise ValueError("Las notas de medio y fin de ciclo deben estar entre 0 y 10.")
            if not (0 <= asistencia <= 100):
                raise ValueError("La asistencia debe estar entre 0 y 100.")

            recuperacion = None
            if recup_raw != "":
                recuperacion = float(recup_raw)
                if not (0 <= recuperacion <= 10):
                    raise ValueError("La nota de recuperación debe estar entre 0 y 10.")

            evaluacion = evaluar_algoritmo(medio_ciclo, fin_ciclo, asistencia, recuperacion)

            if evaluacion["requiere_recuperacion"]:
                pedir_recuperacion = True
                flash(
                    f"Promedio {evaluacion['promedio']:.2f} con asistencia {asistencia:.1f}%: "
                    "Debe dar la prueba de recuperación. Ingresa la nota de recuperación (0 a 10) y guarda.",
                    "warning",
                )
            else:
                conn = get_db_connection()
                try:
                    conn.execute(
                        """
                        INSERT INTO estudiantes (
                            nombre, medio_ciclo, fin_ciclo, asistencia,
                            promedio, recuperacion, nota_final, resultado, aprobado
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            nombre,
                            medio_ciclo,
                            fin_ciclo,
                            asistencia,
                            evaluacion["promedio"],
                            evaluacion["recuperacion"],
                            evaluacion["nota_final"],
                            evaluacion["resultado"],
                            evaluacion["aprobado"],
                        ),
                    )
                    conn.commit()
                finally:
                    conn.close()

                flash(f"Guardado: {nombre} -> {evaluacion['resultado']}", "success")
                return redirect(url_for("index"))

        except ValueError as exc:
            flash(str(exc), "danger")
        except Exception as exc:
            flash(f"Error al conectar o guardar en Turso: {exc}", "danger")

    estudiantes, resumen = obtener_estudiantes_y_resumen()
    return render_template(
        "index.html",
        estudiantes=estudiantes,
        resumen=resumen,
        form_data=form_data,
        pedir_recuperacion=pedir_recuperacion,
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
