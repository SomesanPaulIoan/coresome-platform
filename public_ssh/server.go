package main

import (
	"context"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"errors"
	"fmt"
	"log/slog"
	"net"
	"os"
	"sync"
	"time"

	"golang.org/x/crypto/ssh"
)

type ipState struct {
	active     int
	connects   int
	failures   int
	windowFrom time.Time
}

type connectionLimiter struct {
	mu           sync.Mutex
	states       map[string]*ipState
	maxActive    int
	connectsRate int
	failuresRate int
}

func newConnectionLimiter(cfg Config) *connectionLimiter {
	return &connectionLimiter{
		states:       make(map[string]*ipState),
		maxActive:    cfg.MaxConnectionsPerIP,
		connectsRate: cfg.ConnectionsPerIPPerMinute,
		failuresRate: cfg.MaxAuthFailuresPerIPPerMinute,
	}
}

func (limiter *connectionLimiter) stateLocked(ip string) *ipState {
	state := limiter.states[ip]
	now := time.Now()
	if state == nil {
		state = &ipState{windowFrom: now}
		limiter.states[ip] = state
	} else if now.Sub(state.windowFrom) >= time.Minute {
		state.connects = 0
		state.failures = 0
		state.windowFrom = now
	}
	return state
}

func (limiter *connectionLimiter) allowConnection(ip string) bool {
	limiter.mu.Lock()
	defer limiter.mu.Unlock()
	state := limiter.stateLocked(rateLimitKey(ip))
	if state.active >= limiter.maxActive || state.connects >= limiter.connectsRate || state.failures >= limiter.failuresRate {
		return false
	}
	state.active++
	state.connects++
	return true
}

func (limiter *connectionLimiter) release(ip string) {
	limiter.mu.Lock()
	defer limiter.mu.Unlock()
	state := limiter.stateLocked(rateLimitKey(ip))
	if state.active > 0 {
		state.active--
	}
}

func (limiter *connectionLimiter) authAllowed(ip string) bool {
	limiter.mu.Lock()
	defer limiter.mu.Unlock()
	state := limiter.stateLocked(rateLimitKey(ip))
	return state.failures < limiter.failuresRate
}

func (limiter *connectionLimiter) recordAuthFailure(ip string) {
	limiter.mu.Lock()
	defer limiter.mu.Unlock()
	limiter.stateLocked(rateLimitKey(ip)).failures++
}

func (limiter *connectionLimiter) prune() {
	limiter.mu.Lock()
	defer limiter.mu.Unlock()
	now := time.Now()
	for ip, state := range limiter.states {
		if state.active == 0 && now.Sub(state.windowFrom) > 10*time.Minute {
			delete(limiter.states, ip)
		}
	}
}

type PublicSSHServer struct {
	config      Config
	broker      *BrokerClient
	limiter     *connectionLimiter
	server      *ssh.ServerConfig
	connections chan struct{}
}

func NewPublicSSHServer(cfg Config, broker *BrokerClient) (*PublicSSHServer, error) {
	keyBytes, err := os.ReadFile(cfg.HostKeyFile)
	if err != nil {
		return nil, fmt.Errorf("read SSH host key: %w", err)
	}
	signer, err := ssh.ParsePrivateKey(keyBytes)
	if err != nil {
		return nil, fmt.Errorf("parse SSH host key: %w", err)
	}
	if signer.PublicKey().Type() != ssh.KeyAlgoED25519 {
		return nil, errors.New("public SSH host key must be Ed25519")
	}
	server := &PublicSSHServer{
		config:      cfg,
		broker:      broker,
		limiter:     newConnectionLimiter(cfg),
		connections: make(chan struct{}, cfg.MaxConnections),
	}
	sshConfig := &ssh.ServerConfig{
		MaxAuthTries:      3,
		ServerVersion:     "SSH-2.0-CoresomeSSH_1.0",
		PublicKeyCallback: server.publicKeyCallback,
	}
	sshConfig.AddHostKey(signer)
	server.server = sshConfig
	slog.Info("public SSH ingress configured",
		"host_key_fingerprint", ssh.FingerprintSHA256(signer.PublicKey()),
		"listen", cfg.Listen,
	)
	return server, nil
}

func remoteIP(address net.Addr) string {
	if tcp, ok := address.(*net.TCPAddr); ok {
		return tcp.IP.String()
	}
	host, _, err := net.SplitHostPort(address.String())
	if err == nil {
		return host
	}
	return ""
}

// rateLimitKey normalizes IPv4 and groups IPv6 clients by /64. A single IPv6
// customer normally receives at least a /64, so per-/128 keys would let it
// bypass connection and authentication-failure limits by rotating addresses.
func rateLimitKey(ip string) string {
	parsed := net.ParseIP(ip)
	if parsed == nil {
		return ip
	}
	if ipv4 := parsed.To4(); ipv4 != nil {
		return ipv4.String()
	}
	return parsed.Mask(net.CIDRMask(64, 128)).String() + "/64"
}

func hashedSource(ip string) string {
	digest := sha256.Sum256([]byte("coresome-public-ssh-v1:" + ip))
	return hex.EncodeToString(digest[:])[:16]
}

func (server *PublicSSHServer) publicKeyCallback(metadata ssh.ConnMetadata, key ssh.PublicKey) (*ssh.Permissions, error) {
	ip := remoteIP(metadata.RemoteAddr())
	if ip == "" || !server.limiter.authAllowed(ip) {
		slog.Warn("public SSH authentication rate limited", "source", hashedSource(ip))
		return nil, errors.New("permission denied")
	}
	keyType := key.Type()
	if keyType != ssh.KeyAlgoED25519 && keyType != ssh.KeyAlgoRSA &&
		keyType != ssh.KeyAlgoECDSA256 && keyType != ssh.KeyAlgoECDSA384 && keyType != ssh.KeyAlgoECDSA521 {
		server.limiter.recordAuthFailure(ip)
		return nil, errors.New("permission denied")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
	defer cancel()
	response, err := server.broker.Authorize(
		ctx,
		metadata.User(),
		keyType,
		base64.StdEncoding.EncodeToString(key.Marshal()),
		ssh.FingerprintSHA256(key),
		ip,
	)
	if err != nil {
		server.limiter.recordAuthFailure(ip)
		slog.Warn("public SSH authorization unavailable",
			"source", hashedSource(ip), "reason", err.Error())
		return nil, errors.New("permission denied")
	}
	if !response.Active || response.AuthToken == "" {
		server.limiter.recordAuthFailure(ip)
		slog.Info("public SSH authorization denied",
			"source", hashedSource(ip), "reason", sanitizeReason(response.Reason))
		return nil, errors.New("permission denied")
	}
	return &ssh.Permissions{Extensions: map[string]string{
		"coresome-auth-token": response.AuthToken,
	}}, nil
}

func sanitizeReason(reason string) string {
	if reason == "" {
		return "denied"
	}
	if len(reason) > 64 {
		return reason[:64]
	}
	return reason
}

func (server *PublicSSHServer) Serve(listener net.Listener) error {
	for {
		conn, err := listener.Accept()
		if err != nil {
			if errors.Is(err, net.ErrClosed) {
				return nil
			}
			return err
		}
		ip := remoteIP(conn.RemoteAddr())
		if ip == "" || !server.limiter.allowConnection(ip) {
			_ = conn.Close()
			continue
		}
		select {
		case server.connections <- struct{}{}:
			go server.handleConnection(conn, ip)
		default:
			server.limiter.release(ip)
			_ = conn.Close()
		}
	}
}

func (server *PublicSSHServer) handleConnection(networkConn net.Conn, ip string) {
	defer func() {
		<-server.connections
		server.limiter.release(ip)
		_ = networkConn.Close()
	}()
	if tcp, ok := networkConn.(*net.TCPConn); ok {
		_ = tcp.SetKeepAlive(true)
		_ = tcp.SetKeepAlivePeriod(30 * time.Second)
	}
	_ = networkConn.SetDeadline(time.Now().Add(time.Duration(server.config.HandshakeTimeoutSeconds) * time.Second))
	serverConn, channels, requests, err := ssh.NewServerConn(networkConn, server.server)
	if err != nil {
		slog.Info("public SSH handshake rejected", "source", hashedSource(ip), "reason", err.Error())
		return
	}
	_ = networkConn.SetDeadline(time.Time{})
	defer serverConn.Close()
	token := serverConn.Permissions.Extensions["coresome-auth-token"]
	if token == "" {
		return
	}
	backendContext, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	backend, err := openBackend(backendContext, server.broker, token)
	cancel()
	if err != nil {
		slog.Warn("public SSH backend unavailable", "source", hashedSource(ip), "reason", sanitizeReason(err.Error()))
		return
	}
	defer backend.Close()

	stopWatch := make(chan struct{})
	defer close(stopWatch)
	go server.watchAuthorization(stopWatch, backend, serverConn, ip)

	go func() {
		for request := range requests {
			request.Reply(false, nil)
		}
	}()

	sessions := make(chan struct{}, server.config.MaxSessionsPerConnection)
	var sessionWait sync.WaitGroup
	for newChannel := range channels {
		if newChannel.ChannelType() != "session" {
			_ = newChannel.Reject(ssh.Prohibited, "forwarding and non-session channels are disabled")
			continue
		}
		select {
		case sessions <- struct{}{}:
			channel, sessionRequests, acceptErr := newChannel.Accept()
			if acceptErr != nil {
				<-sessions
				continue
			}
			sessionWait.Add(1)
			go func() {
				defer sessionWait.Done()
				defer func() { <-sessions }()
				handleSession(channel, sessionRequests, backend)
			}()
		default:
			_ = newChannel.Reject(ssh.ResourceShortage, "session limit reached")
		}
	}
	sessionWait.Wait()
	backend.Close()
}

func (server *PublicSSHServer) watchAuthorization(stop <-chan struct{}, backend *backendConnection, connection *ssh.ServerConn, ip string) {
	ticker := time.NewTicker(time.Duration(server.config.StatusIntervalSeconds) * time.Second)
	defer ticker.Stop()
	for {
		select {
		case <-stop:
			return
		case <-ticker.C:
			ctx, cancel := context.WithTimeout(context.Background(), 6*time.Second)
			response, err := server.broker.Status(ctx, backend.leaseID)
			cancel()
			if err != nil || !response.Active {
				slog.Info("public SSH session revoked", "source", hashedSource(ip))
				backend.Close()
				_ = connection.Close()
				return
			}
		}
	}
}
