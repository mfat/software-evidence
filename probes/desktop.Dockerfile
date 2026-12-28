# Debian 13 slim, Linux amd64. Only the image build has network access.
FROM debian:13-slim@sha256:110eb7328fd5fe79e6ffe98b9049db1d444f645f6978f5b3575aefdf998d4dea
RUN apt-get -o Acquire::Retries=3 update && \
    DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
      python3 bash coreutils procps passwd xauth xvfb x11-utils x11-xkb-utils xdotool openbox \
      dbus-daemon dbus-x11 fonts-dejavu-core fonts-dejavu-mono hicolor-icon-theme adwaita-icon-theme \
      libgtk-4-1 libadwaita-1-0 libegl1 libgl1 libgl1-mesa-dri libopengl0 libx11-xcb1 \
      libxcb-dri2-0 libxcb-dri3-0 libwayland-client0 libasound2t64 libjack-jackd2-0 libpipewire-0.3-0t64 \
      libusb-1.0-0 libice6 libsm6 libcom-err2 libgpg-error0 libstdc++6 libxkbcommon-x11-0 \
      openssh-client ca-certificates && \
    rm -rf /var/lib/apt/lists/* && \
    groupadd --gid 12000 tester && useradd --no-create-home --uid 12000 --gid 12000 --shell /bin/bash tester
COPY desktop_session.py desktop_sshpilot.py desktop_flickterm.py desktop.Dockerfile /opt/check/
ENV HOME=/home/tester USER=tester LOGNAME=tester SHELL=/bin/bash LANG=C.UTF-8
WORKDIR /tmp
USER 12000:12000
ENTRYPOINT ["python3","-I","-B","/opt/check/desktop_session.py"]
