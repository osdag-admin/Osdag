"""
Entry point for Osdag GUI application.
Handles splash screen and main window launch.

Startup sequence:
1. OS/environment setup (GPU detection, Qt configuration)
2. Safety initialization (multiprocessing spawn, OCC guards)  
3. GUI launch
"""


# Isolated environment setup to prevent user site packages from interfering with Osdag's dependencies.

# Must run before any osdag import
import site
import sys
import os

# Affects spawned child processes (Osdag uses multiprocessing 'spawn')
os.environ["PYTHONNOUSERSITE"] = "1"

# Remove the user site from sys.path for this process
_user_site = os.path.normcase(site.getusersitepackages())
sys.path[:] = [p for p in sys.path if not os.path.normcase(p).startswith(_user_site)]

# When stdout/stderr go to a file or pipe (the installer's launcher redirects them to
# osdag_launch.log), Windows Python writes in the ANSI code page (cp1252) and any print
# with a character such as an arrow raises UnicodeEncodeError. Write UTF-8 instead,
# escaping anything unencodable, so console output can never crash Osdag.
for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="backslashreplace")

# =============================================================================
# CRITICAL: Import and run safety protocols BEFORE any PySide6/Qt imports
# =============================================================================
from .OS_safety_protocols import setup_environment, ensure_safe_startup

setup_environment()
ensure_safe_startup()

# =============================================================================
# Now safe to import Qt and other modules
# =============================================================================
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox
from PySide6.QtCore import Qt, QThread, Signal, QFile, QTextStream, QTimer
from PySide6.QtGui import QFontDatabase, QFont, QIcon

# Disable native file dialogs globally to prevent OpenGL context conflicts
# This is critical for Linux systems with Intel/Mesa graphics drivers
QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs, True)
from osdag_gui.ui.utils.internet_connectivity import InternetConnectivity
from .ui.windows.launch_screen import OsdagLaunchScreen
from .ui.utils.theme_manager import ThemeManager
from .resources import resources_rc
import sys, click, os
from pathlib import Path

# Intg_osdag.sqlite is built/refreshed by osdag_core.utils.database_setup on import,
# so the database is ready no matter which module touches it first.
from osdag_core.cli import run_module

class LoadingThread(QThread):
    finished = Signal()

    def run(self):
        import time
        # database_config also imports common.py which can also cause empty Material list issue
        from .data.database.database_config import refactor_database, create_user_database
        # Create user database if not exist
        create_user_database()
        # Clean up user database to ensure 10 records and atmost 60 days older with path exist
        refactor_database()
        # Show launch screen for at least 5 seconds
        time.sleep(5)
        self.finished.emit()
    

class LaunchScreenPopup(QMainWindow):
    def __init__(self, on_finish):
        super().__init__()
        self.ui = OsdagLaunchScreen()
        self.ui.setupUi(self)
        self.show()

        self.loader = LoadingThread()
        self.loader.finished.connect(self.close_and_launch)
        self.on_finish = on_finish
        self.loader.start()

    def close_and_launch(self):
        self.close()
        if self.on_finish:
            self.on_finish()

def show_crash_dialog(reason, excecption, logfile):
    msg = QMessageBox()
    msg.setIcon(QMessageBox.Critical)
    msg.setWindowTitle("Osdag Error")

    if reason == "PYTHON EXCEPTION":
        text = "Osdag encountered an internal error"
    elif "FREEZE" in reason:
        text = "Not responding. Osdag has detected a freeze."
    else:
        text = "Osdag crashed due to a system error."

    msg.setText(text)
    msg.setInformativeText(f"A crash report was saved to:\n{logfile}")
    msg.exec()
    QApplication.quit()


def gui():
    from osdag_core.utils.error_handler import TerminalLogger

    # Default folder for open/save dialogs. Osdag's own files (database, logs,
    # reports, ...) live in the per-user folder, see osdag_core.utils.user_paths.
    user_docs = os.path.join(Path.home(), "Documents")
    app_dir = os.path.join(user_docs, "Osdag")
    os.makedirs(app_dir, exist_ok=True)
    os.chdir(app_dir)

    # Log uncaught exceptions (core writes the log, the GUI only tells the user)
    def show_crash_message(log_path):
        from .ui.components.dialogs.custom_messagebox import CustomMessageBox, MessageBoxType
        CustomMessageBox(
            title="Error",
            text=f" An unexpected error occurred. A crash log has been saved to:\n\n{log_path}\n\nPlease include this file when reporting the issue.",
            buttons=["OK"],
            dialogType=MessageBoxType.Critical,
        ).exec()

    TerminalLogger(on_crash=show_crash_message)
    
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    # Load bundled Ubuntu Sans font - works on all OS without needing font installed
    fid = QFontDatabase.addApplicationFont(":/fonts/UbuntuSans-Regular.ttf")
    if fid != -1:
        font_family = QFontDatabase.applicationFontFamilies(fid)[0]
        app.setFont(QFont(font_family, 10))  # Set as default app font
    else:
        print("[WARNING] Failed to load Ubuntu Sans font from resources")

    app.theme_manager = ThemeManager(app)
    app.theme_manager.load_theme(app.theme_manager.current_theme)

    if app.theme_manager.is_light():
        file = QFile(":/themes/lightstyle.qss")
    else:
        file = QFile(":/themes/darkstyle.qss")

    if file.open(QFile.ReadOnly | QFile.Text):
        stream = QTextStream(file)
        stylesheet = stream.readAll()
        file.close()
        app.setStyleSheet(stylesheet)
    
    def show_main_window():
        from .main_window import MainWindow
        app.internet_connectivity = InternetConnectivity() # --- Internet Connectivity object ---
        # Parallely load the MainWindow
        app.main_window = MainWindow()
        # To ensure no Jittering on startup
        def show_final():
            app.main_window.show()
            app.setQuitOnLastWindowClosed(True)
        QTimer.singleShot(50, show_final)
        app.setWindowIcon(QIcon(":/images/osdag_logo.png"))

    splash = LaunchScreenPopup(on_finish=show_main_window)
    app.setQuitOnLastWindowClosed(False)
    splash.show()   
    sys.exit(app.exec())

# --- Main CLI group ---
help_msg = """\n\b
==================================================
Osdag Steel Design and Graphics Application

Usage:\n
  osdag                       # Launch GUI (default)\n
  osdag cli run               # Use CLI tools (see below)

By default, running 'osdag' launches the GUI.
You can also run in CLI mode using 'osdag cli run'.

Examples:\n
  osdag\n
  osdag cli run -i TensionBolted.osi\n
  osdag cli run -i TensionBolted.osi -t save_csv -o result.csv\n
  osdag cli run -i TensionBolted.osi -t generate_report -o result.pdf\n
  osdag cli run -i TensionBolted.osi -t print_result\n
==================================================\n
"""

@click.group(invoke_without_command=True,
            help="\nOsdag Application. Run osdag to launch GUI, or use 'osdag cli run' for command-line tools.\n",
            epilog=help_msg,
            context_settings=dict(help_option_names=['-h', '--help']),
            )

@click.pass_context
def main(ctx):
    if ctx.invoked_subcommand is None:
        gui()


# --- CLI group ---
@main.group(help="\nRun in CLI mode (use subcommands like 'run').\n",
            epilog=help_msg,
            context_settings=dict(help_option_names=['-h', '--help']),
            )
def cli():
    pass


# --- Subcommand: run ---
@cli.command(help="\nOsdag Application. Run osdag to launch GUI, or use 'osdag cli run' for command-line tools.\n",
            epilog=help_msg,
            context_settings=dict(help_option_names=['-h', '--help']),
            )
@click.option("-i", "--input", "input_path",
              type=click.Path(exists=True, dir_okay=False),
              required=True,
              help="Path to input file (.osi)")
@click.option("-t", "--op_type", "op_type",
              type=click.Choice(["save_csv", "generate_report", "print_result"]),
              default="print_result",
              show_default=True,
              help="Type of operation")
@click.option("-o", "--output", "output_path",
              type=click.Path(dir_okay=False, writable=True),
              help="Path for output file")
def run(input_path, op_type, output_path):
    from osdag_core.utils.error_handler import TerminalLogger
    TerminalLogger()  # log uncaught exceptions to the per-user logs folder

    result = run_module(input_path=input_path,
                        op_type=op_type,
                        output_path=output_path)

    if not result["success"]:
        click.echo("Errors encountered:")
        for err in result["errors"]:
            click.echo(f"   - {err}")
    else:
        click.echo("Operation completed successfully")
        if result.get("output"):
            click.echo(f"Output saved at: {result['output']}")


if __name__ == "__main__":
    main()
