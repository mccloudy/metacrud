# Desktop integration

Installers that add the `imprint` command and a right-click **Show metadata**
entry for the current user. Nothing is installed system-wide and no
administrator rights are needed.

Build the single-file application first: `python build.py` (creates
`dist/imprint.pyz`).

## Linux

```
sh integration/linux/install.sh
sh integration/linux/uninstall.sh
```

| What | Where |
|---|---|
| Application | `~/.local/share/imprint/imprint.pyz` |
| Command | `~/.local/bin/imprint` |
| GNOME Files | `~/.local/share/nautilus/scripts/Show metadata` (right-click, Scripts) |
| Nemo | `~/.local/share/nemo/actions/imprint.nemo_action` |
| KDE Dolphin | `~/.local/share/kio/servicemenus/imprint.desktop` |

Requires `python3`. The window also needs Tkinter (`python3-tk` on Debian and
Ubuntu, `python3-tkinter` on Fedora). If `~/.local/bin` is not on your `PATH`,
the installer says so. Restart the file manager if the entry does not appear.

## Windows

```
powershell -ExecutionPolicy Bypass -File integration\windows\install.ps1 -AddToPath
powershell -ExecutionPolicy Bypass -File integration\windows\uninstall.ps1
```

| What | Where |
|---|---|
| Application and `imprint.cmd` | `%LOCALAPPDATA%\imprint\` |
| Right-click entry | `HKCU\Software\Classes\*\shell\imprint` |
| `PATH` entry (with `-AddToPath`) | User `Path` variable |

Requires Python 3 from python.org (the installer looks for `python.exe`, then
the `py` launcher, and ignores the Microsoft Store stub). On Windows 11 the
entry is under **Show more options**.

## Upgrading from filemeta

Both installers remove an installation made under the tool's former name, so
only one right-click entry remains.

## If the window is slow

Run `imprint gui FILE --debug` from a terminal. It prints how long each step
takes, which shows whether the delay is in start-up, the dialog or saving.
