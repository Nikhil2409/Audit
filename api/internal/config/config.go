package config

import (
	"errors"
	"fmt"
	"net/url"
	"os"
	"time"

	"gopkg.in/yaml.v3"
)

type Config struct {
	Server struct {
		Listen string `yaml:"listen"`
	} `yaml:"server"`

	Upstream struct {
		BaseURL string        `yaml:"base_url"`
		Timeout time.Duration `yaml:"timeout"`
	} `yaml:"upstream"`

	FakeLLM struct {
		Listen string `yaml:"listen"`
	} `yaml:"fakellm"`
}

// LoadConfig only reads and parses. Each program validates what it needs.
func LoadConfig(path string) (Config, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return Config{}, fmt.Errorf("reading config: %w", err)
	}
	var cfg Config
	if err := yaml.Unmarshal(data, &cfg); err != nil {
		return Config{}, fmt.Errorf("parsing config: %w", err)
	}
	return cfg, nil
}

// ValidateProxy checks the fields the proxy needs.
func (c Config) ValidateProxy() error {
	if c.Server.Listen == "" {
		return errors.New("invalid config: server.listen is required")
	}
	if c.Upstream.BaseURL == "" {
		return errors.New("invalid config: upstream.base_url is required")
	}
	u, err := url.Parse(c.Upstream.BaseURL)
	if err != nil || (u.Scheme != "http" && u.Scheme != "https") || u.Host == "" {
		return fmt.Errorf("invalid config: upstream.base_url %q is not a valid http(s) URL", c.Upstream.BaseURL)
	}
	if c.Upstream.Timeout <= 0 {
		return errors.New("invalid config: upstream.timeout must be greater than 0 (e.g. 10s)")
	}
	return nil
}

// ValidateFakeLLM checks the fields the fake LLM needs.
func (c Config) ValidateFakeLLM() error {
	if c.FakeLLM.Listen == "" {
		return errors.New("invalid config: fakellm.listen is required")
	}
	return nil
}
