package main

import (
	"encoding/binary"
	"errors"
	"fmt"
	"io"
	"net"
	"strconv"
	"time"
)

func dialThroughSOCKS5(proxyAddress, targetHost string, targetPort int, timeout time.Duration) (net.Conn, error) {
	proxyHost, proxyPortText, err := net.SplitHostPort(proxyAddress)
	if err != nil {
		return nil, fmt.Errorf("invalid SOCKS5 proxy: %w", err)
	}
	proxyIP := net.ParseIP(proxyHost)
	if proxyIP == nil || !proxyIP.IsLoopback() {
		return nil, errors.New("SOCKS5 proxy must be loopback")
	}
	dialer := net.Dialer{Timeout: timeout}
	conn, err := dialer.Dial("tcp", net.JoinHostPort(proxyHost, proxyPortText))
	if err != nil {
		return nil, fmt.Errorf("connect SOCKS5 proxy: %w", err)
	}
	fail := func(err error) (net.Conn, error) {
		conn.Close()
		return nil, err
	}
	_ = conn.SetDeadline(time.Now().Add(timeout))
	if _, err := conn.Write([]byte{0x05, 0x01, 0x00}); err != nil {
		return fail(fmt.Errorf("SOCKS5 greeting: %w", err))
	}
	var greeting [2]byte
	if _, err := io.ReadFull(conn, greeting[:]); err != nil {
		return fail(fmt.Errorf("SOCKS5 greeting response: %w", err))
	}
	if greeting != [2]byte{0x05, 0x00} {
		return fail(errors.New("SOCKS5 proxy refused unauthenticated loopback session"))
	}
	targetIP := net.ParseIP(targetHost)
	if targetIP == nil {
		return fail(errors.New("SOCKS5 target must be a literal address"))
	}
	request := []byte{0x05, 0x01, 0x00}
	if ipv4 := targetIP.To4(); ipv4 != nil {
		request = append(request, 0x01)
		request = append(request, ipv4...)
	} else if ipv6 := targetIP.To16(); ipv6 != nil {
		request = append(request, 0x04)
		request = append(request, ipv6...)
	} else {
		return fail(errors.New("SOCKS5 target address is invalid"))
	}
	portBytes := make([]byte, 2)
	binary.BigEndian.PutUint16(portBytes, uint16(targetPort))
	request = append(request, portBytes...)
	if _, err := conn.Write(request); err != nil {
		return fail(fmt.Errorf("SOCKS5 connect request: %w", err))
	}
	var header [4]byte
	if _, err := io.ReadFull(conn, header[:]); err != nil {
		return fail(fmt.Errorf("SOCKS5 connect response: %w", err))
	}
	if header[0] != 0x05 {
		return fail(errors.New("SOCKS5 proxy returned an invalid version"))
	}
	if header[1] != 0x00 {
		return fail(fmt.Errorf("SOCKS5 connect failed with status %s", strconv.Itoa(int(header[1]))))
	}
	var addressLength int
	switch header[3] {
	case 0x01:
		addressLength = 4
	case 0x04:
		addressLength = 16
	case 0x03:
		var length [1]byte
		if _, err := io.ReadFull(conn, length[:]); err != nil {
			return fail(fmt.Errorf("SOCKS5 domain length: %w", err))
		}
		addressLength = int(length[0])
	default:
		return fail(errors.New("SOCKS5 proxy returned an invalid address type"))
	}
	remaining := make([]byte, addressLength+2)
	if _, err := io.ReadFull(conn, remaining); err != nil {
		return fail(fmt.Errorf("SOCKS5 bound address: %w", err))
	}
	_ = conn.SetDeadline(time.Time{})
	return conn, nil
}
