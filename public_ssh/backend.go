package main

import (
	"context"
	"encoding/base64"
	"errors"
	"fmt"
	"net"
	"strconv"
	"sync"
	"time"

	"golang.org/x/crypto/ssh"
)

type backendConnection struct {
	client  *ssh.Client
	leaseID string
	broker  *BrokerClient
	once    sync.Once
}

func openBackend(ctx context.Context, broker *BrokerClient, authToken string) (*backendConnection, error) {
	response, err := broker.Backend(ctx, authToken)
	if err != nil {
		return nil, err
	}
	if !response.Active || response.Backend == nil || response.LeaseID == "" {
		reason := response.Reason
		if reason == "" {
			reason = "backend_not_authorized"
		}
		return nil, errors.New(reason)
	}
	endpoint := response.Backend
	if endpoint.Port < 1 || endpoint.Port > 65535 {
		return nil, errors.New("backend port is invalid")
	}
	if net.ParseIP(endpoint.Host) == nil {
		return nil, errors.New("backend host is invalid")
	}
	hostPublic, _, _, _, err := ssh.ParseAuthorizedKey([]byte(endpoint.HostPublicKey))
	if err != nil {
		return nil, fmt.Errorf("backend host key: %w", err)
	}
	if ssh.FingerprintSHA256(hostPublic) != endpoint.HostKeyFingerprint {
		return nil, errors.New("backend host key fingerprint mismatch")
	}
	privateBytes, err := base64.StdEncoding.DecodeString(endpoint.PrivateKey)
	if err != nil {
		return nil, errors.New("backend access key is malformed")
	}
	privateSigner, err := ssh.ParsePrivateKey(privateBytes)
	if err != nil {
		return nil, errors.New("backend access key cannot be parsed")
	}
	conn, err := dialThroughSOCKS5(
		endpoint.SOCKS5Proxy,
		endpoint.Host,
		endpoint.Port,
		10*time.Second,
	)
	if err != nil {
		_ = broker.CloseBackend(context.Background(), response.LeaseID)
		return nil, err
	}
	clientConfig := &ssh.ClientConfig{
		User: "root",
		Auth: []ssh.AuthMethod{
			ssh.PublicKeys(privateSigner),
		},
		HostKeyCallback: func(_ string, _ net.Addr, key ssh.PublicKey) error {
			if ssh.FingerprintSHA256(key) != endpoint.HostKeyFingerprint {
				return errors.New("workload SSH host key changed")
			}
			return nil
		},
		Timeout:       10 * time.Second,
		ClientVersion: "SSH-2.0-CoresomeSSHBackend_1.0",
	}
	addr := net.JoinHostPort(endpoint.Host, strconv.Itoa(endpoint.Port))
	clientConn, channels, requests, err := ssh.NewClientConn(conn, addr, clientConfig)
	if err != nil {
		_ = conn.Close()
		_ = broker.CloseBackend(context.Background(), response.LeaseID)
		return nil, fmt.Errorf("backend SSH handshake failed: %w", err)
	}
	return &backendConnection{
		client:  ssh.NewClient(clientConn, channels, requests),
		leaseID: response.LeaseID,
		broker:  broker,
	}, nil
}

func (backend *backendConnection) Close() {
	backend.once.Do(func() {
		if backend.client != nil {
			_ = backend.client.Close()
		}
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		_ = backend.broker.CloseBackend(ctx, backend.leaseID)
	})
}
