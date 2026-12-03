package main

import (
	"bytes"
	"database/sql"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestImportPyrogramSession(t *testing.T) {
	dir := t.TempDir()
	input := filepath.Join(dir, "source.sqlite")
	sdb, err := sql.Open("sqlite", input)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := sdb.Exec(`CREATE TABLE sessions (dc_id integer, auth_key blob, user_id integer)`); err != nil {
		t.Fatal(err)
	}
	key := bytes.Repeat([]byte{0x42}, 256)
	if _, err := sdb.Exec(`INSERT INTO sessions VALUES (?,?,?)`, 2, key, 123); err != nil {
		t.Fatal(err)
	}
	sdb.Close()

	output := filepath.Join(dir, "gotd.json")
	if err := importPyrogramSession(input, output); err != nil {
		t.Fatal(err)
	}
	info, err := os.Stat(output)
	if err != nil {
		t.Fatal(err)
	}
	if info.Mode().Perm() != 0o600 {
		t.Fatalf("session mode = %o, want 600", info.Mode().Perm())
	}
	if err := os.Remove(output); err != nil {
		t.Fatal(err)
	}
	sdb, err = sql.Open("sqlite", input)
	if err != nil {
		t.Fatal(err)
	}
	defer sdb.Close()
	if _, err := sdb.Exec(`UPDATE sessions SET auth_key = ?`, []byte("short")); err != nil {
		t.Fatal(err)
	}
	if err := importPyrogramSession(input, output); err == nil || !strings.Contains(err.Error(), "256") {
		t.Fatalf("invalid key accepted: %v", err)
	}
}
