from pathlib import Path
import sys, os, json, re, html, subprocess, tempfile, importlib.util
from packaging.version import Version, InvalidVersion

from PySide6.QtWidgets import (
    QApplication, 
    QDialog, 
    QVBoxLayout, 
    QPushButton, 
    QHBoxLayout, 
    QWidget, 
    QLabel,
    QLineEdit,
    QTextBrowser, 
    QSizePolicy,
    QProgressBar,
    QMessageBox
)
from PySide6.QtCore import QProcess, Qt
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtGui import QIcon

from osdag_gui.__config__ import INSTALLATION_TYPE, VERSION
from osdag_gui.ui.components.dialogs.custom_titlebar import CustomTitleBar

IS_WIN = sys.platform.startswith("win")

# Windows updater, run by cmd.exe in its own console AFTER Osdag has exited,
# so no Osdag file (osdag.exe, python DLLs, PySide6/OCC .pyd files) is locked.
# Every path arrives as an argument, so this text stays plain ASCII and paths
# with spaces or non-English characters need no escaping inside the script.
#   %1 Osdag PID   %2 conda.exe   %3 env prefix   %4 activate.bat ("" if none)
#   %5 pythonw.exe   %6 module to restart ("" = don't restart)
#   %7 python.exe (console, runs the registry step)   %8 registry script
#   %9 install folder (the InstallLocation the installer wrote)   %10... conda args
_WIN_UPDATE_HELPER = r"""@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Updating Osdag
set "OSDAG_PID=%~1"
set "CONDA=%~2"
set "PREFIX=%~3"
set "ACTIVATE=%~4"
set "PYTHONW=%~5"
set "MODULE=%~6"
set "PYTHON=%~7"
set "REGSYNC=%~8"
set "INSTALLDIR=%~9"
shift
shift
shift
shift
shift
shift
shift
shift
shift
set "EXTRA="
:collect
if "%~1"=="" goto collected
set "EXTRA=%EXTRA% %~1"
shift
goto collect
:collected

echo Waiting for Osdag to close...
set "TRIES=0"
:wait
tasklist /FI "PID eq %OSDAG_PID%" /NH 2>nul | find " %OSDAG_PID% " >nul
if errorlevel 1 goto closed
set /a TRIES+=1
if %TRIES% GEQ 30 goto stuck
timeout /t 1 /nobreak >nul
goto wait
:stuck
echo.
echo Osdag is still running in the background - process %OSDAG_PID%.
echo End it from Task Manager, then press any key to continue.
pause >nul
set "TRIES=0"
goto wait
:closed
rem Give the osdag.exe launcher that started Python a moment to exit as well
timeout /t 2 /nobreak >nul

if defined ACTIVATE if exist "%ACTIVATE%" call "%ACTIVATE%" "%PREFIX%"
rem An installation for all users (e.g. under ProgramData) cannot be changed without
rem administrator rights: conda then has to run as administrator. Test by writing a file.
set "ELEVATE="
2>nul (>"%PREFIX%\conda-meta\osdag_write_test.tmp" echo.) || set "ELEVATE=1"
del "%PREFIX%\conda-meta\osdag_write_test.tmp" 2>nul
if defined ELEVATE goto elevated
echo Updating Osdag. Please do not close this window.
echo.
"%CONDA%" update -y -p "%PREFIX%"%EXTRA% osdag
set "RC=%errorlevel%"
goto updated
:elevated
echo Osdag is installed for all users: Windows will ask for administrator permission.
echo The update then runs in a second window. Please do not close either window.
echo.
rem Windows' own cmd.exe is what runs as administrator; it runs conda from the
rem installation folder and then the Installed apps step, so there is one prompt.
rem The registry script was written to TEMP, which the user can change. It is
rem never run from there as administrator: the elevated window first copies it into
rem the installation folder (protected from then on), checks that copy against the
rem SHA-256 put on its command line - fixed when the prompt is approved - and only
rem then runs and deletes it. Exit code 3 = updated, but that last step failed.
rem The values are read from this script's environment, so no path needs escaping
rem here; a path with a quote or percent sign is refused (code 87) because cmd.exe
rem would interpret it. 1223 = the user answered No to the administrator prompt.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "$q=[char]34; foreach($v in $env:CONDA,$env:PREFIX,$env:ACTIVATE,$env:EXTRA,$env:REGSYNC,$env:PYTHON,$env:INSTALLDIR){ if($v -match ('[%%'+$q+']')){ exit 87 } }; $act=''; if($env:ACTIVATE){ $act='call '+$q+$env:ACTIVATE+$q+' '+$q+$env:PREFIX+$q+' & ' }; $reg=''; if($env:REGSYNC){ $h=(Get-FileHash -LiteralPath $env:REGSYNC -Algorithm SHA256).Hash; $t=$q+$env:PREFIX+'\osdag_registry_sync.py'+$q; $reg=' & (copy /y '+$q+$env:REGSYNC+$q+' '+$t+' >nul && certutil -hashfile '+$t+' SHA256 | findstr /i /x '+$h+' >nul && '+$q+$env:PYTHON+$q+' -I '+$t+' '+$q+$env:PREFIX+$q+' '+$q+$env:INSTALLDIR+$q+' && (del '+$t+' & exit 0)) & del '+$t+' 2>nul & echo Warning: the Installed apps entry could not be updated. & timeout /t 5 >nul & exit 3' }; $c='/d /v:off /s /c '+$q+$act+$q+$env:CONDA+$q+' update -y -p '+$q+$env:PREFIX+$q+$env:EXTRA+' osdag || (echo. & echo Update FAILED. See the messages above. & pause & exit 1)'+$reg+$q; try{ $p=Start-Process -FilePath ($env:SystemRoot+'\System32\cmd.exe') -ArgumentList $c -Verb RunAs -Wait -PassThru; exit $p.ExitCode }catch{ exit 1223 }"
set "RC=%errorlevel%"
rem The elevated window already did the Installed apps step (or reported why not)
set "REGDONE=1"
if "%RC%"=="3" echo Warning: the Installed apps entry could not be updated. Osdag itself was updated.
if "%RC%"=="3" set "RC=0"
if "%RC%"=="1223" echo Administrator permission was not given, so Osdag was not updated.
if "%RC%"=="87" echo The installation path contains a character that cannot be passed on safely.
:updated
echo.
if not "%RC%"=="0" goto failed
rem Refresh Osdag's entry in Windows Installed apps - version and size. Only for
rem the installer's own installation: REGSYNC is empty for a conda-installed Osdag,
rem so the registry is not even read. A failure here is only reported.
if not defined REGSYNC goto regdone
if defined REGDONE goto regdone
echo Updating the Osdag entry in Windows Installed apps...
"%PYTHON%" -I "%REGSYNC%" "%PREFIX%" "%INSTALLDIR%"
if errorlevel 1 echo Warning: the Installed apps entry could not be updated. Osdag itself was updated.
:regdone
echo.
echo Update completed successfully. Restarting Osdag...
timeout /t 3 /nobreak >nul
goto restart
:failed
echo Update FAILED with exit code %RC%. See the messages above.
echo Osdag will now start again with the version that is installed.
pause
:restart
if not defined MODULE goto norestart
rem Same as "pythonw -m MODULE", but pythonw has no stdout/stderr: give it dummy
rem ones first, so code that writes to sys.stdout directly cannot crash the restart.
start "" "%PYTHONW%" -c "import sys,os,runpy;sys.stdout=sys.stdout or open(os.devnull,'w');sys.stderr=sys.stderr or open(os.devnull,'w');runpy.run_module('%MODULE%',run_name='__main__',alter_sys=True)"
goto cleanup
:norestart
echo Please start Osdag again.
pause
:cleanup
if defined REGSYNC del "%REGSYNC%" 2>nul
(goto) 2>nul & del "%~f0"
"""

# Registry step of the Windows updater, written next to the .bat and run by the
# environment's python.exe after a successful update. It is a standalone stdlib
# script (not part of the osdag package), so it works whatever the new version contains.
_WIN_REGISTRY_SYNC = r'''r"""Refresh Osdag's entry in Windows "Installed apps" after an update.

Usage:  python -I <this file> <env prefix> <install folder>

The Osdag installer writes the entry to one of:
  HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\osdag  (installed for one user)
  HKLM\Software\Microsoft\Windows\CurrentVersion\Uninstall\osdag  (installed for all users, 64-bit view)
Only an entry that points to THIS installation folder is changed, so another
Osdag installed in another folder keeps its own version number.
Writing to HKLM needs administrator rights. Without them, this script asks
Windows to run its own cmd.exe as administrator to do "reg add" for the values.
The UAC prompt then shows "Windows Command Processor, Verified publisher:
Microsoft Windows" instead of an unsigned python.exe from an unknown publisher,
and nothing from the user-writable TEMP folder runs as administrator.
"""
import glob, json, os, re, sys, winreg

UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
APP_KEY_NAME = "osdag"  # key name the installer uses
# Where the installer may have written the entry, most likely first. The 32-bit
# view (WOW6432Node) is only a fallback for entries written by 32-bit tools.
VIEWS = [
    ("HKCU", winreg.HKEY_CURRENT_USER, 0),
    ("HKLM", winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY),
    ("HKLM (32-bit view)", winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY),
]
ERROR_CANCELLED = 1223  # the user answered No to the UAC prompt
# Text that goes onto the elevated cmd.exe command line must not contain
# characters cmd.exe would interpret: " ends the quoting, % expands variables.
SAFE_VERSION = re.compile(r"^[A-Za-z0-9._+!-]{1,64}$")  # conda version characters


def norm(path):
    path = str(path or "").strip().strip('"')
    if not path:
        return ""
    try:
        path = os.path.realpath(path)
    except (OSError, ValueError):
        pass
    return os.path.normcase(os.path.normpath(path)).rstrip("\\/")


def version_key(text):
    try:
        from packaging.version import Version
        return (1, Version(text), text)
    except Exception:
        return (0, text, text)


def installed_version(prefix):
    """Version of the osdag package now installed, read from conda's own records
    (conda-meta), so it is right even if conda installed something other than
    the newest version the check found."""
    found = []
    pattern = os.path.join(glob.escape(prefix), "conda-meta", "osdag-*.json")
    for path in glob.glob(pattern):
        try:
            with open(path, encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            continue
        if meta.get("name") == "osdag" and meta.get("version"):
            found.append(str(meta["version"]))
    return max(found, key=version_key) if found else None


def folder_size_kb(root):
    """Same measure as the installer: every file under the install folder."""
    total = 0
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            try:
                total += os.lstat(os.path.join(dirpath, name)).st_size
            except OSError:
                pass
    return min(round(total / 1024), 0xFFFFFFFF)  # EstimatedSize is a DWORD


def read_value(key, name):
    try:
        value, _type = winreg.QueryValueEx(key, name)
    except OSError:
        return ""
    return value if isinstance(value, str) else ""


def entry_folder(key):
    """Install folder an entry points to: InstallLocation, else the folder of
    UninstallString or DisplayIcon (the installer writes all three)."""
    location = read_value(key, "InstallLocation")
    if location.strip():
        return norm(location)
    for name in ("UninstallString", "DisplayIcon"):
        value = read_value(key, name).strip()
        if value.startswith('"'):
            value = value[1:].split('"', 1)[0]
        else:
            value = value.split(",", 1)[0]  # DisplayIcon can be "file.ico,0"
        if value:
            return norm(os.path.dirname(value))
    return ""


def find_entries(targets, only_hklm=False):
    """(label, hive, view, subkey) of every Uninstall entry for this installation.
    The key named "osdag" is preferred; another key whose DisplayName starts with
    "osdag" and that points to this folder is accepted as a fallback."""
    entries = []
    for label, hive, view in VIEWS:
        if only_hklm and hive != winreg.HKEY_LOCAL_MACHINE:
            continue
        try:
            root = winreg.OpenKey(hive, UNINSTALL, 0, winreg.KEY_READ | view)
        except OSError:
            continue
        with root:
            names, i = [], 0
            while True:
                try:
                    names.append(winreg.EnumKey(root, i))
                except OSError:
                    break
                i += 1
            names.sort(key=lambda n: n.lower() != APP_KEY_NAME)
            for name in names:
                try:
                    with winreg.OpenKey(root, name, 0, winreg.KEY_READ | view) as key:
                        display = read_value(key, "DisplayName").strip().lower()
                        if name.lower() != APP_KEY_NAME and not display.startswith("osdag"):
                            continue
                        if entry_folder(key) in targets:
                            entries.append((label, hive, view, UNINSTALL + "\\" + name))
                except OSError:
                    continue
    return entries


def write_entry(hive, view, subkey, version, size_kb):
    with winreg.OpenKey(hive, subkey, 0, winreg.KEY_SET_VALUE | view) as key:
        if version:
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, version)
        winreg.SetValueEx(key, "EstimatedSize", 0, winreg.REG_DWORD, size_kb)


def run_elevated(program, parameters):
    """Run program as administrator (UAC prompt) and wait for it.
    Returns (exit code, 0), or (None, Windows error) if it didn't start."""
    import ctypes
    from ctypes import wintypes

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong),
            ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
            ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
            ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int),
            ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
            ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
            ("dwHotKey", wintypes.DWORD), ("hIconOrMonitor", wintypes.HANDLE),
            ("hProcess", wintypes.HANDLE),
        ]

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
    shell32.ShellExecuteExW.restype = wintypes.BOOL
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    info = SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x00000040  # SEE_MASK_NOCLOSEPROCESS: keep a handle to wait on
    info.lpVerb = "runas"
    info.lpFile = program
    info.lpParameters = parameters
    info.nShow = 0  # SW_HIDE: it only writes a few registry values
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        return None, ctypes.get_last_error()
    if not info.hProcess:
        return 0, 0
    try:
        kernel32.WaitForSingleObject(info.hProcess, 0xFFFFFFFF)
        code = wintypes.DWORD()
        kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        return code.value, 0
    finally:
        kernel32.CloseHandle(info.hProcess)


def elevated_reg_add(entries, version, size_kb):
    """One UAC prompt for Microsoft's cmd.exe, which runs "reg add" for every
    all-users entry. Returns (exit code, 0) or (None, Windows error)."""
    commands = []
    for view, subkey in entries:
        reg_view = "/reg:32" if view == winreg.KEY_WOW64_32KEY else "/reg:64"
        key = '"HKLM\\' + subkey + '"'
        if version:
            commands.append("reg add %s /v DisplayVersion /t REG_SZ /d \"%s\" /f %s >nul"
                            % (key, version, reg_view))
        commands.append("reg add %s /v EstimatedSize /t REG_DWORD /d %d /f %s >nul"
                        % (key, size_kb, reg_view))
    system32 = os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32")
    # /d: no AutoRun commands; /v:off: "!" is literal; /s /c "...": cmd removes
    # exactly the outer quotes. "&&" stops at the first failing command.
    return run_elevated(os.path.join(system32, "cmd.exe"),
                        '/d /v:off /s /c "' + " && ".join(commands) + '"')


def main(argv):
    if len(argv) < 2:
        print("usage: python -I registry_sync.py <env prefix> <install folder>")
        return 2
    prefix, install_dir = argv[0], argv[1]
    # Second guard (the dialog checks first): the updated environment must BE the
    # installer's folder. A conda env elsewhere, or one in <install folder>\envs,
    # must never change the installer's entry.
    if not norm(install_dir) or norm(prefix) != norm(install_dir):
        print("This Osdag is not the installer's installation; Installed apps is not changed.")
        return 0
    targets = {norm(install_dir)}

    entries = find_entries(targets)
    if not entries:
        print("No Installed apps entry points to this installation; nothing to change.")
        return 0
    version = installed_version(prefix)
    if version and not SAFE_VERSION.match(version):
        print("Unexpected version text from conda: %r; only the size is updated." % version)
        version = None
    if version:
        print("Installed version: " + version)
    else:
        print("Could not read the installed version from conda; only the size is updated.")
    print("Measuring the installation folder...")
    size_kb = folder_size_kb(install_dir)

    failed = False
    need_admin = []  # (view, subkey) of all-users entries this account can't write
    for label, hive, view, subkey in entries:
        try:
            write_entry(hive, view, subkey, version, size_kb)
            print("Updated " + label + "\\" + subkey)
        except PermissionError:
            if hive == winreg.HKEY_LOCAL_MACHINE and not any(c in subkey for c in '"%'):
                need_admin.append((view, subkey))
            else:
                print("Access denied: " + label + "\\" + subkey)
                failed = True
        except OSError as e:
            print("Could not update " + label + "\\" + subkey + ": " + str(e))
            failed = True

    if need_admin:
        print("Osdag is installed for all users: Windows will ask for administrator permission.")
        code, err = elevated_reg_add(need_admin, version, size_kb)
        if code == 0:
            print("Updated the all-users entry.")
        elif code is None and err == ERROR_CANCELLED:
            print("Administrator permission was not given, so Installed apps still shows the old version.")
            failed = True
        else:
            print("Could not update the all-users entry (code %s)." % (code if code is not None else err))
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
'''


class UpdateDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        app = QApplication.instance()
        self.theme = app.theme_manager
        self.old_version = Version(VERSION)
        self.internet_connectivity = QApplication.instance().internet_connectivity
        self.process = None
        self.output_data = ""
        self.error_data = ""
        self.update_log = ""
        self.latest_version = None  # newest version found by the last check
        self.updating = False  # True while `conda update` runs: closing is blocked
        self.conda_channels = ["osdag", "conda-forge", "geompy"]
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setModal(True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("UpdateDialog")
        self.setWindowIcon(QIcon(":/images/osdag_logo.png"))
        self.setFixedSize(580, 450)

        # Layout and style
        self.setStyleSheet("""
            QProgressBar { border: 1px solid #ccc; border-radius: 5px; text-align: center; height: 20px; }
            QProgressBar::chunk { background-color: #90AF13; }
        """)

        mainLayout = QVBoxLayout(self)
        mainLayout.setContentsMargins(1, 1, 1, 1)
        mainLayout.setSpacing(0)

        # Title bar
        self.titleBar = CustomTitleBar()
        self.titleBar.setTitle("Check for Updates")
        mainLayout.addWidget(self.titleBar)

        # Content
        contentWidget = QWidget(self)
        contentWidget.setObjectName("ContentWidget")
        contentLayout = QVBoxLayout(contentWidget)
        contentLayout.setContentsMargins(10, 10, 10, 10)
        contentLayout.setSpacing(10)

        self.logoLabel = QSvgWidget(self)
        self._logo_is_light = None  # which logo is loaded; None = none yet
        self._update_logo()
        self.logoLabel.setFixedHeight(106)
        self.logoLabel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        contentLayout.addWidget(self.logoLabel, 0, Qt.AlignCenter)

        self.textBrowser = QTextBrowser(self)
        self.textBrowser.setOpenExternalLinks(True)
        self.textBrowser.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.textBrowser.setStyleSheet(
            "font-size: 12pt;color:green"
            )
        contentLayout.addWidget(self.textBrowser)

        channelLabel = QLabel("Conda channels used for update", self)
        contentLayout.addWidget(channelLabel)

        channelEntryLayout = QHBoxLayout()
        self.channelInput = QLineEdit(self)
        self.channelInput.setPlaceholderText("Add conda channel, for example conda-forge")
        self.addChannelButton = QPushButton("Add", self)
        self.addChannelButton.setFixedHeight(30)
        self.addChannelButton.clicked.connect(self.add_channel)
        channelEntryLayout.addWidget(self.channelInput)
        channelEntryLayout.addWidget(self.addChannelButton)
        contentLayout.addLayout(channelEntryLayout)

        self.channelListLabel = QLabel(self)
        self.channelListLabel.setWordWrap(True)
        contentLayout.addWidget(self.channelListLabel)
        self._refresh_channel_label()

        self.progressBar = QProgressBar(self)
        self.progressBar.setRange(0, 0) 
        self.progressBar.hide()
        contentLayout.addWidget(self.progressBar)

        buttonLayout = QHBoxLayout()
        buttonLayout.addStretch()
        self.checkButton = QPushButton("Check for Updates", self)
        self.checkButton.setFixedHeight(30)
        self.checkButton.clicked.connect(self.check_for_updates)
        buttonLayout.addWidget(self.checkButton)

        self.okButton = QPushButton("OK", self)
        self.okButton.setFixedHeight(30)
        self.okButton.clicked.connect(self._handle_ok)
        buttonLayout.addWidget(self.okButton)

        # Update buttons (hidden initially)
        self.updateNowButton = QPushButton("Update Now", self)
        self.updateLaterButton = QPushButton("Update Later", self)
        self.updateNowButton.setFixedHeight(30)
        self.updateLaterButton.setFixedHeight(30)
        self.updateNowButton.clicked.connect(self.update_to_latest)
        self.updateLaterButton.clicked.connect(self.close)
        self.updateNowButton.hide()
        self.updateLaterButton.hide()
        buttonLayout.addWidget(self.updateNowButton)
        buttonLayout.addWidget(self.updateLaterButton)

        # Linux/macOS only: shown after a successful in-place update
        self.restartButton = QPushButton("Restart Osdag", self)
        self.restartButton.setFixedHeight(30)
        self.restartButton.clicked.connect(self._restart_osdag)
        self.restartButton.hide()
        buttonLayout.addWidget(self.restartButton)

        contentLayout.addLayout(buttonLayout)
        mainLayout.addWidget(contentWidget)


        self.textBrowser.setHtml("Read update instructions <a href='https://osdag.fossee.in/resources/downloads'>here</a>.<br>Click the button below to check for updates.")
        self._set_exec_paths()
    
    def _update_logo(self):
        """Load the logo for the current theme, but only if the theme changed.
        load() schedules a repaint, so loading on every paintEvent caused an
        endless repaint loop (constant CPU use while the dialog was open)."""
        is_light = self.theme.is_light()
        if is_light != self._logo_is_light:
            self._logo_is_light = is_light
            self.logoLabel.load(":/vectors/Osdag_light.svg" if is_light else ":/vectors/Osdag_dark.svg")

    def paintEvent(self, event):
        self._update_logo()  # cheap: reloads only when the theme has switched
        return super().paintEvent(event)

    @staticmethod
    def _conda_in(root: Path) -> Path:
        return root / "Scripts" / "conda.exe" if IS_WIN else root / "bin" / "conda"


    def _set_exec_paths(self):
        """Find the conda that manages the environment Osdag is running from.
        Never searches PATH, so a conda from an unrelated install is never used."""
        env_path = Path(sys.prefix)

        # Normal conda env: <base>/envs/<name> -> base is two folders up.
        # Constructor installer: sys.prefix (e.g. F:\OSDAG) is itself the base.
        if env_path.parent.name.lower() == "envs":
            base_conda_path = env_path.parent.parent
        else:
            base_conda_path = env_path
        self.base_conda_path = base_conda_path

        self.conda_path = None
        self.conda_lookup = [f"Environment: {env_path}"]  # shown if nothing is found

        def same_path(a, b):
            try:
                return Path(a).resolve() == Path(b).resolve()
            except OSError:
                return False

        candidates = []  # (description, path)

        # 1) CONDA_EXE, set when an env is activated. Trusted only if it is inside this
        #    installation, or if the env that was activated is the one Osdag runs from.
        conda_exe = os.environ.get("CONDA_EXE")
        if conda_exe:
            inside = False
            try:
                inside = Path(conda_exe).resolve().is_relative_to(base_conda_path.resolve())
            except OSError:
                pass
            activated_this_env = same_path(os.environ.get("CONDA_PREFIX") or "", env_path)
            if inside or activated_this_env:
                candidates.append(("CONDA_EXE", Path(conda_exe)))
            else:
                self.conda_lookup.append(f"CONDA_EXE ignored (belongs to another environment): {conda_exe}")
        else:
            self.conda_lookup.append("CONDA_EXE is not set (environment not activated)")

        # 2) conda inside this installation
        candidates.append(("installation", self._conda_in(base_conda_path)))


        # 3) the standalone conda that installers built with `constructor` ship,
        #    for installs that don't include the conda package itself
        for name in (("_conda.exe",) if IS_WIN else ("_conda", "conda.exe")):
            candidates.append(("installer's standalone conda", base_conda_path / name))

        for source, path in candidates:
            try:
                found = path.is_file()
            except OSError:
                found = False
            self.conda_lookup.append(f"{'found' if found else 'missing'} ({source}): {path}")
            if found:
                self.conda_path = str(path)
                break

    def _show_conda_not_found(self):
        details = html.escape("\n".join(self.conda_lookup))
        self.update_text(
            "<p style='color:red;'>conda was not found for this Osdag installation, "
            "so updates can't be checked from here.</p>"
            f"<pre style='color:red; font-size:9pt;'>{details}</pre>"
        )

    def _refresh_channel_label(self):
        channels = ", ".join(self.conda_channels)
        self.channelListLabel.setText(f"Current channels: {channels}")

    # Channel name (conda-forge, osdag) or URL (https://conda.anaconda.org/osdag).
    # Must not start with "-" and must not contain spaces, so it can't be read as a conda option.
    _CHANNEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:\-]*$")

    def add_channel(self):
        channel = self.channelInput.text().strip()
        if not channel:
            return
        if not self._CHANNEL_RE.match(channel):
            self.update_text(
                f"<p style='color:red;'>Invalid channel name: <b>{html.escape(channel)}</b><br>"
                f"Use a name like <i>conda-forge</i> or a channel URL.</p>"
            )
            return
        if channel not in self.conda_channels:
            self.conda_channels.append(channel)
            self._refresh_channel_label()
        self.channelInput.clear()

    def _conda_channel_args(self):
        # --override-channels: use ONLY these channels, in this exact order
        # (ignore channels from .condarc)
        channel_args = ["--override-channels"]
        for channel in self.conda_channels:
            channel_args.extend(["-c", channel])
        return channel_args

    def check_for_updates(self):
        """Run QProcess to fetch version asynchronously."""
        if not self.internet_connectivity.is_online():
            self.update_text("<p style='color:red;'>No internet connection. Please check your connectivity.</p>")
            self.progressBar.hide()
            return
        if not self.conda_path:
            self._show_conda_not_found()
            return
        if self.process and self.process.state() != QProcess.NotRunning:
            return
        
        try:
            if INSTALLATION_TYPE == "conda":
                # Search ONLY the osdag channel: fast, because conda doesn't have to
                # download the large conda-forge index just to look up one package.
                # The full channel list is still used for the update itself.
                cmd = [self.conda_path, "search", "--info", "--json",
                       "--override-channels", "-c", "osdag", "osdag"]
            else:
                self.update_text("<p style='color:red;'>Unknown installation type.</p>")
                return
        except Exception as e:
            self.update_text(f"<p style='color:red;'>Error: {e}</p>")
            return
        
        self.checkButton.setEnabled(False)
        self.okButton.show()
        self.updateNowButton.hide()
        self.updateLaterButton.hide()
        self.progressBar.show()
        self.output_data = ""
        self.error_data = ""
        self.update_text("<p>Checking for updates...</p>")
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.handle_stdout_update_check)
        self.process.readyReadStandardError.connect(self.handle_stderr_update_check)
        self.process.finished.connect(self.handle_update_check_finished)
        self.process.errorOccurred.connect(self._handle_process_error)
        self.process.start(cmd[0], cmd[1:])

    @staticmethod
    def _decode(qbytearray):
        # errors="replace": never crash on non-UTF-8 bytes in conda output (Windows code pages)
        return qbytearray.data().decode(errors="replace")

    def handle_stdout_update_check(self):
        self.output_data += self._decode(self.process.readAllStandardOutput())

    def handle_stderr_update_check(self):
        self.error_data += self._decode(self.process.readAllStandardError())

    def handle_update_check_finished(self, exit_code=None, exit_status=None):
        self.progressBar.hide()
        self.checkButton.setEnabled(True)
        latest_version = None

        try:
            if INSTALLATION_TYPE == "conda":
                try:
                    data = json.loads(self.output_data)
                except json.JSONDecodeError:
                    data = None

                # conda reports failures (package not found, channel unreachable, ...)
                # as JSON with "error"/"message" keys; show that instead of a generic message
                if data is None or "error" in data:
                    if data is not None:
                        reason = data.get("message") or data.get("error")
                    else:
                        reason = self.error_data.strip() or self.output_data.strip() or "No output from conda."
                    self.okButton.show()
                    self.update_text(
                        "<p style='color:red;'>Could not fetch version information.</p>"
                        f"<pre style='color:red;'>{html.escape(str(reason)[-2000:])}</pre>"
                    )
                    return

                # conda allows version strings that packaging can't parse:
                # skip those instead of failing the whole check
                parsed = []
                for entry in data.get("osdag", []):
                    try:
                        parsed.append((Version(entry["version"]), entry["version"]))
                    except (InvalidVersion, KeyError, TypeError):
                        continue
                if parsed:
                    latest_version = max(parsed, key=lambda item: item[0])[1]

            self.latest_version = latest_version
            if latest_version:
                lv = Version(latest_version)
                if lv > self.old_version:
                    self.update_text(
                        f"<p style='color:green;'>A new version of Osdag is available: "
                        f"<b>{latest_version}</b> (You have {VERSION}).<br>"
                        f"Visit <a href='https://osdag.fossee.in/resources/downloads'>downloads</a>.</p>"
                    )
                    self.okButton.hide()
                    self.updateNowButton.show()
                    self.updateLaterButton.show()
                else:
                    self.okButton.show()
                    self.update_text(
                        f"<p style='color:#90AF13;'>You are using the latest version of Osdag "
                        f"(<b>{VERSION}</b>).</p>"
                    )
            else:
                self.okButton.show()
                self.update_text("<p style='color:red;'>Could not fetch version information.</p>")

        except Exception as e:
            self.okButton.show()
            self.update_text(f"<p style='color:red;'>Error checking for updates: {e}</p>")

    def update_to_latest(self):
        """Windows: hand the update to a helper that runs after Osdag exits.
        Linux/macOS: update in place (running files aren't locked there), then restart."""
        if IS_WIN and INSTALLATION_TYPE == "conda":
            self._update_after_exit()
            return
        try:
            if INSTALLATION_TYPE == "conda":
                # -p: always update the env Osdag is running from, activated or not
                cmd = [self.conda_path, "update", "-y", "-p", sys.prefix,
                       *self._conda_channel_args(), "osdag"]
            else:
                self.update_text("<p style='color:red;'>Unknown installation type.</p>")
                return

            self.progressBar.show()
            self.progressBar.setRange(0, 0) 
            self.checkButton.setEnabled(False)
            self.updateNowButton.hide()
            self.updateLaterButton.hide()
            self.addChannelButton.setEnabled(False)
            self.output_data = ""
            self.error_data = ""
            self.update_log = ""
            self.updating = True

            # Configure process
            self.process = QProcess(self)
            self.process.readyReadStandardOutput.connect(self.handle_stdout_update)
            self.process.readyReadStandardError.connect(self.handle_stderr_update)
            self.process.finished.connect(self.handle_update_finished)
            self.process.errorOccurred.connect(self._handle_process_error)

            # Start update
            self.update_text("<p style='color:blue;'>Updating Osdag to the latest version...</p>")
            self.process.start(cmd[0], cmd[1:])

        except Exception as e:
            self._reset_after_process()
            self.update_text(f"<p style='color:red;'>Update failed: {html.escape(str(e))}</p>")

    
    def update_text(self, html: str):
        self.textBrowser.setHtml(html)


    # conda writes progress to stderr and results to stdout: show both in ONE log,
    # in the order they arrive, escaped so "<" / ">" in the output can't break the HTML
    def _append_log(self, text):
        self.update_log += text
        self.update_text(f"<pre style='color:#90AF13;'>{html.escape(self.update_log[-20000:])}</pre>")
        bar = self.textBrowser.verticalScrollBar()
        bar.setValue(bar.maximum())

    def handle_stdout_update(self):
        text = self._decode(self.process.readAllStandardOutput())
        self.output_data += text
        self._append_log(text)

    def handle_stderr_update(self):
        text = self._decode(self.process.readAllStandardError())
        self.error_data += text
        self._append_log(text)

    def handle_update_finished(self, exit_code=None, exit_status=None):
        self._reset_after_process()
        exit_code = self.process.exitCode()
        if exit_code == 0 and self.process.exitStatus() == QProcess.NormalExit:
            # The running Osdag still has the old code loaded: a restart is needed
            self.update_text(
                "<p style='color:#90AF13;'>Update completed successfully!</p>"
                "<p>Restart Osdag to start using the new version.</p>"
            )
            self.restartButton.show()
            self.checkButton.setEnabled(False)  # this session still reports the old version
        else:
            # Keep the actual error visible instead of only the exit code
            tail = (self.error_data.strip() or self.update_log.strip())[-3000:]
            self.update_text(
                f"<p style='color:red;'>Update failed with exit code {exit_code}.</p>"
                f"<pre style='color:red;'>{html.escape(tail)}</pre>"
            )

    # ------------------------------------------------------------------
    # Restart / update-after-exit (independent of how Osdag was started:
    # .vbs launcher, osdag.exe, the conda entry point or python -m)
    # ------------------------------------------------------------------
    @staticmethod
    def _osdag_module():
        """Top-level package of this file (e.g. 'osdag_gui'), if it can be run with -m."""
        top = (__package__ or "").split(".")[0]
        try:
            if top and importlib.util.find_spec(f"{top}.__main__") is not None:
                return top
        except Exception:
            pass
        return None

    @staticmethod
    def _close_all_windows():
        """Close every window through its normal closeEvent, so the main window can
        ask about unsaved work. Returns False if the user cancelled closing."""
        app = QApplication.instance()
        app.closeAllWindows()
        return not any(w.isVisible() for w in app.topLevelWidgets())

    def _update_after_exit(self):
        if not self.conda_path:
            self._show_conda_not_found()
            return
        if not self._confirm_update():
            return

        # Prepare everything that can fail BEFORE closing any window
        try:
            cmdline = self._prepare_windows_helper()
        except Exception as e:
            self.update_text(f"<p style='color:red;'>Could not prepare the updater: {html.escape(str(e))}</p>")
            return

        self.accept()
        if not self._close_all_windows():
            return  # user kept Osdag open (e.g. unsaved work): nothing was started

        try:
            self._launch_detached_windows(cmdline)
        except Exception as e:
            QMessageBox.critical(None, "Update Osdag", f"Could not start the updater:\n{e}")
        QApplication.instance().quit()

    def _confirm_update(self):
        """Explain exactly what will happen; returns True if the user chose to update."""
        if self.latest_version:
            heading = f"Update Osdag from version {VERSION} to {self.latest_version}?"
        else:
            heading = "Update Osdag to the latest version?"
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("Update Osdag")
        box.setText(f"<b>{html.escape(heading)}</b>")
        admin_note = (
            "If Osdag was installed for all users, Windows asks for administrator "
            "permission to install the update.<br>"
            if IS_WIN and self._is_installer_install() else ""
        )
        box.setInformativeText(
            "Osdag cannot update itself while it is open, so it has to close first.<br><br>"
            "1. Osdag closes. <b>Save any open designs before you continue</b>; "
            "unsaved changes may be lost.<br>"
            "2. A command window opens and downloads and installs the update. "
            "This can take several minutes. Do not close that window.<br>"
            f"{admin_note}"
            "3. When the update is finished, Osdag starts again on its own.<br><br>"
            "If the update fails, the window shows the error and Osdag starts again "
            "with your current version."
        )
        update_btn = box.addButton("Close Osdag and Update", QMessageBox.AcceptRole)
        cancel_btn = box.addButton("Cancel", QMessageBox.RejectRole)
        box.setDefaultButton(cancel_btn)  # Enter must not close Osdag by accident
        box.setEscapeButton(cancel_btn)
        box.exec()
        return box.clickedButton() is update_btn

    @staticmethod
    def _is_installer_install():
        """True only if Osdag runs from the folder the Osdag installer created.
        The installer installs into the base of its own conda (sys.prefix is the
        install folder itself) and puts Uninstall-osdag.exe there, so:
          - Osdag in a conda env (...\\envs\\<name>) -> False, even an env made
            inside the installer's folder
          - Osdag in a separate Miniconda/Anaconda base -> False (no uninstaller)"""
        prefix = Path(sys.prefix)
        if prefix.parent.name.lower() == "envs":
            return False
        try:
            return (prefix / "Uninstall-osdag.exe").is_file()
        except OSError:
            return False

    def _prepare_windows_helper(self):
        helper = Path(tempfile.gettempdir()) / f"osdag_update_{os.getpid()}.bat"
        # cmd.exe needs CRLF line endings; the script itself is pure ASCII
        helper.write_bytes(_WIN_UPDATE_HELPER.replace("\n", "\r\n").encode("ascii"))

        # Registry step only for the installer's own installation. For a conda-installed
        # Osdag no script is written and the helper gets "", so it skips the step and
        # never reads the registry (the installer's entry belongs to the other copy).
        regsync = ""
        if self._is_installer_install():
            regsync_path = helper.with_suffix(".py")  # the helper deletes it at the end
            regsync_path.write_text(_WIN_REGISTRY_SYNC, encoding="utf-8")
            regsync = str(regsync_path)

        exe = Path(sys.executable)
        pythonw = exe.with_name("pythonw.exe")  # no console window for the restarted Osdag
        python = exe.with_name("python.exe")    # console: registry step messages stay visible
        activate = self.base_conda_path / "Scripts" / "activate.bat"
        args = [
            str(helper),
            str(os.getpid()),
            self.conda_path,
            sys.prefix,
            str(activate) if activate.exists() else "",
            str(pythonw if pythonw.exists() else exe),
            self._osdag_module() or "",
            str(python if python.exists() else exe) if regsync else "",
            regsync,
            # The installer's InstallDir: InstallLocation in the Uninstall entry
            str(self.base_conda_path) if regsync else "",
            *self._conda_channel_args(),  # validated channel names only, no quotes/spaces
        ]
        # /s + outer quotes: cmd removes exactly the outer pair, so every inner quoted
        # argument (paths with spaces) survives. /d: skip any AutoRun commands.
        inner = " ".join(f'"{a}"' for a in args)
        comspec = os.environ.get("COMSPEC") or os.path.join(
            os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")
        return f'"{comspec}" /d /s /c "{inner}"'

    @staticmethod
    def _launch_detached_windows(cmdline):
        flags = subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP
        breakaway = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000)
        try:
            # Leave any job object, so the helper isn't killed when Osdag exits
            subprocess.Popen(cmdline, creationflags=flags | breakaway, close_fds=True)
        except OSError:
            # The job doesn't allow breakaway: start normally
            subprocess.Popen(cmdline, creationflags=flags, close_fds=True)

    def _restart_osdag(self):
        """Linux/macOS: start a fresh Osdag, then quit this one."""
        module = self._osdag_module()
        self.accept()
        if not self._close_all_windows():
            return
        if module:
            subprocess.Popen([sys.executable, "-m", module], start_new_session=True, close_fds=True)
        QApplication.instance().quit()

    def _handle_process_error(self, error):
        # finished() is never emitted when the program can't be started,
        # so without this the progress bar would spin forever
        if error == QProcess.FailedToStart:
            self._reset_after_process()
            self.update_text(
                f"<p style='color:red;'>Could not start conda:<br>"
                f"{html.escape(self.process.program())}<br>"
                f"{html.escape(self.process.errorString())}</p>"
            )

    def _reset_after_process(self):
        self.updating = False
        self.progressBar.hide()
        self.checkButton.setEnabled(True)
        self.addChannelButton.setEnabled(True)
        self.okButton.show()

    def _block_if_updating(self):
        """Never kill conda mid-update: that can leave the environment half-updated."""
        if self.updating:
            self.update_text(
                "<p style='color:red;'>An update is in progress. "
                "Please wait for it to finish before closing this window.</p>"
                f"<pre style='color:#90AF13;'>{html.escape(self.update_log[-3000:])}</pre>"
            )
            return True
        return False

    def _stop_process(self):
        # Only reached when NOT updating (e.g. during the version search), where killing is safe
        if self.process and self.process.state() != QProcess.NotRunning:
            self.process.kill()
            self.process.waitForFinished(1000)

    def _handle_ok(self):
        """Handle OK button safely"""
        if self._block_if_updating():
            return
        self._stop_process()
        self.accept()

    def reject(self):
        """Esc key (and QDialog.close) end up here; closeEvent alone doesn't catch Esc."""
        if self._block_if_updating():
            return
        self._stop_process()
        super().reject()

    def closeEvent(self, event):
        """Handle user clicking the close (X) button"""
        if self._block_if_updating():
            event.ignore()
            return
        self._stop_process()
        super().closeEvent(event)
