package main

import (
	"errors"
	"fmt"
	"io"
	"sync"

	"golang.org/x/crypto/ssh"
)

const maxSessionRequestBytes = 64 * 1024

func handleSession(channel ssh.Channel, requests <-chan *ssh.Request, backend *backendConnection) {
	var ptyPayload []byte
	started := false
	for request := range requests {
		if len(request.Payload) > maxSessionRequestBytes {
			request.Reply(false, nil)
			continue
		}
		switch request.Type {
		case "pty-req":
			if started || ptyPayload != nil {
				request.Reply(false, nil)
				continue
			}
			ptyPayload = append([]byte(nil), request.Payload...)
			request.Reply(true, nil)
		case "env":
			// Do not forward client environment into the workload. The host
			// agent injects the reviewed read-only environment profile.
			request.Reply(false, nil)
		case "shell", "exec", "subsystem":
			if started {
				request.Reply(false, nil)
				continue
			}
			var subsystem string
			if request.Type == "subsystem" {
				var payload struct{ Name string }
				if err := ssh.Unmarshal(request.Payload, &payload); err != nil || payload.Name != "sftp" {
					request.Reply(false, nil)
					continue
				}
				subsystem = payload.Name
			}
			if request.Type == "exec" {
				var payload struct{ Command string }
				if err := ssh.Unmarshal(request.Payload, &payload); err != nil || payload.Command == "" {
					request.Reply(false, nil)
					continue
				}
			}
			session, err := startBackendSession(backend, request.Type, request.Payload, subsystem, ptyPayload)
			if err != nil {
				request.Reply(false, nil)
				sendDeniedMessage(channel, "Coresome: the authorized workload could not start this session.\r\n")
				sendExitStatus(channel, 126)
				_ = channel.Close()
				return
			}
			request.Reply(true, nil)
			started = true
			proxySession(channel, requests, session)
			return
		default:
			request.Reply(false, nil)
		}
	}
	if !started {
		sendExitStatus(channel, 255)
		_ = channel.Close()
	}
}

type backendSession struct {
	channel  ssh.Channel
	requests <-chan *ssh.Request
}

func startBackendSession(backend *backendConnection, requestType string, payload []byte, _ string, ptyPayload []byte) (*backendSession, error) {
	channel, requests, err := backend.client.OpenChannel("session", nil)
	if err != nil {
		return nil, err
	}
	if ptyPayload != nil {
		ok, err := channel.SendRequest("pty-req", true, ptyPayload)
		if err != nil || !ok {
			_ = channel.Close()
			return nil, errors.New("workload PTY request was rejected")
		}
	}
	ok, err := channel.SendRequest(requestType, true, payload)
	if err != nil || !ok {
		_ = channel.Close()
		return nil, errors.New("workload session request was rejected")
	}
	return &backendSession{channel: channel, requests: requests}, nil
}

func proxySession(channel ssh.Channel, requests <-chan *ssh.Request, session *backendSession) {
	var output sync.WaitGroup
	output.Add(2)
	go func() {
		defer output.Done()
		_, _ = io.Copy(channel, session.channel)
	}()
	go func() {
		defer output.Done()
		_, _ = io.Copy(channel.Stderr(), session.channel.Stderr())
	}()
	go func() {
		_, _ = io.Copy(session.channel, channel)
		_ = session.channel.CloseWrite()
	}()
	done := make(chan uint32, 1)
	go func() { done <- waitBackendSession(session) }()

	for {
		select {
		case request, ok := <-requests:
			if !ok {
				_ = session.channel.Close()
				<-done
				output.Wait()
				_ = channel.Close()
				return
			}
			handleSessionRequest(session, request)
		case status := <-done:
			output.Wait()
			sendExitStatus(channel, status)
			_ = channel.Close()
			return
		}
	}
}

func waitBackendSession(session *backendSession) uint32 {
	var status uint32 = 255
	for request := range session.requests {
		switch request.Type {
		case "exit-status":
			var payload struct{ Status uint32 }
			if err := ssh.Unmarshal(request.Payload, &payload); err == nil {
				status = payload.Status
			}
			request.Reply(false, nil)
		case "exit-signal":
			status = 255
			request.Reply(false, nil)
		default:
			request.Reply(false, nil)
		}
	}
	return status
}

func handleSessionRequest(session *backendSession, request *ssh.Request) {
	if len(request.Payload) > maxSessionRequestBytes {
		request.Reply(false, nil)
		return
	}
	switch request.Type {
	case "window-change":
		ok, err := session.channel.SendRequest("window-change", false, request.Payload)
		request.Reply(ok && err == nil, nil)
	case "signal":
		var payload struct{ Signal string }
		if err := ssh.Unmarshal(request.Payload, &payload); err != nil || payload.Signal == "" {
			request.Reply(false, nil)
			return
		}
		_, err := session.channel.SendRequest(
			"signal",
			false,
			ssh.Marshal(struct{ Signal string }{Signal: payload.Signal}),
		)
		request.Reply(err == nil, nil)
	default:
		request.Reply(false, nil)
	}
}

func sendExitStatus(channel ssh.Channel, status uint32) {
	_, _ = channel.SendRequest("exit-status", false, ssh.Marshal(struct{ Status uint32 }{Status: status}))
}

func sendDeniedMessage(channel ssh.Channel, message string) {
	_, _ = fmt.Fprint(channel.Stderr(), message)
}
