"""Administración de la base de datos del portal (usa el usuario de MIGRACIÓN, no el de la app).

  python -m portal.manage init [--reset]   crea el esquema y carga los datos de demostración
  python -m portal.manage check            cuenta filas por tabla
  python -m portal.manage schema-sql       imprime el DDL MySQL generado

Datos 100 % ficticios y reproducibles (semilla fija). Correos en el dominio reservado
.example (RFC 2606). Contraseña de demostración: PORTAL_DEMO_PASSWORD (por defecto Pinoalto2026).
"""
from __future__ import annotations

import os
import random
import sys
from datetime import date, time, timedelta
from decimal import Decimal

from sqlalchemy import create_engine, func, select
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Session as DBSession
from sqlalchemy.schema import CreateTable

from .config import load_settings
from .models import Base, Course, Enrollment, Grade, Schedule, Student, User
from .security import hash_password

PERIODO = "2026-II"
SEED = 20262

STUDENTS = [  # usuario, código, nombres, apellidos, programa, ciclo, ingreso, asesor
    ("ana.quispe", "2023100142", "Ana Lucía", "Quispe Huamán", "Ingeniería de Sistemas", 7, 2023, "Mg. Patricia Valdivia Ríos"),
    ("luis.mamani", "2022100087", "Luis Alberto", "Mamani Torres", "Ingeniería de Sistemas", 9, 2022, "Dr. Raúl Medina Salas"),
    ("carla.rojas", "2024100031", "Carla Valeria", "Rojas Paredes", "Ingeniería de Telecomunicaciones", 5, 2024, "Ing. Jorge Castillo Arce"),
    ("diego.flores", "2023100205", "Diego Andrés", "Flores Céspedes", "Ingeniería de Sistemas", 7, 2023, "Mg. Elena Huerta Campos"),
]

COURSES = [  # código, nombre, créditos, docente, departamento, color, descripción
    ("SIS-701", "Redes de Computadoras II", 4, "Dr. Raúl Medina Salas", "Departamento de Sistemas", "#2f6b4f",
     "Conmutación, enrutamiento dinámico, redes definidas por software y diseño de redes de campus."),
    ("SIS-702", "Seguridad de la Información", 4, "Mg. Patricia Valdivia Ríos", "Departamento de Sistemas", "#8a5a14",
     "Gestión de riesgos, controles defensivos, monitorización de eventos y respuesta a incidentes."),
    ("SIS-703", "Base de Datos II", 4, "Ing. Jorge Castillo Arce", "Departamento de Sistemas", "#5b4b8a",
     "Transacciones, optimización de consultas, seguridad en bases de datos y replicación."),
    ("SIS-704", "Sistemas Operativos", 3, "Mg. Elena Huerta Campos", "Departamento de Sistemas", "#9b3d3d",
     "Procesos, planificación, memoria virtual, sistemas de archivos y virtualización."),
    ("SIS-705", "Ingeniería de Software II", 4, "Dr. Martín Salazar Núñez", "Departamento de Sistemas", "#2d5f7a",
     "Arquitectura de software, pruebas automatizadas, integración continua y calidad."),
    ("MAT-301", "Estadística Aplicada", 3, "Mg. Rosa Delgado Ponce", "Departamento de Ciencias", "#6b6b2a",
     "Inferencia estadística, regresión y análisis de datos experimentales."),
    ("TEL-501", "Comunicaciones Digitales", 4, "Ing. Víctor Paz Olivares", "Departamento de Telecomunicaciones", "#4f5d2f",
     "Modulación digital, codificación de canal y sistemas de transmisión."),
    ("SIS-901", "Gestión de Proyectos de TI", 3, "Mg. Sofía Benavides Lazo", "Departamento de Sistemas", "#7a4a2d",
     "Planificación, costos, riesgos y gobierno de proyectos tecnológicos."),
]

SCHEDULES = {  # código → [(día, inicio, fin, aula, tipo)]
    "SIS-701": [(1, "08:00", "10:00", "Pabellón B-204", "Teoría"), (3, "08:00", "10:00", "Lab. Redes 2", "Laboratorio")],
    "SIS-702": [(2, "10:00", "12:00", "Pabellón B-301", "Teoría"), (4, "10:00", "12:00", "Lab. Seguridad", "Laboratorio")],
    "SIS-703": [(1, "14:00", "16:00", "Pabellón A-105", "Teoría"), (5, "08:00", "10:00", "Lab. Cómputo 3", "Práctica")],
    "SIS-704": [(3, "14:00", "16:00", "Pabellón A-210", "Teoría"), (5, "10:00", "11:00", "Pabellón A-210", "Práctica")],
    "SIS-705": [(2, "16:00", "18:00", "Pabellón C-102", "Teoría"), (4, "16:00", "18:00", "Lab. Cómputo 1", "Laboratorio")],
    "MAT-301": [(2, "08:00", "10:00", "Pabellón D-001", "Teoría"), (6, "09:00", "10:00", "Pabellón D-001", "Práctica")],
    "TEL-501": [(1, "10:00", "12:00", "Pabellón T-110", "Teoría"), (4, "08:00", "10:00", "Lab. Telecom", "Laboratorio")],
    "SIS-901": [(3, "18:00", "20:00", "Pabellón C-203", "Teoría"), (6, "10:00", "12:00", "Pabellón C-203", "Práctica")],
}

ENROLL = {
    "ana.quispe": ["SIS-701", "SIS-702", "SIS-703", "SIS-704", "MAT-301"],
    "luis.mamani": ["SIS-701", "SIS-702", "SIS-705", "SIS-901"],
    "carla.rojas": ["SIS-701", "TEL-501", "MAT-301", "SIS-704"],
    "diego.flores": ["SIS-702", "SIS-703", "SIS-705", "SIS-704", "MAT-301"],
}

EVALUATIONS = [  # nombre, peso, fecha (None = pendiente)
    ("Práctica calificada 1", Decimal("15"), date(2026, 9, 11)),
    ("Práctica calificada 2", Decimal("15"), date(2026, 10, 9)),
    ("Examen parcial", Decimal("25"), date(2026, 10, 23)),
    ("Proyecto de laboratorio", Decimal("20"), date(2026, 12, 4)),
    ("Examen final", Decimal("25"), None),
]


def _t(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def admin_engine():
    s = load_settings(prefix="PORTAL_ADMIN_")
    return create_engine(s.db_url, pool_pre_ping=True)


def seed(db: DBSession) -> None:
    rng = random.Random(SEED)
    demo_pw = os.environ.get("PORTAL_DEMO_PASSWORD", "Pinoalto2026")
    courses = {}
    for code, name, cr, doc, dept, color, desc in COURSES:
        c = Course(codigo=code, nombre=name, creditos=cr, docente=doc, departamento=dept,
                   color=color, descripcion=desc)
        c.schedules = [Schedule(dia=d, hora_inicio=_t(a), hora_fin=_t(b), aula=room, tipo=k)
                       for d, a, b, room, k in SCHEDULES[code]]
        courses[code] = c
        db.add(c)
    for user, code, nom, ape, prog, ciclo, anio, asesor in STUDENTS:
        st = Student(codigo=code, nombres=nom, apellidos=ape, programa=prog, ciclo=ciclo,
                     anio_ingreso=anio, asesor=asesor,
                     correo=f"{user}@estudiantes.pinoalto.edu.example")
        db.add(st)
        db.add(User(usuario=user, password_hash=hash_password(demo_pw), rol="estudiante",
                    student=st, activo=True))
        nivel = rng.uniform(12.5, 17.5)        # rendimiento base del estudiante
        for i, cc in enumerate(ENROLL[user]):
            e = Enrollment(student=st, course=courses[cc], periodo=PERIODO,
                           estado="en curso", seccion="A" if i % 2 == 0 else "B")
            for orden, (ev, peso, fecha) in enumerate(EVALUATIONS, start=1):
                nota = None
                if fecha is not None:
                    nota = Decimal(str(round(min(20, max(6, rng.gauss(nivel, 2.2))), 1)))
                e.grades.append(Grade(evaluacion=ev, orden=orden, peso=peso, nota=nota,
                                      fecha=fecha))
            db.add(e)
    db.add(User(usuario="admin.portal", password_hash=hash_password(demo_pw),
                rol="administrativo", activo=True))


def cmd_init(reset: bool) -> None:
    eng = admin_engine()
    if reset:
        Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    with DBSession(eng) as db:
        if db.scalar(select(func.count()).select_from(User)):
            print("Datos ya presentes: no se vuelven a cargar (use --reset para regenerarlos)")
        else:
            seed(db)
            db.commit()
            print("Datos de demostración cargados")
    cmd_check()


def cmd_check() -> None:
    eng = admin_engine()
    with DBSession(eng) as db:
        for model in (User, Student, Course, Enrollment, Grade, Schedule):
            n = db.scalar(select(func.count()).select_from(model))
            print(f"{model.__tablename__:15s} {n}")


def cmd_schema_sql() -> None:
    for table in Base.metadata.sorted_tables:
        print(str(CreateTable(table).compile(dialect=mysql.dialect())).strip() + ";\n")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["init"]:
        cmd_init("--reset" in args)
    elif args[:1] == ["check"]:
        cmd_check()
    elif args[:1] == ["schema-sql"]:
        cmd_schema_sql()
    else:
        print(__doc__)
        sys.exit(2)
