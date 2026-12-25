package haproxy

import (
	"context"
	"fmt"

	"github.com/biptec/opnsense-go/pkg/api"
)

type haIdentity struct {
	name   string
	policy string
}

// HAProxy sync preserves the name and HA policy but assigns receiver-local
// UUIDs. Search only after a definitive missing UUID on an HA-managed object.
// Read the candidate by UUID before accepting it: list rows may display the
// policy label instead of the selected policy ID.
func lookupReplica[Model, Row any](
	identity func(*Model) haIdentity,
	search func(context.Context) (*api.SearchResponse[Row], error),
	item func(Row) namedRemoteItem,
) func(context.Context, *Model) (string, error) {
	return func(ctx context.Context, prior *Model) (string, error) {
		key := identity(prior)
		if key.name == "" || key.policy == "" {
			return "", nil
		}
		result, err := search(ctx)
		if err != nil {
			return "", err
		}
		if result == nil || result.Rows == nil || result.Total != len(result.Rows) {
			return "", fmt.Errorf("incomplete HAProxy search for %q", key.name)
		}
		var id string
		for _, row := range result.Rows {
			candidate := item(row)
			if candidate.Name == "" || candidate.ID == "" {
				return "", fmt.Errorf("invalid HAProxy search row for %q", key.name)
			}
			if candidate.Name != key.name {
				continue
			}
			if id != "" {
				return "", fmt.Errorf("multiple HAProxy objects named %q", key.name)
			}
			id = candidate.ID
		}
		return id, nil
	}
}
