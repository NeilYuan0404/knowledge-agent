# Host Research OS with private project ownership

Status: accepted product direction, 2026-12-05; implementation architecture pending.

Research OS will be a hosted website for medical researchers, each owning multiple
private projects, because browser access without installing or maintaining a local
service is the highest priority. The initial invite-only pilot will serve two
researchers; the product owner's Inclisiran study is a validation case rather than
a product boundary.

## Considered Options

- Per-researcher self-hosting, as proposed in the earlier Research OS plan: rejected
  as the primary delivery model because installation and maintenance obstruct pilot
  access for the intended audience.
- Browser-only conversations, as recorded in ADR-0002 for the historical article
  product: unsuitable for the new hosted workspace's persistent project memory and
  recovery requirements. ADR-0002 remains historical; no application migration is
  claimed here.
- URL-only literature ownership in ADR-0001: not the Research OS material policy.
  The new product accepts explicitly uploaded documents and preserves source-linked
  research records, while external literature access depends on verified services.

## Consequences

The platform must enforce user/project isolation, authorize outbound model context,
restrict operational access, and provide persistent records, backup and recovery,
and defined deletion. Users do not need provider keys. Start with free APIs and
infrastructure, with visible quotas and no automatic paid fallback; feasibility
and providers remain unverified. See the
[product definition](../research-os-product-definition.md) for authoritative scope.
