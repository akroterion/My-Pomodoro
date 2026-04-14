"""
pomodoro-clock-simply.py
========================
A PyQt5 Pomodoro timer application with three independent modules:

  1. Pomodoro  — classic 25/5/15-minute work/short-break/long-break cycle
                 (4 work sessions then a long break, then repeat)
  2. Freestyle — user-defined work + break durations, loops automatically
  3. Alarm     — set a one-shot daily alarm by HH:MM

Alarm sound: "Drunken Sailor.mp3" placed next to the script (or executable).
A custom .mp3/.wav/.ogg/.flac file can be selected in Settings.
"""

import sys
import os
from datetime import datetime

from PyQt5.QtWidgets import (          # type: ignore[import-untyped]
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QSpinBox, QGroupBox, QFileDialog, QLineEdit,
    QDialog, QDialogButtonBox
)
from PyQt5.QtCore import QTimer, QTime, Qt, QUrl, QRegularExpression  # type: ignore[import-untyped]
from PyQt5.QtGui import QFont, QRegularExpressionValidator             # type: ignore[import-untyped]
from PyQt5.QtMultimedia import QMediaPlayer, QMediaContent             # type: ignore[import-untyped]

import winsound   # type: ignore[import]  # Windows-only; beep fallback when no audio file is found

# ---------------------------------------------------------------------------
# Locate the default alarm file relative to the script (or frozen executable)
# ---------------------------------------------------------------------------
if getattr(sys, 'frozen', False):
    # Running as a PyInstaller bundle — use the executable's directory
    _base = os.path.dirname(sys.executable)
else:
    _base = os.path.dirname(os.path.abspath(__file__))
_DEFAULT_ALARM = os.path.join(_base, "Drunken Sailor.mp3")


# ---------------------------------------------------------------------------
# Global stylesheet — Catppuccin Mocha dark theme
# ---------------------------------------------------------------------------
DARK_STYLE = """
    QWidget {
        background-color: #1e1e2e;
        color: #cdd6f4;
        font-family: 'Segoe UI';
    }
    QGroupBox {
        border: 1px solid #45475a;
        border-radius: 8px;
        margin-top: 10px;
        padding-top: 16px;
        font-size: 13px;
        font-weight: bold;
    }
    QGroupBox::title {
        subcontrol-origin: margin;
        left: 12px;
        padding: 0 6px;
    }
    QPushButton {
        background-color: #45475a;
        border: none;
        border-radius: 6px;
        padding: 8px 20px;
        font-size: 13px;
        font-weight: bold;
        color: #cdd6f4;
    }
    QPushButton:hover {
        background-color: #585b70;
    }
    QSpinBox, QTimeEdit, QLineEdit {
        background-color: #313244;
        border: 1px solid #45475a;
        border-radius: 4px;
        padding: 4px 8px;
        color: #cdd6f4;
        font-size: 13px;
    }
    QDialogButtonBox QPushButton {
        padding: 6px 16px;
    }
"""


# ===========================================================================
# Settings dialog
# ===========================================================================
class SettingsDialog(QDialog):
    """
    Modal dialog that lets the user configure:
      - Work / short-break / long-break durations (minutes)
      - Alarm sound file (MP3/WAV/OGG/FLAC) or reset to the default
      - Melody duration — how many seconds the alarm plays before auto-stopping
    """

    def __init__(self, parent, work_min, break_min, long_min,
                 custom_sound_path, melody_duration_s):
        super().__init__(parent)
        self.setWindowTitle("Pomodoro Settings")
        self.setMinimumWidth(380)
        self.setStyleSheet(DARK_STYLE)

        # Store current custom path so the user can preview before confirming
        self._custom_sound_path = custom_sound_path

        # Media player used exclusively for the 5-second preview inside this dialog
        self._player = QMediaPlayer(self)
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._stop_preview)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)

        # ── Duration spinners ────────────────────────────────────────────────
        times_group = QGroupBox("Durations")
        times_layout = QVBoxLayout(times_group)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Work:"))
        self._work_spin = QSpinBox()
        self._work_spin.setRange(1, 120)
        self._work_spin.setValue(work_min)
        self._work_spin.setSuffix(" min")
        row1.addWidget(self._work_spin)
        times_layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Short break:"))
        self._break_spin = QSpinBox()
        self._break_spin.setRange(1, 60)
        self._break_spin.setValue(break_min)
        self._break_spin.setSuffix(" min")
        row2.addWidget(self._break_spin)
        times_layout.addLayout(row2)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel("Long break:"))
        self._long_spin = QSpinBox()
        self._long_spin.setRange(1, 60)
        self._long_spin.setValue(long_min)
        self._long_spin.setSuffix(" min")
        row3.addWidget(self._long_spin)
        times_layout.addLayout(row3)

        layout.addWidget(times_group)

        # ── Alarm sound picker ───────────────────────────────────────────────
        sound_group = QGroupBox("Alarm sound")
        sound_layout = QVBoxLayout(sound_group)

        # Shows currently selected file name (or "default")
        self._sound_label = QLabel(self._sound_name())
        self._sound_label.setStyleSheet("font-size: 11px;")
        sound_layout.addWidget(self._sound_label)

        btn_row = QHBoxLayout()
        pick_btn = QPushButton("Choose file")
        pick_btn.clicked.connect(self._on_pick_sound)
        btn_row.addWidget(pick_btn)
        reset_btn = QPushButton("Default (Drunken Sailor)")
        reset_btn.clicked.connect(self._on_reset_sound)
        btn_row.addWidget(reset_btn)
        sound_layout.addLayout(btn_row)

        # Melody duration spinner
        dur_row = QHBoxLayout()
        dur_row.addWidget(QLabel("Melody duration:"))
        self._dur_spin = QSpinBox()
        self._dur_spin.setRange(5, 300)
        self._dur_spin.setValue(melody_duration_s)
        self._dur_spin.setSuffix(" s")
        self._dur_spin.setToolTip("How long the alarm plays before auto-stopping (5–300 s)")
        dur_row.addWidget(self._dur_spin)
        sound_layout.addLayout(dur_row)

        # Preview button — plays the selected sound for 5 seconds
        self._preview_btn = QPushButton("Preview (5 s)")
        self._preview_btn.clicked.connect(self._on_preview)
        sound_layout.addWidget(self._preview_btn)

        layout.addWidget(sound_group)

        # ── OK / Cancel ──────────────────────────────────────────────────────
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    # -- Helpers -------------------------------------------------------------

    def _sound_name(self):
        """Return a human-readable label for the currently selected sound."""
        if self._custom_sound_path:
            return f"Sound: {os.path.basename(self._custom_sound_path)}"
        return "Sound: default (Drunken Sailor)"

    def _on_pick_sound(self):
        """Open a file-picker and store the chosen audio path."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose audio file", "",
            "Audio (*.mp3 *.wav *.ogg *.flac);;All files (*)"
        )
        if path:
            self._custom_sound_path = path
            self._sound_label.setText(self._sound_name())

    def _on_reset_sound(self):
        """Revert to the built-in Drunken Sailor alarm."""
        self._custom_sound_path = None
        self._sound_label.setText(self._sound_name())

    def _on_preview(self):
        """Start playing a 5-second preview of the selected alarm sound."""
        self._stop_preview()
        path = self._custom_sound_path or _DEFAULT_ALARM
        self._player.setMedia(QMediaContent(QUrl.fromLocalFile(path)))
        self._player.play()
        self._preview_timer.start(5000)     # auto-stop after 5 s
        self._preview_btn.setText("Stop")
        self._preview_btn.clicked.disconnect()
        self._preview_btn.clicked.connect(self._stop_preview)

    def _stop_preview(self):
        """Stop the preview and restore the preview button to its default state."""
        self._preview_timer.stop()
        self._player.stop()
        self._preview_btn.setText("Preview (5 s)")
        self._preview_btn.clicked.disconnect()
        self._preview_btn.clicked.connect(self._on_preview)

    def get_values(self):
        """Return the dialog's current values as a tuple."""
        return (
            self._work_spin.value(),
            self._break_spin.value(),
            self._long_spin.value(),
            self._custom_sound_path,
            self._dur_spin.value(),
        )


# ===========================================================================
# Main application window
# ===========================================================================
class PomodoroClockApp(QWidget):
    """
    Main window hosting three independent timer modules:
      - Pomodoro  (classic 25-5-15 cycle)
      - Freestyle (custom MM:SS work + break, loops)
      - Alarm     (one-shot HH:MM clock alarm)

    A single QTimer fires every second and drives all three modules.
    """

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Pomodoro Clock")
        self.setMinimumWidth(380)

        # ── Alarm sound settings ─────────────────────────────────────────────
        self._custom_sound_path = None          # None → use _DEFAULT_ALARM
        self._melody_duration_s = 30            # seconds before alarm auto-stops

        # ── Pomodoro defaults (minutes) ──────────────────────────────────────
        self._work_min = 25
        self._break_min = 5
        self._long_min = 15

        # Media player shared by Pomodoro, Freestyle, and Alarm
        self._player = QMediaPlayer(self)

        # One-shot timer that silences the alarm after _melody_duration_s
        self._alarm_stop_timer = QTimer(self)
        self._alarm_stop_timer.setSingleShot(True)
        self._alarm_stop_timer.timeout.connect(self._stop_alarm)

        # ── Pomodoro state ───────────────────────────────────────────────────
        self._pomo_running = False
        self._pomo_paused = False
        self._pomo_seconds_left = 0
        self._pomo_phase = "work"       # "work" | "break" | "long_break"
        self._pomo_cycle = 0            # counts completed work sessions (resets at 4)

        # ── Clock alarm state ────────────────────────────────────────────────
        self._alarm_active = False
        self._alarm_h = 7
        self._alarm_m = 30
        self._alarm_fired = False       # prevents re-triggering within the same minute

        # ── Freestyle state ──────────────────────────────────────────────────
        self._free_running = False
        self._free_paused = False
        self._free_seconds_left = 0
        self._free_phase = "idle"       # "idle" | "work" | "break"

        self._build_ui()
        self.setStyleSheet(DARK_STYLE)

        # Master 1-second tick driving the clock, Pomodoro, Freestyle, and alarm check
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._on_tick)
        self._tick.start(1000)
        self._update_clock()   # show the current time immediately on launch

    # =========================================================================
    # UI construction
    # =========================================================================

    def _build_ui(self):
        """Build and arrange all widgets."""
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # ── Live clock display ───────────────────────────────────────────────
        self._clock_label = QLabel()
        self._clock_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._clock_label.setFont(QFont("Consolas", 42, QFont.Bold))
        layout.addWidget(self._clock_label)

        # ── Pomodoro section ─────────────────────────────────────────────────
        pomo_group = QGroupBox("Pomodoro")
        pomo_layout = QVBoxLayout(pomo_group)

        self._phase_label = QLabel("Ready")
        self._phase_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._phase_label.setFont(QFont("Segoe UI", 13, QFont.Bold))
        pomo_layout.addWidget(self._phase_label)

        self._timer_label = QLabel("25:00")
        self._timer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._timer_label.setFont(QFont("Consolas", 36))
        pomo_layout.addWidget(self._timer_label)

        btn_row = QHBoxLayout()
        self._start_btn = QPushButton("Start")
        self._start_btn.clicked.connect(self._on_start_pause)
        self._reset_btn = QPushButton("Reset")
        self._reset_btn.clicked.connect(self._on_reset)
        self._settings_btn = QPushButton("Settings")
        self._settings_btn.clicked.connect(self._on_open_settings)
        btn_row.addWidget(self._start_btn)
        btn_row.addWidget(self._reset_btn)
        btn_row.addWidget(self._settings_btn)
        pomo_layout.addLayout(btn_row)

        layout.addWidget(pomo_group)

        # ── Freestyle section ────────────────────────────────────────────────
        free_group = QGroupBox("Pomodoro Freestyle")
        free_layout = QVBoxLayout(free_group)

        self._free_label = QLabel("30:00")
        self._free_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._free_label.setFont(QFont("Consolas", 36))
        free_layout.addWidget(self._free_label)

        free_input_row = QHBoxLayout()
        free_input_row.addWidget(QLabel("Work MM:SS:"))
        self._free_time_input = QLineEdit("30:00")
        self._free_time_input.setFixedWidth(72)
        self._free_time_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._free_time_input.setPlaceholderText("MM:SS")
        # Live-update the display as the user types the work duration
        self._free_time_input.textChanged.connect(self._free_update_display_from_input)
        free_input_row.addWidget(self._free_time_input)
        free_input_row.addWidget(QLabel("Break MM:SS:"))
        self._free_break_input = QLineEdit("05:00")
        self._free_break_input.setFixedWidth(72)
        self._free_break_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._free_break_input.setPlaceholderText("MM:SS")
        free_input_row.addWidget(self._free_break_input)
        free_layout.addLayout(free_input_row)

        free_btn_row = QHBoxLayout()
        self._free_start_btn = QPushButton("Start")
        self._free_start_btn.clicked.connect(self._on_free_start_pause)
        self._free_reset_btn = QPushButton("Reset")
        self._free_reset_btn.clicked.connect(self._on_free_reset)
        free_btn_row.addWidget(self._free_start_btn)
        free_btn_row.addWidget(self._free_reset_btn)
        free_layout.addLayout(free_btn_row)

        self._free_phase_label = QLabel("")
        self._free_phase_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._free_phase_label.setFont(QFont("Segoe UI", 11, QFont.Bold))
        free_layout.addWidget(self._free_phase_label)

        layout.addWidget(free_group)

        # ── Alarm section ────────────────────────────────────────────────────
        alarm_group = QGroupBox("Alarm")
        alarm_layout = QVBoxLayout(alarm_group)

        alarm_row = QHBoxLayout()
        alarm_row.addWidget(QLabel("Time:"))
        self._alarm_input = QLineEdit("07:30")
        self._alarm_input.setFixedWidth(80)
        self._alarm_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # Validate input format: HH:MM (00:00 – 23:59)
        self._alarm_input.setValidator(QRegularExpressionValidator(
            QRegularExpression(r"^([01]?\d|2[0-3]):[0-5]\d$")))
        self._alarm_input.setPlaceholderText("HH:MM")
        alarm_row.addWidget(self._alarm_input)

        self._alarm_btn = QPushButton("Set")
        self._alarm_btn.clicked.connect(self._on_alarm_toggle)
        alarm_row.addWidget(self._alarm_btn)
        alarm_layout.addLayout(alarm_row)

        self._alarm_status = QLabel("Alarm inactive")
        self._alarm_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        alarm_layout.addWidget(self._alarm_status)

        # "Stop alarm" button — only visible while the alarm is sounding
        self._stop_btn = QPushButton("Stop alarm")
        self._stop_btn.clicked.connect(self._on_stop_alarm_btn)
        self._stop_btn.setVisible(False)
        alarm_layout.addWidget(self._stop_btn)

        layout.addWidget(alarm_group)

    # =========================================================================
    # Settings
    # =========================================================================

    def _on_open_settings(self):
        """Open the Settings dialog and apply any changes on acceptance."""
        dlg = SettingsDialog(
            self,
            self._work_min, self._break_min, self._long_min,
            self._custom_sound_path,
            self._melody_duration_s,
        )
        if dlg.exec_() == QDialog.Accepted:
            (self._work_min, self._break_min, self._long_min,
             self._custom_sound_path, self._melody_duration_s) = dlg.get_values()
            # Refresh the Pomodoro countdown display if the timer is not running
            if not self._pomo_running and not self._pomo_paused:
                self._pomo_seconds_left = self._work_min * 60
                self._update_timer_display()

    # =========================================================================
    # Live clock
    # =========================================================================

    def _update_clock(self):
        """Refresh the HH:MM:SS display at the top of the window."""
        self._clock_label.setText(datetime.now().strftime("%H:%M:%S"))

    # =========================================================================
    # Pomodoro logic
    # =========================================================================

    def _on_start_pause(self):
        """Toggle the Pomodoro timer between running and paused states."""
        if not self._pomo_running:
            if not self._pomo_paused:
                # Fresh start — initialise from the beginning
                self._pomo_seconds_left = self._work_min * 60
                self._pomo_phase = "work"
                self._pomo_cycle = 0
            self._pomo_running = True
            self._pomo_paused = False
            self._start_btn.setText("Pause")
            self._settings_btn.setEnabled(False)   # lock settings while running
            self._update_phase_label()
        else:
            self._pomo_running = False
            self._pomo_paused = True
            self._start_btn.setText("Resume")

    def _on_reset(self):
        """Reset the Pomodoro to its initial state."""
        self._pomo_running = False
        self._pomo_paused = False
        self._pomo_cycle = 0
        self._pomo_phase = "work"
        self._pomo_seconds_left = self._work_min * 60
        self._start_btn.setText("Start")
        self._settings_btn.setEnabled(True)
        self._phase_label.setText("Ready")
        self._phase_label.setStyleSheet("")
        self._update_timer_display()

    def _update_phase_label(self):
        """Update the phase label text and colour to match the current phase."""
        if self._pomo_phase == "work":
            text = f"WORK  ({self._pomo_cycle + 1}/4)"
            self._phase_label.setStyleSheet("color: #f38ba8;")   # red
        elif self._pomo_phase == "break":
            text = f"BREAK  ({self._pomo_cycle}/4)"
            self._phase_label.setStyleSheet("color: #a6e3a1;")   # green
        else:
            text = "LONG BREAK"
            self._phase_label.setStyleSheet("color: #89b4fa;")   # blue
        self._phase_label.setText(text)

    def _update_timer_display(self):
        """Render the remaining Pomodoro seconds as MM:SS."""
        m, s = divmod(max(0, self._pomo_seconds_left), 60)
        self._timer_label.setText(f"{m:02d}:{s:02d}")

    def _pomo_tick(self):
        """Decrement the Pomodoro counter by one second; advance phase on expiry."""
        if not self._pomo_running:
            return
        self._pomo_seconds_left -= 1
        self._update_timer_display()
        if self._pomo_seconds_left <= 0:
            self._play_alarm()
            self._advance_phase()

    def _advance_phase(self):
        """
        Move to the next Pomodoro phase according to the classic sequence:
          work → (short) break → work → … → (after 4 work sessions) long break → work
        """
        if self._pomo_phase == "work":
            self._pomo_cycle += 1
            if self._pomo_cycle >= 4:
                # Every 4 work sessions → long break, then reset cycle counter
                self._pomo_phase = "long_break"
                self._pomo_seconds_left = self._long_min * 60
            else:
                self._pomo_phase = "break"
                self._pomo_seconds_left = self._break_min * 60
        else:
            if self._pomo_phase == "long_break":
                self._pomo_cycle = 0   # reset after a full Pomodoro round
            self._pomo_phase = "work"
            self._pomo_seconds_left = self._work_min * 60
        self._update_phase_label()
        self._update_timer_display()

    # =========================================================================
    # Clock alarm
    # =========================================================================

    def _on_alarm_toggle(self):
        """Activate or deactivate the clock alarm."""
        if self._alarm_active:
            # Deactivate
            self._alarm_active = False
            self._alarm_fired = False
            self._alarm_btn.setText("Set")
            self._alarm_status.setText("Alarm inactive")
            self._alarm_status.setStyleSheet("")
        else:
            # Parse HH:MM from the input field
            text = self._alarm_input.text().strip()
            parts = text.split(":")
            if len(parts) != 2:
                self._alarm_status.setText("Enter time in HH:MM format")
                self._alarm_status.setStyleSheet("color: #f38ba8;")
                return
            try:
                h, m = int(parts[0]), int(parts[1])
                if not (0 <= h <= 23 and 0 <= m <= 59):
                    raise ValueError
            except ValueError:
                self._alarm_status.setText("Invalid time")
                self._alarm_status.setStyleSheet("color: #f38ba8;")
                return
            self._alarm_h = h
            self._alarm_m = m
            self._alarm_active = True
            self._alarm_fired = False
            self._alarm_btn.setText("Disable")
            self._alarm_status.setText(f"Alarm set for {h:02d}:{m:02d}")
            self._alarm_status.setStyleSheet("color: #a6e3a1;")

    def _check_alarm(self):
        """Fire the alarm if the current HH:MM matches the configured alarm time."""
        if not self._alarm_active or self._alarm_fired:
            return
        now = QTime.currentTime()
        if now.hour() == self._alarm_h and now.minute() == self._alarm_m:
            self._alarm_fired = True   # prevent repeated firing within the same minute
            self._play_alarm()
            self._alarm_status.setText(f"ALARM! {self._alarm_h:02d}:{self._alarm_m:02d}")
            self._alarm_status.setStyleSheet("color: #f38ba8; font-weight: bold;")
            self._stop_btn.setVisible(True)

    def _on_stop_alarm_btn(self):
        """Handle the 'Stop alarm' button: silence the sound and reset alarm state."""
        self._stop_alarm()
        self._alarm_active = False
        self._alarm_fired = False
        self._alarm_btn.setText("Set")
        self._alarm_status.setText("Alarm inactive")
        self._alarm_status.setStyleSheet("")
        self._stop_btn.setVisible(False)

    def _stop_alarm(self):
        """Stop any currently playing alarm sound immediately."""
        self._alarm_stop_timer.stop()
        self._player.stop()
        try:
            winsound.PlaySound(None, winsound.SND_PURGE)   # silence winsound beep fallback
        except Exception:
            pass

    def _play_alarm(self):
        """
        Play the alarm sound.
        Tries the custom (or default) MP3 file first; falls back to a
        880 Hz winsound.Beep if the file is missing.
        The alarm auto-stops after _melody_duration_s seconds.
        """
        self._stop_alarm()   # stop any previous sound before starting a new one
        path = self._custom_sound_path or _DEFAULT_ALARM
        if os.path.exists(path):
            self._player.setMedia(QMediaContent(QUrl.fromLocalFile(path)))
            self._player.play()
        else:
            winsound.Beep(880, 1000)   # single 880 Hz beep as emergency fallback
        # Schedule auto-stop
        self._alarm_stop_timer.start(self._melody_duration_s * 1000)

    # =========================================================================
    # Freestyle logic
    # =========================================================================

    def _parse_mmss(self, text):
        """
        Convert a 'MM:SS' string to total seconds.
        Returns 0 on any parse error.
        """
        parts = text.strip().split(":")
        if len(parts) == 2:
            try:
                m, s = int(parts[0]), int(parts[1])
                return m * 60 + max(0, min(59, s))
            except ValueError:
                pass
        return 0

    def _free_update_display_from_input(self):
        """Mirror the work-duration input to the countdown display while idle."""
        if not self._free_running and not self._free_paused:
            secs = self._parse_mmss(self._free_time_input.text())
            m, s = divmod(secs, 60)
            self._free_label.setText(f"{m:02d}:{s:02d}")

    def _on_free_start_pause(self):
        """Toggle the Freestyle timer between running and paused states."""
        if not self._free_running:
            if not self._free_paused:
                # Fresh start — read work duration from the input field
                secs = self._parse_mmss(self._free_time_input.text())
                if secs <= 0:
                    return    # refuse to start with a zero duration
                self._free_seconds_left = secs
                self._free_phase = "work"
                self._free_phase_label.setText("WORK")
                self._free_phase_label.setStyleSheet("color: #f38ba8;")
            self._free_running = True
            self._free_paused = False
            self._free_start_btn.setText("Pause")
            # Lock inputs while the timer is running
            self._free_time_input.setEnabled(False)
            self._free_break_input.setEnabled(False)
        else:
            self._free_running = False
            self._free_paused = True
            self._free_start_btn.setText("Resume")

    def _on_free_reset(self):
        """Reset the Freestyle timer to idle and restore input fields."""
        self._free_running = False
        self._free_paused = False
        self._free_phase = "idle"
        self._free_start_btn.setText("Start")
        self._free_time_input.setEnabled(True)
        self._free_break_input.setEnabled(True)
        secs = self._parse_mmss(self._free_time_input.text())
        self._free_seconds_left = secs
        m, s = divmod(secs, 60)
        self._free_label.setText(f"{m:02d}:{s:02d}")
        self._free_phase_label.setText("")
        self._free_phase_label.setStyleSheet("")

    def _free_tick(self):
        """
        Decrement the Freestyle countdown by one second.
        On expiry:
          - work phase → play alarm → start break (if break duration > 0)
          - break phase → play alarm → restart work (loops indefinitely)
        """
        if not self._free_running:
            return
        self._free_seconds_left -= 1
        m, s = divmod(max(0, self._free_seconds_left), 60)
        self._free_label.setText(f"{m:02d}:{s:02d}")

        if self._free_seconds_left > 0:
            return   # nothing more to do this tick

        # ── Phase expired ────────────────────────────────────────────────────
        self._free_running = False
        self._free_paused = False
        self._play_alarm()

        if self._free_phase == "work":
            break_secs = self._parse_mmss(self._free_break_input.text())
            if break_secs > 0:
                # Transition to break
                self._free_phase = "break"
                self._free_seconds_left = break_secs
                self._free_running = True
                self._free_start_btn.setText("Pause")
                self._free_phase_label.setText("BREAK")
                self._free_phase_label.setStyleSheet("color: #a6e3a1;")
            else:
                # No break configured → stop completely
                self._free_phase = "idle"
                self._free_start_btn.setText("Start")
                self._free_time_input.setEnabled(True)
                self._free_break_input.setEnabled(True)
                self._free_phase_label.setText("Done!")
                self._free_phase_label.setStyleSheet("color: #f38ba8;")
        else:
            # Break ended → restart work phase (infinite loop)
            secs = self._parse_mmss(self._free_time_input.text())
            if secs > 0:
                self._free_phase = "work"
                self._free_seconds_left = secs
                self._free_running = True
                self._free_start_btn.setText("Pause")
                self._free_phase_label.setText("WORK")
                self._free_phase_label.setStyleSheet("color: #f38ba8;")
            else:
                self._free_phase = "idle"
                self._free_start_btn.setText("Start")
                self._free_time_input.setEnabled(True)
                self._free_break_input.setEnabled(True)
                self._free_phase_label.setText("Break done!")
                self._free_phase_label.setStyleSheet("color: #89b4fa;")

    # =========================================================================
    # Master tick (called every second)
    # =========================================================================

    def _on_tick(self):
        """Single entry point for all per-second updates."""
        self._update_clock()
        self._pomo_tick()
        self._free_tick()
        self._check_alarm()


# ===========================================================================
# Entry point
# ===========================================================================
if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = PomodoroClockApp()
    window.show()
    sys.exit(app.exec_())
