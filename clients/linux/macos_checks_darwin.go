// SPDX-License-Identifier: AGPL-3.0-or-later

package main

import (
	"context"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"time"
)

func runMacUpdateTool(path string, timeout time.Duration, includeStderr bool, args ...string) ([]byte, error) {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	cmd := exec.CommandContext(ctx, path, args...)
	home, err := os.UserHomeDir()
	if err != nil {
		return nil, err
	}
	cmd.Env = []string{"PATH=/usr/bin:/bin:/usr/sbin:/sbin", "HOME=" + home, "LC_ALL=C",
		"HOMEBREW_NO_AUTO_UPDATE=1", "HOMEBREW_NO_ANALYTICS=1", "HOMEBREW_NO_ENV_HINTS=1"}
	out := &cappedBuffer{limit: 1 << 20}
	cmd.Stdout = out
	if includeStderr {
		cmd.Stderr = out
	}
	err = cmd.Run()
	return out.Bytes(), err
}

func brewUpdateCheck() macUpdateCheck {
	result := macUpdateCheck{Status: "unavailable", Items: []macUpdateItem{}}
	for _, prefix := range []string{"/opt/homebrew", "/usr/local"} {
		path := filepath.Join(prefix, "bin", "brew")
		if _, err := os.Lstat(path); os.IsNotExist(err) {
			continue
		} else if err != nil {
			return macUpdateCheck{Status: "error", Items: []macUpdateItem{}}
		}
		resolved, err := filepath.EvalSymlinks(path)
		if err != nil || (resolved != path && resolved != filepath.Join(prefix, "Homebrew", "bin", "brew")) {
			return macUpdateCheck{Status: "error", Items: []macUpdateItem{}}
		}
		info, err := os.Stat(resolved)
		if err != nil || !info.Mode().IsRegular() || info.Mode().Perm()&0022 != 0 {
			return macUpdateCheck{Status: "error", Items: []macUpdateItem{}}
		}
		owner, ok := info.Sys().(*syscall.Stat_t)
		if !ok || (owner.Uid != 0 && owner.Uid != uint32(os.Geteuid())) {
			return macUpdateCheck{Status: "error", Items: []macUpdateItem{}}
		}
		raw, err := runMacUpdateTool(path, 25*time.Second, false, "outdated", "--formula", "--json=v2")
		if err != nil {
			return macUpdateCheck{Status: "error", Items: []macUpdateItem{}}
		}
		items, err := brewUpdateItems(raw, " ("+prefix+")")
		if err != nil || len(result.Items)+len(items) > maxMacUpdates {
			return macUpdateCheck{Status: "error", Items: []macUpdateItem{}}
		}
		result.Items = append(result.Items, items...)
		result.Status = "ok"
	}
	return result
}

func (s *store) macUpdateEvidence(build string) (*macUpdateEvidence, error) {
	const cacheLimit = 128 << 10
	cache := filepath.Join(s.dir, "macos-update-cache.json")
	now := time.Now().UTC()
	raw, err := safeRead(cache, cacheLimit)
	if err != nil && !os.IsNotExist(err) {
		return nil, err
	}
	var evidence macUpdateEvidence
	if err == nil && decode(raw, &evidence) == nil && evidence.Build == build {
		checked, err := time.Parse(time.RFC3339, evidence.CheckedAt)
		if err == nil && !checked.After(now) && now.Sub(checked) < 6*time.Hour {
			return &evidence, nil
		}
	}
	evidence = macUpdateEvidence{Build: build, CheckedAt: now.Format(time.RFC3339)}
	evidence.Apple = macUpdateCheck{Status: "error", Items: []macUpdateItem{}}
	raw, err = runMacUpdateTool("/usr/sbin/softwareupdate", 90*time.Second, true, "--list")
	if err == nil {
		if items, parseErr := appleUpdateItems(string(raw)); parseErr == nil {
			evidence.Apple = macUpdateCheck{Status: "ok", Items: items}
		}
	}
	evidence.Homebrew = brewUpdateCheck()
	raw, err = json.Marshal(evidence)
	if err != nil {
		return nil, err
	}
	return &evidence, writePrivate(cache, raw)
}
