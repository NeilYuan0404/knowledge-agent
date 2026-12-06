# Coding standards

Judgement calls for review. Anything a tool can check belongs in a lint rule, a pre-commit hook or a CI job instead.

## Tests

**Every new test can go red on the behaviour it names.** For each assertion, say what would have to break for it to fail. Flag assertions that pass whatever the code does, such as a reload check on a state that looks the same whether or not it was saved, or a race test whose timing never hits the race. A test written after its code earns the same check: break the behaviour and watch it fail.

## Researcher-facing text

**Text the Researcher reads is in Chinese.** That includes backend messages the UI shows as they are, such as an objective's pause question or a Conversation reply the server writes. Flag English in those places; API error details and logs may stay in English.

## Comments and commit messages

**Doc comments and commit messages describe what the code does.** Read each claim against the code it describes: who wins a merge, when a status is saved, which errors a function handles. Flag a claim the code contradicts, and say which of the two is wrong.
