"""Lectura incremental de eve.json, tolerante a rotaciones, truncados y registros incompletos.

- Solo se entregan líneas COMPLETAS (terminadas en '\\n'): si Suricata está escribiendo una
  línea, se espera al siguiente ciclo sin avanzar el desplazamiento.
- La posición (inodo, desplazamiento) la persiste el almacén junto con cada alerta, en la
  misma transacción, para reanudar exactamente donde se quedó tras un reinicio.
- Rotación (logrotate renombra eve.json → eve.json.1 y Suricata abre uno nuevo): se termina
  de leer el fichero antiguo y después se pasa al nuevo desde el principio.
- Si al arrancar el inodo guardado ya no es eve.json, se busca en eve.json.1 para terminarlo.
"""
from __future__ import annotations

import os


class EveTailer:
    def __init__(self, path: str, inode: int | None = None, offset: int = 0):
        self.path = path
        self.saved_inode, self.saved_offset = inode, offset
        self.fh = None
        self.inode: int | None = None
        self.offset = 0
        self.stats = {"rotaciones": 0, "truncados": 0, "incompletas_en_espera": 0,
                      "reanudado_desde_rotado": 0}

    # -------------------------------------------------------------- apertura
    def _open(self, path: str, offset: int) -> bool:
        try:
            fh = open(path, "rb")
        except FileNotFoundError:
            return False
        st = os.fstat(fh.fileno())
        if offset > st.st_size:
            offset = 0
        fh.seek(offset)
        if self.fh:
            self.fh.close()
        self.fh, self.inode, self.offset = fh, st.st_ino, offset
        return True

    def _open_initial(self) -> bool:
        try:
            st = os.stat(self.path)
        except FileNotFoundError:
            return False
        if self.saved_inode and self.saved_inode != st.st_ino:
            rotated = self.path + ".1"
            try:
                if os.stat(rotated).st_ino == self.saved_inode:
                    self.stats["reanudado_desde_rotado"] += 1
                    return self._open(rotated, self.saved_offset)
            except FileNotFoundError:
                pass
            return self._open(self.path, 0)        # el antiguo ya no existe: se empieza el actual
        return self._open(self.path, self.saved_offset if self.saved_inode else 0)

    # ---------------------------------------------------------------- lectura
    def poll(self, max_lines: int = 500) -> list[tuple[bytes, int, int]]:
        """Devuelve [(línea, inodo, desplazamiento_tras_la_línea)]."""
        out: list[tuple[bytes, int, int]] = []
        if self.fh is None and not self._open_initial():
            return out
        while len(out) < max_lines:
            line = self.fh.readline()
            if not line:
                break
            if not line.endswith(b"\n"):          # registro incompleto: se reintenta luego
                self.fh.seek(self.offset)
                self.stats["incompletas_en_espera"] += 1
                break
            self.offset += len(line)
            out.append((line, self.inode, self.offset))
        if len(out) < max_lines:
            self._check_rotation()
        return out

    def _check_rotation(self) -> None:
        try:
            st = os.stat(self.path)
        except FileNotFoundError:
            return                                # rotado y aún sin fichero nuevo
        if st.st_ino != self.inode:
            # Terminar el fichero antiguo antes de cambiar (puede quedar algo sin leer)
            rest = self.fh.read()
            if rest.count(b"\n"):
                self.fh.seek(self.offset)
                return                            # quedan líneas: se leerán en el próximo poll
            self.stats["rotaciones"] += 1
            self._open(self.path, 0)
        elif st.st_size < self.offset:            # truncado (copytruncate)
            self.stats["truncados"] += 1
            self._open(self.path, 0)

    def close(self) -> None:
        if self.fh:
            self.fh.close()
            self.fh = None
