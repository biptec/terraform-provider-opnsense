package haproxy

import (
	"context"
	"errors"
	"testing"

	"github.com/biptec/opnsense-go/pkg/api"
)

func TestLookupReplica(t *testing.T) {
	type response = api.SearchResponse[namedRemoteItem]
	endpoint := haIdentity{"backend", "endpoint"}
	local := haIdentity{"backend", ""}
	candidate := namedRemoteItem{"new", "backend"}
	one := &response{Total: 1, Rows: []namedRemoteItem{candidate}}
	for _, tc := range []struct {
		name      string
		prior     haIdentity
		result    *response
		err       error
		wantID    string
		wantError bool
	}{
		{"same name on peer", endpoint, one, nil, "new", false},
		{"local object", local, one, nil, "", false},
		{"import with no name", haIdentity{}, one, nil, "", false},
		{"absent", endpoint, &response{Rows: []namedRemoteItem{}}, nil, "", false},
		{"different name", haIdentity{"other", "endpoint"}, one, nil, "", false},
		{"duplicate", endpoint, &response{Total: 2, Rows: []namedRemoteItem{candidate, {"second", "backend"}}}, nil, "", true},
		{"no UUID", endpoint, &response{Total: 1, Rows: []namedRemoteItem{{"", "backend"}}}, nil, "", true},
		{"missing rows", endpoint, &response{}, nil, "", true},
		{"incomplete", endpoint, &response{Total: 2, Rows: []namedRemoteItem{candidate}}, nil, "", true},
		{"search failed", endpoint, nil, errors.New("network error"), "", true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			find := lookupReplica(func(prior *haIdentity) haIdentity { return *prior }, func(context.Context) (*response, error) {
				if tc.prior.name == "" || tc.prior.policy == "" {
					t.Fatal("unexpected search for a local or untracked resource")
				}
				return tc.result, tc.err
			}, func(row namedRemoteItem) namedRemoteItem { return row })
			id, err := find(t.Context(), &tc.prior)
			if id != tc.wantID || (err != nil) != tc.wantError {
				t.Fatalf("id=%q err=%v", id, err)
			}
		})
	}
}
