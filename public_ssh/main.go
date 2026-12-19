package main

import (
	"flag"
	"fmt"
	"log/slog"
	"net"
	"os"
	"os/signal"
	"syscall"
	"time"
)

func main() {
	configPath := flag.String("config", "/etc/coresome-public-ssh/config.json", "configuration file")
	flag.Parse()
	slog.SetDefault(slog.New(slog.NewTextHandler(os.Stderr, &slog.HandlerOptions{Level: slog.LevelInfo})))
	cfg, err := loadConfig(*configPath)
	if err != nil {
		slog.Error("invalid public SSH configuration", "error", err)
		os.Exit(2)
	}
	broker := NewBrokerClient(cfg.BrokerSocket)
	server, err := NewPublicSSHServer(cfg, broker)
	if err != nil {
		slog.Error("public SSH server initialization failed", "error", err)
		os.Exit(1)
	}
	listener, err := net.Listen("tcp", cfg.Listen)
	if err != nil {
		slog.Error("public SSH listener failed", "error", err)
		os.Exit(1)
	}
	fmt.Printf("CORESOME_PUBLIC_SSH_READY listen=%s\n", listener.Addr().String())
	stop := make(chan os.Signal, 1)
	signal.Notify(stop, syscall.SIGTERM, syscall.SIGINT)
	serveErr := make(chan error, 1)
	go func() { serveErr <- server.Serve(listener) }()
	go func() {
		ticker := time.NewTicker(5 * time.Minute)
		defer ticker.Stop()
		for range ticker.C {
			server.limiter.prune()
		}
	}()
	select {
	case sig := <-stop:
		slog.Info("public SSH shutdown requested", "signal", sig.String())
		_ = listener.Close()
	case err := <-serveErr:
		if err != nil {
			slog.Error("public SSH listener stopped", "error", err)
			os.Exit(1)
		}
	}
	_ = listener.Close()
	time.Sleep(250 * time.Millisecond)
}
