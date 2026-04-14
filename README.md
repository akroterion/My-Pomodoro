# pomodoro-clock-simply

A simple desktop Pomodoro timer built with PyQt5.  
Three independent modules in one compact window: classic Pomodoro, Freestyle timer, and a clock alarm.

---

## Features

### Pomodoro
Classic work/break cycle:
- **25 min** work → **5 min** short break (×4) → **15 min** long break → repeat
- All durations are configurable in Settings
- Phase label shows current state (WORK / BREAK / LONG BREAK) with colour coding

### Freestyle
Custom-duration timer with automatic work↔break looping:
- Enter any **Work MM:SS** and **Break MM:SS**
- After each work session the break starts automatically, then work resumes — loops until Reset
- Break field can be left at `00:00` to skip breaks entirely

### Alarm
One-shot daily clock alarm:
- Set any **HH:MM** time
- Fires once per activation; re-arm manually after it goes off

### Alarm sound
- Default: `Drunken Sailor.mp3` placed next to the script
- Any `.mp3 / .wav / .ogg / .flac` file can be selected in Settings
- Configurable auto-stop duration (5–300 s)
- 5-second preview button in Settings
- Falls back to a system beep (`winsound.Beep`) if no audio file is found

---

## Requirements

- Python 3.8+
- Windows (uses `winsound` for the beep fallback)

```
pip install PyQt5
```

---

## Usage

```bash
python pomodoro-clock-simply.py
```

Place `Drunken Sailor.mp3` in the same folder as the script for the default alarm to work.

---

## Files

| File | Description |
|------|-------------|
| `pomodoro-clock-simply.py` | Main application |
| `Drunken Sailor.mp3` | Default alarm sound (not included, add your own) |
