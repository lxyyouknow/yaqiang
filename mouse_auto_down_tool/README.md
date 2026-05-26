# Mouse Auto Down Tool

## Run

Double-click `run_mouse_auto_down.bat`, or run:

```powershell
python .\mouse_auto_down.py
```

## What It Does

- Click `开启` to arm the tool
- Hold the left mouse button to automatically move the cursor downward
- Enter a larger number for faster downward movement
- Click `停止` to disable it
- Save named speed presets and reuse them later
- Select an existing preset to edit its name or speed, then click `更新预设`
- See which preset is currently active after starting

## Build EXE

```powershell
python -m PyInstaller .\MouseAutoDown.spec
```

The built file will be in `dist\MouseAutoDown.exe`.
