package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"time"
)

const maxBrokerResponseBytes = 256 * 1024

type BrokerClient struct {
	socketPath string
}

func NewBrokerClient(socketPath string) *BrokerClient {
	return &BrokerClient{socketPath: socketPath}
}

type BackendEndpoint struct {
	Host               string  `json:"host"`
	Port               int     `json:"port"`
	HostPublicKey      string  `json:"host_public_key"`
	HostKeyFingerprint string  `json:"host_key_fingerprint"`
	PrivateKey         string  `json:"private_key"`
	SOCKS5Proxy        string  `json:"socks5_proxy"`
	ExpiresAt          float64 `json:"expires_at"`
}

type BrokerResponse struct {
	OK        bool             `json:"ok"`
	Active    bool             `json:"active"`
	Reason    string           `json:"reason"`
	AuthToken string           `json:"auth_token"`
	LeaseID   string           `json:"lease_id"`
	ExpiresAt float64          `json:"expires_at"`
	Backend   *BackendEndpoint `json:"backend"`
}

func (client *BrokerClient) call(ctx context.Context, payload map[string]any) (BrokerResponse, error) {
	var response BrokerResponse
	dialer := net.Dialer{Timeout: 5 * time.Second}
	conn, err := dialer.DialContext(ctx, "unix", client.socketPath)
	if err != nil {
		return response, fmt.Errorf("connect broker: %w", err)
	}
	defer conn.Close()
	deadline := time.Now().Add(30 * time.Second)
	if configured, ok := ctx.Deadline(); ok && configured.Before(deadline) {
		deadline = configured
	}
	_ = conn.SetDeadline(deadline)
	if err := json.NewEncoder(conn).Encode(payload); err != nil {
		return response, fmt.Errorf("encode broker request: %w", err)
	}
	limited := io.LimitReader(conn, maxBrokerResponseBytes+1)
	raw, err := io.ReadAll(limited)
	if err != nil {
		return response, fmt.Errorf("read broker response: %w", err)
	}
	if len(raw) > maxBrokerResponseBytes {
		return response, errors.New("broker response exceeded the size limit")
	}
	if err := json.Unmarshal(raw, &response); err != nil {
		return response, fmt.Errorf("decode broker response: %w", err)
	}
	if !response.OK {
		reason := response.Reason
		if reason == "" {
			reason = "broker_denied"
		}
		return response, errors.New(reason)
	}
	return response, nil
}

func (client *BrokerClient) Authorize(ctx context.Context, route, keyType, keyBase64, fingerprint, clientIP string) (BrokerResponse, error) {
	return client.call(ctx, map[string]any{
		"action":          "authorize",
		"route_username":  route,
		"key_type":        keyType,
		"key_base64":      keyBase64,
		"key_fingerprint": fingerprint,
		"client_ip":       clientIP,
	})
}

func (client *BrokerClient) Backend(ctx context.Context, authToken string) (BrokerResponse, error) {
	return client.call(ctx, map[string]any{
		"action":     "backend",
		"auth_token": authToken,
	})
}

func (client *BrokerClient) Status(ctx context.Context, leaseID string) (BrokerResponse, error) {
	return client.call(ctx, map[string]any{
		"action":   "status",
		"lease_id": leaseID,
	})
}

func (client *BrokerClient) CloseBackend(ctx context.Context, leaseID string) error {
	_, err := client.call(ctx, map[string]any{
		"action":   "close",
		"lease_id": leaseID,
	})
	return err
}
