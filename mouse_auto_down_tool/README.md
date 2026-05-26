# Mouse Auto Down Tool

## Run

Double-click `run_mouse_auto_down.bat`, or run:

```powershell
python .\mouse_auto_down.py
```

## What It Does

- Click `开启` to arm the tool
- Hold the first mouse side button to trigger movement
- Configure fixed vertical step, horizontal step, interval, max duration, and cooldown
- Click `停止` to disable it
- Save named presets and reuse them later
- Select an existing preset to edit its parameters, then click `更新预设`
- See which preset is currently active after starting

## Build EXE

```powershell
python -m PyInstaller .\MouseAutoDown.spec
```

The built file will be in `dist\MouseAutoDown.exe`.
