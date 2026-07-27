#!/usr/bin/env bash
set -euo pipefail

# =================================================================
# MIXTRALOS ISO BUILDER – Fixed edition
# Hỗ trợ: VirtualBox / VMware / BIOS / UEFI / mọi VGA
# =================================================================

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="/tmp/mixtralros-build"
CHROOT="$WORK/chroot"
IMAGE="$WORK/image"
ISO_OUT="$ROOT/fileOS/Mixtralr.iso"
mkdir -p "$ROOT/fileOS"

DISTRO="bookworm"
ARCH="amd64"

echo "[*] ROOT    = $ROOT"
echo "[*] WORK    = $WORK"
echo "[*] ISO OUT = $ISO_OUT"

# ── Helper: mount/umount chroot filesystems ────────────────────────
chroot_mount() {
    sudo mount --bind /proc  "$CHROOT/proc"
    sudo mount --bind /sys   "$CHROOT/sys"
    sudo mount --bind /dev   "$CHROOT/dev"
    sudo mount --bind /dev/pts "$CHROOT/dev/pts"
}

chroot_umount() {
    sudo umount "$CHROOT/dev/pts" 2>/dev/null || true
    sudo umount "$CHROOT/dev"     2>/dev/null || true
    sudo umount "$CHROOT/sys"     2>/dev/null || true
    sudo umount "$CHROOT/proc"    2>/dev/null || true
}

# Đảm bảo umount dù build fail
trap chroot_umount EXIT

# ── Clean ─────────────────────────────────────────────────────────
sudo rm -rf "$WORK"
mkdir -p "$WORK" "$CHROOT" "$IMAGE"

# ── Dependencies (host) ────────────────────────────────────────────
# FIX #7: bỏ isolinux vì grub-mkrescue đảm nhiệm hết BIOS+UEFI
# FIX: bỏ python3/pyqt6/psutil khỏi host – chúng chỉ cần trong chroot
echo "[*] Installing build deps..."
sudo apt-get -o Acquire::Check-Valid-Until=false -o Acquire::Check-Date=false update -qq
sudo apt-get -o Acquire::Check-Valid-Until=false -o Acquire::Check-Date=false install -y \
    debootstrap squashfs-tools xorriso \
    grub-pc-bin grub-efi-amd64-bin grub-common \
    mtools dosfstools rsync

# ── Fix CRLF ──────────────────────────────────────────────────────
echo "[*] Fixing CRLF..."
find "$ROOT" -type f \( -name "*.py" -o -name "*.sh" \) \
    -exec sed -i 's/\r$//' {} \; 2>/dev/null || true

# ── Rename typo ───────────────────────────────────────────────────
[ -f "$ROOT/scripts/mixtralr-autostart.servie" ] && \
mv "$ROOT/scripts/mixtralr-autostart.servie" \
   "$ROOT/scripts/mixtralr-autostart.service" || true
# FIX #4: thêm sudo để chmod không fail với file owned by root
sudo chmod +x "$ROOT/scripts/"* 2>/dev/null || true

# ── Debootstrap ───────────────────────────────────────────────────
echo "[*] Creating Debian rootfs (bookworm)..."
sudo debootstrap \
    --arch="$ARCH" \
    "$DISTRO" \
    "$CHROOT" \
    http://deb.debian.org/debian

sudo cp /etc/resolv.conf "$CHROOT/etc/resolv.conf"

# FIX #1: Mount /proc /sys /dev trước khi chroot
mkdir -p "$CHROOT/proc" "$CHROOT/sys" "$CHROOT/dev" "$CHROOT/dev/pts"
chroot_mount

# ── Chroot setup script ───────────────────────────────────────────
sudo tee "$CHROOT/setup.sh" > /dev/null << 'EOF'
#!/usr/bin/env bash
set -e

# FIX #3: thêm flag bypass date check cho cả install
APT="apt-get -o Acquire::Check-Valid-Until=false -o Acquire::Check-Date=false"
export DEBIAN_FRONTEND=noninteractive

$APT update -qq

# Cài đầy đủ drivers VGA để không bị màn hình đen
$APT install -y \
    linux-image-amd64 \
    live-boot live-config live-config-systemd \
    systemd-sysv \
    sudo locales \
    xserver-xorg xinit xauth \
    xserver-xorg-video-vesa \
    xserver-xorg-video-fbdev \
    xserver-xorg-video-all \
    xserver-xorg-video-dummy \
    mesa-utils libgl1-mesa-dri \
    libgles2 libegl1 \
    openbox \
    dbus-x11 xterm \
    x11-xserver-utils \
    network-manager \
    python3 python3-pyqt6 \
    python3-psutil python3-dbus \
    fonts-dejavu fonts-noto-color-emoji \
    ca-certificates curl wget nano \
    xdg-utils xdotool wmctrl \
    pciutils usbutils \
    alsa-utils

# Locale
sed -i 's/# en_US.UTF-8/en_US.UTF-8/' /etc/locale.gen
locale-gen
export LANG=en_US.UTF-8

# User
useradd -m -s /bin/bash mixtralr 2>/dev/null || true
echo "mixtralr:mixtralr" | chpasswd
echo 'mixtralr ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/mixtralr
chmod 0440 /etc/sudoers.d/mixtralr

# NetworkManager – /proc đã được mount nên systemctl hoạt động đúng
systemctl enable NetworkManager 2>/dev/null || true

# ── Autologin TTY1 ────────────────────────────────────────────────
mkdir -p /etc/systemd/system/getty@tty1.service.d
cat > /etc/systemd/system/getty@tty1.service.d/autologin.conf << CONF
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin mixtralr --noclear %I \$TERM
CONF

# ── .xinitrc: startx đọc file này ───────────────────────────────
cat > /home/mixtralr/.xinitrc << 'XINITRC'
#!/bin/sh
exec /usr/bin/start-mixtralr-session
XINITRC
chown mixtralr:mixtralr /home/mixtralr/.xinitrc
chmod 755 /home/mixtralr/.xinitrc

# ── Auto-start X khi login TTY1 ──────────────────────────────────
cat > /home/mixtralr/.bash_profile << 'PROF'
export LANG=en_US.UTF-8
if [ -z "$DISPLAY" ] && [ "$(tty)" = "/dev/tty1" ]; then
    exec startx -- :0 vt1 -keeptty -novtswitch 2>/tmp/x-error.log
fi
PROF
chown mixtralr:mixtralr /home/mixtralr/.bash_profile

# ── Xorg config tường minh cho VirtualBox (vesa + fbdev fallback) ─
mkdir -p /etc/X11/xorg.conf.d
cat > /etc/X11/xorg.conf.d/10-mixtralr.conf << 'XCONF'
Section "ServerFlags"
    Option "AutoAddDevices" "true"
    Option "AllowMouseOpenFail" "true"
EndSection

Section "Device"
    Identifier  "MixtralrGPU"
    Driver      "vesa"
EndSection

Section "Screen"
    Identifier  "MixtralrScreen"
    Device      "MixtralrGPU"
    DefaultDepth 24
    SubSection "Display"
        Depth    24
        Modes    "1280x720" "1024x768" "800x600"
    EndSubSection
EndSection

Section "Monitor"
    Identifier  "MixtralrMonitor"
    HorizSync   28-75
    VertRefresh 43-75
EndSection
XCONF
rm -f /etc/X11/xorg.conf

# Script wrapper để fallback driver nếu cần
cat > /usr/bin/start-mixtralr-session << 'SESS'
#!/usr/bin/env bash
# ══════════════════════════════════════════════════════
#  MixtralOS Session Launcher – Full Debug on Crash
# ══════════════════════════════════════════════════════
LOG=/tmp/mixtralr-session.log
ERR=/tmp/mixtralr-desktop.log

# Tất cả output vào log VÀ console
exec > >(tee -a "$LOG") 2>&1
echo "=== $(date '+%F %T') MixtralOS session start ==="

# ── Biến môi trường ───────────────────────────────────
export DISPLAY="${DISPLAY:-:0}"
export QT_QPA_PLATFORM=xcb
export QT_QPA_PLATFORMTHEME=
export XDG_CURRENT_DESKTOP=Mixtralr
export XDG_SESSION_TYPE=x11
export QT_SCALE_FACTOR=1
export QT_AUTO_SCREEN_SCALE_FACTOR=0
export LANG=en_US.UTF-8
export PYTHONPATH="/usr/share/mixtralr/desktop"
export PYTHONUNBUFFERED=1

UID_VAL="$(id -u)"
export XDG_RUNTIME_DIR="/run/user/${UID_VAL}"
mkdir -p "$XDG_RUNTIME_DIR"
chmod 700 "$XDG_RUNTIME_DIR"

# ── Hàm hiện lỗi tức thì lên màn hình ───────────────
show_error() {
    local TITLE="$1"
    local MSG="$2"
    echo "[ERROR] $TITLE"
    echo "$MSG"
    # Hiện xterm đỏ với nội dung lỗi đầy đủ
    if command -v xterm >/dev/null 2>&1; then
        xterm -fg red -bg black -fs 12 \
              -title "MixtralOS ERROR – $TITLE" \
              -e bash -c "
echo '╔══════════════════════════════════════════╗'
echo '║  MixtralOS – LỖI KHỞI ĐỘNG              ║'
echo '╚══════════════════════════════════════════╝'
echo ''
echo 'MỤC: $TITLE'
echo '──────────────────────────────────────────'
echo '$MSG'
echo ''
echo '══ LOG ĐẦY ĐỦ: $LOG ══'
echo ''
cat '$LOG'
echo ''
echo '══ LỖI PYTHON: $ERR ══'
echo ''
cat '$ERR' 2>/dev/null
echo ''
echo 'Nhấn ENTER để mở shell debug...'
read
exec bash
" &
    fi
}

# ── Chờ X server sẵn sàng ────────────────────────────
echo "[*] Waiting for X server on $DISPLAY..."
X_READY=0
for i in $(seq 1 30); do
    if xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
        X_READY=1
        echo "[✓] X ready after ${i}s"
        break
    fi
    sleep 1
done

if [ "$X_READY" -eq 0 ]; then
    echo "[!] X not ready — trying fbdev Xorg fallback..."
    cat > /tmp/xorg-fbdev.conf << 'XEOF'
Section "Device"
    Identifier "fbdev-card"
    Driver     "fbdev"
    Option     "fbdev" "/dev/fb0"
EndSection
Section "Screen"
    Identifier "fbdev-screen"
    Device     "fbdev-card"
    DefaultDepth 24
EndSection
Section "Monitor"
    Identifier "fbdev-monitor"
EndSection
XEOF
    Xorg :0 vt1 -keeptty -novtswitch -config /tmp/xorg-fbdev.conf &
    sleep 5
    if ! xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
        show_error "X Server Fail" \
"Xorg không khởi động được.
Driver vesa và fbdev đều thất bại.
Xem: /var/log/Xorg.0.log

$(tail -30 /var/log/Xorg.0.log 2>/dev/null)"
        # Fallback: TTY shell
        exec bash
    fi
fi

# ── Nền desktop ───────────────────────────────────────
xsetroot -solid '#080b14' 2>/dev/null || true

# ── dbus ──────────────────────────────────────────────
if command -v dbus-launch >/dev/null 2>&1; then
    eval "$(dbus-launch --sh-syntax 2>/dev/null)" || true
fi

# ── Bootstrap user dirs ───────────────────────────────
/usr/bin/mixtralr-user-bootstrap 2>/dev/null || true

# ── Kiểm tra Python + PyQt6 ──────────────────────────
echo "[*] Checking Python environment..."
if ! python3 -c "import PyQt6.QtWidgets" 2>>"$ERR"; then
    show_error "PyQt6 không tìm thấy" \
"python3-pyqt6 chưa được cài hoặc bị lỗi.
$(python3 -c 'import PyQt6' 2>&1)"
    exec bash
fi

# ── Launch desktop ────────────────────────────────────
cd /usr/share/mixtralr/desktop
echo "[*] Launching splash.py..."
python3 -u splash.py >> "$ERR" 2>&1
EXIT_CODE=$?
echo "[*] splash.py exited with code: $EXIT_CODE"

if [ "$EXIT_CODE" -ne 0 ]; then
    echo "[!] splash.py crashed — trying desktop.py..."
    python3 -u desktop.py >> "$ERR" 2>&1
    EXIT_CODE2=$?
    echo "[*] desktop.py exited with code: $EXIT_CODE2"

    if [ "$EXIT_CODE2" -ne 0 ]; then
        show_error "Desktop Crash" \
"splash.py exit=$EXIT_CODE
desktop.py exit=$EXIT_CODE2

$(tail -40 $ERR)"
        # Mở xterm shell debug, không để màn hình đen
        exec xterm -fg white -bg black -fs 11 \
                   -title "MixtralOS Debug Shell" \
                   -e bash 2>/dev/null || exec bash
    fi
fi
echo "=== $(date '+%F %T') session end ==="
SESS
chmod 0755 /usr/bin/start-mixtralr-session

mkdir -p /usr/share/mixtralr/desktop /usr/local/bin
cp /usr/bin/start-mixtralr-session /usr/share/mixtralr/desktop/ 2>/dev/null || true

# User bootstrap script
cat > /usr/bin/mixtralr-user-bootstrap << 'BOOT'
#!/bin/sh
mkdir -p /home/mixtralr/Desktop /home/mixtralr/.config/mixtralr \
         /home/mixtralr/Documents /home/mixtralr/Pictures
chown -R mixtralr:mixtralr /home/mixtralr/ 2>/dev/null || true
BOOT
chmod 0755 /usr/bin/mixtralr-user-bootstrap

# Hostname
echo "mixtralros" > /etc/hostname
echo "127.0.1.1 mixtralros" >> /etc/hosts

# Quiet boot
echo ""       > /etc/motd
touch /etc/legal; chmod 000 /etc/legal
echo "MixtralOS" > /etc/issue
echo "MixtralOS" > /etc/issue.net

EOF

sudo chmod +x "$CHROOT/setup.sh"
sudo chroot "$CHROOT" /bin/bash /setup.sh
sudo rm -f "$CHROOT/setup.sh"

# ── Copy desktop files ────────────────────────────────────────────
echo "[*] Copying desktop files..."
sudo mkdir -p "$CHROOT/usr/share/mixtralr/desktop"
# FIX #6: rsync đã copy toàn bộ desktop/ kể cả các module mới → bỏ loop thừa
sudo rsync -a "$ROOT/desktop/" "$CHROOT/usr/share/mixtralr/desktop/"
sudo chmod +x \
    "$CHROOT/usr/share/mixtralr/desktop/desktop.py" \
    "$CHROOT/usr/share/mixtralr/desktop/splash.py" 2>/dev/null || true

# ── Copy wallpapers ───────────────────────────────────────────────
echo "[*] Copying wallpapers..."
sudo mkdir -p "$CHROOT/usr/share/mixtralr/picture"

# Copy thư mục picture/ cũ nếu có
if [ -d "$ROOT/picture" ]; then
    sudo rsync -a "$ROOT/picture/" "$CHROOT/usr/share/mixtralr/picture/"
fi

# Copy animon.png từ image/ → wallpaper mặc định
if [ -f "$ROOT/image/animon.png" ]; then
    sudo cp "$ROOT/image/animon.png" "$CHROOT/usr/share/mixtralr/picture/animon.png"
    sudo chown root:root "$CHROOT/usr/share/mixtralr/picture/animon.png"
    sudo chmod 0444    "$CHROOT/usr/share/mixtralr/picture/animon.png"
    echo "[✓] animon.png → /usr/share/mixtralr/picture/ (protected)"
else
    echo "[!] image/animon.png không tìm thấy!"
fi

# Set animon.png làm wallpaper mặc định trong config
sudo mkdir -p "$CHROOT/home/mixtralr/.config/mixtralr"
sudo tee "$CHROOT/home/mixtralr/.config/mixtralr/config.json" > /dev/null << 'WCFG'
{
    "theme": "neon-dark",
    "wallpaper": "/usr/share/mixtralr/picture/animon.png",
    "volume": 75,
    "username": "mixtralr"
}
WCFG
sudo chown -R mixtralr:mixtralr "$CHROOT/home/mixtralr/.config"
echo "[✓] Default wallpaper set → animon.png"

# Bảo vệ wallpaper cũ nếu còn
DEFAULT_WP="$CHROOT/usr/share/mixtralr/picture/mixtralr-ui-d.png"
if [ -f "$DEFAULT_WP" ]; then
    sudo chown root:root "$DEFAULT_WP"
    sudo chmod 0444 "$DEFAULT_WP"
fi

# (Plymouth không dùng nữa — đã thay bằng quiet kernel params)

# Quiet boot — tắt kernel printk spam
sudo mkdir -p "$CHROOT/etc/sysctl.d"
echo "kernel.printk = 3 4 1 3" | sudo tee "$CHROOT/etc/sysctl.d/99-quiet-boot.conf" > /dev/null

# live-config: tắt các hook không cần thiết để boot nhanh hơn
sudo mkdir -p "$CHROOT/etc/live/config.conf.d"
sudo tee "$CHROOT/etc/live/config.conf.d/mixtralr.conf" > /dev/null << 'LCONF'
LIVE_CONFIG_NOROOT=false
LIVE_HOSTNAME=mixtralros
LIVE_USERNAME=mixtralr
LIVE_USER_DEFAULT_GROUPS=audio,cdrom,dip,floppy,video,plugdev,netdev,sudo
LCONF

# ── Initramfs ─────────────────────────────────────────────────────
echo "[*] Updating initramfs..."
sudo chroot "$CHROOT" update-initramfs -u

# ── MXL system ────────────────────────────────────────────────────
echo "[*] Installing MXL system..."
sudo mkdir -p "$CHROOT/usr/share/mixtralr/mxl"
sudo cp "$ROOT/mxl/mxl_runner.py"  "$CHROOT/usr/share/mixtralr/mxl/"
sudo cp "$ROOT/mxl/mxl_builder.py" "$CHROOT/usr/share/mixtralr/mxl/"

sudo tee "$CHROOT/usr/local/bin/mxl-run" > /dev/null << 'EOF'
#!/usr/bin/env bash
exec python3 /usr/share/mixtralr/mxl/mxl_runner.py "$@"
EOF
sudo chmod 0755 "$CHROOT/usr/local/bin/mxl-run"

sudo tee "$CHROOT/usr/local/bin/mxl-builder" > /dev/null << 'EOF'
#!/usr/bin/env bash
exec python3 /usr/share/mixtralr/mxl/mxl_builder.py "$@"
EOF
sudo chmod 0755 "$CHROOT/usr/local/bin/mxl-builder"

# FIX #1: Umount trước khi đóng squashfs
chroot_umount
trap - EXIT

# ── SquashFS ──────────────────────────────────────────────────────
echo "[*] Creating squashfs..."
mkdir -p "$IMAGE/live"
sudo mksquashfs \
    "$CHROOT" \
    "$IMAGE/live/filesystem.squashfs" \
    -comp xz -e boot

# ── Kernel ────────────────────────────────────────────────────────
echo "[*] Copying kernel..."
KERNEL=$(find "$CHROOT/boot" -name "vmlinuz-*" | sort -V | tail -n1)
INITRD=$(find "$CHROOT/boot" -name "initrd.img-*" | sort -V | tail -n1)

[ -n "$KERNEL" ] && [ -f "$KERNEL" ] || { echo "[!] Kernel missing!"; exit 1; }
[ -n "$INITRD" ] && [ -f "$INITRD" ] || { echo "[!] Initrd missing!"; exit 1; }

sudo cp "$KERNEL" "$IMAGE/vmlinuz"
sudo cp "$INITRD" "$IMAGE/initrd"

# ── GRUB config – hỗ trợ BIOS + UEFI + mọi VGA ──────────────────
echo "[*] Creating GRUB config..."
mkdir -p "$IMAGE/boot/grub"

cat > "$IMAGE/boot/grub/grub.cfg" << 'EOF'
# ══════════════════════════════════════════════════════
#  MixtralOS GRUB – Universal + Full Debug on Error
# ══════════════════════════════════════════════════════
set timeout=10
set default=0
set gfxpayload=text
terminal_output console
terminal_input  console
set menu_color_normal=cyan/black
set menu_color_highlight=black/cyan

# ── 1. VirtualBox / VMware (mặc định) ────────────────
menuentry "MixtralOS  [VirtualBox / VMware]" {
    linux /vmlinuz boot=live \
          quiet loglevel=1 \
          nomodeset vga=792 \
          rd.systemd.show_status=false \
          rd.udev.log_level=0 \
          vt.global_cursor_default=0 \
          fsck.mode=skip \
          net.ifnames=0 biosdevname=0
    initrd /initrd
}

# ── 2. Máy thật Intel/AMD GPU ────────────────────────
menuentry "MixtralOS  [Bare Metal – Intel/AMD GPU]" {
    linux /vmlinuz boot=live \
          quiet loglevel=1 \
          vt.global_cursor_default=0 \
          fsck.mode=skip \
          net.ifnames=0 biosdevname=0
    initrd /initrd
}

# ── 3. Safe Mode VESA 800x600 ────────────────────────
menuentry "MixtralOS  [Safe Mode – VESA 800x600]" {
    linux /vmlinuz boot=live \
          nomodeset vga=788 \
          loglevel=3 \
          net.ifnames=0 biosdevname=0
    initrd /initrd
}

# ── 4. DEBUG MODE – hiện toàn bộ lỗi kernel+boot ────
menuentry "MixtralOS  [DEBUG – Full Log on Screen]" {
    linux /vmlinuz boot=live \
          nomodeset vga=788 \
          loglevel=7 \
          systemd.log_level=debug \
          systemd.log_target=console \
          rd.systemd.show_status=true \
          rd.udev.log_level=info \
          ignore_loglevel \
          earlyprintk=vga,keep \
          net.ifnames=0 biosdevname=0
    initrd /initrd
}

# ── 5. Recovery Shell (root) ─────────────────────────
menuentry "MixtralOS  [Recovery Shell]" {
    linux /vmlinuz boot=live \
          nomodeset loglevel=7 \
          ignore_loglevel \
          earlyprintk=vga,keep \
          systemd.unit=rescue.target \
          net.ifnames=0 biosdevname=0
    initrd /initrd
}
EOF

# ── Build ISO (BIOS + UEFI hybrid) ───────────────────────────────
echo "[*] Building ISO (BIOS + UEFI hybrid)..."

sudo grub-mkrescue \
    --modules="part_gpt part_msdos fat ext2 normal boot linux echo all_video gfxterm" \
    -o "$ISO_OUT" \
    "$IMAGE" \
    2>&1

echo ""
echo "====================================="
echo " BUILD thành công – MixtralOS"
echo "====================================="
echo " ISO: $ISO_OUT"
echo " Size: $(du -sh "$ISO_OUT" 2>/dev/null | cut -f1)"
echo ""
echo " Boot options:"
echo "   MixtralOS           → nomodeset (an toàn cho VM)"
echo "   KMS entry           → native GPU (máy thật)"
echo "   Safe Mode           → 800x600 VESA"
echo "   Recovery Shell      → debug"
echo ""
