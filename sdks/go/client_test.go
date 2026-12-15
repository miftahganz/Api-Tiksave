package tiksave

import (
	"context"
	"testing"
)

func TestSearchSuggestLive(t *testing.T) {
	c := NewClient("")
	res, err := c.SearchSuggest(context.Background(), "kucing")
	if err != nil {
		t.Fatalf("SearchSuggest failed: %v", err)
	}
	if code, _ := res["code"].(float64); code != 0 {
		t.Fatalf("unexpected code: %v", res["code"])
	}
	t.Logf("GO_OK: code=0, data_len=%d", len(res["data"].([]any)))
}
