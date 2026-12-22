- A person can confirm a deleted test file: when deletions are all `test_integrity` found, a commit is refused and
  names `CHOCK_ALLOW=test-integrity`, as a deleted file has no line for a waiver. An agent's commit ignores it, and `ci`
  and the turn's end still refuse.
