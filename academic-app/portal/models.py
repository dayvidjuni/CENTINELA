"""Modelo relacional del Portal Académico (SQLAlchemy 2.x, MySQL/InnoDB, utf8mb4).

usuarios ─┐                 cursos ─┬─ horarios
          └─ estudiantes ─ matrículas ─ calificaciones
sesiones → usuarios
"""
from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (Boolean, CheckConstraint, Date, DateTime, Enum, ForeignKey, Index,
                        Numeric, SmallInteger, String, Text, Time, UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

TABLE_ARGS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4",
              "mysql_collate": "utf8mb4_0900_ai_ci"}


class Base(DeclarativeBase):
    pass


class Student(Base):
    __tablename__ = "estudiantes"
    __table_args__ = (TABLE_ARGS,)
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(12), unique=True)
    nombres: Mapped[str] = mapped_column(String(80))
    apellidos: Mapped[str] = mapped_column(String(80))
    correo: Mapped[str] = mapped_column(String(120), unique=True)
    programa: Mapped[str] = mapped_column(String(120))
    ciclo: Mapped[int] = mapped_column(SmallInteger)
    anio_ingreso: Mapped[int] = mapped_column(SmallInteger)
    asesor: Mapped[str] = mapped_column(String(120))
    enrollments: Mapped[list["Enrollment"]] = relationship(back_populates="student")


class User(Base):
    __tablename__ = "usuarios"
    __table_args__ = (TABLE_ARGS,)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    rol: Mapped[str] = mapped_column(Enum("estudiante", "administrativo", name="rol_usuario"),
                                     default="estudiante")
    estudiante_id: Mapped[int | None] = mapped_column(ForeignKey("estudiantes.id"), unique=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    ultimo_acceso: Mapped[datetime | None] = mapped_column(DateTime)
    student: Mapped[Student | None] = relationship()


class Course(Base):
    __tablename__ = "cursos"
    __table_args__ = (TABLE_ARGS,)
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(12), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    creditos: Mapped[int] = mapped_column(SmallInteger)
    docente: Mapped[str] = mapped_column(String(120))
    departamento: Mapped[str] = mapped_column(String(120))
    descripcion: Mapped[str] = mapped_column(Text)
    color: Mapped[str] = mapped_column(String(7))
    schedules: Mapped[list["Schedule"]] = relationship(back_populates="course",
                                                       order_by="Schedule.dia")


class Enrollment(Base):
    __tablename__ = "matriculas"
    __table_args__ = (UniqueConstraint("estudiante_id", "curso_id", "periodo"), TABLE_ARGS)
    id: Mapped[int] = mapped_column(primary_key=True)
    estudiante_id: Mapped[int] = mapped_column(ForeignKey("estudiantes.id"))
    curso_id: Mapped[int] = mapped_column(ForeignKey("cursos.id"))
    periodo: Mapped[str] = mapped_column(String(7))
    estado: Mapped[str] = mapped_column(Enum("en curso", "aprobada", "retirada",
                                             name="estado_matricula"), default="en curso")
    seccion: Mapped[str] = mapped_column(String(3))
    student: Mapped[Student] = relationship(back_populates="enrollments")
    course: Mapped[Course] = relationship()
    grades: Mapped[list["Grade"]] = relationship(back_populates="enrollment",
                                                 order_by="Grade.orden")


class Grade(Base):
    """Calificaciones en escala vigesimal (0-20); nota mínima aprobatoria 10.5 (11)."""
    __tablename__ = "calificaciones"
    __table_args__ = (CheckConstraint("nota IS NULL OR (nota >= 0 AND nota <= 20)"),
                      CheckConstraint("peso > 0 AND peso <= 100"), TABLE_ARGS)
    id: Mapped[int] = mapped_column(primary_key=True)
    matricula_id: Mapped[int] = mapped_column(ForeignKey("matriculas.id", ondelete="CASCADE"))
    evaluacion: Mapped[str] = mapped_column(String(60))
    orden: Mapped[int] = mapped_column(SmallInteger)
    peso: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    nota: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    fecha: Mapped[date | None] = mapped_column(Date)
    enrollment: Mapped[Enrollment] = relationship(back_populates="grades")


class Schedule(Base):
    __tablename__ = "horarios"
    __table_args__ = (CheckConstraint("dia BETWEEN 1 AND 6"),
                      CheckConstraint("hora_fin > hora_inicio"), TABLE_ARGS)
    id: Mapped[int] = mapped_column(primary_key=True)
    curso_id: Mapped[int] = mapped_column(ForeignKey("cursos.id", ondelete="CASCADE"))
    dia: Mapped[int] = mapped_column(SmallInteger)          # 1=lunes … 6=sábado
    hora_inicio: Mapped[time] = mapped_column(Time)
    hora_fin: Mapped[time] = mapped_column(Time)
    aula: Mapped[str] = mapped_column(String(40))
    tipo: Mapped[str] = mapped_column(Enum("Teoría", "Práctica", "Laboratorio",
                                           name="tipo_sesion"))
    course: Mapped[Course] = relationship(back_populates="schedules")


class Session(Base):
    """Sesiones de inicio de sesión. Solo se guarda el SHA-256 del token, nunca el token."""
    __tablename__ = "sesiones"
    __table_args__ = (Index("ix_sesiones_expira", "expira_en"), TABLE_ARGS)
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"))
    creada_en: Mapped[datetime] = mapped_column(DateTime)
    ultimo_uso: Mapped[datetime] = mapped_column(DateTime)
    expira_en: Mapped[datetime] = mapped_column(DateTime)
    user: Mapped[User] = relationship()
