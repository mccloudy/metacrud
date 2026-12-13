# Desktop integration

Installers that add the `metacrud` command, its short name `mcrud`, and a
right-click **Show metadata** entry for the current user. Nothing is installed system-wide and no
administrator rights are needed.

Build the single-file application first: `python build.py` (creates
`dist/metacrud.pyz` and the manual pages in `dist/man/`).

## Linux

```
sh integration/linux/install.sh
sh integration/linux/uninstall.sh
```

| What | Where |
|---|---|
| Application | `~/.local/share/metacrud/metacrud.pyz` |
| Command | `~/.local/bin/metacrud`, and `~/.local/bin/mcrud` for the short name |
| Manual pages | `~/.local/share/man/man1/metacrud.1`, `~/.local/share/man/man1/mcrud.1` (shows the same page), `~/.local/share/man/man7/metacrud-guide.7`, `~/.local/share/man/man7/metacrud-examples.7`, `~/.local/share/man/man7/metacrud-licenses.7` |
| bash completion | `~/.local/share/bash-completion/completions/metacrud`, and `mcrud` beside it |
| zsh completion | `~/.local/share/zsh/site-functions/_metacrud` |
| Example configuration, template and vocabulary | `~/.config/metacrud/examples/` (not in use where it lies; left alone if already there, and by the uninstaller) |
| GNOME Files | `~/.local/share/nautilus/scripts/Show metadata` (right-click, Scripts) |
| Nemo | `~/.local/share/nemo/actions/metacrud.nemo_action` |
| KDE Dolphin | `~/.local/share/kio/servicemenus/metacrud.desktop` |

Requires `python3`. The window also needs Tkinter (`python3-tk` on Debian and
Ubuntu, `python3-tkinter` on Fedora). If `~/.local/bin` is not on your `PATH`,
the installer says so. Restart the file manager if the entry does not appear.

`man metacrud` describes every command and option, `man metacrud-guide` is the
guide, `man metacrud-examples` the worked examples and `man metacrud-licenses`
the licenses of the bundled vocabularies; they hold the same text
as `metacrud help`. `~/.local/share/man` is the per-user counterpart of
`/usr/share/man`, and `man` searches it by itself once `~/.local/bin` is on
your `PATH`. Until then, `man -M ~/.local/share/man metacrud` reads the page.
Where `mandb` is installed the pages are also indexed, so `whatis metacrud` and
`apropos metadata` find them. Windows has no manual pages; `metacrud help` is
the equivalent there.

Tab completion works in a new bash terminal where the `bash-completion`
package is installed; without it, add `eval "$(metacrud completion bash)"` to
`~/.bashrc`. For zsh, add
`fpath=(~/.local/share/zsh/site-functions $fpath)` to `~/.zshrc` before
`compinit`, or add `eval "$(metacrud completion zsh)"` after it.

## Windows

```
powershell -ExecutionPolicy Bypass -File integration\windows\install.ps1 -AddToPath
powershell -ExecutionPolicy Bypass -File integration\windows\uninstall.ps1
```

| What | Where |
|---|---|
| Application, `metacrud.cmd` and `mcrud.cmd` (the short name) | `%LOCALAPPDATA%\metacrud\` |
| Right-click entry | `HKCU\Software\Classes\*\shell\metacrud` |
| `PATH` entry (with `-AddToPath`) | User `Path` variable |
| Example configuration, template and vocabulary | `%APPDATA%\metacrud\examples\` (not in use where it lies; left alone if already there, and by the uninstaller) |

Requires Python 3 from python.org (the installer looks for `python.exe`, then
the `py` launcher, and ignores the Microsoft Store stub). On Windows 11 the
entry is under **Show more options**.

Windows PowerShell runs no scripts unless allowed, so `.\install.ps1` typed on
its own is refused ("running scripts is disabled on this system"). The commands
above allow it for that one run with `-ExecutionPolicy Bypass` and change no
setting.

For Tab completion in PowerShell, `metacrud` has to be a command on your path
(install with `-AddToPath`, then open a new terminal). The line that loads it
is `metacrud completion powershell | Out-String | Invoke-Expression`, and there
are three ways to have it run:

- **In one window:** type the line there.
- **In every window from a shortcut or a Windows Terminal profile:** start
  PowerShell as
  `powershell -NoExit -Command "metacrud completion powershell | Out-String | Invoke-Expression"`.
- **In every window, from your profile:** a script whose path PowerShell keeps
  in `$PROFILE` (a PowerShell variable, not an environment variable; Windows
  PowerShell and PowerShell 7 each have their own). The file, and often its
  folder, does not exist until you make it:

  ```powershell
  if (-not (Test-Path $PROFILE)) { New-Item -ItemType File -Path $PROFILE -Force }
  Add-Content $PROFILE 'metacrud completion powershell | Out-String | Invoke-Expression'
  ```

  PowerShell 7 loads it as it is. Windows PowerShell loads no script, the
  profile included, until scripts are allowed for your account
  (`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`); where that is not
  wanted or not permitted, use one of the first two ways, which run no script
  file and so need no change.

## Upgrading from imprint or filemeta

Both installers remove an installation made under either of the tool's
former names, so only one right-click entry remains. A configuration is not
moved: rename `imprint.conf` and its folder to `metacrud.conf` and
`metacrud`, and `IMPRINT_*` environment variables to `METACRUD_*`.

## If the window is slow

Run `metacrud gui FILE --debug` from a terminal. It prints how long each step
takes, which shows whether the delay is in start-up, the dialog, saving or
closing.

On Linux under WSL, the window can stay on screen for a while after it is
closed. The program has already finished by then: `--debug` shows "main loop
ended" straight after "close requested". An empty Tkinter window with none of
this tool's code does the same on an affected machine
(`python3 -c "import tkinter; tkinter.Tk().mainloop()"`), so the delay comes
from WSL's display layer (WSLg), not from metacrud. Nothing is lost; saved
changes are already in the file.
