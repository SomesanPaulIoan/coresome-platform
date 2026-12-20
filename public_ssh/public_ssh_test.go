package main

import (
	"net"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func testConfig() Config {
	return Config{
		Listen:                        ":2222",
		HostKeyFile:                   "/etc/coresome-public-ssh/ssh_host_ed25519_key",
		BrokerSocket:                  "/run/coresome-gateway/public-ssh.sock",
		MaxConnections:                2,
		MaxConnectionsPerIP:           1,
		ConnectionsPerIPPerMinute:     2,
		MaxAuthFailuresPerIPPerMinute: 2,
		MaxSessionsPerConnection:      2,
		HandshakeTimeoutSeconds:       15,
		StatusIntervalSeconds:         1,
	}
}

func TestLoadConfigRejectsUnknownFields(t *testing.T) {
	path := filepath.Join(t.TempDir(), "config.json")
	if err := os.WriteFile(path, []byte(`{"unexpected": true}`), 0o600); err != nil {
		t.Fatal(err)
	}
	if _, err := loadConfig(path); err == nil {
		t.Fatal("expected unknown config field to be rejected")
	}
}

func TestLoadConfigAppliesBoundedDefaults(t *testing.T) {
	path := filepath.Join(t.TempDir(), "config.json")
	if err := os.WriteFile(path, []byte(`{"listen": ":2222"}`), 0o600); err != nil {
		t.Fatal(err)
	}
	cfg, err := loadConfig(path)
	if err != nil {
		t.Fatal(err)
	}
	if cfg.Listen != ":2222" || cfg.MaxConnections != 256 || cfg.MaxSessionsPerConnection != 4 {
		t.Fatalf("unexpected defaults: %+v", cfg)
	}
}

func TestConnectionLimiterEnforcesConcurrencyAndRate(t *testing.T) {
	limiter := newConnectionLimiter(testConfig())
	if !limiter.allowConnection("198.51.100.10") {
		t.Fatal("first connection should be allowed")
	}
	if limiter.allowConnection("198.51.100.10") {
		t.Fatal("per-source concurrent limit was not enforced")
	}
	limiter.release("198.51.100.10")
	if !limiter.allowConnection("198.51.100.10") {
		t.Fatal("second connection in the minute should be allowed")
	}
	limiter.release("198.51.100.10")
	if limiter.allowConnection("198.51.100.10") {
		t.Fatal("per-source connection rate was not enforced")
	}
	if !limiter.allowConnection("203.0.113.20") {
		t.Fatal("an unrelated source should not inherit another source rate")
	}
	limiter.release("203.0.113.20")
	if limiter.authAllowed("203.0.113.20") != true {
		t.Fatal("fresh source should be allowed to authenticate")
	}
	limiter.recordAuthFailure("203.0.113.20")
	limiter.recordAuthFailure("203.0.113.20")
	if limiter.authAllowed("203.0.113.20") {
		t.Fatal("authentication failure limit was not enforced")
	}
}

func TestConnectionLimiterGroupsIPv6ByPrefixAndNormalizesIPv4(t *testing.T) {
	limiter := newConnectionLimiter(testConfig())
	first := net.ParseIP("2001:db8:10:20::1").String()
	second := net.ParseIP("2001:db8:10:20::ffff").String()
	other := net.ParseIP("2001:db8:10:21::1").String()
	if rateLimitKey(first) != rateLimitKey(second) {
		t.Fatal("IPv6 addresses in the same /64 must share a limiter key")
	}
	if rateLimitKey(first) == rateLimitKey(other) {
		t.Fatal("different IPv6 /64 prefixes must have separate limiter keys")
	}
	if rateLimitKey("::ffff:198.51.100.10") != "198.51.100.10" {
		t.Fatal("IPv4-mapped IPv6 must normalize to the IPv4 limiter key")
	}
	if !limiter.allowConnection(first) {
		t.Fatal("first IPv6 client should be allowed")
	}
	if limiter.allowConnection(second) {
		t.Fatal("address rotation inside the same IPv6 /64 bypassed the limit")
	}
	limiter.release(first)
	if !limiter.allowConnection(other) {
		t.Fatal("an unrelated IPv6 /64 should not inherit another prefix limit")
	}
	limiter.release(other)
}

func TestSOCKS5RejectsNonLoopbackProxy(t *testing.T) {
	if _, err := dialThroughSOCKS5("192.0.2.5:1080", "100.64.0.1", 22, time.Second); err == nil {
		t.Fatal("non-loopback SOCKS5 proxy must be rejected")
	}
}

func TestSourceHashDoesNotExposeAddress(t *testing.T) {
	hashed := hashedSource("198.51.100.44")
	if hashed == "198.51.100.44" || len(hashed) != 16 {
		t.Fatalf("unexpected source hash %q", hashed)
	}
}
