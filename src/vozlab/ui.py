from __future__ import annotations

from dataclasses import replace
import io
import math
from pathlib import Path
import struct
import tempfile
import wave

from PySide6.QtCore import Qt, QThread, Signal, QUrl, QPointF, QRectF, QTimer, QEvent
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap, QPen, QPolygonF
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFrame, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QListView, QMainWindow, QMessageBox, QProgressBar, QPushButton,
    QSlider, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget, QSizePolicy, QAbstractSpinBox, QTextEdit, QPlainTextEdit,
)

from .audio import convert_audio, boost_audio, DEFAULT_GAIN_DB
from .device_state import (
    DEFAULT_CONSUMABLES,
    DEFAULT_ROBOT_SETTINGS,
    demo_robot_state,
    execute_robot_command,
    read_state,
    set_volume,
)
from .display_protocol import DisplayMapFrame, demo_map_frame, nav_mode_description
from .service_info import inspect_services
from .session import last_connection, save_connection, forget_connection
from .demo import DemoRemote
from .discovery import local_networks, scan_networks, preferred_candidate
from .models import Snapshot, Sound, VozLabError, digest, inspect_wav
from .packs import VoicePack, read_pack, write_pack
from .pack_library import voicepacks_directory, index_voicepacks
from .profiles import PROFILES
from .catalogues import adapt_voicepack, matching_targets
from .sound_order import CATEGORIES, is_frequent_sound, sound_category, sound_order, ordered_pack
from .remote import ConnectionOptions, SSHRemote, TrustRequired
from .service import Library
from .storage import Store, atomic_bytes
from .theme import stylesheet, set_palette
from .updater import (
    APP_VERSION,
    UpdateInfo,
    can_self_update,
    check_for_updates,
    download_and_stage_update,
    launch_windows_updater,
)


def _extract_waveform(data: bytes | None, bars: int = 56) -> tuple[list[float], str]:
    """Decode 16-bit PCM WAV bytes into normalized peak bars and a telemetry summary."""
    if not data:
        return [0.08] * bars, "SIN SEÑAL"
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            rate = wav.getframerate()
            channels = wav.getnchannels()
            width = wav.getsampwidth()
            frames = wav.getnframes()
            raw = wav.readframes(frames)
        if width != 2 or not raw:
            return [0.15] * bars, f"{rate} Hz"
        count = len(raw) // 2
        samples = struct.unpack(f"<{count}h", raw[: count * 2])
        if channels > 1:
            samples = samples[::channels]
        if not samples:
            return [0.08] * bars, f"{rate / 1000:.1f} kHz · 0.0 s"
        peak_raw = max(abs(s) for s in samples) or 1
        db = 20.0 * math.log10(max(peak_raw / 32768.0, 1e-4))
        step = max(1, len(samples) // bars)
        peaks = []
        for i in range(bars):
            chunk = samples[i * step : (i + 1) * step]
            if not chunk:
                peaks.append(0.08)
            else:
                local_max = max(abs(s) for s in chunk) / peak_raw
                peaks.append(max(0.08, min(1.0, math.pow(local_max, 0.85))))
        # If synthetic constant-amplitude test tone is detected, modulate envelope visually
        if len(peaks) > 6 and (max(peaks[2:-2]) - min(peaks[2:-2])) < 0.06:
            seed = sum(raw[:64]) % 17
            shaped = []
            for i in range(bars):
                t = i / max(1, bars - 1)
                window = math.pow(math.sin(math.pi * t), 0.55)
                syllable = 0.28 + 0.72 * abs(math.sin((t * 3.5 + seed * 0.17) * math.pi)) * (0.55 + 0.45 * abs(math.cos((t * 8.0 + seed) * math.pi)))
                shaped.append(max(0.10, min(0.95, window * syllable)))
            peaks = shaped
        duration = len(samples) / max(rate, 1)
        ch_label = "MONO" if channels == 1 else f"{channels}CH"
        return peaks, f"PK {db:+.1f} dB · {rate / 1000:.1f}k · {ch_label} · {duration:.1f}s"
    except Exception:
        return [0.12] * bars, "AUDIO RAW"


def vector_icon(kind: str, color: str = "#E5E7EB") -> QIcon:
    """Render crisp, font-independent 16x16 vector icons with QPainter."""
    pix = QPixmap(16, 16)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = QColor(color)
    pen = QPen(c, 1.55, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if kind == "play":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawPolygon(QPolygonF([QPointF(4.0, 2.8), QPointF(13.0, 8.0), QPointF(4.0, 13.2)]))
    elif kind == "stop":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(3.5, 3.5, 9.0, 9.0), 1.8, 1.8)
    elif kind == "speaker":
        p.setBrush(c)
        p.drawPolygon(QPolygonF([QPointF(2.5, 6.2), QPointF(5.5, 6.2), QPointF(9.0, 3.2), QPointF(9.0, 12.8), QPointF(5.5, 9.8), QPointF(2.5, 9.8)]))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(7.5, 4.5, 5.0, 7.0), -60 * 16, 120 * 16)
    elif kind == "pack":
        p.drawRoundedRect(QRectF(2.5, 3.5, 11.0, 9.5), 2.0, 2.0)
        p.drawLine(QPointF(2.5, 6.8), QPointF(13.5, 6.8))
        p.drawLine(QPointF(8.0, 3.5), QPointF(8.0, 6.8))
    elif kind == "radar":
        p.drawEllipse(QPointF(8.0, 8.0), 5.5, 5.5)
        p.drawEllipse(QPointF(8.0, 8.0), 2.2, 2.2)
    elif kind == "map":
        p.drawPolygon(QPolygonF([QPointF(2.2, 4.0), QPointF(6.0, 2.6), QPointF(10.0, 4.2), QPointF(13.8, 2.8),
                                 QPointF(13.8, 12.0), QPointF(10.0, 13.4), QPointF(6.0, 11.8), QPointF(2.2, 13.2)]))
        p.drawLine(QPointF(6.0, 2.6), QPointF(6.0, 11.8))
        p.drawLine(QPointF(10.0, 4.2), QPointF(10.0, 13.4))
    elif kind == "wrench":
        p.drawEllipse(QPointF(8.0, 8.0), 2.6, 2.6)
        p.drawEllipse(QPointF(8.0, 8.0), 5.6, 5.6)
        p.drawLine(QPointF(8.0, 1.4), QPointF(8.0, 3.0))
        p.drawLine(QPointF(8.0, 13.0), QPointF(8.0, 14.6))
        p.drawLine(QPointF(1.4, 8.0), QPointF(3.0, 8.0))
        p.drawLine(QPointF(13.0, 8.0), QPointF(14.6, 8.0))
    elif kind == "mic":
        p.drawLine(QPointF(3.0, 8.0), QPointF(3.0, 8.0))
        p.drawLine(QPointF(5.5, 5.2), QPointF(5.5, 10.8))
        p.drawLine(QPointF(8.0, 2.8), QPointF(8.0, 13.2))
        p.drawLine(QPointF(10.5, 5.2), QPointF(10.5, 10.8))
        p.drawLine(QPointF(13.0, 7.0), QPointF(13.0, 9.0))
    elif kind == "sliders":
        p.drawLine(QPointF(2.5, 4.5), QPointF(13.5, 4.5))
        p.drawLine(QPointF(2.5, 8.0), QPointF(13.5, 8.0))
        p.drawLine(QPointF(2.5, 11.5), QPointF(13.5, 11.5))
        p.setBrush(c)
        p.drawEllipse(QPointF(6.0, 4.5), 1.6, 1.6)
        p.drawEllipse(QPointF(10.5, 8.0), 1.6, 1.6)
        p.drawEllipse(QPointF(5.0, 11.5), 1.6, 1.6)
    elif kind == "home":
        p.drawPolyline(QPolygonF([QPointF(2.5, 7.8), QPointF(8.0, 2.6), QPointF(13.5, 7.8)]))
        p.drawPolyline(QPolygonF([QPointF(4.2, 6.8), QPointF(4.2, 13.2), QPointF(11.8, 13.2), QPointF(11.8, 6.8)]))
    elif kind == "help":
        p.drawEllipse(QPointF(8.0, 8.0), 5.8, 5.8)
        p.drawArc(QRectF(6.2, 4.8, 3.6, 3.4), -30 * 16, 210 * 16)
        p.drawPoint(QPointF(8.0, 11.3))
    elif kind == "plus":
        p.drawLine(QPointF(8.0, 3.2), QPointF(8.0, 12.8))
        p.drawLine(QPointF(3.2, 8.0), QPointF(12.8, 8.0))
    elif kind == "up":
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(c)
        p.drawPolygon(QPolygonF([QPointF(8.0, 3.2), QPointF(13.2, 11.8), QPointF(2.8, 11.8)]))
    elif kind == "down":
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(c)
        p.drawPolygon(QPolygonF([QPointF(2.8, 4.2), QPointF(13.2, 4.2), QPointF(8.0, 12.8)]))
    elif kind == "left":
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(c)
        p.drawPolygon(QPolygonF([QPointF(3.2, 8.0), QPointF(11.8, 2.8), QPointF(11.8, 13.2)]))
    elif kind == "right":
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(c)
        p.drawPolygon(QPolygonF([QPointF(12.8, 8.0), QPointF(4.2, 2.8), QPointF(4.2, 13.2)]))
    p.end()
    return QIcon(pix)


class StudioCheckBox(QCheckBox):
    """Custom checkbox that paints a crisp vector checkmark over the indicator."""
    def paintEvent(self, event):
        super().paintEvent(event)
        if self.isChecked():
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor("#FFFFFF"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            y_mid = self.height() / 2.0
            painter.drawPolyline(QPolygonF([
                QPointF(4.2, y_mid + 0.2),
                QPointF(7.2, y_mid + 3.2),
                QPointF(12.8, y_mid - 2.8),
            ]))
            painter.end()


class WaveformWidget(QWidget):
    """Hardware-inspired PCM oscilloscope with A/B mode and live playhead."""
    clicked = Signal()

    def __init__(self, height: int = 48, parent=None):
        super().__init__(parent)
        self.setFixedHeight(height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.peaks = [0.08] * 56
        self.meta = "SIN AUDIO"
        self.mode_label = "ACTUAL EN ROBOT"
        self.is_pending = False
        self.progress = 0.0
        self.theme = "dark"

    def set_audio(self, data: bytes | None, *, pending: bool = False, label_text: str = ""):
        self.peaks, self.meta = _extract_waveform(data, 56)
        self.is_pending = pending
        self.mode_label = label_text or ("NUEVO AUDIO · LISTO" if pending else "ACTUAL EN ROBOT")
        self.progress = 0.0
        self.update()

    def set_progress(self, ratio: float):
        self.progress = max(0.0, min(1.0, ratio))
        self.update()

    def set_theme(self, theme: str):
        self.theme = theme
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        dark = self.theme != "light"

        bg = QColor("#111318" if dark else "#F5F6F8")
        border = QColor("#262A33" if dark else "#E5E7EB")
        grid = QColor("#1D2028" if dark else "#E5E7EB")
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(bg)
        painter.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 6.0, 6.0)

        # Subtle oscilloscope gridlines
        painter.setPen(QPen(grid, 1.0, Qt.PenStyle.DotLine))
        mid_y = h * 0.58
        painter.drawLine(8, int(mid_y), w - 8, int(mid_y))

        # Top telemetry header inside oscilloscope
        font = QFont("Consolas", 8)
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        accent = QColor("#38BDF8" if self.is_pending else ("#2DD4BF" if dark else "#0F766E"))
        painter.setPen(accent)
        painter.drawText(QRectF(8, 3, w * 0.52, 13), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.mode_label)

        meta_color = QColor("#94A3B8" if dark else "#64748B")
        painter.setPen(meta_color)
        painter.drawText(QRectF(w * 0.38, 3, w * 0.62 - 8, 13), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.meta)

        # Draw symmetric acoustic bars
        top_pad = 17.0
        bot_pad = 5.0
        avail_h = max(10.0, h - top_pad - bot_pad)
        center_y = top_pad + avail_h / 2.0
        left_x = 8.0
        avail_w = max(20.0, w - 16.0)
        n = len(self.peaks)
        step_x = avail_w / n
        bar_w = max(2.0, step_x * 0.62)

        active_color = QColor("#3B82F6" if self.is_pending else ("#2DD4BF" if dark else "#0D9488"))
        idle_color = QColor("#1E3A8A" if (self.is_pending and dark) else
                            "#93C5FD" if (self.is_pending and not dark) else
                            "#26354D" if dark else "#CBD5E1")
        played_idx = int(self.progress * n) if self.progress > 0.001 else -1

        painter.setPen(Qt.PenStyle.NoPen)
        for i, peak in enumerate(self.peaks):
            bar_h = max(3.0, peak * avail_h)
            x = left_x + i * step_x
            y = center_y - bar_h / 2.0
            if played_idx >= 0:
                painter.setBrush(active_color if i <= played_idx else idle_color)
            else:
                painter.setBrush(active_color if self.is_pending else (QColor("#38BDF8") if dark else QColor("#2563EB")))
            painter.drawRoundedRect(QRectF(x, y, bar_w, bar_h), 1.2, 1.2)

        if 0.001 < self.progress < 0.999:
            px = left_x + self.progress * avail_w
            painter.setPen(QPen(QColor("#FFFFFF" if dark else "#0F172A"), 1.5))
            painter.drawLine(QPointF(px, top_pad - 1), QPointF(px, h - bot_pad + 1))
        painter.end()


ROOM_PALETTE_DARK = {
    5: ("#142924", "#34D399", "Living"),
    6: ("#172338", "#60A5FA", "Cocina"),
    7: ("#1F242D", "#9CA3AF", "Pasillo"),
    8: ("#241E33", "#A78BFA", "Dormitorio"),
    9: ("#2A2417", "#FBBF24", "Estudio"),
}

ROOM_PALETTE_LIGHT = {
    5: ("#D1FAE5", "#059669", "Living"),
    6: ("#DBEAFE", "#2563EB", "Cocina"),
    7: ("#E5E7EB", "#4B5563", "Pasillo"),
    8: ("#EDE9FE", "#7C3AED", "Dormitorio"),
    9: ("#FEF3C7", "#D97706", "Estudio"),
}


class ConsumableGauge(QWidget):
    """Hardware life-expectancy bar gauge with percentage telemetry."""
    def __init__(self, pct: float = 90.0, parent=None):
        super().__init__(parent)
        self.pct = max(0.0, min(100.0, float(pct)))
        self.theme = "dark"
        self.setFixedHeight(16)

    def set_value(self, pct: float):
        self.pct = max(0.0, min(100.0, float(pct)))
        self.update()

    def set_theme(self, theme: str):
        self.theme = theme
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        dark = self.theme != "light"
        track = QColor("#0F172A" if dark else "#F1F5F9")
        border = QColor("#334155" if dark else "#CBD5E1")
        p.setPen(QPen(border, 1.0))
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0.5, 2.0, w - 1.0, h - 4.0), 4.0, 4.0)

        if self.pct >= 50:
            fill = QColor("#2DD4BF" if dark else "#0D9488")
        elif self.pct >= 20:
            fill = QColor("#FBBF24" if dark else "#D97706")
        else:
            fill = QColor("#F43F5E" if dark else "#E11D48")

        seg_count = 20
        avail_w = w - 6.0
        step = avail_w / seg_count
        seg_w = max(2.0, step - 2.0)
        active_segs = int(round((self.pct / 100.0) * seg_count))
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(seg_count):
            p.setBrush(fill if i < active_segs else QColor("#1E293B" if dark else "#E2E8F0"))
            p.drawRoundedRect(QRectF(3.0 + i * step, 4.5, seg_w, h - 9.0), 1.5, 1.5)
        p.end()


class LidarMapWidget(QWidget):
    """Interactive 2D LiDAR & SLAM Radar Canvas with Click-to-Go target selection."""
    target_selected = Signal(int, int, int, int)  # x_rel, y_rel, x_abs, y_abs

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(380, 320)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.frame: DisplayMapFrame | None = demo_map_frame()
        self.theme = "dark"
        self.show_rooms = True
        self.show_route = True
        self.show_carpets = True
        self.show_grid = True
        self.zoom = 1.0
        self.target_rel: tuple[int, int] | None = None
        self._map_rect = QRectF(0, 0, 1, 1)

    def set_map_frame(self, frame: DisplayMapFrame | None):
        self.frame = frame
        self.update()

    def set_theme(self, theme: str):
        self.theme = theme
        self.update()

    def set_zoom(self, delta: float):
        self.zoom = max(0.75, min(2.5, round(self.zoom + delta, 2)))
        self.update()

    def reset_view(self):
        self.zoom = 1.0
        self.target_rel = None
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.frame and self.frame.width > 0 and self.frame.height > 0:
            pos = event.position()
            if self._map_rect.contains(pos):
                gx = int((pos.x() - self._map_rect.left()) / max(1e-5, self._map_rect.width()) * self.frame.width)
                gy = int((pos.y() - self._map_rect.top()) / max(1e-5, self._map_rect.height()) * self.frame.height)
                gx = max(0, min(self.frame.width - 1, gx))
                gy = max(0, min(self.frame.height - 1, gy))
                self.target_rel = (gx, gy)
                self.target_selected.emit(gx, gy, self.frame.x_min + gx, self.frame.y_min + gy)
                self.update()
        super().mousePressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        dark = self.theme != "light"

        bg = QColor("#111318" if dark else "#F5F6F8")
        border = QColor("#262A33" if dark else "#E5E7EB")
        p.setPen(QPen(border, 1.0))
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 10.0, 10.0)

        # Subtle background grid
        if self.show_grid:
            grid_pen = QPen(QColor("#181B22" if dark else "#E8EAEE"), 1.0)
            p.setPen(grid_pen)
            step = 28
            for x in range(step, int(w), step):
                p.drawLine(x, 1, x, int(h) - 1)
            for y in range(step, int(h), step):
                p.drawLine(1, y, int(w) - 1, y)

        mf = self.frame
        if not mf or mf.width <= 0 or mf.height <= 0:
            p.setPen(QColor("#9CA3AF" if dark else "#6B7280"))
            p.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "Esperando mapa del robot…")
            p.end()
            return

        pad_top, pad_bot, pad_x = 34.0, 28.0, 22.0
        avail_w = max(40.0, w - 2 * pad_x)
        avail_h = max(40.0, h - pad_top - pad_bot)
        scale = min(avail_w / mf.width, avail_h / mf.height) * self.zoom
        draw_w = mf.width * scale
        draw_h = mf.height * scale
        ox = pad_x + (avail_w - draw_w) / 2.0
        oy = pad_top + (avail_h - draw_h) / 2.0
        self._map_rect = QRectF(ox, oy, draw_w, draw_h)

        p.save()
        p.setClipRect(QRectF(2.0, 26.0, w - 4.0, h - 50.0))

        palette = ROOM_PALETTE_DARK if dark else ROOM_PALETTE_LIGHT
        default_floor = QColor("#182538" if dark else "#CBD5E1")
        wall_color = QColor("#E2E8F0" if dark else "#1E293B")
        carpet_color = QColor(56, 189, 248, 52) if dark else QColor(37, 99, 235, 42)

        beauty = mf.beauty_grid
        hit = mf.hit_grid
        carpet = mf.carpet_grid
        mw, mh = mf.width, mf.height

        # Fast horizontal run-length scanline rendering for rooms, floor & walls
        p.setPen(Qt.PenStyle.NoPen)
        room_centers: dict[int, list[float]] = {}
        if beauty and len(beauty) >= mw * mh:
            for y in range(mh):
                row_off = y * mw
                ry = oy + y * scale
                ch = max(1.2, scale + 0.45)
                x = 0
                while x < mw:
                    val = beauty[row_off + x]
                    run = 1
                    while x + run < mw and beauty[row_off + x + run] == val:
                        run += 1
                    if val != 0:
                        if val == 1:
                            p.setBrush(wall_color)
                        elif val >= 5 and self.show_rooms:
                            fill_hex = palette.get(val, ("#1E293B" if dark else "#E0F2FE", "#38BDF8", f"AMB {val - 4}"))[0]
                            p.setBrush(QColor(fill_hex))
                            acc = room_centers.setdefault(val, [0.0, 0.0, 0.0])
                            acc[0] += (x + run / 2.0) * run
                            acc[1] += y * run
                            acc[2] += run
                        else:
                            p.setBrush(default_floor)
                        p.drawRect(QRectF(ox + x * scale, ry, run * scale + 0.45, ch))
                    elif hit and len(hit) >= mw * mh and hit[row_off + x] != 0:
                        hval = hit[row_off + x]
                        p.setBrush(wall_color if hval == 4 else default_floor)
                        p.drawRect(QRectF(ox + x * scale, ry, run * scale + 0.45, ch))
                    x += run
        elif hit and len(hit) >= mw * mh:
            for y in range(mh):
                row_off = y * mw
                ry = oy + y * scale
                ch = max(1.2, scale + 0.45)
                x = 0
                while x < mw:
                    val = hit[row_off + x]
                    run = 1
                    while x + run < mw and hit[row_off + x + run] == val:
                        run += 1
                    if val != 0:
                        p.setBrush(wall_color if val == 4 else default_floor)
                        p.drawRect(QRectF(ox + x * scale, ry, run * scale + 0.45, ch))
                    x += run

        # Carpet ultrasonic overlay
        if self.show_carpets and carpet and len(carpet) >= mw * mh:
            p.setBrush(carpet_color)
            for y in range(0, mh, 2):
                row_off = y * mw
                for x in range(0, mw, 2):
                    if carpet[row_off + x]:
                        p.drawRect(QRectF(ox + x * scale, oy + y * scale, scale * 1.5, scale * 1.5))

        # Room labels
        if self.show_rooms and room_centers:
            tag_font = QFont("Consolas", 8, QFont.Weight.Bold)
            p.setFont(tag_font)
            for rid, (sx, sy, cnt) in room_centers.items():
                if cnt < 45:
                    continue
                cx = ox + (sx / cnt) * scale
                cy = oy + (sy / cnt) * scale
                _, stroke_hex, rname = palette.get(rid, ("#1E293B", "#38BDF8", f"AMB 0{rid - 4}"))
                pill = QRectF(cx - 56, cy - 8, 112, 16)
                p.setPen(QPen(QColor(stroke_hex), 1.0))
                p.setBrush(QColor(15, 23, 42, 220) if dark else QColor(255, 255, 255, 235))
                p.drawRoundedRect(pill, 4.0, 4.0)
                p.drawText(pill, Qt.AlignmentFlag.AlignCenter, rname)

        # Cleaning route trajectory
        if self.show_route and len(mf.route_points) >= 2:
            poly = QPolygonF([QPointF(ox + rx * scale, oy + ry * scale) for rx, ry in mf.route_points])
            glow_pen = QPen(QColor(56, 189, 248, 60 if dark else 75), max(2.6, scale * 0.95), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(glow_pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolyline(poly)
            core_pen = QPen(QColor("#F8FAFC" if dark else "#1D4ED8"), max(1.3, scale * 0.42), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(core_pen)
            p.drawPolyline(poly)

        # Dock station beacon
        dock_px = ox + mf.charger_x * scale
        dock_py = oy + mf.charger_y * scale
        p.setPen(QPen(QColor("#2DD4BF" if dark else "#0D9488"), 1.8))
        p.setBrush(QColor("#0F292E" if dark else "#CCFBF1"))
        p.drawRoundedRect(QRectF(dock_px - 7, dock_py - 7, 14, 14), 3.5, 3.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#2DD4BF" if dark else "#0D9488"))
        p.drawEllipse(QPointF(dock_px, dock_py), 3.2, 3.2)

        # Interactive Click-to-Go Target Pin
        if self.target_rel is not None:
            tx = ox + self.target_rel[0] * scale
            ty = oy + self.target_rel[1] * scale
            p.setPen(QPen(QColor("#38BDF8" if dark else "#2563EB"), 1.6, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawLine(QPointF(ox + mf.robot_x * scale, oy + mf.robot_y * scale), QPointF(tx, ty))
            p.setPen(QPen(QColor("#38BDF8" if dark else "#2563EB"), 1.8))
            p.setBrush(QColor(56, 189, 248, 50) if dark else QColor(37, 99, 235, 45))
            p.drawEllipse(QPointF(tx, ty), 9.0, 9.0)
            p.drawLine(QPointF(tx - 12, ty), QPointF(tx + 12, ty))
            p.drawLine(QPointF(tx, ty - 12), QPointF(tx, ty + 12))

        # Robot position + LiDAR heading cone
        rob_px = ox + mf.robot_x * scale
        rob_py = oy + mf.robot_y * scale
        heading_deg = -math.degrees(mf.robot_angle)
        cone_rect = QRectF(rob_px - 22, rob_py - 22, 44, 44)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(56, 189, 248, 68) if dark else QColor(37, 99, 235, 65))
        p.drawPie(cone_rect, int((heading_deg - 28) * 16), int(56 * 16))

        p.setPen(QPen(QColor("#FFFFFF" if dark else "#0F172A"), 2.0))
        p.setBrush(QColor("#2563EB"))
        p.drawEllipse(QPointF(rob_px, rob_py), 7.5, 7.5)
        p.setBrush(QColor("#38BDF8" if dark else "#FFFFFF"))
        p.drawEllipse(QPointF(rob_px, rob_py), 2.6, 2.6)

        p.restore()

        # Top HUD Bar inside Map Canvas (clean human-friendly labels)
        hud_font = QFont("Segoe UI", 8, QFont.Weight.DemiBold)
        p.setFont(hud_font)
        p.setPen(QColor("#9CA3AF" if dark else "#4B5563"))
        area_m2 = round((sum(1 for b in beauty if b >= 2) if beauty else len(mf.route_points) * 4) * 0.0025, 1)
        p.drawText(
            QRectF(14, 7, w * 0.62, 16),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"Mapa en vivo · ~{max(18.5, area_m2):.1f} m² cubiertos",
        )
        p.setPen(QColor("#6B7280" if dark else "#6B7280"))
        p.drawText(
            QRectF(w * 0.55, 7, w * 0.45 - 14, 16),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"Zoom {self.zoom:.1f}×",
        )

        # Bottom Legend & Target HUD
        if self.target_rel is not None:
            tx_abs = mf.x_min + self.target_rel[0]
            ty_abs = mf.y_min + self.target_rel[1]
            p.setPen(QColor("#60A5FA" if dark else "#2563EB"))
            bottom_left = f"Punto marcado ({tx_abs}, {ty_abs}) · Pulsa «Ir al punto» para enviar el robot"
        else:
            p.setPen(QColor("#6B7280" if dark else "#6B7280"))
            bottom_left = "Haz clic en cualquier lugar del mapa para enviar el robot allí"
        p.drawText(QRectF(14, h - 22, w - 28, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, bottom_left)
        p.end()


class ChoiceBox(QComboBox):
    """Use a normal list popup on every platform, without wheel changes on forms."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setView(QListView(self))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMaxVisibleItems(10)
        self.setMinimumContentsLength(20)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)

    def wheelEvent(self, event):
        if self.view().isVisible():
            super().wheelEvent(event)
        else:
            event.ignore()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(self.palette().buttonText().color(), 1.8))
        x, y = self.width() - 16, self.height() / 2
        painter.drawPolyline(QPolygonF([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)]))


def label(text="", name="", wrap=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
    if name:
        widget.setObjectName(name)
    return widget


def button(text, callback=None, kind=""):
    widget = QPushButton(text)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.setAccessibleName(text)
    if callback:
        widget.clicked.connect(callback)
    if kind:
        widget.setObjectName(kind)
    return widget


def card(name="Card", padding=16):
    frame = QFrame()
    frame.setObjectName(name)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(padding, padding, padding, padding)
    layout.setSpacing(10)
    return frame, layout


def table(headers):
    widget = QTableWidget(0, len(headers))
    widget.setHorizontalHeaderLabels(headers)
    widget.verticalHeader().hide()
    widget.setAlternatingRowColors(True)
    widget.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    widget.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    widget.setShowGrid(False)
    widget.verticalHeader().setDefaultSectionSize(38)
    return widget


def app_icon():
    """Render a top-down robotic vacuum & LiDAR radar icon."""
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    # Outer midnight slate squircle frame
    painter.setPen(QPen(QColor("#334155"), 2.0))
    painter.setBrush(QColor("#0F172A"))
    painter.drawRoundedRect(2, 2, 60, 60, 16, 16)
    # LiDAR sweep cone
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(56, 189, 248, 65))
    painter.drawPie(QRectF(8, 8, 48, 48), 35 * 16, 110 * 16)
    # Robot circular chassis
    painter.setPen(QPen(QColor("#38BDF8"), 2.2))
    painter.setBrush(QColor("#1E293B"))
    painter.drawEllipse(QPointF(32, 33), 20, 20)
    # Front bumper arc
    painter.setPen(QPen(QColor("#F8FAFC"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.drawArc(QRectF(15, 16, 34, 34), 40 * 16, 100 * 16)
    # Central LiDAR laser turret (Cobalt Blue & Sky)
    painter.setPen(QPen(QColor("#0F172A"), 2.0))
    painter.setBrush(QColor("#2563EB"))
    painter.drawEllipse(QPointF(32, 35), 7.5, 7.5)
    painter.setBrush(QColor("#E0F2FE"))
    painter.drawEllipse(QPointF(32, 35), 2.5, 2.5)
    painter.end()
    return QIcon(pix)


class Job(QThread):
    success = Signal(object)
    failure = Signal(object)
    progress = Signal(str)

    def __init__(self, function):
        super().__init__()
        self.function = function

    def run(self):
        try:
            result = self.function(self.progress.emit)
            self.success.emit(result)
        except Exception as exc:
            self.failure.emit(exc)


class ImportDialog(QDialog):
    def __init__(self, pack: VoicePack, snapshot: Snapshot, parent=None):
        super().__init__(parent)
        adaptation = adapt_voicepack(pack, snapshot)
        self.pack = pack = ordered_pack(adaptation.pack)
        self.setWindowTitle("Revisar pack · " + pack.name)
        self.resize(920, 580)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(10)
        layout.addWidget(label("REVISIÓN E INSTALACIÓN DE PACK", "Eyebrow"))
        header = QHBoxLayout()
        header.addWidget(label("Importar pack · " + pack.name, "PageTitle"), 1)
        header.addWidget(label("Volumen de salida"))
        self.gain = ChoiceBox()
        for title, db in (("Original (0 dB)", 0), ("Más fuerte · +3 dB", 3), ("Más fuerte · +6 dB", 6), ("Más fuerte · +9 dB", 9), ("Máximo · +12 dB", 12)):
            self.gain.addItem(title, db)
        self.gain.setCurrentIndex(self.gain.findData(DEFAULT_GAIN_DB))
        header.addWidget(self.gain)
        layout.addLayout(header)
        note = "Verifica el destino de cada audio antes de transferirlo por SSH. Puedes omitir los avisos que prefieras conservar."
        if adaptation.notice:
            note = adaptation.notice
        if pack.models and snapshot.device.profile not in pack.models:
            note += " Este pack declara otros modelos: " + ", ".join(pack.models) + "."
        layout.addWidget(label(note, "Muted", True))
        self.grid = table(["Audio del pack", "Destino en tu aspiradora", "Duración"])
        self.grid.verticalHeader().setDefaultSectionSize(44)
        self.grid.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.grid.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.grid.setColumnWidth(2, 95)
        self.grid.setRowCount(len(pack.entries))
        self.targets = []
        writable = sorted((n for n, s in snapshot.sounds.items() if s.info and s.info.format.width == 2), key=sound_order)
        mono = QFont("Consolas", 10)
        for i, entry in enumerate(pack.entries):
            title = entry.label or entry.target
            self.grid.setItem(i, 0, QTableWidgetItem(title))
            self.grid.item(i, 0).setToolTip(entry.target)
            combo = ChoiceBox()
            combo.addItem("Omitir este audio", "")
            for name in writable:
                if snapshot.device.profile == "gadnic-z1300":
                    from .catalogues import z1300_catalogue
                    reference = z1300_catalogue()["sounds"].get(name, {}).get("label", "")
                    combo.addItem(name + (" · " + reference if reference else ""), name)
                else:
                    combo.addItem(name, name)
            index = combo.findData(entry.target)
            if index >= 0:
                combo.setCurrentIndex(index)
            combo.currentIndexChanged.connect(self.update_count)
            self.targets.append(combo)
            self.grid.setCellWidget(i, 1, combo)
            dur_item = QTableWidgetItem(f"{inspect_wav(entry.data).duration:.1f} s")
            dur_item.setFont(mono)
            self.grid.setItem(i, 2, dur_item)
        layout.addWidget(self.grid, 1)
        self.error = label("", "Notice", True)
        layout.addWidget(self.error)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button("Cancelar", self.reject))
        self.apply_button = button("Aplicar", self.accept, "Primary")
        row.addWidget(self.apply_button)
        layout.addLayout(row)
        self.update_count()

    def update_count(self):
        if not hasattr(self, "apply_button"):
            return
        names = [c.currentData() for c in self.targets if c.currentData()]
        duplicate = len(names) != len(set(names))
        self.apply_button.setText(f"Aplicar {len(names)} audio(s)")
        self.apply_button.setEnabled(bool(names) and not duplicate)
        self.error.setText("Dos audios apuntan al mismo archivo. Elige destinos distintos." if duplicate else "Los audios se convertirán automáticamente al formato exacto de cada destino.")

    def selected(self):
        return [(entry, combo.currentData()) for entry, combo in zip(self.pack.entries, self.targets) if combo.currentData()]


class PackBrowserDialog(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.pack = None
        self.busy = False
        self.jobs = []
        self.testing = False
        self.setWindowTitle("Catálogo de Voicepacks")
        self.resize(1080, 660)
        self.setMinimumSize(870, 520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        top_eyebrow = label("CATÁLOGO LOCAL · ARCHIVOS .VOZLAB.ZIP", "Eyebrow")
        layout.addWidget(top_eyebrow)
        heading = QHBoxLayout()
        heading.addWidget(label("Voicepacks listos para usar", "PageTitle"), 1)
        heading.addWidget(label("Nivel de salida"))
        self.gain = ChoiceBox()
        for title, db in (("Original", 0), ("+3 dB", 3), ("+6 dB", 6), ("+9 dB", 9), ("Máximo · +12 dB", 12)):
            self.gain.addItem(title, db)
        self.gain.setCurrentIndex(self.gain.findData(DEFAULT_GAIN_DB))
        heading.addWidget(self.gain)
        self.folder_button = button("Abrir carpeta", self.open_folder)
        self.refresh_button = button("Actualizar", self.reload)
        heading.addWidget(self.folder_button)
        heading.addWidget(self.refresh_button)
        layout.addLayout(heading)

        path = label(str(owner.pack_directory), "MonoPill", True)
        path.setObjectName("PackFolderPath")
        path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(path)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(6)
        left_layout.addWidget(label("PACKS DETECTADOS", "DeckEyebrow"))
        self.listing = QListWidget()
        self.listing.setAccessibleName("Packs de voces disponibles")
        self.listing.setWordWrap(True)
        self.listing.currentRowChanged.connect(self.select_pack)
        left_layout.addWidget(self.listing, 1)
        splitter.addWidget(left_panel)

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)
        self.waveform = WaveformWidget(height=50)
        self.waveform.set_theme(owner.theme)
        self.waveform.clicked.connect(self.listen)
        right_layout.addWidget(self.waveform)

        self.audios = table(["Frase / Evento en el pack", "Archivo destino en el robot"])
        self.audios.setAccessibleName("Audios del voicepack")
        self.audios.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.audios.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.audios.itemSelectionChanged.connect(self.update_controls)
        self.audios.itemDoubleClicked.connect(lambda *_: self.listen())
        right_layout.addWidget(self.audios, 1)
        splitter.addWidget(right_panel)
        splitter.setSizes([280, 760])
        layout.addWidget(splitter, 1)

        self.message = label("Buscando packs…", "Muted", True)
        layout.addWidget(self.message)

        row = QHBoxLayout()
        self.listen_button = button("Escuchar en PC", self.listen)
        self.listen_button.setIcon(vector_icon("play", "#2DD4BF"))
        self.stop_button = button("Detener PC", owner.player.stop)
        self.stop_button.setIcon(vector_icon("stop", "#94A3B8"))
        self.robot_button = button("Probar en robot", self.preview_robot)
        self.robot_button.setIcon(vector_icon("speaker", "#38BDF8"))
        self.load_button = button("Cargar en aspiradora", self.load, "Primary")
        self.close_button = button("Cerrar", self.reject)
        for control in (self.listen_button, self.stop_button, self.robot_button):
            row.addWidget(control)
        row.addStretch()
        row.addWidget(self.load_button)
        row.addWidget(self.close_button)
        layout.addLayout(row)
        self.update_controls()
        self.reload()

    def work(self, text, function, done):
        self.busy = True
        self.message.setText(text)
        self.update_controls()
        job = Job(lambda progress: function())
        self.jobs.append(job)

        def finish(result=None, error=None):
            self.busy = False
            if error is not None:
                self.message.setText(str(error))
            else:
                try:
                    done(result)
                except Exception as exc:
                    self.message.setText(str(exc))
            self.update_controls()

        job.success.connect(lambda result: finish(result))
        job.failure.connect(lambda exc: finish(error=exc))
        job.finished.connect(lambda: self.jobs.remove(job) if job in self.jobs else None)
        job.finished.connect(job.deleteLater)
        job.start()

    def reload(self):
        if self.busy or self.testing:
            return
        self.owner.player.stop()
        self.pack = None
        self.listing.blockSignals(True)
        self.listing.clear()
        self.listing.blockSignals(False)
        self.audios.setRowCount(0)
        self.waveform.set_audio(None, label_text="SIN PACK SELECCIONADO")

        def show(entries):
            self.listing.blockSignals(True)
            for entry in entries:
                note = "No se pudo leer" if entry.error else f"{entry.count} audios incluidos"
                item = QListWidgetItem(entry.name + "\n" + note)
                item.setToolTip(str(entry.path))
                item.setData(Qt.ItemDataRole.UserRole, entry)
                self.listing.addItem(item)
            self.listing.blockSignals(False)
            if entries:
                self.listing.setCurrentRow(0)
            else:
                self.message.setText("No hay packs. Copia archivos .vozlab.zip a esta carpeta y pulsa Actualizar.")

        self.work("Buscando packs…", lambda: index_voicepacks(self.owner.pack_directory), show)

    def select_pack(self, row):
        if self.busy or self.testing or row < 0:
            return
        self.owner.player.stop()
        self.pack = None
        self.audios.setRowCount(0)
        entry = self.listing.item(row).data(Qt.ItemDataRole.UserRole)
        if entry.error:
            self.waveform.set_audio(None, label_text="PACK INVÁLIDO")
            self.message.setText(entry.error)
            self.update_controls()
            return

        def show(pack):
            self.pack = pack = ordered_pack(pack)
            self.audios.setRowCount(len(pack.entries))
            selected = 0
            mono = QFont("Consolas", 10)
            for i, audio in enumerate(pack.entries):
                item = QTableWidgetItem(audio.label or audio.target)
                item.setToolTip(audio.label or audio.target)
                self.audios.setItem(i, 0, item)
                destination = audio.target
                if self.owner.library and self.owner.library.snapshot.device.profile == "gadnic-z1300":
                    targets = matching_targets(self.owner.library.snapshot, audio.target)
                    destination = ", ".join(targets) if targets else "Sin equivalencia Z1300"
                dest_item = QTableWidgetItem(destination)
                dest_item.setFont(mono)
                self.audios.setItem(i, 1, dest_item)
            self.audios.selectRow(selected)
            self.audios.scrollToItem(self.audios.item(selected, 0))
            hint = "La prueba en el robot no instala el pack." if self.owner.library else "Conecta la aspiradora para probar o cargar el pack. Puedes escucharlo en el PC."
            if self.owner.library and self.owner.library.snapshot.device.profile == "gadnic-z1300":
                hint = adapt_voicepack(pack, self.owner.library.snapshot).notice
            self.message.setText(f"{pack.name} · {len(pack.entries)} audios. " + hint)

        self.work("Validando los audios del pack…", lambda: read_pack(entry.path), show)

    def selected_entry(self):
        rows = self.audios.selectionModel().selectedRows()
        return self.pack.entries[rows[0].row()] if self.pack and rows else None

    def update_controls(self):
        active = not self.busy and not self.testing and not self.owner.busy
        entry = self.selected_entry()
        if entry:
            self.waveform.set_audio(entry.data, pending=True, label_text=f"MUESTRA · {(entry.label or entry.target)[:28].upper()}")
        elif not self.busy:
            self.waveform.set_audio(None, label_text="ELIGE UN AUDIO DEL PACK")
        self.listing.setEnabled(active)
        self.audios.setEnabled(active)
        self.refresh_button.setEnabled(active)
        self.folder_button.setEnabled(active)
        self.gain.setEnabled(active)
        self.listen_button.setEnabled(bool(active and entry))
        self.stop_button.setEnabled(active)
        self.load_button.setEnabled(bool(active and self.pack and self.owner.library))
        self.robot_button.setEnabled(bool(active and entry and self.owner.library and not self.owner.library.snapshot.device.demo))
        if entry and self.owner.library and self.owner.library.snapshot.device.profile == "gadnic-z1300":
            snapshot = self.owner.library.snapshot
            compatible = any(snapshot.sounds[n].info and snapshot.sounds[n].info.format.width == 2
                             for n in matching_targets(snapshot, entry.target))
            self.robot_button.setEnabled(bool(active and not snapshot.device.demo and compatible))
        self.close_button.setEnabled(active)

    def open_folder(self):
        try:
            self.owner.pack_directory.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.owner.pack_directory)))
        except OSError as exc:
            self.message.setText("No se pudo abrir voicepacks: " + str(exc))

    def listen(self):
        entry = self.selected_entry()
        if entry:
            db = self.gain.currentData()
            def play(data):
                self.owner.play_bytes(data)
                self.message.setText(f"Reproduciendo en PC · {('+' + str(db) + ' dB') if db else 'nivel original'}.")
            self.work("Preparando la prueba de audio…", lambda: boost_audio(entry.data, db) if db else entry.data, play)

    def preview_robot(self):
        entry = self.selected_entry()
        library = self.owner.library
        if not entry or not library or self.owner.busy or library.snapshot.device.demo:
            return
        targets = matching_targets(library.snapshot, entry.target)
        if library.snapshot.device.profile == "gadnic-z1300":
            targets = [n for n in targets if library.snapshot.sounds[n].info and
                       library.snapshot.sounds[n].info.format.width == 2]
        if library.snapshot.device.profile == "gadnic-z1300" and not targets:
            self.message.setText("Este audio no tiene una equivalencia asignada en el catálogo Z1300. Puedes escucharlo en el PC.")
            return
        target = library.snapshot.sounds.get(targets[0]) if targets else None
        if not target or not target.info or target.info.format.width != 2:
            target = next((s for s in library.snapshot.sounds.values() if s.info and s.info.format.width == 2), None)
        if target is None:
            self.message.setText("El robot no tiene un destino WAV compatible para probar este audio.")
            return
        self.testing = True
        self.update_controls()
        self.message.setText("Reproduciendo por el parlante de la aspiradora…")
        gain_db = self.gain.currentData()

        def play(progress):
            data = entry.data
            if gain_db or inspect_wav(data).format != target.info.format:
                with tempfile.TemporaryDirectory(prefix="vozlab-pack-preview-") as temp:
                    source = Path(temp) / "preview.wav"
                    source.write_bytes(data)
                    data = convert_audio(source, target.info.format, gain_db)
            library.remote.play_audio(target.name, data)

        def finish(error=None):
            self.testing = False
            self.message.setText(str(error) if error else "Prueba terminada. El pack no se instaló.")
            self.update_controls()

        self.owner.run_job("Probando el audio del pack en la aspiradora…", play, lambda result: finish(), lambda exc: finish(exc))

    def load(self):
        if self.pack and self.owner.library and not self.busy and not self.testing:
            self.owner.player.stop()
            self.accept()

    def reject(self):
        if self.busy or self.testing or any(job.isRunning() for job in self.jobs):
            self.message.setText("Espera a que termine la operación.")
            return
        self.owner.player.stop()
        super().reject()

    def closeEvent(self, event):
        if self.busy or self.testing or any(job.isRunning() for job in self.jobs):
            event.ignore()
        else:
            self.owner.player.stop()
            super().closeEvent(event)


class ExportDialog(QDialog):
    def __init__(self, library: Library, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Crear un pack")
        self.resize(680, 610)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(10)
        layout.addWidget(label("EMPAQUETADOR VOZLAB V1", "Eyebrow"))
        layout.addWidget(label("Crear pack de voces", "PageTitle"))
        layout.addWidget(label("Selecciona los sonidos que quieras incluir en el archivo .vozlab.zip con sus referencias y sumas SHA-256.", "Muted", True))
        layout.addWidget(label("Nombre del pack"))
        self.name = QLineEdit("Mis voces")
        layout.addWidget(self.name)
        self.items = QListWidget()
        for name, sound in library.snapshot.sounds.items():
            if not sound.info or sound.info.format.width != 2 or sound.info.duration > 30:
                continue
            item = QListWidgetItem(library.store.label(library.snapshot.device, name) + "\n" + name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if library.store.modified(library.snapshot, name) else Qt.CheckState.Unchecked)
            self.items.addItem(item)
        layout.addWidget(self.items, 1)
        controls = QHBoxLayout()
        controls.addWidget(button("Seleccionar todos", lambda: self.toggle(True)))
        controls.addWidget(button("Ninguno", lambda: self.toggle(False)))
        controls.addStretch()
        controls.addWidget(button("Cancelar", self.reject))
        controls.addWidget(button("Guardar ZIP…", self.accept, "Primary"))
        layout.addLayout(controls)

    def toggle(self, checked):
        for i in range(self.items.count()):
            self.items.item(i).setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)

    def selected(self):
        return [self.items.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.items.count())
                if self.items.item(i).checkState() == Qt.CheckState.Checked]


class MainWindow(QMainWindow):
    def __init__(self, store: Store, *, demo=False, pack_directory: Path | None = None):
        super().__init__()
        self.store = store
        self.pack_directory = pack_directory or voicepacks_directory()
        self.library: Library | None = None
        self.options: ConnectionOptions | None = None
        self.pending: bytes | None = None
        self.pending_name = ""
        self.selected_name = ""
        self.active_category = "all"
        self.busy = False
        self.jobs = []
        self.theme = self.store.preference("theme", "dark")
        self.last_options = None
        self.automatic_attempt = False
        self.auto_retry = False
        self.polling = False
        self.robot_state = None
        self.shutting_down = False
        self.available_update: UpdateInfo | None = None
        self._checking_updates = False
        if self.theme not in ("dark", "light"):
            self.theme = "dark"
        self.setWindowTitle("RoboControl · Gestión y Mapa para Aspiradoras Robot")
        self.setWindowIcon(app_icon())
        self.resize(1400, 900)
        self.setMinimumSize(1060, 750)
        set_palette(QApplication.instance(), self.theme)
        self.setStyleSheet(stylesheet(self.theme))
        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.audio_output.setVolume(.55)
        self.player.setAudioOutput(self.audio_output)
        self.build()
        self._drive_key = None
        QApplication.instance().installEventFilter(self)
        self.state_timer = QTimer(self)
        self.state_timer.setInterval(15000)
        self.state_timer.timeout.connect(self.poll_state)
        self.state_timer.start()
        if not demo:
            self.restore_connection()
            if self.store.preference("auto_update", True):
                QTimer.singleShot(2500, lambda: self.check_updates(silent=True))
        self.player.positionChanged.connect(self.update_player)
        self.player.durationChanged.connect(lambda value: self.seek.setMaximum(value))
        self.player.errorOccurred.connect(lambda *args: self.status.setText("No se pudo reproducir el audio. Revisa el dispositivo de salida de Windows."))
        if demo:
            self.load_library(Library(DemoRemote(), self.store))

    def build(self):
        shell = QWidget()
        outer = QHBoxLayout(shell)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Left Minimalist Sidebar (4 Primary Sections + Quick Packs)
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(196)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(14, 18, 14, 14)
        side.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(9)
        logo_lbl = QLabel()
        logo_lbl.setPixmap(app_icon().pixmap(30, 30))
        brand_row.addWidget(logo_lbl)
        brand_txt = QVBoxLayout()
        brand_txt.setSpacing(0)
        brand_txt.addWidget(label("RoboControl", "Brand"))
        brand_txt.addWidget(label("Hogar inteligente", "BrandSub"))
        brand_row.addLayout(brand_txt, 1)
        side.addLayout(brand_row)
        side.addSpacing(14)
        side.addWidget(label("PRINCIPAL", "SideSection"))

        self.nav = []
        self.page_headers = (
            ("Voces y audio", "Personaliza los avisos del robot"),
            ("Ajustes y respaldo", "Copia original, historial y red"),
            ("Registro de actividad", "Historial de cambios"),
            ("Mapa y limpieza", "Control de tu aspiradora"),
            ("Mantenimiento", "Repuestos y automatizaciones"),
        )
        # Keep self.nav indices [0..4] for compatibility; present 4 clean primary items with icons
        nav_specs = (
            (0, "Voces y Audio", "mic"),
            (1, "Ajustes", "sliders"),
            (2, "Historial", "sliders"),
            (3, "Mapa y Limpieza", "map"),
            (4, "Mantenimiento", "wrench"),
        )
        for idx, text, icon_kind in nav_specs:
            item = button(text, lambda checked=False, index=idx: self.show_page(index), "Nav")
            item.setCheckable(True)
            item.setIcon(vector_icon(icon_kind, "#9CA3AF"))
            self.nav.append(item)

        # 4 streamlined navigation entries
        side.addWidget(self.nav[3])  # 1. Mapa y Limpieza (Primary)
        side.addWidget(self.nav[4])  # 2. Mantenimiento
        side.addWidget(self.nav[0])  # 3. Voces y Audio
        side.addWidget(self.nav[1])  # 4. Ajustes (Backup + Historial + Red)
        self.nav[2].hide()           # Accessible inside Ajustes; kept for test compatibility

        side.addSpacing(10)
        side.addWidget(label("EXTRAS", "SideSection"))
        self.pack_button = button("Packs de Voces", self.open_voicepacks, "PackNav")
        self.pack_button.setIcon(vector_icon("pack", "#60A5FA"))
        self.pack_button.setAccessibleName("Voicepacks")
        side.addWidget(self.pack_button)

        self.nav[3].setChecked(True)
        side.addStretch()
        side.addWidget(label("Conexión Wi-Fi local\nsin nube · 100% privado", "SideNote", True))
        side.addSpacing(4)
        help_btn = button("Guía rápida", self.show_help, "Nav")
        help_btn.setIcon(vector_icon("help", "#9CA3AF"))
        side.addWidget(help_btn)
        side.addWidget(label(f"v{APP_VERSION} · RoboControl", "SideNote"))
        outer.addWidget(sidebar)

        # Main Workspace
        content = QWidget()
        body = QVBoxLayout(content)
        body.setContentsMargins(20, 14, 20, 10)
        body.setSpacing(10)

        # Clean Top Header
        heading = QHBoxLayout()
        texts = QVBoxLayout()
        texts.setSpacing(1)
        self.page_eyebrow = label("Mapa y limpieza", "Eyebrow")
        self.page_title = label("Control de tu aspiradora", "PageTitle")
        texts.addWidget(self.page_eyebrow)
        texts.addWidget(self.page_title)
        heading.addLayout(texts, 1)
        self.quick_map_button = button("Ir al Mapa", lambda: self.show_page(3), "Accent")
        self.quick_map_button.setIcon(vector_icon("map", "#34D399"))
        self.quick_map_button.hide()
        self.update_badge_button = button("Actualizar", self.install_or_open_update, "Primary")
        self.update_badge_button.hide()
        heading.addWidget(self.update_badge_button)
        self.connection_badge = label("Sin conexión", "Badge")
        heading.addWidget(self.connection_badge)
        self.theme_button = button("Tema claro" if self.theme == "dark" else "Tema oscuro", self.toggle_theme)
        heading.addWidget(self.theme_button)
        body.addLayout(heading)

        # Disconnected Console Card
        self.connection_card, connection = card(padding=18)
        self.connection_card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        conn_head = QHBoxLayout()
        conn_titles = QVBoxLayout()
        conn_titles.setSpacing(2)
        conn_titles.addWidget(label("Conectar aspiradora", "Eyebrow"))
        conn_titles.addWidget(label("Vincula tu robot en la red Wi-Fi local", "CardTitle"))
        conn_titles.addWidget(label("Busca automáticamente tu aspiradora o escribe su IP local.", "Muted"))
        conn_head.addLayout(conn_titles, 1)
        connection.addLayout(conn_head)

        fields = QHBoxLayout()
        fields.setSpacing(10)
        model_layout = QVBoxLayout()
        model_layout.setSpacing(4)
        model_layout.addWidget(label("Modelo"))
        self.profile = ChoiceBox()
        self.profile.setAccessibleName("Modelo de aspiradora")
        for key, profile in PROFILES.items():
            self.profile.addItem(profile.name, key)
        self.profile.addItem("Otro modelo · experimental", "experimental")
        self.profile.currentIndexChanged.connect(self.change_profile)
        model_layout.addWidget(self.profile)
        fields.addLayout(model_layout, 2)

        ip_layout = QVBoxLayout()
        ip_layout.setSpacing(4)
        ip_layout.addWidget(label("Dirección IP"))
        self.ip = QLineEdit()
        self.ip.setPlaceholderText("Ej. 192.168.1.50")
        self.ip.setAccessibleName("Dirección IP de la aspiradora")
        self.ip.returnPressed.connect(self.connect_device)
        ip_layout.addWidget(self.ip)
        fields.addLayout(ip_layout, 2)

        scan_layout = QVBoxLayout()
        scan_layout.setSpacing(4)
        scan_layout.addWidget(label("Detección"))
        self.scan_button = button("Buscar en mi red", self.scan)
        self.scan_button.setIcon(vector_icon("radar", "#60A5FA"))
        scan_layout.addWidget(self.scan_button)
        self.candidates = []
        self.results_button = button("Ver equipos encontrados", self.show_candidates, "Quiet")
        self.results_button.hide()
        scan_layout.addWidget(self.results_button)
        fields.addLayout(scan_layout, 1)
        connection.addLayout(fields)

        opts_row = QHBoxLayout()
        self.factory = StudioCheckBox("Acceso automático de fábrica (AC701)")
        self.factory.setChecked(True)
        self.factory.toggled.connect(self.credential_mode)
        opts_row.addWidget(self.factory)
        opts_row.addSpacing(16)
        self.remember_connection = StudioCheckBox("Reconectar automáticamente al abrir")
        self.remember_connection.setChecked(True)
        self.remember_connection.toggled.connect(lambda checked: None if checked else self.forget_last_connection())
        opts_row.addWidget(self.remember_connection, 1)
        opts_row.addWidget(button("Olvidar equipo", self.forget_last_connection, "Quiet"))
        connection.addLayout(opts_row)

        self.credentials = QWidget()
        credential_layout = QHBoxLayout(self.credentials)
        credential_layout.setContentsMargins(0, 0, 0, 0)
        self.user = QLineEdit("root")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        credential_layout.addWidget(label("Usuario"))
        credential_layout.addWidget(self.user)
        credential_layout.addWidget(label("Contraseña"))
        credential_layout.addWidget(self.password)
        connection.addWidget(self.credentials)
        self.credentials.hide()

        self.path_fields = QWidget()
        path_layout = QHBoxLayout(self.path_fields)
        path_layout.setContentsMargins(0, 0, 0, 0)
        path_layout.addWidget(label("Carpeta de voces"))
        self.directory = QLineEdit("/usr/local/voice")
        path_layout.addWidget(self.directory)
        connection.addWidget(self.path_fields)
        self.path_fields.hide()

        self.legacy_ssh = StudioCheckBox("Compatibilidad SSH antigua (ssh-rsa)")
        self.legacy_ssh.hide()
        connection.addWidget(self.legacy_ssh)

        row = QHBoxLayout()
        self.connection_note = label("Solo se realiza un intento con las credenciales elegidas.", "Muted", True)
        row.addWidget(self.connection_note, 1)
        row.addWidget(button("Probar demostración", self.demo, "Quiet"))
        self.connect_button = button("Conectar", self.connect_device, "Primary")
        row.addWidget(self.connect_button)
        connection.addLayout(row)
        body.addWidget(self.connection_card)

        # Compact Unified Connected Status Bar (Single-Row Visual Pills — Zero Duplication!)
        self.connected_card, connected = card(padding=10)
        connected.setSpacing(0)
        self.connected_card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        connected_row = QHBoxLayout()
        connected_row.setSpacing(8)
        self.device_label = label("", "CardTitle")
        connected_row.addWidget(self.device_label)
        self.device_detail = label("", "MonoPill")
        self.device_detail.hide()
        self.robot_state_label = label("Estado pendiente", "Mono", True)
        self.robot_state_label.hide()

        # Compact visual pills replacing the old 4 duplicate KPI boxes
        self.kpi_mode_val = label("En espera", "StatPill")
        self.kpi_battery_val = label("92%", "StatPillMint")
        self.kpi_area_val = label("2,489 m²", "StatPill")
        self.kpi_cycles_val = label("244 ciclos", "StatPill")
        connected_row.addWidget(self.kpi_mode_val)
        connected_row.addWidget(self.kpi_battery_val)
        connected_row.addWidget(self.kpi_area_val)
        connected_row.addWidget(self.kpi_cycles_val)
        connected_row.addStretch(1)

        # Keep volume_button, level_button, services_button as attributes for tests, placed in their respective pages
        self.volume_button = button("Volumen…", self.change_robot_volume)
        self.level_button = button("Subir +dB…", self.increase_voice_level)
        self.services_button = button("Diagnóstico de red…", self.show_services)
        self.refresh_button = button("Actualizar", self.refresh)
        self.disconnect_button = button("Desconectar", self.disconnect)
        connected_row.addWidget(self.refresh_button)
        connected_row.addWidget(self.disconnect_button)
        connected.addLayout(connected_row)
        self.connected_card.hide()
        body.addWidget(self.connected_card)

        # Disconnected Welcome Overview (Clean 3-Card Home)
        self.welcome_card, welcome = card(padding=18)
        self.welcome_card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        welcome_head = QHBoxLayout()
        welcome_titles = QVBoxLayout()
        welcome_titles.setSpacing(2)
        welcome_titles.addWidget(label("Todo tu robot desde la PC", "Eyebrow"))
        welcome_titles.addWidget(label("Controla la limpieza, el mapa, la base y las voces sin depender del celular", "CardTitle"))
        welcome_head.addLayout(welcome_titles, 1)
        welcome_head.addWidget(button("Abrir demostración", self.demo, "Accent"))
        welcome.addLayout(welcome_head)

        steps_row = QHBoxLayout()
        steps_row.setSpacing(12)
        steps_data = (
            ("Mapa y limpieza", "Control en vivo y envío a puntos",
             "Visualiza el mapa de tu casa, inicia limpiezas, ajusta la potencia o maneja el robot con las teclas W A S D."),
            ("Estación y repuestos", "Cuidado del equipo",
             "Consulta la vida útil de los cepillos, filtro HEPA y paños, y controla el lavado o secado en la estación base."),
            ("Voces a tu gusto", "Packs y avisos personalizados",
             "Cambia las voces del robot por tus propios audios o packs con copia de seguridad automática."),
        )
        for num, stitle, sdesc in steps_data:
            step_box, step_layout = card("SubDeck", 14)
            badge_row = QHBoxLayout()
            badge_row.addWidget(label(num, "StepNum"))
            badge_row.addStretch()
            step_layout.addLayout(badge_row)
            step_layout.addWidget(label(stitle, "StepTitle"))
            step_layout.addWidget(label(sdesc, "Muted", True))
            steps_row.addWidget(step_box, 1)
        welcome.addLayout(steps_row)
        body.addWidget(self.welcome_card)

        self.empty_space = QWidget()
        body.addWidget(self.empty_space, 1)

        self.pages = QStackedWidget()
        self.pages.addWidget(self.sound_page())
        self.pages.addWidget(self.backup_page())
        self.pages.addWidget(self.history_page())
        self.pages.addWidget(self.map_control_page())
        self.pages.addWidget(self.maintenance_page())
        body.addWidget(self.pages, 1)

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 0)
        self.progress.hide()
        body.addWidget(self.progress)

        self.status = label("Conecta un robot o abre la demostración para empezar.", "Muted", True)
        self.status.setAccessibleName("Estado de la operación")
        body.addWidget(self.status)

        outer.addWidget(content, 1)
        self.setCentralWidget(shell)
        self.set_connected(False)

    def sound_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        # Backup Status Strip
        self.notice_card, notice = card("NoticeCard", 7)
        notice_row = QHBoxLayout()
        self.backup_notice = label("Todavía no hay una copia original. Antes del primer cambio te pediremos crearla.", "Notice", True)
        notice_row.addWidget(self.backup_notice, 1)
        self.backup_shortcut = button("Hacer backup", self.create_backup)
        notice_row.addWidget(self.backup_shortcut)
        notice.addLayout(notice_row)
        layout.addWidget(self.notice_card)

        # Search + Pack Actions Bar
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar por frase en español, evento o archivo (.wav)…")
        self.search.setAccessibleName("Buscar sonidos")
        self.search.textChanged.connect(self.filter_sounds)
        bar.addWidget(self.search, 1)
        self.modified_only = StudioCheckBox("Solo modificados")
        self.modified_only.toggled.connect(self.filter_sounds)
        bar.addWidget(self.modified_only)
        bar.addWidget(self.volume_button)
        bar.addWidget(self.level_button)
        self.import_button = button("Importar ZIP", self.import_pack)
        self.export_button = button("Crear pack", self.export_pack)
        bar.addWidget(self.import_button)
        bar.addWidget(self.export_button)
        layout.addLayout(bar)

        # Semantic Category Filter Pills
        chips_row = QHBoxLayout()
        chips_row.setSpacing(6)
        self.category_buttons = {}
        for key, title in CATEGORIES:
            chip = button(title, lambda checked=False, k=key: self.set_category(k), "Chip")
            chip.setCheckable(True)
            chip.setChecked(key == "all")
            self.category_buttons[key] = chip
            chips_row.addWidget(chip)
        chips_row.addStretch()
        layout.addLayout(chips_row)

        # Main Studio Splitter: Sound Table + A/B Inspector Deck
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.sounds = table(["Referencia", "Archivo en el robot", "Duración", "Estado"])
        self.sounds.setObjectName("SoundTable")
        self.sounds.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.sounds.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.sounds.setColumnWidth(1, 165)
        self.sounds.setColumnWidth(2, 76)
        self.sounds.setColumnWidth(3, 94)
        self.sounds.itemSelectionChanged.connect(self.select_sound)
        self.sounds.itemDoubleClicked.connect(lambda *_: self.play(False))
        splitter.addWidget(self.sounds)

        # Right-hand Fixed Studio Inspector (carefully sized for 1060x750 minimum resolution)
        self.detail, detail = card("Detail", 11)
        detail.setSpacing(4)
        self.detail.setMinimumWidth(320)
        self.detail.setMaximumWidth(380)

        title_row = QHBoxLayout()
        title_row.setSpacing(4)
        self.sound_title = label("Elige un sonido", "DetailName", True)
        self.sound_title.setMaximumHeight(42)
        title_row.addWidget(self.sound_title, 1)
        self.edit_label_button = button("Editar referencia", self.edit_label, "Quiet")
        title_row.addWidget(self.edit_label_button)
        detail.addLayout(title_row)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(6)
        self.sound_filename = label("", "MonoPill", False)
        self.sound_filename.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        meta_row.addWidget(self.sound_filename)
        self.sound_format = label("", "Mono", True)
        meta_row.addWidget(self.sound_format, 1)
        detail.addLayout(meta_row)

        # Real-time PCM Waveform Oscilloscope
        self.waveform = WaveformWidget(height=44)
        self.waveform.set_theme(self.theme)
        self.waveform.clicked.connect(lambda: self.play_pending() if self.pending is not None else self.play(False))
        detail.addWidget(self.waveform)

        timeline = QHBoxLayout()
        timeline.setSpacing(6)
        self.seek = QSlider(Qt.Orientation.Horizontal)
        self.seek.setAccessibleName("Posición de reproducción")
        self.seek.sliderMoved.connect(self.player.setPosition)
        timeline.addWidget(self.seek, 1)
        self.player_time = label("0:00 / 0:00", "Mono")
        timeline.addWidget(self.player_time)
        detail.addLayout(timeline)

        # Deck A: Current Sound Transport
        play_row = QHBoxLayout()
        play_row.setSpacing(5)
        self.play_button = button("Reproducir en PC", lambda: self.play(False))
        self.play_button.setIcon(vector_icon("play", "#2DD4BF"))
        self.stop_button = button("Detener", self.player.stop)
        self.stop_button.setIcon(vector_icon("stop", "#94A3B8"))
        play_row.addWidget(self.play_button, 1)
        play_row.addWidget(self.stop_button)
        detail.addLayout(play_row)

        originals = QHBoxLayout()
        originals.setSpacing(5)
        self.play_original_button = button("Escuchar backup", lambda: self.play(True), "Quiet")
        self.robot_play_button = button("Reproducir en robot", lambda: self.test_robot(False))
        self.robot_play_button.setIcon(vector_icon("speaker", "#38BDF8"))
        self.robot_play_button.setToolTip("Prueba experimental con aplay. No cambia el volumen ni mueve el robot.")
        originals.addWidget(self.play_original_button)
        originals.addWidget(self.robot_play_button, 1)
        detail.addLayout(originals)

        # Deck B: Replacement Staging
        detail.addWidget(label("NUEVO SONIDO · REEMPLAZO (+12 dB)", "Eyebrow"))
        self.choose_button = button("Elegir nuevo sonido…", self.choose_replacement)
        self.choose_button.setIcon(vector_icon("plus", "#38BDF8"))
        detail.addWidget(self.choose_button)
        self.pending_label = label("WAV, MP3, OGG o FLAC · hasta 30 s", "Muted", True)
        self.pending_label.setMaximumHeight(32)
        detail.addWidget(self.pending_label)

        previews = QHBoxLayout()
        previews.setSpacing(5)
        self.preview_pending = button("Escuchar archivo", self.play_pending, "Quiet")
        self.robot_pending_button = button("Probar en robot", lambda: self.test_robot(True))
        self.robot_pending_button.setIcon(vector_icon("speaker", "#38BDF8"))
        self.robot_pending_button.setToolTip("Prueba temporal: reproduce el archivo sin instalarlo ni mover el robot.")
        previews.addWidget(self.preview_pending)
        previews.addWidget(self.robot_pending_button, 1)
        detail.addLayout(previews)

        detail.addStretch()

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.replace_button = button("Reemplazar sonido", self.replace_selected, "Primary")
        self.restore_button = button("Restaurar backup", self.restore_selected)
        self.restore_button.setToolTip("Vuelve al primer backup que hiciste con VozLab.")
        actions.addWidget(self.replace_button, 1)
        actions.addWidget(self.restore_button)
        detail.addLayout(actions)

        splitter.addWidget(self.detail)
        splitter.setChildrenCollapsible(False)
        splitter.setSizes([820, 350])
        layout.addWidget(splitter, 1)

        self.count_label = label("Las referencias son orientativas: escucha el audio para confirmar qué dice.", "Muted", True)
        layout.addWidget(self.count_label)
        return page

    def backup_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # Card 1: Copia de seguridad original
        frame, inside = card(padding=20)
        inside.setSpacing(10)
        inside.addWidget(label("Respaldo de seguridad", "Eyebrow"))
        inside.addWidget(label("Copia original de voces del robot", "CardTitle"))
        inside.addWidget(label("RoboControl guarda una copia verificada de los sonidos de fábrica antes del primer cambio para que siempre puedas volver atrás.", "Muted", True))
        self.backup_summary = label("Conecta la aspiradora para ver sus copias.", "StepTitle", True)
        inside.addWidget(self.backup_summary)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.backup_button = button("Crear backup", self.create_backup, "Primary")
        self.export_backup_button = button("Guardar en ZIP…", self.export_backup)
        self.restore_all_button = button("Restaurar originales", self.restore_all)
        row.addWidget(self.backup_button)
        row.addWidget(self.export_backup_button)
        row.addWidget(self.restore_all_button)
        row.addStretch()
        inside.addLayout(row)
        layout.addWidget(frame)

        # Card 2: Historial y Diagnóstico de red
        tools_row = QHBoxLayout()
        tools_row.setSpacing(12)

        hist_card, hist_col = card(padding=18)
        hist_col.setSpacing(8)
        hist_col.addWidget(label("Actividad", "Eyebrow"))
        hist_col.addWidget(label("Historial de cambios", "CardTitle"))
        hist_col.addWidget(label("Consulta el registro de backups, reemplazos de voz y restauraciones realizadas en este equipo.", "Muted", True))
        h_btns = QHBoxLayout()
        h_btns.addWidget(button("Ver historial", lambda: self.show_page(2)))
        h_btns.addWidget(button("Abrir carpeta local", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.root))), "Quiet"))
        h_btns.addStretch()
        hist_col.addLayout(h_btns)
        tools_row.addWidget(hist_card, 1)

        diag_card, diag_col = card(padding=18)
        diag_col.setSpacing(8)
        diag_col.addWidget(label("Red y diagnóstico", "Eyebrow"))
        diag_col.addWidget(label("Servicios del robot", "CardTitle"))
        diag_col.addWidget(label("Comprueba qué servicios locales responden en la aspiradora (SSH, mapa en vivo y comunicación interna).", "Muted", True))
        d_btns = QHBoxLayout()
        d_btns.addWidget(self.services_button)
        d_btns.addStretch()
        diag_col.addLayout(d_btns)
        tools_row.addWidget(diag_card, 1)

        layout.addLayout(tools_row)

        # Card 3: Actualizaciones automáticas
        upd_card, upd_col = card(padding=18)
        upd_col.setSpacing(8)
        upd_col.addWidget(label("Actualizaciones", "Eyebrow"))
        upd_col.addWidget(label(f"RoboControl v{APP_VERSION}", "CardTitle"))
        self.update_status_label = label("Comprueba automáticamente si hay una versión más reciente en GitHub Releases.", "Muted", True)
        upd_col.addWidget(self.update_status_label)
        self.auto_update_check = StudioCheckBox("Buscar actualizaciones automáticamente al abrir")
        self.auto_update_check.setChecked(bool(self.store.preference("auto_update", True)))
        self.auto_update_check.toggled.connect(lambda checked: self.store.set_preference("auto_update", bool(checked)))
        upd_col.addWidget(self.auto_update_check)
        u_btns = QHBoxLayout()
        u_btns.setSpacing(8)
        self.check_updates_button = button("Buscar actualizaciones", lambda: self.check_updates(silent=False))
        self.install_update_button = button("Instalar actualización", self.install_or_open_update, "Primary")
        self.install_update_button.hide()
        u_btns.addWidget(self.check_updates_button)
        u_btns.addWidget(self.install_update_button)
        u_btns.addStretch()
        upd_col.addLayout(u_btns)
        layout.addWidget(upd_card)

        layout.addStretch()
        return page

    def history_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(label("AUDITORÍA DE OPERACIONES SSH", "Eyebrow"))
        layout.addWidget(label("Historial de cambios", "PageTitle"))
        layout.addWidget(label("Registro cronológico de backups, reemplazos y restauraciones verificadas para este robot.", "Muted", True))
        self.history = table(["Fecha (UTC)", "Operación", "Detalle", "Resultado"])
        self.history.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.history.setColumnWidth(0, 175)
        self.history.setColumnWidth(1, 125)
        self.history.setColumnWidth(3, 160)
        layout.addWidget(self.history, 1)
        return page

    def map_control_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # Main Splitter: Spacious Live 2D Map + Clean Tabbed Control Panel
        splitter = QSplitter(Qt.Orientation.Horizontal)

        map_container, map_col = card("Card", 12)
        map_col.setSpacing(8)

        # Minimal Toolbar above Map Canvas
        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)
        self.layer_rooms_btn = button("Ambientes", lambda c: self._toggle_map_layer("rooms", c), "Chip")
        self.layer_rooms_btn.setCheckable(True); self.layer_rooms_btn.setChecked(True)
        self.layer_route_btn = button("Recorrido", lambda c: self._toggle_map_layer("route", c), "Chip")
        self.layer_route_btn.setCheckable(True); self.layer_route_btn.setChecked(True)
        self.layer_carpet_btn = button("Alfombras", lambda c: self._toggle_map_layer("carpets", c), "Chip")
        self.layer_carpet_btn.setCheckable(True); self.layer_carpet_btn.setChecked(True)
        self.layer_grid_btn = button("Grilla", lambda c: self._toggle_map_layer("grid", c), "Chip")
        self.layer_grid_btn.setCheckable(True); self.layer_grid_btn.setChecked(True)
        for b in (self.layer_rooms_btn, self.layer_route_btn, self.layer_carpet_btn):
            toolbar.addWidget(b)
        self.layer_grid_btn.hide()
        toolbar.addStretch()
        toolbar.addWidget(button("−", lambda: self.lidar_map.set_zoom(-0.25), "Quiet"))
        toolbar.addWidget(button("Centrar", lambda: self.lidar_map.reset_view(), "Quiet"))
        toolbar.addWidget(button("+", lambda: self.lidar_map.set_zoom(0.25), "Quiet"))
        self.refresh_map_button = button("Actualizar mapa", self.poll_state)
        toolbar.addWidget(self.refresh_map_button)
        map_col.addLayout(toolbar)

        self.lidar_map = LidarMapWidget()
        self.lidar_map.set_theme(self.theme)
        self.lidar_map.target_selected.connect(self._on_map_target_selected)
        map_col.addWidget(self.lidar_map, 1)

        # Click-to-Go Action Strip at Bottom of Map
        goto_row = QHBoxLayout()
        goto_row.setSpacing(8)
        self.goto_coord_label = label("Haz clic en un punto del mapa para enviar la aspiradora allí.", "Muted", True)
        goto_row.addWidget(self.goto_coord_label, 1)
        self.goto_button = button("Ir al punto", self.send_goto_target, "Primary")
        self.goto_button.setEnabled(False)
        self.save_map_button = button("Guardar mapa", lambda: self.run_robot_cmd("save_map"))
        goto_row.addWidget(self.goto_button)
        goto_row.addWidget(self.save_map_button)
        map_col.addLayout(goto_row)

        splitter.addWidget(map_container)

        # Right-hand Control Deck: Always-visible Hero Actions + 3 Clean Tabs (Limpieza · Base · Manual)
        cmd_panel, cmd_col = card("Detail", 14)
        cmd_col.setSpacing(10)
        cmd_panel.setMinimumWidth(340)
        cmd_panel.setMaximumWidth(400)

        # Hero Primary Controls
        self.btn_clean_whole = button("Limpiar toda la casa", lambda: self.run_robot_cmd("mode", mode=1), "HeroPrimary")
        self.btn_clean_whole.setIcon(vector_icon("play", "#FFFFFF"))
        cmd_col.addWidget(self.btn_clean_whole)

        m_row2 = QHBoxLayout(); m_row2.setSpacing(6)
        self.btn_pause = button("Pausar", lambda: self.run_robot_cmd("mode", mode=15))
        self.btn_resume = button("Reanudar", lambda: self.run_robot_cmd("mode", mode=17))
        self.btn_stop_mode = button("Detener", lambda: self.run_robot_cmd("mode", mode=16), "DPadStop")
        self.btn_quick_map = button("Mapeo rápido", lambda: self.run_robot_cmd("mode", mode=2))
        self.btn_dock = button("Base", lambda: self.run_robot_cmd("mode", mode=9), "Accent")
        self.btn_dock.setIcon(vector_icon("home", "#34D399"))
        m_row2.addWidget(self.btn_pause, 1)
        m_row2.addWidget(self.btn_resume, 1)
        m_row2.addWidget(self.btn_stop_mode, 1)
        m_row2.addWidget(self.btn_dock, 1)
        self.btn_quick_map.hide()
        cmd_col.addLayout(m_row2)

        # Segmented 3-Tab Switcher (Limpieza · Base · Manual)
        tab_bar = QFrame()
        tab_bar.setObjectName("TabBar")
        tab_lay = QHBoxLayout(tab_bar)
        tab_lay.setContentsMargins(4, 4, 4, 4)
        tab_lay.setSpacing(4)
        self.control_tab_buttons: list[QPushButton] = []
        for t_idx, t_name in enumerate(("Limpieza", "Base", "Manual")):
            tb = button(t_name, lambda checked=False, i=t_idx: self._show_control_tab(i), "TabSeg")
            tb.setCheckable(True)
            tb.setChecked(t_idx == 0)
            self.control_tab_buttons.append(tb)
            tab_lay.addWidget(tb, 1)
        cmd_col.addWidget(tab_bar)

        self.control_tabs = QStackedWidget()
        self.unsupported_headings = []

        def pending_heading(parent_layout, text):
            heading = label(text, "DeckEyebrow")
            self.unsupported_headings.append((heading, text))
            parent_layout.addWidget(heading)

        # --- Tab 0: Limpieza ---
        tab_clean = QWidget()
        clean_lay = QVBoxLayout(tab_clean)
        clean_lay.setContentsMargins(0, 4, 0, 0)
        clean_lay.setSpacing(10)

        clean_lay.addWidget(label("Potencia de succión", "DeckEyebrow"))
        suc_row = QHBoxLayout(); suc_row.setSpacing(4)
        self.suction_buttons: dict[int, QPushButton] = {}
        for lvl, title in ((0, "Silencio"), (1, "Eco"), (2, "Normal"), (3, "Turbo"), (4, "Máx")):
            b = button(title, lambda checked=False, l=lvl: self.run_robot_cmd("suction", level=l), "Seg")
            b.setCheckable(True)
            b.setChecked(lvl == 2)
            self.suction_buttons[lvl] = b
            suc_row.addWidget(b, 1)
        clean_lay.addLayout(suc_row)

        pending_heading(clean_lay, "Modo de limpieza")
        wm_row = QHBoxLayout(); wm_row.setSpacing(4)
        self.work_mode_buttons: dict[int, QPushButton] = {}
        for wm, title in ((0, "Aspirar y fregar"), (1, "Solo aspirar"), (2, "Solo fregar")):
            b = button(title, lambda checked=False, m=wm: self.run_robot_cmd("work_mode", mode=m), "Seg")
            b.setCheckable(True)
            b.setChecked(wm == 0)
            self.work_mode_buttons[wm] = b
            wm_row.addWidget(b, 1)
        clean_lay.addLayout(wm_row)

        pending_heading(clean_lay, "Nivel de agua en mopa")
        wat_row = QHBoxLayout(); wat_row.setSpacing(4)
        self.water_buttons: dict[int, QPushButton] = {}
        for lvl, title in ((0, "Seco"), (1, "Bajo"), (2, "Medio"), (3, "Alto")):
            b = button(title, lambda checked=False, l=lvl: self.run_robot_cmd("cistern", level=l), "Seg")
            b.setCheckable(True)
            b.setChecked(lvl == 2)
            self.water_buttons[lvl] = b
            wat_row.addWidget(b, 1)
        clean_lay.addLayout(wat_row)

        extra_box, extra_lay = card("SubDeck", 10)
        extra_lay.setSpacing(6)
        extra_lay.addWidget(label("Limpieza dirigida", "StepTitle"))
        extra_lay.addWidget(label("Recorre zócalos y esquinas o busca el robot por sonido.", "Muted", True))
        extra_row = QHBoxLayout(); extra_row.setSpacing(6)
        self.btn_clean_rooms = button("Limpiar bordes", lambda: self.run_robot_cmd("mode", mode=10), "Accent")
        self.btn_locate = button("Buscar robot", lambda: self.run_robot_cmd("locate"))
        self.btn_locate.setIcon(vector_icon("speaker", "#60A5FA"))
        extra_row.addWidget(self.btn_clean_rooms, 1)
        extra_row.addWidget(self.btn_locate, 1)
        extra_lay.addLayout(extra_row)
        clean_lay.addWidget(extra_box)

        self.control_capabilities = label("", "Muted", True)
        clean_lay.addWidget(self.control_capabilities)
        clean_lay.addStretch()
        self.control_tabs.addWidget(tab_clean)

        # --- Tab 1: Estación Base ---
        tab_base = QWidget()
        base_lay = QVBoxLayout(tab_base)
        base_lay.setContentsMargins(0, 4, 0, 0)
        base_lay.setSpacing(10)
        pending_heading(base_lay, "Acciones de la estación base")

        self.btn_wash_mop = button("Lavar mopas", lambda: self.run_robot_cmd("station", op="wash"))
        self.btn_dry_mop = button("Secar mopas", lambda: self.run_robot_cmd("station", op="dry"))
        self.btn_collect_dust = button("Vaciar polvo", lambda: self.run_robot_cmd("station", op="dust"))

        for st_title, st_desc, st_btn in (
            ("Lavado de mopas", "Enjuaga los paños rotativos en la bandeja de la base.", self.btn_wash_mop),
            ("Secado con aire", "Seca las mopas para evitar humedad y olores.", self.btn_dry_mop),
            ("Recolección de polvo", "Aspira el depósito interno hacia la bolsa de la estación.", self.btn_collect_dust),
        ):
            sbox, slay = card("SubDeck", 12)
            slay.setSpacing(6)
            top_r = QHBoxLayout()
            t_col = QVBoxLayout(); t_col.setSpacing(2)
            t_col.addWidget(label(st_title, "StepTitle"))
            t_col.addWidget(label(st_desc, "Muted", True))
            top_r.addLayout(t_col, 1)
            top_r.addWidget(st_btn)
            slay.addLayout(top_r)
            base_lay.addWidget(sbox)
        base_lay.addStretch()
        self.control_tabs.addWidget(tab_base)

        # --- Tab 2: Control Manual (D-Pad + WASD) ---
        tab_manual = QWidget()
        man_lay = QVBoxLayout(tab_manual)
        man_lay.setContentsMargins(0, 4, 0, 0)
        man_lay.setSpacing(10)

        self.toggle_dpad_btn = button("Ocultar control manual", self._toggle_dpad_panel, "Quiet")
        self.toggle_dpad_btn.hide()

        self.dpad_box, dpad_lay = card("SubDeck", 14)
        dpad_lay.setSpacing(8)
        dpad_lay.addWidget(label("Conducción directa", "StepTitle"))
        self.manual_notice = label("Mantené W A S D para mover el robot. Soltá o usá Espacio para detener.", "Muted", True)
        dpad_lay.addWidget(self.manual_notice)
        self.manual_key_status = label("W adelante · A izquierda · S atrás · D derecha", "MonoPill", True)
        dpad_lay.addWidget(self.manual_key_status)
        dpad_lay.addSpacing(4)

        r_up = QHBoxLayout(); r_up.addStretch()
        self.dpad_fwd = button("Adelante · W", lambda: self.run_robot_cmd("manual", dir_code=3), "DPad")
        self.dpad_fwd.setIcon(vector_icon("up", "#60A5FA"))
        self.dpad_fwd.setMinimumWidth(128)
        r_up.addWidget(self.dpad_fwd); r_up.addStretch()
        dpad_lay.addLayout(r_up)

        r_mid = QHBoxLayout(); r_mid.setSpacing(8)
        self.dpad_left = button("A · Izq.", lambda: self.run_robot_cmd("manual", dir_code=0), "DPad")
        self.dpad_left.setIcon(vector_icon("left", "#60A5FA"))
        self.dpad_stop = button("Detener", lambda: self.run_robot_cmd("manual", dir_code=4), "DPadStop")
        self.dpad_stop.setIcon(vector_icon("stop", "#FCA5A5"))
        self.dpad_right = button("D · Der.", lambda: self.run_robot_cmd("manual", dir_code=1), "DPad")
        self.dpad_right.setIcon(vector_icon("right", "#60A5FA"))
        r_mid.addWidget(self.dpad_left, 1)
        r_mid.addWidget(self.dpad_stop, 1)
        r_mid.addWidget(self.dpad_right, 1)
        dpad_lay.addLayout(r_mid)

        r_dn = QHBoxLayout(); r_dn.addStretch()
        self.dpad_back = button("Atrás · S", lambda: self.run_robot_cmd("manual", dir_code=2), "DPad")
        self.dpad_back.setIcon(vector_icon("down", "#60A5FA"))
        self.dpad_back.setMinimumWidth(128)
        r_dn.addWidget(self.dpad_back); r_dn.addStretch()
        dpad_lay.addLayout(r_dn)
        man_lay.addWidget(self.dpad_box)
        man_lay.addStretch()
        self.control_tabs.addWidget(tab_manual)

        cmd_col.addWidget(self.control_tabs, 1)

        splitter.addWidget(cmd_panel)
        splitter.setChildrenCollapsible(False)
        splitter.setSizes([820, 360])
        layout.addWidget(splitter, 1)
        return page

    def maintenance_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left Column: Consumables Health & Reset
        cons_card, cons_col = card("Card", 18)
        cons_col.setSpacing(8)
        cons_col.addWidget(label("Repuestos y desgaste", "Eyebrow"))
        cons_col.addWidget(label("Estado de los componentes", "CardTitle"))
        cons_col.addWidget(label("Revisa la vida útil estimada de cada pieza y reinicia su contador al reemplazarla.", "Muted", True))

        self.consumable_widgets: dict[str, tuple[QLabel, ConsumableGauge]] = {}
        self.consumable_reset_buttons = {}
        consumable_specs = (
            ("roll_brush", "Cepillo principal", "300 h · Limpiar cabellos semanalmente"),
            ("edge_brush", "Cepillos laterales", "150 h · Reemplazar si las cerdas se curvan"),
            ("filter", "Filtro HEPA", "150 h · No lavar con agua caliente"),
            ("mop_rag", "Paños de microfibra", "120 h · Lavables en estación base"),
            ("dust_bag", "Bolsa de polvo", "Capacidad 3 L · Cambiar cada ~60 días"),
            ("cleaning_solution", "Solución limpiadora", "Dosificación automática en lavado"),
        )
        for key, title, hint in consumable_specs:
            box, blay = card("SubDeck", 10)
            blay.setSpacing(4)
            top = QHBoxLayout()
            top.addWidget(label(title, "StepTitle"), 1)
            pct_lbl = label("90%", "MonoPill")
            top.addWidget(pct_lbl)
            rst_btn = button("Reiniciar", lambda checked=False, k=key: self.run_robot_cmd("reset_consumable", key=k), "Quiet")
            self.consumable_reset_buttons[key] = rst_btn
            top.addWidget(rst_btn)
            blay.addLayout(top)
            gauge = ConsumableGauge(DEFAULT_CONSUMABLES.get(key, 90.0))
            gauge.set_theme(self.theme)
            blay.addWidget(gauge)
            blay.addWidget(label(hint, "Muted"))
            self.consumable_widgets[key] = (pct_lbl, gauge)
            cons_col.addWidget(box)
        cons_col.addStretch()
        splitter.addWidget(cons_card)

        # Right Column: Robot & Base Station Automation Toggles
        settings_card, set_col = card("Detail", 18)
        set_col.setSpacing(10)
        set_col.addWidget(label("Comportamiento inteligente", "Eyebrow"))
        set_col.addWidget(label("Automatizaciones de limpieza y base", "CardTitle"))
        set_col.addWidget(label("Personaliza cómo reacciona tu robot ante alfombras, lavado de mopas y horarios nocturnos.", "Muted", True))

        self.setting_checks: dict[str, StudioCheckBox] = {}
        toggle_specs = (
            ("auto_boost", "Auto-Boost en alfombras (aumenta la succión automáticamente)"),
            ("ultrasound", "Detección ultrasónica de alfombras"),
            ("carpet_evasion", "Evitar alfombras mientras friega con agua"),
            ("mop_wash_switch", "Lavado periódico automático de mopas"),
            ("hot_water_switch", "Lavado de mopas con agua caliente (60 °C)"),
            ("dry_switch", "Secado automático al finalizar la limpieza"),
            ("use_cleaning_solution", "Usar solución limpiadora en la base"),
            ("switch_disturb", "Modo No Molestar (silenciar avisos nocturnos)"),
            ("sound_switch", "Avisos de voz del robot habilitados"),
        )
        for key, desc in toggle_specs:
            chk = StudioCheckBox(desc)
            chk.setChecked(bool(DEFAULT_ROBOT_SETTINGS.get(key, 1)))
            chk.toggled.connect(lambda checked, k=key: self.run_robot_cmd("setting", key=k, value=1 if checked else 0))
            self.setting_checks[key] = chk
            set_col.addWidget(chk)

        set_col.addStretch()

        splitter.addWidget(settings_card)
        splitter.setSizes([600, 560])
        layout.addWidget(splitter, 1)
        return page

    def _show_drive_key(self, key):
        self._drive_key = key
        mapping = {Qt.Key.Key_W: (self.dpad_fwd, "W · Adelante"),
                   Qt.Key.Key_A: (self.dpad_left, "A · Izquierda"),
                   Qt.Key.Key_S: (self.dpad_back, "S · Atrás"),
                   Qt.Key.Key_D: (self.dpad_right, "D · Derecha"),
                   Qt.Key.Key_Space: (self.dpad_stop, "Espacio · Detener")}
        for code, (control, text) in mapping.items():
            held = key == code
            control.setDown(held)
            control.setProperty("keyHeld", held)
            control.style().unpolish(control); control.style().polish(control)
        self.manual_key_status.setText("Presionando " + mapping[key][1] if key in mapping else
                                       "W adelante · A izquierda · S atrás · D derecha")

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.WindowDeactivate and watched is self and self._drive_key is not None:
            self._show_drive_key(None)
            self.run_robot_cmd("manual", dir_code=4)
        if event.type() not in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            return super().eventFilter(watched, event)
        keys = {Qt.Key.Key_W: 3, Qt.Key.Key_A: 0, Qt.Key.Key_S: 2, Qt.Key.Key_D: 1}
        key = event.key()
        if event.type() == QEvent.Type.KeyRelease and key == self._drive_key:
            if not event.isAutoRepeat():
                self._show_drive_key(None)
                if key != Qt.Key.Key_Space:
                    self.run_robot_cmd("manual", dir_code=4)
            return True
        if not self.isActiveWindow() or self.pages.currentIndex() != 3 or QApplication.activeModalWidget():
            return False
        focus = QApplication.focusWidget()
        if isinstance(focus, (QLineEdit, QComboBox, QAbstractSpinBox, QTextEdit, QPlainTextEdit)):
            return False
        if event.modifiers() != Qt.KeyboardModifier.NoModifier or key not in (*keys, Qt.Key.Key_Space):
            return False
        if event.type() == QEvent.Type.KeyPress and not event.isAutoRepeat():
            if hasattr(self, "control_tabs") and self.control_tabs.currentIndex() != 2:
                self._show_control_tab(2)
            if key == Qt.Key.Key_Space:
                self._show_drive_key(key)
                if self.dpad_stop.isEnabled(): self.run_robot_cmd("manual", dir_code=4)
            elif not self.busy and self.dpad_fwd.isEnabled():
                self._show_drive_key(key)
                self.run_robot_cmd("manual", dir_code=keys[key])
        return True

    def _show_control_tab(self, index: int):
        if hasattr(self, "control_tabs"):
            self.control_tabs.setCurrentIndex(index)
        for i, btn in enumerate(getattr(self, "control_tab_buttons", [])):
            btn.setChecked(i == index)

    def _toggle_dpad_panel(self):
        self._show_control_tab(2)

    def _toggle_map_layer(self, layer: str, checked: bool):
        if layer == "rooms":
            self.lidar_map.show_rooms = checked
        elif layer == "route":
            self.lidar_map.show_route = checked
        elif layer == "carpets":
            self.lidar_map.show_carpets = checked
        elif layer == "grid":
            self.lidar_map.show_grid = checked
        self.lidar_map.update()

    def _on_map_target_selected(self, x_rel: int, y_rel: int, x_abs: int, y_abs: int):
        self._selected_target = (x_rel, y_rel, x_abs, y_abs)
        self.goto_coord_label.setText(f"Destino fijado: celda ({x_rel}, {y_rel}) · coord. absoluta ({x_abs}, {y_abs})")
        self.set_connected(self.library is not None)

    def send_goto_target(self):
        target = getattr(self, "_selected_target", None)
        if not target or not self.library or self.busy:
            return
        x_rel, y_rel, x_abs, y_abs = target
        self.run_robot_cmd("mode", mode=13, x_rel=x_rel, y_rel=y_rel, x_abs=x_abs, y_abs=y_abs)

    def run_robot_cmd(self, action: str, **kwargs):
        if self.library and self.busy and action == "mode" and kwargs.get("mode") == 16:
            cancel = getattr(self.library.remote, "_manual_cancel", None)
            if cancel is not None: cancel.set()
            self._pending_robot_stop = True
            self.status.setText("Detención de misión pendiente de la orden en curso…")
            return
        if self.library and action == "manual" and kwargs.get("dir_code") == 4:
            cancel = getattr(self.library.remote, "_manual_cancel", None)
            if cancel is not None:
                cancel.set()
                self.status.setText("Detención solicitada…")
                return
        if not self.library or self.busy or getattr(self, "_updating_robot_controls", False):
            return
        remote = self.library.remote

        def task(progress):
            msg = execute_robot_command(remote, action, **kwargs)
            if getattr(remote.device, "demo", False):
                return msg, read_state(remote)
            if action == "manual":
                return msg, self.robot_state
            try:
                state = read_state(remote)
            except Exception:
                state = self.robot_state
            return msg, state

        def done(result):
            msg, state = result
            if state is not None:
                self.show_robot_state(state)
            self.status.setText(msg)
            if action == "manual" and not remote.device.demo:
                QTimer.singleShot(50, self.poll_state)

        self.run_job("Enviando orden a la aspiradora…", task, done)

    def set_category(self, key: str):
        self.active_category = key
        for k, btn in self.category_buttons.items():
            btn.blockSignals(True)
            btn.setChecked(k == key)
            btn.blockSignals(False)
        self.filter_sounds()

    def show_page(self, index):
        self.pages.setCurrentIndex(index)
        for i, item in enumerate(self.nav):
            item.setChecked(i == index)
        if hasattr(self, "page_headers") and 0 <= index < len(self.page_headers):
            eyebrow, title = self.page_headers[index]
            self.page_eyebrow.setText(eyebrow)
            self.page_title.setText(title)

    def toggle_theme(self):
        self.theme = "light" if self.theme == "dark" else "dark"
        self.store.set_preference("theme", self.theme)
        set_palette(QApplication.instance(), self.theme)
        self.setStyleSheet(stylesheet(self.theme))
        self.theme_button.setText("Tema claro" if self.theme == "dark" else "Tema oscuro")
        if hasattr(self, "waveform"):
            self.waveform.set_theme(self.theme)
        if hasattr(self, "lidar_map"):
            self.lidar_map.set_theme(self.theme)
        for _, gauge in getattr(self, "consumable_widgets", {}).values():
            gauge.set_theme(self.theme)
        for row in range(self.sounds.rowCount()):
            item = self.sounds.item(row, 3)
            if item:
                item.setForeground(self.state_color(item.text()))

    def state_color(self, state):
        colors = (
            {"Modificado": "#38BDF8", "Original": "#2DD4BF", "Sin backup": "#FBBF24"}
            if self.theme == "dark"
            else {"Modificado": "#1D4ED8", "Original": "#0F766E", "Sin backup": "#B45309"}
        )
        return QColor(colors.get(state, "#94A3B8" if self.theme == "dark" else "#475569"))

    def credential_mode(self):
        self.credentials.setVisible(not self.factory.isChecked())

    def change_profile(self):
        key = self.profile.currentData()
        profile = PROFILES.get(key)
        experimental = profile is None
        self.path_fields.setVisible(experimental or key == "gadnic-z1300")
        self.factory.setVisible(not experimental)
        self.legacy_ssh.setVisible(experimental or key == "gadnic-z1300")
        self.legacy_ssh.setEnabled(experimental)
        self.legacy_ssh.setChecked(bool(profile and profile.legacy_ssh))
        if profile:
            self.directory.setText(profile.directory)
            self.factory.setText(f"Usar acceso de fábrica de {profile.name} (usuario {profile.username})")
        self.factory.setChecked(not experimental)
        self.connection_note.setText(
            "Compatibilidad experimental: requiere SSH y una carpeta de voces conocida. Solo se reemplazan WAV PCM de 16 bits."
            if experimental
            else "Z1300: voces en /usr/default y SSH compatible con ssh-rsa. La huella se verifica antes de enviar la contraseña."
            if key == "gadnic-z1300"
            else "Solo se realiza un intento con las credenciales elegidas."
        )

    def set_connected(self, connected):
        self.connection_card.setVisible(not connected)
        self.connected_card.setVisible(connected)
        self.welcome_card.setVisible(not connected)
        self.empty_space.setVisible(not connected)
        self.pages.setVisible(connected)
        for item in self.nav:
            item.setEnabled(connected)
        if not connected:
            self.show_page(3)
            self.page_eyebrow.setText("RoboControl")
            self.page_title.setText("Conecta tu aspiradora robot")
        else:
            self.show_page(self.pages.currentIndex())
        for widget in (self.search, self.modified_only, self.import_button, self.export_button,
                       self.backup_shortcut, self.backup_button, self.level_button, self.services_button):
            widget.setEnabled(connected and not self.busy)
        for chip in getattr(self, "category_buttons", {}).values():
            chip.setEnabled(connected and not self.busy)
        self.volume_button.setEnabled(bool(connected and not self.busy and self.library and not self.library.snapshot.device.demo))
        self.services_button.setEnabled(bool(connected and not self.busy and self.library and not self.library.snapshot.device.demo))
        simulated = bool(connected and self.library and self.library.snapshot.device.demo)
        self.control_capabilities.setText(
            "DEMOSTRACIÓN · todas las acciones son simuladas." if simulated else
            "DISPONIBLE: mapa, voces y backup. EN PRUEBA: limpieza, succión y movimiento. Agua y estación: sin soporte."
        )
        for heading, text in self.unsupported_headings:
            heading.setText(text if simulated else text + " · SIN SOPORTE")
        self.manual_notice.setText(
            "Mantené W A S D para un tramo breve. Soltá o usá Espacio para detener." if simulated else
            "EN PRUEBA · Mantené W A S D; soltá o usá Espacio para detener. Desde la base puede volver a cargar."
        )
        validated_control = bool(connected and self.library and (simulated or self.library.snapshot.device.profile == "gadnic-ac701"))
        for name in ("dpad_fwd", "dpad_back", "dpad_left", "dpad_right", "btn_locate", "btn_clean_whole",
                     "btn_clean_rooms", "btn_pause", "btn_resume", "btn_quick_map", "btn_dock"):
            control = getattr(self, name, None)
            if control: control.setEnabled(validated_control and not self.busy)
        for name in ("dpad_stop", "btn_stop_mode"):
            control = getattr(self, name, None)
            if control: control.setEnabled(validated_control)
        for control in getattr(self, "suction_buttons", {}).values():
            control.setEnabled(validated_control and not self.busy)
        self.goto_button.setEnabled(bool(validated_control and not self.busy and getattr(self, "_selected_target", None)))
        unsupported = "Lectura disponible. La orden de modificación aún no está validada para el equipo real."
        for controls in (getattr(self, "setting_checks", {}), getattr(self, "water_buttons", {}),
                         getattr(self, "work_mode_buttons", {}), getattr(self, "consumable_reset_buttons", {})):
            for control in controls.values():
                control.setEnabled(simulated and not self.busy)
                control.setToolTip("" if simulated else unsupported)
        for name in ("btn_wash_mop", "btn_dry_mop", "btn_collect_dust", "save_map_button"):
            control = getattr(self, name, None)
            if control:
                control.setEnabled(simulated and not self.busy)
                control.setToolTip("" if simulated else unsupported)
        self.update_selection_buttons()

    def run_job(self, text, function, done=None, error=None):
        if self.busy:
            return
        self.busy = True
        self.player.stop()
        self.status.setText(text)
        self.progress.show()
        for widget in (self.connect_button, self.scan_button, self.refresh_button,
                       self.disconnect_button, self.sounds, self.profile):
            widget.setEnabled(False)
        self.set_connected(self.library is not None)
        job = Job(function)
        self.jobs.append(job)
        job.progress.connect(self.status.setText)

        def finish():
            self.busy = False
            self.progress.hide()
            for widget in (self.connect_button, self.scan_button, self.refresh_button,
                           self.disconnect_button, self.sounds, self.profile):
                widget.setEnabled(True)
            self.set_connected(self.library is not None)
            if getattr(self, "_pending_robot_stop", False):
                self._pending_robot_stop = False
                QTimer.singleShot(0, lambda: self.run_robot_cmd("mode", mode=16))

        def success(result):
            finish()
            if done:
                try:
                    done(result)
                except Exception as exc:
                    self.show_error(exc)

        def failure(exc):
            finish()
            if error:
                error(exc)
            else:
                self.show_error(exc)

        job.success.connect(success)
        job.failure.connect(failure)
        job.finished.connect(lambda: self.jobs.remove(job) if job in self.jobs else None)
        job.finished.connect(job.deleteLater)
        job.start()

    def show_error(self, exc):
        self.status.setText(str(exc))
        QMessageBox.warning(self, "No se pudo completar", str(exc))

    def connect_device(self):
        if self.busy:
            return
        self.automatic_attempt = False
        self.auto_retry = False
        profile = PROFILES.get(self.profile.currentData())
        factory = self.factory.isChecked() and profile is not None
        username = profile.username if factory else (self.user.text().strip() or "root")
        password = self.password.text()
        if not password and self.last_options and self.last_options.host == self.ip.text().strip() and self.last_options.username == username and self.last_options.profile == self.profile.currentData():
            password = self.last_options.password
        self.options = ConnectionOptions(
            self.ip.text().strip(),
            username,
            profile.password if factory else password,
            self.directory.text().strip(),
            self.profile.currentData(),
            legacy_ssh=self.legacy_ssh.isChecked(),
        )
        self.perform_connection()

    def perform_connection(self):
        options = self.options
        assert options is not None

        def connect(progress):
            progress("Conectando por SSH y leyendo la biblioteca…")
            remote = SSHRemote.connect(options, self.store.root / "known_hosts")
            try:
                return Library(remote, self.store)
            except Exception:
                remote.close()
                raise

        def failed(exc):
            if self.automatic_attempt:
                self.options = None
                self.connection_badge.setText("Sin conexión")
                self.status.setText("No se pudo reconectar. " + str(exc))
                if isinstance(exc, TrustRequired) or "huella" in str(exc).lower() or "rechazó el acceso" in str(exc):
                    self.auto_retry = False
                return
            if isinstance(exc, TrustRequired):
                answer = QMessageBox.question(
                    self,
                    "Reconocer esta aspiradora",
                    f"Primera conexión a {exc.host}.\n\nHuella pública SSH:\n{exc.fingerprint}\n\n"
                    "Comprueba que la IP corresponda a tu aspiradora. ¿Guardar esta huella y continuar?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel,
                )
                if answer == QMessageBox.StandardButton.Yes:
                    self.options = replace(options, approved_fingerprint=exc.fingerprint)
                    self.perform_connection()
                else:
                    self.options = None
                    self.status.setText("Conexión cancelada. No se enviaron credenciales al equipo desconocido.")
            else:
                self.options = None
                self.show_error(exc)

        self.run_job("Conectando…", connect, self.load_library, failed)

    def load_library(self, library):
        if self.library and self.library is not library:
            self.library.close()
        self.library = library
        options = self.options
        if options and not library.snapshot.device.demo:
            self.last_options = replace(options, approved_fingerprint="")
            self.auto_retry = self.remember_connection.isChecked()
            if self.remember_connection.isChecked():
                save_connection(self.store, options, factory=self.factory.isChecked(), automatic=True)
        self.options = None
        self.password.clear()
        device = library.snapshot.device
        self.connection_badge.setText("Demostración · tonos" if device.demo else "Conectado")
        self.device_label.setText(device.title + " · " + device.host)
        self.device_detail.setText(device.directory + "  ·  " + ("MODO SIMULACIÓN" if device.demo else device.fingerprint[:28] + "…"))
        self.set_connected(True)
        self.show_page(3)
        self.render_library()
        self.robot_state = None
        if device.demo:
            self.show_robot_state(demo_robot_state(library.remote))
        else:
            self.robot_state_label.setText("Comprobando estado…")
            QTimer.singleShot(100, self.poll_state)
        self.status.setText(
            "Demostración: sonidos y mapa LiDAR simulados; explora Mapa y Control o prueba el reemplazo de voces."
            if device.demo
            else "Biblioteca leída. Explora Mapa y Control, revisa consumibles o gestiona los sonidos."
        )

    def demo(self):
        if self.busy:
            return
        self.load_library(Library(DemoRemote(), self.store))

    def disconnect(self, *, lost=False):
        if self.busy:
            return
        self.player.stop()
        if self.library:
            self.library.close()
        self.library = None
        self.options = None
        if not lost:
            self.auto_retry = False
        self.selected_name = ""
        self.pending = None
        self.sounds.setRowCount(0)
        self.count_label.setText("Conecta un robot para explorar sus sonidos.")
        self.connection_badge.setText("Sin conexión")
        self.set_connected(False)
        self.status.setText("Desconectado. Tus backups y referencias siguen guardados en este PC.")

    def forget_last_connection(self):
        forget_connection(self.store)
        self.last_options = None
        self.auto_retry = False
        self.remember_connection.blockSignals(True)
        self.remember_connection.setChecked(False)
        self.remember_connection.blockSignals(False)

    def restore_connection(self):
        record, options = last_connection(self.store)
        if not record or not options:
            return
        index = self.profile.findData(options.profile)
        self.profile.setCurrentIndex(index if index >= 0 else self.profile.findData("experimental"))
        self.ip.setText(options.host)
        self.user.setText(options.username)
        self.directory.setText(options.directory)
        self.legacy_ssh.setChecked(options.legacy_ssh)
        self.factory.setChecked(bool(record.get("factory")))
        if not record.get("factory"):
            self.password.setText(options.password)
        self.remember_connection.setChecked(bool(record.get("automatic")))
        self.last_options = options
        self.auto_retry = bool(record.get("automatic") and options.password)
        if self.auto_retry:
            QTimer.singleShot(250, self.reconnect_last)
        elif not options.password:
            self.status.setText("Último equipo recordado. Ingresa la contraseña para conectar.")

    def reconnect_last(self):
        if self.shutting_down or self.busy or self.library or not self.auto_retry or not self.last_options:
            return
        self.options = self.last_options
        self.automatic_attempt = True
        self.perform_connection()

    def poll_state(self):
        if self.shutting_down or self.busy or self.polling:
            return
        if not self.library:
            self.reconnect_last()
            return
        if self.library.snapshot.device.demo or not hasattr(self.library.remote, "run"):
            return
        library = self.library
        self.polling = True
        job = Job(lambda progress: read_state(library.remote))
        self.jobs.append(job)

        def success(state):
            if self.library is library:
                self.show_robot_state(state)

        def failure(exc):
            if self.library is library and not self.busy:
                self.disconnect(lost=True)
                self.connection_badge.setText("Conexión perdida")
                self.status.setText(
                    "La aspiradora no responde. "
                    + ("Volveré a intentar con el último equipo." if self.auto_retry else "Pulsa Conectar para volver a intentar.")
                )

        job.success.connect(success)
        job.failure.connect(failure)

        def finished():
            self.polling = False
            if job in self.jobs:
                self.jobs.remove(job)

        job.finished.connect(finished)
        job.finished.connect(job.deleteLater)
        job.start()

    def show_robot_state(self, state):
        self.robot_state = state
        battery = f"Batería {state.battery}%" if state.battery is not None else "Batería n/d"
        activity = state.activity or (f"Modo firmware {state.firmware_mode}" if state.firmware_mode is not None else "Actividad n/d")
        volume = f"Salida {state.volume}%" if state.volume is not None else "Volumen por archivos"
        if state.app_volume is not None:
            volume += f" · app {state.app_volume}%"
        signal = f"  ·  Wi-Fi {state.wifi_rssi} dBm" if state.wifi_rssi is not None else ""
        self.robot_state_label.setText(f"{battery}  ·  {activity}{signal}  ·  {volume}  ·  {state.checked_at[11:19]} UTC")
        self.robot_state_label.setToolTip(
            "Fuente: "
            + state.telemetry_source
            + (". Código de actividad aún sin equivalencia confirmada." if state.firmware_mode is not None else "")
            + (". Telemetría 8086 no disponible: " + state.telemetry_error if state.telemetry_error else "")
        )
        is_demo = bool(self.library and self.library.snapshot.device.demo)
        self.connection_badge.setText("Demostración · tonos y radar" if is_demo else "Conectado · estado actualizado")

        # Update Map & Control Dashboard KPIs and selectors
        self._updating_robot_controls = True
        try:
            if hasattr(self, "kpi_mode_val"):
                self.kpi_mode_val.setText(activity)
            if hasattr(self, "kpi_battery_val"):
                bat_str = f"{state.battery}%" if state.battery is not None else "n/d"
                wifi_str = f" · {state.wifi_rssi} dBm" if state.wifi_rssi is not None else ""
                self.kpi_battery_val.setText(bat_str + wifi_str)
            if hasattr(self, "kpi_area_val") and state.clean_area_total_m2:
                self.kpi_area_val.setText(f"{state.clean_area_total_m2:,} m²")
            if hasattr(self, "kpi_cycles_val") and state.clean_count_total:
                hours = state.clean_time_total_min / 60.0
                self.kpi_cycles_val.setText(f"{state.clean_count_total} ciclos · {hours:.1f} h")
            if hasattr(self, "lidar_map") and state.map_frame is not None:
                self.lidar_map.set_map_frame(state.map_frame)

            settings = state.robot_settings or {}
            if "suction_model" in settings and hasattr(self, "suction_buttons"):
                cur_s = settings["suction_model"]
                for lvl, btn in self.suction_buttons.items():
                    btn.setChecked(lvl == cur_s)
            if "cistern" in settings and hasattr(self, "water_buttons"):
                cur_w = settings["cistern"]
                for lvl, btn in self.water_buttons.items():
                    btn.setChecked(lvl == cur_w)
            if "clean_work_mode" in settings and hasattr(self, "work_mode_buttons"):
                cur_m = settings["clean_work_mode"]
                for wm, btn in self.work_mode_buttons.items():
                    btn.setChecked(wm == cur_m)
            for key, chk in getattr(self, "setting_checks", {}).items():
                if key in settings:
                    chk.blockSignals(True)
                    chk.setChecked(bool(settings[key]))
                    chk.blockSignals(False)

            consumables = state.consumables or {}
            for key, (pct_lbl, gauge) in getattr(self, "consumable_widgets", {}).items():
                if key in consumables:
                    val = consumables[key]
                    pct_lbl.setText(f"{val:.0f}%")
                    gauge.set_value(val)
                    gauge.show()
                else:
                    pct_lbl.setText("Sin lectura")
                    gauge.hide()
        finally:
            self._updating_robot_controls = False

    def show_services(self):
        if not self.library or self.busy or self.library.snapshot.device.demo:
            return
        remote = self.library.remote

        def show(entries):
            dialog = QDialog(self)
            dialog.setWindowTitle("Servicios de la aspiradora")
            dialog.resize(820, 380)
            layout = QVBoxLayout(dialog)
            layout.addWidget(label("DIAGNÓSTICO PASIVO DE PUERTOS", "Eyebrow"))
            layout.addWidget(label("Servicios de la aspiradora", "PageTitle"))
            layout.addWidget(label("Consulta de puertos y recepción de datos, sin órdenes de movimiento.", "Muted", True))
            listing = table(["Puerto", "Estado", "Proceso", "Información"])
            listing.setRowCount(len(entries))
            listing.verticalHeader().setDefaultSectionSize(70)
            listing.setColumnWidth(0, 65)
            listing.setColumnWidth(1, 100)
            listing.setColumnWidth(2, 120)
            listing.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
            listing.setWordWrap(True)
            for row, entry in enumerate(entries):
                for column, value in enumerate((str(entry.port), "Disponible" if entry.available else "Sin respuesta", entry.process, entry.detail)):
                    listing.setItem(row, column, QTableWidgetItem(value))
            layout.addWidget(listing, 1)
            layout.addWidget(button("Cerrar", dialog.accept))
            dialog.exec()

        self.run_job("Consultando los servicios de la aspiradora…", lambda progress: inspect_services(remote), show)

    def change_robot_volume(self):
        if not self.library or self.busy or self.library.snapshot.device.demo:
            return

        def choose(state):
            self.show_robot_state(state)
            if state.volume is None:
                QMessageBox.information(self, "Volumen", "Este firmware no expone un control compatible. Usa Voces más fuertes para aumentar el nivel de los audios.")
                return
            value, ok = QInputDialog.getInt(self, "Volumen del robot", "Volumen de salida (%)", state.volume, 0, 100)
            if ok:
                remote = self.library.remote
                self.run_job(
                    "Ajustando el volumen del robot…",
                    lambda progress: set_volume(remote, value),
                    lambda result: (self.show_robot_state(result), self.status.setText("Volumen de salida verificado. El firmware puede reajustarlo después.")),
                )

        self.run_job("Leyendo el volumen…", lambda progress: read_state(self.library.remote), choose)

    def increase_voice_level(self):
        if not self.library or self.busy:
            return
        writable = [n for n, s in self.library.snapshot.sounds.items() if s.info and s.info.format.width == 2 and s.info.duration <= 30]
        if not writable:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Voces más fuertes")
        layout = QVBoxLayout(dialog)
        layout.addWidget(label("GANANCIA Y LIMITADOR ACÚSTICO", "Eyebrow"))
        layout.addWidget(label("Aumentar el nivel de los archivos", "CardTitle"))
        layout.addWidget(label("El limitador evita saturación. El backup conserva el volumen original.", "Muted", True))
        scope = ChoiceBox()
        if self.selected_name in writable:
            scope.addItem("Solo el sonido seleccionado", [self.selected_name])
        scope.addItem(f"Los {len(writable)} sonidos actuales", writable)
        layout.addWidget(scope)
        gain = ChoiceBox()
        for db in (3, 6, 9, 12):
            gain.addItem(f"+{db} dB", db)
        gain.setCurrentIndex(gain.findData(DEFAULT_GAIN_DB))
        layout.addWidget(gain)
        layout.addWidget(label("Para un pack nuevo, elige el aumento en su pantalla de revisión. Aumentar varias veces el mismo archivo acumula el cambio.", "Muted", True))
        controls = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        controls.button(QDialogButtonBox.StandardButton.Ok).setText("Preparar cambios")
        controls.accepted.connect(dialog.accept)
        controls.rejected.connect(dialog.reject)
        layout.addWidget(controls)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        names, db = scope.currentData(), gain.currentData()
        source = {n: self.library.snapshot.sounds[n].data for n in names}

        def prepared(data):
            if len(names) == 1:
                name = names[0]
                self.pending, self.pending_name = data[name], name
                self.pending_label.setText(f"Volumen +{db} dB · escucha la prueba antes de reemplazar")
                self.waveform.set_audio(self.pending, pending=True, label_text=f"NUEVO NIVEL +{db} dB")
                self.update_selection_buttons()
            else:
                if QMessageBox.question(
                    self,
                    "Aplicar volumen",
                    f"¿Aumentar +{db} dB los {len(names)} sonidos?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel,
                ) == QMessageBox.StandardButton.Yes:
                    self.apply_replacements(data)

        self.run_job("Aumentando el nivel de las voces…", lambda progress: {n: boost_audio(data, db) for n, data in source.items()}, prepared)

    def render_library(self):
        if not self.library:
            return
        snapshot = self.library.snapshot
        state = self.store.state(snapshot.device)
        selected = self.selected_name
        self.sounds.blockSignals(True)
        self.sounds.setRowCount(len(snapshot.sounds))
        changed = 0
        names = sorted(snapshot.sounds, key=lambda n: sound_order(n, self.reference(n)))
        selected_row = 0
        mono_font = QFont("Consolas", 10)
        cat_counts = {k: 0 for k, _ in CATEGORIES}
        for i, name in enumerate(names):
            sound = snapshot.sounds[name]
            info = sound.info
            original = state["original"].get(name)
            modified = bool(original and original["sha256"] != sound.hash)
            changed += modified
            ref_text = self.reference(name)
            cat = sound_category(name, ref_text)
            cat_counts["all"] += 1
            cat_counts[cat] = cat_counts.get(cat, 0) + 1
            if is_frequent_sound(name):
                cat_counts["frequent"] += 1
            values = [
                ref_text,
                name,
                f"{info.duration:.1f} s" if info else "Otro formato",
                "Modificado" if modified else "Original" if original else "Sin backup",
            ]
            for col, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, name)
                item.setToolTip(text)
                if col == 0:
                    font = item.font()
                    font.setWeight(QFont.Weight.DemiBold)
                    item.setFont(font)
                elif col in (1, 2):
                    item.setFont(mono_font)
                elif col == 3:
                    font = item.font()
                    font.setWeight(QFont.Weight.Bold)
                    item.setFont(font)
                    item.setForeground(self.state_color(text))
                self.sounds.setItem(i, col, item)
            if name == selected:
                selected_row = i

        for key, title in CATEGORIES:
            if key in self.category_buttons:
                self.category_buttons[key].setText(f"{title} ({cat_counts.get(key, 0)})")

        self.sounds.blockSignals(False)
        self.filter_sounds()
        if self.sounds.isRowHidden(selected_row):
            selected_row = next((r for r in range(self.sounds.rowCount()) if not self.sounds.isRowHidden(r)), -1)
        if selected_row >= 0:
            self.sounds.selectRow(selected_row)
        else:
            self.sounds.clearSelection()
        self.select_sound()

        backed = self.store.has_original(snapshot)
        self.backup_notice.setText(
            f"Backup verificado guardado · {len(state['original'])} originales protegidos · {changed} modificado(s)."
            if backed
            else "Todavía no hay una copia original completa. Antes del primer cambio te pediremos crearla."
        )
        self.notice_card.setObjectName("HealthyCard" if backed else "NoticeCard")
        self.notice_card.style().unpolish(self.notice_card)
        self.notice_card.style().polish(self.notice_card)
        self.backup_shortcut.setText("Backup guardado" if backed else "Crear backup")
        self.backup_button.setText("Backup guardado" if backed else "Crear backup")
        created = state.get("original_created_at", "")[:16].replace("T", " ")
        self.backup_summary.setText(
            f"Backup guardado · {len(state['original'])} sonidos\nCreado: {created} UTC"
            if backed
            else "Todavía no guardaste el original de este robot."
        )
        self.export_backup_button.setEnabled(backed and not self.busy)
        self.restore_all_button.setEnabled(changed > 0 and not self.busy)

        events = list(reversed(state["history"]))
        self.history.setRowCount(len(events))
        statuses = {
            "ok": "Completado",
            "pending": "Inicio registrado",
            "rolled_back": "Cambios recuperados",
            "incomplete": "Revisar recuperación",
        }
        actions = {"backup": "Backup", "replace": "Reemplazo", "restore": "Restauración"}
        for i, event in enumerate(events):
            for col, text in enumerate((
                event["at"][:16].replace("T", " ") + " UTC",
                actions.get(event["action"], event["action"]),
                event["detail"],
                statuses.get(event["status"], event["status"]),
            )):
                self.history.setItem(i, col, QTableWidgetItem(text))

    def reference(self, name):
        assert self.library
        return self.store.label(self.library.snapshot.device, name)

    def filter_sounds(self):
        query = self.search.text().casefold().strip()
        cat = getattr(self, "active_category", "all")
        visible = 0
        for row in range(self.sounds.rowCount()):
            item = self.sounds.item(row, 0)
            if not item:
                continue
            name = item.data(Qt.ItemDataRole.UserRole) or self.sounds.item(row, 1).text()
            ref_text = item.text()
            haystack = ref_text + " " + self.sounds.item(row, 1).text()
            modified = self.sounds.item(row, 3).text() == "Modificado"
            cat_match = (
                True
                if cat == "all"
                else is_frequent_sound(name)
                if cat == "frequent"
                else sound_category(name, ref_text) == cat
            )
            show = query in haystack.casefold() and (not self.modified_only.isChecked() or modified) and cat_match
            self.sounds.setRowHidden(row, not show)
            visible += show
        total = self.sounds.rowCount()
        self.count_label.setText(f"{visible} de {total} sonidos · Doble clic en una fila para reproducir en PC.")
        selected = self.sounds.selectionModel().selectedRows()
        if selected and self.sounds.isRowHidden(selected[0].row()):
            first = next((r for r in range(total) if not self.sounds.isRowHidden(r)), -1)
            self.sounds.selectRow(first) if first >= 0 else self.sounds.clearSelection()

    def select_sound(self):
        rows = self.sounds.selectionModel().selectedRows()
        self.selected_name = self.sounds.item(rows[0].row(), 0).data(Qt.ItemDataRole.UserRole) if rows else ""
        self.pending = None
        self.pending_name = ""
        self.pending_label.setText("WAV, MP3, OGG o FLAC · hasta 30 s")
        if self.library and self.selected_name:
            sound = self.library.snapshot.sounds[self.selected_name]
            self.sound_title.setText(self.reference(sound.name))
            self.sound_title.setToolTip(self.reference(sound.name))
            self.sound_filename.setText(sound.name)
            info = sound.info
            self.sound_format.setText(
                info.format.description
                if info
                else "Formato experimental · solo se reemplazan WAV PCM 16-bit."
            )
            self.waveform.set_audio(sound.data, pending=False, label_text="ACTUAL EN ROBOT")
        else:
            self.sound_title.setText("Elige un sonido")
            self.sound_filename.setText("—")
            self.sound_format.setText("Su nombre original se conserva.")
            self.waveform.set_audio(None, pending=False, label_text="SIN SELECCIÓN")
        self.update_selection_buttons()

    def update_selection_buttons(self):
        valid = bool(self.library and self.selected_name and not self.busy)
        for widget in (self.play_button, self.edit_label_button):
            widget.setEnabled(valid)
        sound = self.library.snapshot.sounds.get(self.selected_name) if self.library else None
        writable = bool(valid and sound and sound.info and sound.info.format.width == 2)
        self.choose_button.setEnabled(writable)
        self.replace_button.setEnabled(writable and self.pending is not None and self.pending_name == self.selected_name)
        self.preview_pending.setEnabled(valid and self.pending is not None)
        real_robot = bool(valid and self.library and not self.library.snapshot.device.demo)
        self.robot_play_button.setEnabled(bool(real_robot and sound and sound.info and sound.info.format.width == 2 and sound.info.duration <= 30))
        self.robot_pending_button.setEnabled(bool(real_robot and self.pending is not None))
        original = self.store.state(self.library.snapshot.device)["original"].get(self.selected_name) if valid else None
        self.play_original_button.setEnabled(bool(valid and original))
        self.restore_button.setEnabled(bool(valid and original and self.store.modified(self.library.snapshot, self.selected_name)))
        if hasattr(self, "restore_all_button"):
            self.restore_all_button.setEnabled(bool(self.library and not self.busy and any(self.store.modified(self.library.snapshot, n) for n in self.library.snapshot.sounds)))
        if self.library:
            backed = self.store.has_original(self.library.snapshot)
            for control in (self.backup_shortcut, self.backup_button):
                control.setEnabled(not self.busy and not backed)
                control.setToolTip("El backup ya está guardado y se conserva para restaurar." if backed else "Guarda los sonidos antes de cambiarlos.")
        if hasattr(self, "export_backup_button"):
            self.export_backup_button.setEnabled(bool(self.library and not self.busy and self.store.has_original(self.library.snapshot)))

    def play_bytes(self, data, suffix=".wav"):
        path = self.store.root / "cache" / (digest(data) + suffix)
        if not path.exists():
            atomic_bytes(path, data)
        self.player.stop()
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.player.play()

    def play(self, original=False):
        if not self.library or not self.selected_name:
            return
        try:
            sound = self.store.original(self.library.snapshot.device, self.selected_name) if original else self.library.snapshot.sounds[self.selected_name]
            self.waveform.set_audio(sound.data, pending=False, label_text="BACKUP ORIGINAL" if original else "ACTUAL EN ROBOT")
            self.play_bytes(sound.data, Path(sound.name).suffix)
        except Exception as exc:
            self.show_error(exc)

    def play_pending(self):
        if self.pending:
            self.waveform.set_audio(self.pending, pending=True, label_text="NUEVO AUDIO · LISTO")
            self.play_bytes(self.pending)

    def test_robot(self, pending=False):
        if not self.library or not self.selected_name or self.library.snapshot.device.demo:
            return
        name = self.selected_name
        data = self.pending if pending else None
        if pending and data is None:
            return
        remote = self.library.remote
        self.run_job(
            "Reproduciendo una prueba por el parlante del robot…",
            lambda progress: remote.play_audio(name, data),
            lambda result: self.status.setText("Prueba terminada. No se reemplazó ninguna voz ni se envió movimiento. Si no se oyó, revisa la salida y el volumen en la app del robot."),
        )

    def update_player(self, position):
        if not self.seek.isSliderDown():
            self.seek.setValue(position)
        dur = self.player.duration()
        if hasattr(self, "waveform"):
            self.waveform.set_progress(position / dur if dur > 0 else 0.0)

        def fmt(ms):
            return f"{ms // 60000}:{ms // 1000 % 60:02d}"

        self.player_time.setText(fmt(position) + " / " + fmt(dur))

    def edit_label(self):
        if not self.library or not self.selected_name:
            return
        name = self.selected_name
        text, accepted = QInputDialog.getText(self, "Editar referencia", "¿Qué dice este sonido o cuándo se reproduce?", text=self.reference(name))
        if accepted:
            try:
                self.store.set_label(self.library.snapshot.device, name, text)
                self.render_library()
            except Exception as exc:
                self.show_error(exc)

    def choose_replacement(self):
        if not self.library or not self.selected_name:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Elegir un audio", "", "Audio (*.wav *.mp3 *.ogg *.flac *.m4a);;Todos los archivos (*)")
        if not path:
            return
        name = self.selected_name
        target = self.library.snapshot.sounds[name].info.format

        def ready(data):
            if name != self.selected_name:
                return
            self.pending = data
            self.pending_name = name
            self.pending_label.setText(Path(path).name + f" · {inspect_wav(data).duration:.1f} s · listo")
            self.pending_label.setToolTip(Path(path).name)
            self.waveform.set_audio(data, pending=True, label_text="NUEVO AUDIO · +12 dB")
            self.update_selection_buttons()
            self.status.setText("Archivo listo. Pulsa Reemplazar sonido para instalarlo.")

        self.run_job("Adaptando el audio al formato de tu robot…", lambda progress: convert_audio(Path(path), target, DEFAULT_GAIN_DB), ready)

    def needs_backup(self, names):
        assert self.library
        if self.store.has_original(self.library.snapshot, names):
            return False
        box = QMessageBox(self)
        box.setWindowTitle("Primero, una copia original")
        box.setText("Antes de reemplazar una voz, guarda los sonidos actuales para poder restaurarlos.")
        box.setInformativeText("Esta primera copia se conserva aunque cambies un sonido varias veces.")
        create = box.addButton("Crear backup y continuar", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return True if box.clickedButton() is create else None

    def replace_selected(self):
        if not self.library or self.pending is None or self.pending_name != self.selected_name:
            return
        name, data = self.selected_name, self.pending
        self.apply_replacements({name: data})

    def apply_replacements(self, replacements, imported_labels=None):
        assert self.library
        backup = self.needs_backup(list(replacements))
        if backup is None:
            return
        library = self.library

        def apply(progress):
            if backup:
                progress("Guardando y verificando el primer backup…")
                library.backup()
            result = library.apply(replacements, progress=progress)
            for name, text in (imported_labels or {}).items():
                if text:
                    self.store.set_label(result.device, name, text)
            return result

        def done(snapshot):
            self.render_library()
            self.status.setText(f"{len(replacements)} sonido(s) reemplazado(s) y verificado(s). Puedes restaurarlos cuando quieras.")

        def failed(exc):
            self.render_library()
            self.show_error(exc)

        self.run_job("Preparando el reemplazo…", apply, done, failed)

    def create_backup(self):
        if self.library and self.store.has_original(self.library.snapshot):
            self.status.setText("El backup ya está guardado. Puedes restaurarlo desde Backup.")
            return
        if self.library:
            self.run_job(
                "Guardando un backup completo de la biblioteca…",
                lambda progress: self.library.backup(),
                lambda result: (self.render_library(), self.status.setText("Backup completo y verificado. Los primeros originales se conservan.")),
            )

    def export_backup(self):
        if not self.library:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Guardar copia original", "vozlab-originales.zip", "Backup ZIP (*.zip)")
        if path:
            self.run_job(
                "Exportando el backup original…",
                lambda progress: self.store.export_backup(self.library.snapshot.device, Path(path)),
                lambda result: self.status.setText("Copia original exportada en " + path),
            )

    def restore_selected(self):
        if self.library and self.selected_name:
            name = self.selected_name
            self.run_job(
                "Restaurando el sonido original…",
                lambda progress: self.library.restore(name, progress),
                lambda result: (self.render_library(), self.status.setText("Original restaurado y verificado: " + name)),
            )

    def restore_all(self):
        if not self.library:
            return
        names = [n for n in self.library.snapshot.sounds if self.store.modified(self.library.snapshot, n)]
        if not names:
            return
        if QMessageBox.question(
            self,
            "Restaurar originales",
            f"Se restaurarán {len(names)} sonidos modificados desde el primer backup. ¿Continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) != QMessageBox.StandardButton.Yes:
            return
        replacements = {n: self.store.original(self.library.snapshot.device, n).data for n in names}
        self.run_job(
            "Restaurando los originales…",
            lambda progress: self.library.apply(replacements, restoring=True, progress=progress),
            lambda result: (self.render_library(), self.status.setText("Todos los sonidos modificados fueron restaurados.")),
        )

    def refresh(self):
        if self.library:
            self.run_job(
                "Actualizando la biblioteca…",
                lambda progress: self.library.refresh(),
                lambda result: (self.render_library(), self.status.setText("Biblioteca actualizada desde la aspiradora.")),
            )

    def open_voicepacks(self):
        if self.busy:
            return
        dialog = PackBrowserDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.pack and self.library:
            self.review_pack(dialog.pack, dialog.gain.currentData())

    def import_pack(self):
        if not self.library:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Abrir un pack VozLab", "", "Pack VozLab (*.zip)")
        if path:
            self.run_job("Validando el pack…", lambda progress: read_pack(Path(path)), self.review_pack)

    def review_pack(self, pack, gain_db=DEFAULT_GAIN_DB):
        assert self.library
        dialog = ImportDialog(pack, self.library.snapshot, self)
        dialog.gain.setCurrentIndex(dialog.gain.findData(gain_db))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        selected = dialog.selected()
        gain_db = dialog.gain.currentData()
        library = self.library

        def prepare(progress):
            replacements, labels = {}, {}
            with tempfile.TemporaryDirectory(prefix="vozlab-pack-") as temp:
                for i, (entry, target) in enumerate(selected):
                    progress(f"Adaptando audio {i + 1} de {len(selected)}…")
                    data = entry.data
                    target_format = library.snapshot.sounds[target].info.format
                    if gain_db or inspect_wav(data).format != target_format:
                        source = Path(temp) / f"{i}.wav"
                        source.write_bytes(data)
                        data = convert_audio(source, target_format, gain_db)
                    replacements[target] = data
                    labels[target] = entry.label
            return replacements, labels

        self.run_job("Preparando los audios del pack…", prepare, lambda result: self.apply_replacements(*result))

    def export_pack(self):
        if not self.library:
            return
        dialog = ExportDialog(self.library, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        selected = dialog.selected()
        if not selected:
            self.show_error(VozLabError("Marca al menos un sonido para crear el pack."))
            return
        path, _ = QFileDialog.getSaveFileName(self, "Guardar el pack", "mis-voces.vozlab.zip", "Pack VozLab (*.zip)")
        if path:
            snapshot = self.library.snapshot
            sounds = [snapshot.sounds[n] for n in selected]
            labels = {n: self.reference(n) for n in selected}
            self.run_job(
                "Creando el pack…",
                lambda progress: write_pack(Path(path), dialog.name.text(), sounds, labels, snapshot.device.profile),
                lambda result: self.status.setText("Pack creado. Puedes importarlo desde otro VozLab."),
            )

    def scan(self):
        networks = [network for _, network in local_networks()]
        if not networks:
            value, accepted = QInputDialog.getText(self, "Red local", "No se detectó una red. Ingresa la red a explorar (máximo /24):")
            if not accepted or not value.strip():
                return
            networks = [value.strip()]
        self.candidates = []
        self.results_button.hide()
        self.run_job(
            "Buscando equipos en las redes locales…",
            lambda progress: scan_networks(networks, progress),
            self.discovery_finished,
        )

    def discovery_finished(self, candidates):
        self.candidates = candidates
        self.results_button.setVisible(bool(candidates))
        if not candidates:
            QMessageBox.information(self, "Sin candidatos", "No se encontraron equipos con SSH. Puedes ingresar la IP que muestra la app del robot.")
            self.status.setText("Búsqueda terminada. También puedes ingresar una IP manualmente.")
            return
        preferred = preferred_candidate(candidates)
        if preferred:
            self.select_candidate(preferred)
            self.connect_device()
        else:
            self.show_candidates()

    def select_candidate(self, candidate):
        self.ip.setText(candidate.host)
        if candidate.profile:
            self.profile.setCurrentIndex(self.profile.findData(candidate.profile))
        identity = " · MAC " + candidate.mac if candidate.mac else ""
        self.status.setText(
            candidate.host
            + identity
            + " · "
            + candidate.note
            + ". Pulsa Conectar para leer sus audios o Ver equipos encontrados para elegir otro."
        )

    def show_candidates(self):
        if self.busy or not self.candidates:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Equipos encontrados")
        dialog.resize(760, 540)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label("DETECCIÓN EN RED LOCAL", "Eyebrow"))
        layout.addWidget(label("Compara la IP o la MAC con la información de la app del robot. El modelo sugerido debe comprobarse al conectar.", "Muted", True))
        listing = QListWidget()
        listing.setAccessibleName("Equipos encontrados en la red local")
        listing.setWordWrap(True)
        for candidate in self.candidates:
            item = QListWidgetItem(candidate.description)
            item.setData(Qt.ItemDataRole.UserRole, candidate)
            listing.addItem(item)
        current = next((i for i, c in enumerate(self.candidates) if c.host == self.ip.text()), 0)
        listing.setCurrentRow(current)
        listing.itemDoubleClicked.connect(dialog.accept)
        layout.addWidget(listing)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Usar este equipo")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted and listing.currentItem():
            self.select_candidate(listing.currentItem().data(Qt.ItemDataRole.UserRole))

    def check_updates(self, *, silent: bool = False):
        if self.shutting_down or self._checking_updates:
            return
        self._checking_updates = True
        if not silent:
            self.check_updates_button.setEnabled(False)
            self.update_status_label.setText("Consultando GitHub Releases…")
        job = Job(lambda progress: check_for_updates())
        self.jobs.append(job)

        def success(info: UpdateInfo):
            self.available_update = info if info.is_newer else None
            if info.is_newer:
                self.update_badge_button.setText(f"Actualizar a v{info.latest_version}")
                self.update_badge_button.show()
                self.install_update_button.setText(f"Instalar v{info.latest_version}")
                self.install_update_button.show()
                self.update_status_label.setText(
                    f"Nueva versión disponible: v{info.latest_version} (actual: v{info.current_version})."
                )
                if not silent:
                    self.status.setText(f"Nueva versión v{info.latest_version} disponible.")
            else:
                self.update_badge_button.hide()
                self.install_update_button.hide()
                self.update_status_label.setText(f"RoboControl está actualizado (v{info.current_version}).")
                if not silent:
                    self.status.setText(f"Ya tienes la última versión (v{info.current_version}).")

        def failure(exc):
            if not silent:
                self.update_status_label.setText("No se pudo comprobar si hay actualizaciones.")
                self.status.setText("Error al buscar actualizaciones: " + str(exc))

        def finished():
            self._checking_updates = False
            self.check_updates_button.setEnabled(True)
            if job in self.jobs:
                self.jobs.remove(job)

        job.success.connect(success)
        job.failure.connect(failure)
        job.finished.connect(finished)
        job.finished.connect(job.deleteLater)
        job.start()

    def install_or_open_update(self):
        info = self.available_update
        if not info or self.busy:
            return
        notes_preview = (info.notes[:280] + "…") if len(info.notes) > 280 else info.notes
        can_auto = can_self_update() and bool(info.asset_url)
        prompt = (
            f"Hay una nueva versión de RoboControl: v{info.latest_version} (actual: v{info.current_version}).\n\n"
            + (notes_preview + "\n\n" if notes_preview else "")
            + (
                "¿Descargar, verificar SHA-256 e instalar automáticamente ahora? Tus voicepacks y backups se conservan."
                if can_auto
                else "¿Abrir la página de descargas de GitHub para obtener la nueva versión?"
            )
        )
        answer = QMessageBox.question(
            self,
            f"Actualizar a v{info.latest_version}",
            prompt,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Yes,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if not can_auto:
            QDesktopServices.openUrl(QUrl(info.release_url))
            return

        def apply_update(source_dir: Path):
            launch_windows_updater(source_dir)
            self.shutting_down = True
            if self.library:
                self.library.close()
            self.state_timer.stop()
            self.player.stop()
            QApplication.instance().quit()

        self.run_job(
            f"Descargando RoboControl v{info.latest_version}…",
            lambda progress: download_and_stage_update(info, progress=progress),
            apply_update,
        )

    def show_help(self):
        QMessageBox.information(
            self,
            "Cómo funciona RoboControl",
            "1. Conecta el PC y la aspiradora a la misma red. Busca el equipo o ingresa la IP de su app.\n\n"
            "2. Elige el perfil de tu aspiradora (AC701, Z1300 u otro modelo), conecta por SSH y reconoce su huella pública la primera vez.\n\n"
            "3. Desde Mapa y Limpieza puedes ver el mapa LiDAR, iniciar limpiezas, enviar el robot a un punto del mapa o moverlo manualmente con el D-Pad.\n\n"
            "4. Desde Mantenimiento y Voces puedes revisar el desgaste de repuestos, controlar la estación base y personalizar los avisos de voz con backup automático.\n\n"
            "La demostración usa tonos y mapa simulados sin conectar a un robot físico.",
        )

    def closeEvent(self, event):
        if self.busy or any(job.isRunning() for job in self.jobs):
            QMessageBox.information(self, "Operación en curso", "Espera a que termine la operación antes de cerrar el programa.")
            event.ignore()
            return
        self.shutting_down = True
        QApplication.instance().removeEventFilter(self)
        if self.library:
            self.library.close()
        self.state_timer.stop()
        self.player.stop()
        event.accept()
