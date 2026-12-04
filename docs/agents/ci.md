# Reading a failed CI job

`gh run view --log-failed` and `gh run view --job <id> --log` print nothing for a cancelled job (one that hit its time limit), and `gh pr checks` has no `--json` here. These work for any failed or cancelled job:

1. Find the run and job ids: `gh pr checks <pr>` lists each job's URL, `.../actions/runs/<run-id>/job/<job-id>`.
2. See which step failed: `gh run view <run-id> --json jobs --jq '.jobs[] | select(.conclusion != "success") | {name, conclusion, steps: [.steps[] | select(.conclusion != "success" and .conclusion != "skipped") | .name]}'`
3. Read the job's log: `gh api repos/NeilYuan0404/knowledge-agent/actions/jobs/<job-id>/logs | tail -60`

A job cancelled during setup (for example while installing dependencies) ran no tests: rerun it with `gh run rerun <run-id> --failed` rather than looking for a test failure.
