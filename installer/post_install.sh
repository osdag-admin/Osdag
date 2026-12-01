#!/usr/bin/env bash

set -e

APP_NAME="osdag"
INSTALL_DIR="$PREFIX"

launch_shortcut="$HOME/.local/share/applications/osdag.desktop"
uninstall_shortcut="$HOME/.local/share/applications/Uninstall-osdag.desktop"
ICON_FILE="$INSTALL_DIR/Osdag.ico"
LAUNCHER="$INSTALL_DIR/osdag-launcher.sh"
UNINSTALLER="$INSTALL_DIR/Uninstall-osdag.sh"

echo "Creating launcher script..."

cat <<'EOF' > "$LAUNCHER"
#!/usr/bin/env bash
# Activates the osdag conda environment, then launches osdag.
# - From a terminal: output goes straight to the terminal, untouched.
# - From a shortcut: output is logged; if activation or osdag fails,
#   an error window shows the log. On a clean exit nothing is shown.

INSTALL_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"

activate_env() {
    if [ ! -f "$INSTALL_DIR/bin/activate" ]; then
        echo "ERROR: activate script not found: $INSTALL_DIR/bin/activate" >&2
        return 127
    fi

    # shellcheck disable=SC1091
    source "$INSTALL_DIR/bin/activate" "$INSTALL_DIR" || {
        echo "ERROR: failed to activate conda environment at $INSTALL_DIR" >&2
        return 1
    }
}

if [ -t 1 ] || [ -t 2 ]; then
    # Started from a terminal: run osdag directly, no logging or extra output.
    # exec replaces this script, so Ctrl+C and the exit code behave exactly
    # as if osdag had been run by hand.
    activate_env || exit $?
    exec "$INSTALL_DIR/bin/osdag" "$@"
fi

# ---- Started from a shortcut (no terminal) ----

LOG_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/osdag"
LOG_FILE="$LOG_DIR/launch.log"
mkdir -p "$LOG_DIR"

# Unbuffered output, so the log is complete even if osdag crashes hard
export PYTHONUNBUFFERED=1

run_osdag() {
    echo "=== Osdag launch: $(date) ==="
    echo "Install dir: $INSTALL_DIR"
    activate_env || return $?
    "$INSTALL_DIR/bin/osdag" "$@"
}

show_error() {
    local title="Osdag - launch error"
    if command -v zenity >/dev/null 2>&1; then
        zenity --text-info --title="$title" --filename="$LOG_FILE" \
               --width=800 --height=500 2>/dev/null && return
    fi
    if command -v kdialog >/dev/null 2>&1; then
        kdialog --title "$title" --textbox "$LOG_FILE" 800 500 2>/dev/null && return
    fi
    if command -v xmessage >/dev/null 2>&1; then
        xmessage -title "$title" -file "$LOG_FILE" 2>/dev/null && return
    fi
    if command -v notify-send >/dev/null 2>&1; then
        notify-send -u critical "$title" "Osdag failed to start. See log: $LOG_FILE" && return
    fi
    cat "$LOG_FILE" >&2
}

run_osdag "$@" > "$LOG_FILE" 2>&1
status=$?

if [ "$status" -ne 0 ]; then
    {
        echo
        echo "-------------------------------------------"
        echo "Osdag exited with error code $status"
        echo "Log file: $LOG_FILE"
    } >> "$LOG_FILE"
    show_error
fi

exit "$status"
EOF

chmod +x "$LAUNCHER"

echo "Creating application launcher..."

mkdir -p "$HOME/.local/share/applications"

cat <<EOF > "$launch_shortcut"
[Desktop Entry]
Name=osdag
Exec="$LAUNCHER"
Icon=$ICON_FILE
Type=Application
Categories=Engineering;
Terminal=false
EOF

chmod +x "$launch_shortcut"

echo "Launcher created at:"
echo "$launch_shortcut"

echo "Creating application Uninstaller..."

cat <<EOF > "$uninstall_shortcut"
[Desktop Entry]
Name=Uninstall osdag
Exec="$UNINSTALLER"
Icon=$ICON_FILE
Type=Application
Categories=Engineering;
Terminal=true
EOF

chmod +x "$UNINSTALLER"
chmod +x "$uninstall_shortcut"

update-desktop-database ~/.local/share/applications 2>/dev/null || true
echo "Uninstaller created at:"
echo "$uninstall_shortcut"
