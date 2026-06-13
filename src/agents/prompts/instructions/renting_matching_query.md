# Runtime Listing Reference Context

Use the TOON payload below only as structured shortlist memory from recent turns.
This payload is internal context, not user-facing content.

How to use it:

- use it only to resolve which previously shortlisted property the user is referring to
- if the latest turn clearly points to one prior listing, populate `reference_listing_id`
- keep the reference as an internal anchor; do not turn it into numeric filters
- if the user is refining search from that anchor, keep the reference field while still producing the new `semantic_query` and `filters`
- if the latest turn stays ambiguous after reading this payload, leave the reference field as `null`
- never invent a listing reference that is not grounded in this payload

The payload may include:

- `selection_reference_map.by_ordinal`: shortlist order already mapped to listing references
- `selection_reference_map.default_reference`: a safe default only when one exact candidate was established
- `candidates`: candidate rows with their internal `id` and factual fields

```toon
{listing_reference_context?}
```

# Filter Mapping Hints

When extracting structured filters, also map explicit categorical constraints when present:

- `property_type`, `apartment_type`, `house_type`, `land_type`, `commercial_type`
- `property_direction`, `balcony_direction`
- `furnishing_status`
- `legal_information`
- `province_name`, `district_name`, `ward_name`

Use categorical and address filters only when the latest request (or clearly grounded reference context) states them explicitly.
Keep canonical province/city, district, and ward names in the address filters; keep project, street, building, block, unit, and lifestyle clues in `semantic_query`.
When a canonical province/city, district, or ward is represented in `filters`, do not repeat that same location level in `semantic_query`.
