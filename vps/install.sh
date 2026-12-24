#!/usr/bin/env bash
# 装到自己的 Linux 服务器上（亚马逊的 Ubuntu、Amazon Linux 2023 都行）：bash vps/install.sh
# 做四件事：试取一遍数据；设好每周二早上的定时；开一个网页；建一个推送频道。
# 换了 IP、改了 settings，就再跑一次。不要了：bash vps/install.sh remove
set -euo pipefail
cd "$(dirname "$0")/.."
DIR=$PWD; CONF=vps/settings; UNITS=${UNITS:-/etc/systemd/system}
SUDO=; [ "$(id -u)" = 0 ] || SUDO=sudo
stop() { echo "$1"; exit 1; }
command -v systemctl > /dev/null || stop '这台机器没有 systemd，装不了。可以自己用 cron 每周二跑一次 python3 vps/lamp.py run'

if [ "${1:-}" = remove ]; then
  $SUDO systemctl disable --now liquidity-lamp.timer liquidity-lamp-web.service || true
  $SUDO rm -f "$UNITS/liquidity-lamp.service" "$UNITS/liquidity-lamp.timer" "$UNITS/liquidity-lamp-web.service"
  $SUDO systemctl daemon-reload; echo '定时和网页都停了，数据还在这个文件夹里。'; exit 0
fi

PY=$(command -v python3) || stop '这台机器没有 python3，先装一个'
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 9))' || stop 'python3 太旧，要 3.9 以上'

if [ ! -f "$CONF" ]; then
  word() { "$PY" -c 'import secrets; print(secrets.token_hex(5))'; }
  (umask 077; cat > "$CONF" <<END
# 网页的端口，和网址最后那一段（别人猜不到就打不开）
PORT=8787
KEY=$(word)
# 推送：手机上装 ntfy，订阅下面这个名字。不要就删掉等号后面的字
NTFY=liquidity-$(word)
# 想推到 Telegram，就填机器人的 token 和你的 chat id
TG_TOKEN=
TG_CHAT=
END
  )
fi
PORT=$(sed -n 's/^PORT=//p' "$CONF"); KEY=$(sed -n 's/^KEY=//p' "$CONF"); NTFY=$(sed -n 's/^NTFY=//p' "$CONF")
IP=$(curl -fsS -m 8 https://checkip.amazonaws.com || echo 你的服务器IP); URL="http://$IP:$PORT/$KEY/"
sed -i '/^URL=/d' "$CONF"; echo "URL=$URL" >> "$CONF"

echo '先把每个网站试取一遍，两三分钟……'
"$PY" scripts/update.py --trial || echo '上面写着没取到的，在这台服务器上不通。其余的照常更新，那几个会停在旧数据。'
"$PY" scripts/build.py

unit() { $SUDO tee "$UNITS/$1" > /dev/null; }
unit liquidity-lamp.service <<END
[Unit]
Description=liquidity lamp: update
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
User=$(id -un)
WorkingDirectory=$DIR
ExecStart="$PY" "$DIR/vps/lamp.py" run
END
unit liquidity-lamp.timer <<END
[Unit]
Description=liquidity lamp: Tuesday 08:49 Singapore time

[Timer]
OnCalendar=Tue *-*-* 08:49:00 Asia/Singapore
Persistent=true

[Install]
WantedBy=timers.target
END
unit liquidity-lamp-web.service <<END
[Unit]
Description=liquidity lamp: page
After=network-online.target

[Service]
User=$(id -un)
WorkingDirectory=$DIR
ExecStart="$PY" "$DIR/vps/lamp.py" serve
Restart=always
RestartSec=5
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=read-only
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
END
$SUDO systemctl daemon-reload
$SUDO systemctl enable --now liquidity-lamp.timer
$SUDO systemctl enable liquidity-lamp-web.service
$SUDO systemctl restart liquidity-lamp-web.service
"$PY" vps/lamp.py push

cat <<END

装好了。
网址  $URL
      打不开，就去亚马逊后台给这台机器放行 TCP $PORT（Lightsail 在 Networking，EC2 在 Security groups）
推送  ${NTFY:+手机装 ntfy，订阅 $NTFY 。}想用 Telegram，填 $DIR/vps/settings 里那两行
定时  每周二早上 8:49（新加坡时间）启动，满两周才更新
END
