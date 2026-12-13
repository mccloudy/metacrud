# Desktop integration

Installers that add the `imprint` command and a right-click **Show metadata**
entry for the current user. Nothing is installed system-wide and no
administrator rights are needed.

Build the single-file application first: `python build.py` (creates
`dist/imprint.pyz` and the manual pages in `dist/man/`).

## Linux

```
sh integration/linux/install.sh
sh integration/linux/uninstall.sh
```

| What | Where |
|---|---|
| Application | `~/.local/share/imprint/imprint.pyz` |
| Command | `~/.local/bin/imprint` |
| Manual pages | `~/.local/share/man/man1/imprint.1`, `~/.local/share/man/man7/imprint-guide.7`, `~/.local/share/man/man7/imprint-examples.7`, `~/.local/share/man/man7/imprint-licenses.7` |
| bash completion | `~/.local/share/bash-completion/completions/imprint` |
| zsh completion | `~/.local/share/zsh/site-functions/_imprint` |
| Example configuration, template and vocabulary | `~/.config/imprint/examples/` (not in use where it lies; left alone if already there, and by the uninstaller) |
| GNOME Files | `~/.local/share/nautilus/scripts/Show metadata` (right-click, Scripts) |
| Nemo | `~/.local/share/nemo/actions/imprint.nemo_action` |
| KDE Dolphin | `~/.local/share/kio/servicemenus/imprint.desktop` |

Requires `python3`. The window also needs Tkinter (`python3-tk` on Debian and
Ubuntu, `python3-tkinter` on Fedora). If `~/.local/bin` is not on your `PATH`,
the installer says so. Restart the file manager if the entry does not appear.

`man imprint` describes every command and option, `man imprint-guide` is the
guide, `man imprint-examples` the worked examples and `man imprint-licenses`
the licenses of the bundled vocabularies; they hold the same text
as `imprint help`. `~/.local/share/man` is the per-user counterpart of
`/usr/share/man`, and `man` searches it by itself once `~/.local/bin` is on
your `PATH`. Until then, `man -M ~/.local/share/man imprint` reads the page.
Where `mandb` is installed the pages are also indexed, so `whatis imprint` and
`apropos metadata` find them. Windows has no manual pages; `imprint help` is
the equivalent there.

Tab completion works in a new bash terminal where the `bash-completion`
package is installed; without it, add `eval "$(imprint completion bash)"` to
`~/.bashrc`. For zsh, add
`fpath=(~/.local/share/zsh/site-functions $fpath)` to `~/.zshrc` before
`compinit`, or add `eval "$(imprint completion zsh)"` after it.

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
| Example configuration, template and vocabulary | `%APPDATA%\imprint\examples\` (not in use where it lies; left alone if already there, and by the uninstaller) |

Requires Python 3 from python.org (the installer looks for `python.exe`, then
the `py` launcher, and ignores the Microsoft Store stub). On Windows 11 the
entry is under **Show more options**.

Windows PowerShell runs no scripts unless allowed, so `.\install.ps1` typed on
its own is refused ("running scripts is disabled on this system"). The commands
above allow it for that one run with `-ExecutionPolicy Bypass` and change no
setting.

For Tab completion in PowerShell, `imprint` has to be a command on your path
(install with `-AddToPath`, then open a new terminal). The line that loads it
is `imprint completion powershell | Out-String | Invoke-Expression`, and there
are three ways to have it run:

- **In one window:** type the line there.
- **In every window from a shortcut or a Windows Terminal profile:** start
  PowerShell as
  `powershell -NoExit -Command "imprint completion powershell | Out-String | Invoke-Expression"`.
- **In every window, from your profile:** a script whose path PowerShell keeps
  in `$PROFILE` (a PowerShell variable, not an environment variable; Windows
  PowerShell and PowerShell 7 each have their own). The file, and often its
  folder, does not exist until you make it:

  ```powershell
  if (-not (Test-Path $PROFILE)) { New-Item -ItemType File -Path $PROFILE -Force }
  Add-Content $PROFILE 'imprint completion powershell | Out-String | Invoke-Expression'
  ```

  PowerShell 7 loads it as it is. Windows PowerShell loads no script, the
  profile included, until scripts are allowed for your account
  (`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`); where that is not
  wanted or not permitted, use one of the first two ways, which run no script
  file and so need no change.

## Upgrading from filemeta

Both installers remove an installation made under the tool's former name, so
only one right-click entry remains.

## If the window is slow

Run `imprint gui FILE --debug` from a terminal. It prints how long each step
takes, which shows whether the delay is in start-up, the dialog, saving or
closing.

On Linux under WSL, the window can stay on screen for a while after it is
closed. The program has already finished by then: `--debug` shows "main loop
ended" straight after "close requested". An empty Tkinter window with none of
this tool's code does the same on an affected machine
(`python3 -c "import tkinter; tkinter.Tk().mainloop()"`), so the delay comes
from WSL's display layer (WSLg), not from imprint. Nothing is lost; saved
changes are already in the file.
