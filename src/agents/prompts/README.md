# Prompt Layering

This directory separates reusable agent prompt assets into three layers:

- `descriptions/`: short static agent descriptions passed via `description`
- `static_instructions/`: stable operating rules passed via `static_instruction` so ADK can cache them
- `instructions/`: per-turn runtime context passed via `instruction`, typically session-state references or time context

Prompt design rules:

- keep durable role, workflow, and schema guidance in `static_instructions/`
- keep dynamic runtime data in `instructions/`
- keep `descriptions/` short and role-oriented; avoid duplicating workflow, examples, or long output rules there
- omit the `instruction` file entirely for agents that do not need per-turn prompt context
- never move session-state placeholders such as `{property_detail_process_result?}` into `static_instructions/`
