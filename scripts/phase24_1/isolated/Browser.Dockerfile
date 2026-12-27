# Test only. Keep the matching WebKit build and run already installed browser suites.
FROM mcr.microsoft.com/playwright:v1.55.1-noble@sha256:2f29369043d81d6d69a815ceb80760f55e85f5020371ad06a4d996f18503ad1c
RUN sed -i 's|http://|https://|g' /etc/apt/sources.list.d/ubuntu.sources \
 && apt-get -o Acquire::Retries=2 update -o APT::Update::Error-Mode=any \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --only-upgrade --no-install-recommends \
    apt dbus dbus-bin dbus-daemon dbus-session-bus-common dbus-system-bus-common dbus-user-session \
    dirmngr gpg gpg-agent gpgconf gpgv gstreamer1.0-plugins-bad libapt-pkg6.0t64 libbrotli1 \
    libc-bin libc6 libdbus-1-3 libgstreamer-plugins-bad1.0-0 libssl3t64 libtiff6 login openssl passwd \
 && rm -rf /usr/lib/node_modules/npm /usr/lib/node_modules/yarn /usr/lib/node_modules/corepack \
 && rm -f /usr/bin/npm /usr/bin/npx /usr/bin/yarn /usr/bin/yarnpkg /usr/bin/corepack
USER pwuser
