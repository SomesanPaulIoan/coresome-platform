package main

import (
	"bufio"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
	"encoding/binary"
	"encoding/json"
	"encoding/pem"
	"fmt"
	"io"
	"net"
	"os"
	"path/filepath"
	"testing"
	"time"

	"golang.org/x/crypto/ssh"
)

func testSigner(t *testing.T) (ssh.Signer, string) {
	t.Helper()
	_, private, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	signer, err := ssh.NewSignerFromKey(private)
	if err != nil {
		t.Fatal(err)
	}
	return signer, string(ssh.MarshalAuthorizedKey(signer.PublicKey()))
}

func writeKeyPair(t *testing.T) (ssh.Signer, string) {
	t.Helper()
	_, private, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	actual, err := ssh.NewSignerFromKey(private)
	if err != nil {
		t.Fatal(err)
	}
	block, err := ssh.MarshalPrivateKey(private, "")
	if err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(t.TempDir(), "host_ed25519")
	if err := os.WriteFile(path, pem.EncodeToMemory(block), 0o600); err != nil {
		t.Fatal(err)
	}
	if actual.PublicKey().Type() != ssh.KeyAlgoED25519 {
		t.Fatal("unexpected generated key type")
	}
	return actual, path
}

func startTestSOCKS5(t *testing.T) string {
	t.Helper()
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = listener.Close() })
	go func() {
		for {
			conn, err := listener.Accept()
			if err != nil {
				return
			}
			go func(client net.Conn) {
				defer client.Close()
				var greeting [3]byte
				if _, err := io.ReadFull(client, greeting[:]); err != nil || greeting != [3]byte{5, 1, 0} {
					return
				}
				_, _ = client.Write([]byte{5, 0})
				var header [4]byte
				if _, err := io.ReadFull(client, header[:]); err != nil || header[0] != 5 || header[1] != 1 {
					return
				}
				var host string
				switch header[3] {
				case 1:
					raw := make([]byte, 4)
					if _, err := io.ReadFull(client, raw); err != nil {
						return
					}
					host = net.IP(raw).String()
				case 4:
					raw := make([]byte, 16)
					if _, err := io.ReadFull(client, raw); err != nil {
						return
					}
					host = net.IP(raw).String()
				default:
					return
				}
				var portBytes [2]byte
				if _, err := io.ReadFull(client, portBytes[:]); err != nil {
					return
				}
				upstream, err := net.Dial("tcp", net.JoinHostPort(host, fmt.Sprint(binary.BigEndian.Uint16(portBytes[:]))))
				if err != nil {
					_, _ = client.Write([]byte{5, 5, 0, 1, 0, 0, 0, 0, 0, 0})
					return
				}
				defer upstream.Close()
				_, _ = client.Write([]byte{5, 0, 0, 1, 127, 0, 0, 1, 0, 0})
				done := make(chan struct{}, 1)
				go func() { _, _ = io.Copy(upstream, client); done <- struct{}{} }()
				_, _ = io.Copy(client, upstream)
				<-done
			}(conn)
		}
	}()
	return listener.Addr().String()
}

func startTestBackend(t *testing.T, accessSigner ssh.Signer) (string, string, string) {
	t.Helper()
	hostSigner, hostPublic := testSigner(t)
	config := &ssh.ServerConfig{
		PublicKeyCallback: func(_ ssh.ConnMetadata, key ssh.PublicKey) (*ssh.Permissions, error) {
			if string(ssh.MarshalAuthorizedKey(key)) != string(ssh.MarshalAuthorizedKey(accessSigner.PublicKey())) {
				return nil, fmt.Errorf("unexpected key")
			}
			return &ssh.Permissions{}, nil
		},
		ServerVersion: "SSH-2.0-CoresomeTestBackend_1.0",
	}
	config.AddHostKey(hostSigner)
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = listener.Close() })
	go func() {
		for {
			conn, err := listener.Accept()
			if err != nil {
				return
			}
			go func(client net.Conn) {
				defer client.Close()
				serverConn, channels, requests, err := ssh.NewServerConn(client, config)
				if err != nil {
					return
				}
				defer serverConn.Close()
				go ssh.DiscardRequests(requests)
				for channel := range channels {
					if channel.ChannelType() != "session" {
						_ = channel.Reject(ssh.UnknownChannelType, "session only")
						continue
					}
					sessionChannel, sessionRequests, err := channel.Accept()
					if err != nil {
						continue
					}
					go func(ch ssh.Channel, reqs <-chan *ssh.Request) {
						defer ch.Close()
						for request := range reqs {
							if request.Type != "exec" {
								request.Reply(false, nil)
								continue
							}
							var payload struct{ Command string }
							if err := ssh.Unmarshal(request.Payload, &payload); err != nil {
								request.Reply(false, nil)
								return
							}
							request.Reply(true, nil)
							_, _ = fmt.Fprintf(ch, "ok:%s\n", payload.Command)
							_, _ = ch.SendRequest("exit-status", false, ssh.Marshal(struct{ Status uint32 }{Status: 0}))
							return
						}
					}(sessionChannel, sessionRequests)
				}
			}(conn)
		}
	}()
	return listener.Addr().String(), hostPublic, ssh.FingerprintSHA256(hostSigner.PublicKey())
}

func startTestBroker(t *testing.T, backendAddress, backendPublic, backendFingerprint, privateKey, socksProxy string) string {
	t.Helper()
	socket := filepath.Join(t.TempDir(), "broker.sock")
	listener, err := net.Listen("unix", socket)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = listener.Close() })
	privateBytes, err := os.ReadFile(privateKey)
	if err != nil {
		t.Fatal(err)
	}
	backendHost, backendPort, err := net.SplitHostPort(backendAddress)
	if err != nil {
		t.Fatal(err)
	}
	go func() {
		for {
			conn, err := listener.Accept()
			if err != nil {
				return
			}
			var request map[string]any
			if err := json.NewDecoder(bufio.NewReader(conn)).Decode(&request); err != nil {
				_ = conn.Close()
				continue
			}
			response := map[string]any{"ok": true}
			switch request["action"] {
			case "authorize":
				response["active"] = true
				response["auth_token"] = "test-token"
			case "backend":
				response["active"] = true
				response["lease_id"] = "test-lease"
				response["backend"] = map[string]any{
					"host": backendHost, "port": mustPort(t, backendPort),
					"host_public_key": backendPublic, "host_key_fingerprint": backendFingerprint,
					"private_key":  base64.StdEncoding.EncodeToString(privateBytes),
					"socks5_proxy": socksProxy, "expires_at": time.Now().Add(time.Hour).Unix(),
				}
			case "status":
				response["active"] = true
			case "close":
				response["closed"] = true
			}
			_ = json.NewEncoder(conn).Encode(response)
			_ = conn.Close()
		}
	}()
	return socket
}

func mustPort(t *testing.T, value string) int {
	t.Helper()
	var port int
	if _, err := fmt.Sscan(value, &port); err != nil {
		t.Fatal(err)
	}
	return port
}

func TestPublicSSHExecProxyEndToEnd(t *testing.T) {
	accessSigner, accessKeyPath := writeKeyPair(t)
	backendAddress, backendPublic, backendFingerprint := startTestBackend(t, accessSigner)
	socksProxy := startTestSOCKS5(t)
	brokerSocket := startTestBroker(t, backendAddress, backendPublic, backendFingerprint, accessKeyPath, socksProxy)

	serverSigner, hostKeyPath := writeKeyPair(t)
	cfg := testConfig()
	cfg.HostKeyFile = hostKeyPath
	cfg.BrokerSocket = brokerSocket
	server, err := NewPublicSSHServer(cfg, NewBrokerClient(brokerSocket))
	if err != nil {
		t.Fatal(err)
	}
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = listener.Close() })
	go func() { _ = server.Serve(listener) }()

	clientKey, _ := testSigner(t)
	clientConfig := &ssh.ClientConfig{
		User: "cs-" + "0123456789abcdef0123",
		Auth: []ssh.AuthMethod{ssh.PublicKeys(clientKey)},
		HostKeyCallback: func(_ string, _ net.Addr, key ssh.PublicKey) error {
			if ssh.FingerprintSHA256(key) != ssh.FingerprintSHA256(serverSigner.PublicKey()) {
				return fmt.Errorf("unexpected ingress host key")
			}
			return nil
		},
		Timeout: 5 * time.Second,
	}
	client, err := ssh.Dial("tcp", listener.Addr().String(), clientConfig)
	if err != nil {
		t.Fatal(err)
	}
	defer client.Close()
	session, err := client.NewSession()
	if err != nil {
		t.Fatal(err)
	}
	output, err := session.Output("echo integration-ok")
	if err != nil {
		t.Fatal(err)
	}
	if string(output) != "ok:echo integration-ok\n" {
		t.Fatalf("unexpected proxied output %q", string(output))
	}
}
