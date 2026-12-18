package main

import "testing"

func TestSummarizeClients(t *testing.T) {
	rows := []crmClient{
		{Role: "клиент", Stage: "покупал", Activity: "активный (≤30 дн.)"},
		{Role: "клиент", Stage: "постоянный", Activity: "спящий (>4 мес.)"},
		{Role: "клиент", Stage: "интересовался", Activity: "остывает (1–4 мес.)", Review: 1},
		{Role: "нет данных", Review: 1},
	}
	got := summarizeClients(rows)
	want := crmSummary{Total: 4, Clients: 3, Active: 1, Bought: 2, Dormant: 1, Review: 2}
	if got != want {
		t.Fatalf("got %+v, want %+v", got, want)
	}
}
