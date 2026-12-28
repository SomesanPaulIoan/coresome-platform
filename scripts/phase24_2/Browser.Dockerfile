# Local test only. Use the pinned Playwright Node and WebKit builds with patched system media plugins.
FROM mcr.microsoft.com/playwright:v1.55.1-noble@sha256:2f29369043d81d6d69a815ceb80760f55e85f5020371ad06a4d996f18503ad1c AS browsers
FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd
RUN apt-get -o Acquire::Retries=2 update -o APT::Update::Error-Mode=any \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates fonts-liberation fonts-noto-color-emoji fonts-unifont libasound2t64 libatk-bridge2.0-0t64 \
    libdrm2 libegl1 libenchant-2-2 libepoxy0 libevent-2.1-7t64 libgbm1 libgles2 libglx0 \
    libgtk-4-1 libgudev-1.0-0 libharfbuzz-icu0 libhyphen0 libmanette-0.2-0 libnotify4 libnss3 libopengl0 \
    libsecret-1-0 libsoup-3.0-0 libwebpdemux2 libwoff1 libxslt1.1 libxshmfence1 libxtst6 libxss1 libgtk-3-0t64 \
    gstreamer1.0-libav gstreamer1.0-plugins-bad gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
    libgstreamer-gl1.0-0 \
 && dpkg --compare-versions "$(dpkg-query -W -f='${Version}' libgstreamer-plugins-bad1.0-0)" ge 1.26.2
# WebKit 2203 links the Noble XML, VPX and ICU ABIs. Install signed,
# tracked Ubuntu packages alongside Resolute's newer sonames.
RUN apt-get -y --no-install-recommends install python3 libc6 libc-bin libc-gconv-modules-extra passwd login.defs libavif16 libwayland-server0 \
 && printf '%s\n' 'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://archive.ubuntu.com/ubuntu noble main universe' \
                   'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://archive.ubuntu.com/ubuntu noble-updates main universe' \
                   'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://security.ubuntu.com/ubuntu noble-security main universe' >/etc/apt/sources.list.d/webkit-abi.list \
 && apt-get -o Acquire::Retries=2 update -o APT::Update::Error-Mode=any \
 && apt-get -y --no-install-recommends install libxml2 libvpx9 libicu74 \
 && rm /etc/apt/sources.list.d/webkit-abi.list /usr/bin/pebble
COPY --from=browsers /usr/bin/node /usr/bin/node
COPY --from=browsers /ms-playwright/webkit-2203 /ms-playwright/webkit-2203
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
USER ubuntu
