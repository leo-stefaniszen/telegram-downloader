# main_gui.py
#!/usr/bin/env python3
"""
GUI para Telegram Downloader PRO
Archivo único: reemplazar main_gui.py existente por este.
"""

import sys
import subprocess
import time
import os
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget,
    QVBoxLayout, QPushButton, QTableWidget,
    QTableWidgetItem, QInputDialog, QHBoxLayout,
    QMessageBox, QProgressBar, QAbstractItemView,
    QHeaderView, QLabel
)
from PySide6.QtCore import QTimer

from shared.database import get_db

PY = sys.executable  # intérprete actual


class App(QMainWindow):

    def __init__(self):
        super().__init__()

        self.db = get_db()
        self.last_sizes = {}   # message_id -> last downloaded bytes (para velocidad)
        self.last_time = time.time()

        self.setWindowTitle("Telegram Downloader")
        self.resize(1150, 700)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        # --- Encabezado con estadísticas globales ---
        header_layout = QHBoxLayout()
        self.global_label = QLabel("Jobs: 0  •  Descargas activas: 0")
        header_layout.addWidget(self.global_label)
        header_layout.addStretch()
        layout.addLayout(header_layout)

        # --- Jobs table ---
        self.jobs = QTableWidget()
        self.jobs.setColumnCount(4)
        self.jobs.setHorizontalHeaderLabels(["Nombre", "Estado", "Progreso", "Archivos (done/total)"])
        self.jobs.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.jobs.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.jobs.setSelectionMode(QAbstractItemView.SingleSelection)
        self.jobs.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.jobs)

        # --- Panel de archivos (para el job seleccionado) ---
        files_header_layout = QHBoxLayout()
        self.files_count_label = QLabel("Archivos: 0 / 0")
        files_header_layout.addWidget(self.files_count_label)
        files_header_layout.addStretch()
        layout.addLayout(files_header_layout)

        self.files = QTableWidget()
        self.files.setColumnCount(5)
        self.files.setHorizontalHeaderLabels(["message_id", "Archivo", "Estado", "%", "Velocidad (MB/s)"])
        self.files.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.files.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.files.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.files, stretch=1)

        # --- Botonera ---
        btn_layout = QHBoxLayout()

        add_btn = QPushButton("➕ Agregar")
        add_btn.clicked.connect(self.add_job)

        delete_btn = QPushButton("🗑 Eliminar")
        delete_btn.clicked.connect(self.delete_job)

        open_btn = QPushButton("📂 Abrir carpeta")
        open_btn.clicked.connect(self.open_folder)

        pause_btn = QPushButton("⏯ Pausar / Reanudar")
        pause_btn.clicked.connect(self.toggle_pause_job)

        retry_btn = QPushButton("🔁 Reintentar errores")
        retry_btn.clicked.connect(self.retry_errors)

        btn_layout.addWidget(add_btn)
        btn_layout.addWidget(delete_btn)
        btn_layout.addWidget(open_btn)
        btn_layout.addWidget(pause_btn)
        btn_layout.addWidget(retry_btn)
        btn_layout.addStretch()

        layout.addLayout(btn_layout)

        # Eventos
        self.jobs.itemSelectionChanged.connect(self.load_files)

        # lanzar worker en background si es necesario
        self._ensure_worker_running()

        # temporizador de refresco
        self.timer = QTimer()
        self.timer.timeout.connect(self.refresh)
        self.timer.start(700)

        # refresco inicial
        self.refresh()

    # ---------------- utilities ----------------

    def _ensure_worker_running(self):
        """Lanza worker_service.py como proceso en background si no parece estar corriendo.
        Heurística simple: si no existe worker_service.py -> avisar.
        """
        worker_script = Path("worker_service.py")
        if not worker_script.exists():
            QMessageBox.critical(self, "Error", "No se encontró worker_service.py en el directorio del proyecto.")
            return

        # Intento simple: lanzar el worker con el mismo intérprete.
        try:
            # Windows: evitar que aparezca una consola nueva (DETACHED_PROCESS)
            if os.name == "nt":
                subprocess.Popen([PY, str(worker_script)], creationflags=0x00000008)
            else:
                subprocess.Popen([PY, str(worker_script)])
        except Exception as e:
            print("No pude lanzar worker:", e)

    def _selected_job_row(self):
        return self.jobs.currentRow()

    def _selected_job_id(self):
        row = self._selected_job_row()
        if row < 0:
            return None
        jobs = self.db.execute("SELECT * FROM jobs ORDER BY id").fetchall()
        if row >= len(jobs):
            return None
        return jobs[row][0]

    # ---------------- acciones UI ----------------

    def add_job(self):
        link, ok = QInputDialog.getText(self, "Agregar job", "Pegá link (Copy Message Link):")
        if not ok or not link.strip():
            return

        name, ok = QInputDialog.getText(self, "Nombre", "Nombre carpeta (ej: canal_xyz):")
        if not ok or not name.strip():
            return

        folder = f"downloads/{name}"
        Path(folder).mkdir(parents=True, exist_ok=True)

        # insertar job: status 'queued' por defecto
        self.db.execute("INSERT INTO jobs (name,link,folder,status,progress,last_message_id) VALUES (?,?,?,?,?,?)",
                        (name, link, folder, "queued", 0, 0))
        self.db.commit()
        self.refresh()

    def delete_job(self):
        row = self._selected_job_row()
        if row < 0:
            return

        confirm = QMessageBox.question(self, "Eliminar", "¿Eliminar este job y sus archivos?")
        if confirm != QMessageBox.Yes:
            return

        jobs = self.db.execute("SELECT * FROM jobs ORDER BY id").fetchall()
        job_id = jobs[row][0]
        self.db.execute("DELETE FROM jobs WHERE id=?", (job_id,))
        self.db.execute("DELETE FROM files WHERE job_id=?", (job_id,))
        self.db.commit()
        self.refresh()

    def open_folder(self):
        row = self._selected_job_row()
        if row < 0:
            return

        jobs = self.db.execute("SELECT * FROM jobs ORDER BY id").fetchall()
        folder = jobs[row][3]

        p = Path(folder)
        if not p.exists():
            create = QMessageBox.question(self, "Carpeta no existe",
                                          f"La carpeta {folder} no existe. ¿Crear ahora?")
            if create != QMessageBox.Yes:
                return
            try:
                p.mkdir(parents=True, exist_ok=True)
            except Exception as e:
                QMessageBox.critical(self, "Error", f"No pude crear la carpeta:\n{e}")
                return

        try:
            os.startfile(str(p))
        except Exception as e:
            QMessageBox.critical(self, "Error al abrir carpeta", str(e))

    def toggle_pause_job(self):
        """Alterna entre 'paused' y 'queued' para el job seleccionado.
        Nota: el worker debe respetar status='paused' (si no, modificar worker_service.py).
        """
        row = self._selected_job_row()
        if row < 0:
            return

        jobs = self.db.execute("SELECT * FROM jobs ORDER BY id").fetchall()
        job = jobs[row]
        job_id = job[0]
        status = job[4]

        if status == "paused":
            new = "queued"
        else:
            new = "paused"

        self.db.execute("UPDATE jobs SET status=? WHERE id=?", (new, job_id))
        self.db.commit()
        self.refresh()

    def retry_errors(self):
        """Pone en queued todos los archivos con status 'error' del job seleccionado."""
        row = self._selected_job_row()
        if row < 0:
            return

        jobs = self.db.execute("SELECT * FROM jobs ORDER BY id").fetchall()
        job_id = jobs[row][0]

        self.db.execute("UPDATE files SET status='queued', progress=0, downloaded=0 WHERE job_id=? AND status='error'",
                        (job_id,))
        self.db.execute("UPDATE jobs SET status='queued' WHERE id=?", (job_id,))
        self.db.commit()
        self.refresh()

    # ---------------- refresco y vistas ----------------

    def refresh(self):
        """Refresca la tabla de jobs y la etiqueta global."""
        jobs = self.db.execute("SELECT * FROM jobs ORDER BY id").fetchall()
        total_jobs = len(jobs)
        active_downloads = self.db.execute("SELECT COUNT(*) FROM files WHERE status='downloading'").fetchone()[0] or 0
        self.global_label.setText(f"Jobs: {total_jobs}  •  Descargas activas: {active_downloads}")

        self.jobs.setRowCount(total_jobs)

        for r, j in enumerate(jobs):
            job_id, name, link, folder, status, progress, last_message_id = j

            self.jobs.setItem(r, 0, QTableWidgetItem(str(name)))
            self.jobs.setItem(r, 1, QTableWidgetItem(str(status)))

            bar = QProgressBar()
            bar.setValue(int(progress or 0))
            bar.setFormat(f"{int(progress or 0)}%")
            bar.setTextVisible(True)
            self.jobs.setCellWidget(r, 2, bar)

            # columna archivos: done / total
            total_files = self.db.execute("SELECT COUNT(*) FROM files WHERE job_id=?", (job_id,)).fetchone()[0] or 0
            done_files = self.db.execute("SELECT COUNT(*) FROM files WHERE job_id=? AND status='done'", (job_id,)).fetchone()[0] or 0
            self.jobs.setItem(r, 3, QTableWidgetItem(f"{done_files} / {total_files}"))

        # actualizar vista de archivos del job seleccionado
        self.load_files()

    def load_files(self):
        """Carga y actualiza la lista de archivos del job seleccionado, con velocidad y ETA."""
        row = self._selected_job_row()
        if row < 0:
            # limpiar tabla y etiqueta
            self.files.setRowCount(0)
            self.files_count_label.setText("Archivos: 0 / 0")
            return

        jobs = self.db.execute("SELECT * FROM jobs ORDER BY id").fetchall()
        if row >= len(jobs):
            return
        job_id = jobs[row][0]

        files = self.db.execute("""
            SELECT message_id, filename, status, progress, downloaded, size
            FROM files WHERE job_id=? ORDER BY id
        """, (job_id,)).fetchall()

        total = len(files)
        done = sum(1 for f in files if f[2] == "done")
        self.files_count_label.setText(f"Archivos: {done} / {total}")

        # cálculo de delta time para velocidad
        now = time.time()
        delta_time = max(now - self.last_time, 0.001)

        self.files.setRowCount(total)

        for r, f in enumerate(files):
            message_id, filename, status, pct, downloaded, size = f

            self.files.setItem(r, 0, QTableWidgetItem(str(message_id)))
            self.files.setItem(r, 1, QTableWidgetItem(str(filename)))
            self.files.setItem(r, 2, QTableWidgetItem(str(status)))

            bar = QProgressBar()
            bar.setValue(int(pct or 0))
            bar.setFormat(f"{int(pct or 0)}%")
            bar.setTextVisible(True)
            self.files.setCellWidget(r, 3, bar)

            prev = self.last_sizes.get(message_id, downloaded or 0)
            speed = ((downloaded or 0) - prev) / delta_time  # bytes/sec
            self.last_sizes[message_id] = (downloaded or 0)
            speed_mb = speed / (1024 * 1024)
            speed_text = f"{speed_mb:.2f}"
            # si está done, velocidad 0
            if status == "done" or speed_mb < 0.0001:
                speed_text = "0.00"
            self.files.setItem(r, 4, QTableWidgetItem(speed_text))

        self.last_time = now

    # ---------------- util ----------------

    def closeEvent(self, event):
        """Al cerrar la ventana, no matamos el worker: la idea es que siga en background."""
        confirm = QMessageBox.question(self, "Cerrar", "¿Cerrar la ventana? El worker seguirá ejecutándose en segundo plano.")
        if confirm == QMessageBox.Yes:
            event.accept()
        else:
            event.ignore()


def main():
    app = QApplication(sys.argv)
    w = App()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()