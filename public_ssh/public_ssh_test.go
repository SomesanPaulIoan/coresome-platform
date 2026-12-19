package main

import (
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
