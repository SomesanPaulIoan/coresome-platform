package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"os"
	"path/filepath"
	"strings"
)

const defaults = `{
  "listen": ":2222",
  "host_key_file": "/etc/coresome-public-ssh/ssh_host_ed25519_key",
  "broker_socket": "/run/coresome-gateway/public-ssh.sock",
  "max_connections": 256,
  "max_connections_per_ip": 8,
  "connections_per_ip_per_minute": 30,
  "max_auth_failures_per_ip_per_minute": 20,
  "max_sessions_per_connection": 4,
  "handshake_timeout_seconds": 15,
  "status_interval_seconds": 1
}`

type Config struct {
	Listen                        string `json:"listen"`
	HostKeyFile                   string `json:"host_key_file"`
	BrokerSocket                  string `json:"broker_socket"`
	MaxConnections                int    `json:"max_connections"`
	MaxConnectionsPerIP           int    `json:"max_connections_per_ip"`
	ConnectionsPerIPPerMinute     int    `json:"connections_per_ip_per_minute"`
	MaxAuthFailuresPerIPPerMinute int    `json:"max_auth_failures_per_ip_per_minute"`
	MaxSessionsPerConnection      int    `json:"max_sessions_per_connection"`
	HandshakeTimeoutSeconds       int    `json:"handshake_timeout_seconds"`
	StatusIntervalSeconds         int    `json:"status_interval_seconds"`
}

func loadConfig(path string) (Config, error) {
	var cfg Config
	if err := json.Unmarshal([]byte(defaults), &cfg); err != nil {
		return cfg, err
	}
	raw, err := os.ReadFile(path)
	if err != nil {
		return cfg, fmt.Errorf("read config: %w", err)
	}
	decoder := json.NewDecoder(strings.NewReader(string(raw)))
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(&cfg); err != nil {
		return cfg, fmt.Errorf("decode config: %w", err)
	}
	if err := cfg.validate(); err != nil {
		return cfg, err
	}
	return cfg, nil
}

func (cfg Config) validate() error {
	if cfg.Listen == "" {
		return errors.New("listen address is required")
	}
	_, port, err := net.SplitHostPort(cfg.Listen)
	if err != nil || port == "" {
		return errors.New("listen address must include an explicit port")
	}
	if !filepath.IsAbs(cfg.HostKeyFile) {
		return errors.New("host_key_file must be absolute")
	}
	if !filepath.IsAbs(cfg.BrokerSocket) {
		return errors.New("broker_socket must be absolute")
	}
	if cfg.MaxConnections < 1 || cfg.MaxConnections > 4096 {
		return errors.New("max_connections is outside the safe range")
	}
	if cfg.MaxConnectionsPerIP < 1 || cfg.MaxConnectionsPerIP > cfg.MaxConnections {
		return errors.New("max_connections_per_ip is outside the safe range")
	}
	if cfg.ConnectionsPerIPPerMinute < 1 || cfg.ConnectionsPerIPPerMinute > 1000 {
		return errors.New("connections_per_ip_per_minute is outside the safe range")
	}
	if cfg.MaxAuthFailuresPerIPPerMinute < 1 || cfg.MaxAuthFailuresPerIPPerMinute > 1000 {
		return errors.New("max_auth_failures_per_ip_per_minute is outside the safe range")
	}
	if cfg.MaxSessionsPerConnection < 1 || cfg.MaxSessionsPerConnection > 16 {
		return errors.New("max_sessions_per_connection is outside the safe range")
	}
	if cfg.HandshakeTimeoutSeconds < 5 || cfg.HandshakeTimeoutSeconds > 60 {
		return errors.New("handshake_timeout_seconds is outside the safe range")
	}
	if cfg.StatusIntervalSeconds < 1 || cfg.StatusIntervalSeconds > 10 {
		return errors.New("status_interval_seconds is outside the safe range")
	}
	return nil
}
