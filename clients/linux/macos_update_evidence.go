// SPDX-License-Identifier: AGPL-3.0-or-later
//go:build linux || darwin

package main

import (
	"encoding/json"
	"errors"
	"regexp"
	"strings"
)

const maxMacUpdates = 100

type macUpdateItem struct {
	Name      string `json:"name"`
	Installed string `json:"installed"`
	Available string `json:"available"`
}

type macUpdateCheck struct {
	Status string          `json:"status"`
	Items  []macUpdateItem `json:"items"`
}

type macUpdateEvidence struct {
	CheckedAt string         `json:"checked_at"`
	Build     string         `json:"build"`
	Apple     macUpdateCheck `json:"apple"`
	Homebrew  macUpdateCheck `json:"homebrew"`
}

var appleUpdateVersion = regexp.MustCompile(`(?:^|,\s*)Version:\s*([^,]+)`)

func appleUpdateItems(raw string) ([]macUpdateItem, error) {
	items := []macUpdateItem{}
	labels := map[string]bool{}
	label := ""
	empty := false
	for _, line := range strings.Split(raw, "\n") {
		line = strings.TrimSpace(line)
		switch {
		case line == "No new software available." || line == "Found no new software.":
			empty = true
		case strings.HasPrefix(line, "* Label:"):
			if label != "" {
				return nil, errors.New("unterminated Apple update entry")
			}
			label = strings.TrimSpace(strings.TrimPrefix(line, "* Label:"))
		case label != "" && strings.HasPrefix(line, "Title:"):
			match := appleUpdateVersion.FindStringSubmatch(line)
			if len(match) != 2 || labels[label] || !observationText(label, 200) || !observationText(strings.TrimSpace(match[1]), 120) {
				return nil, errors.New("unsupported Apple update entry")
			}
			labels[label] = true
			items = append(items, macUpdateItem{Name: label, Available: strings.TrimSpace(match[1])})
			label = ""
		}
	}
	if label != "" || (len(items) == 0) != empty || len(items) > maxMacUpdates {
		return nil, errors.New("incomplete Apple update listing")
	}
	return items, nil
}

func brewUpdateItems(raw []byte, suffix string) ([]macUpdateItem, error) {
	var data struct {
		Formulae *[]struct {
			Name      string   `json:"name"`
			Installed []string `json:"installed_versions"`
			Available string   `json:"current_version"`
		} `json:"formulae"`
	}
	if json.Unmarshal(raw, &data) != nil || data.Formulae == nil || len(*data.Formulae) > maxMacUpdates {
		return nil, errors.New("invalid Homebrew formula listing")
	}
	items := []macUpdateItem{}
	for _, formula := range *data.Formulae {
		installed := strings.Join(formula.Installed, ", ")
		if !observationText(formula.Name+suffix, 200) || !observationText(installed, 120) ||
			!observationText(formula.Available, 120) {
			return nil, errors.New("invalid Homebrew version evidence")
		}
		items = append(items, macUpdateItem{formula.Name + suffix, installed, formula.Available})
	}
	return items, nil
}
